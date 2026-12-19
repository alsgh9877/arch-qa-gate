"""``--profile archaeology-heritage`` extension for submission-document-checker.

The existing checker is not modified. This module emits a rules JSON that the
checker already understands (``required_items`` + ``leftover_patterns``), and
can run the heritage-specific checks directly through ``arch_qa_gate``.

Usage from a checkout of submission-document-checker::

    python -m archaeology_heritage_profile --write-rules rules/archaeology_heritage.json
    python presubmit_check.py <제출폴더> --rules rules/archaeology_heritage.json
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

PROFILE_NAME = "archaeology-heritage"

DEFAULT_REQUIRED_TERMS: tuple[str, ...] = ("유구", "출토유물", "도면", "도판")
DEFAULT_REQUIRED_ITEMS: tuple[str, ...] = (
    "조사 개요",
    "조사 방법",
    "유구",
    "출토유물",
    "도면",
    "도판",
)
DEFAULT_LEFTOVER_PATTERNS: tuple[dict[str, str], ...] = (
    {"regex": r"OOO+", "level": "치명", "message": "미완성 자리표시자(OOO)가 남아 있습니다."},
    {"regex": r"○{2,}", "level": "치명", "message": "미완성 자리표시자(○)가 남아 있습니다."},
    {"regex": r"TODO", "level": "주의", "message": "TODO 표시가 남아 있습니다."},
    {"regex": r"미정", "level": "주의", "message": "'미정' 표기가 남아 있습니다."},
    {"regex": r"작성\s*예정", "level": "주의", "message": "'작성 예정' 표기가 남아 있습니다."},
)


@dataclass(frozen=True)
class HeritageProfile:
    name: str = PROFILE_NAME
    required_terms: tuple[str, ...] = DEFAULT_REQUIRED_TERMS
    required_items: tuple[str, ...] = DEFAULT_REQUIRED_ITEMS
    leftover_patterns: tuple[dict[str, str], ...] = DEFAULT_LEFTOVER_PATTERNS
    figure_kinds: tuple[str, ...] = ("도면", "도판")
    metadata: dict[str, str] = field(default_factory=dict)

    def to_rules(self, *, reference_date: str | None = None) -> dict:
        """Build a rules document compatible with presubmit_check.py."""
        rules: dict = {
            "title": "매장유산 보고서 사전 검수 (archaeology-heritage)",
            "files": {
                "allowed_ext": [".hwpx", ".hwp", ".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff"],
                "max_file_mb": None,
                "max_total_mb": None,
                "name_regex": None,
            },
            "attachments": [],
            "required_items": list(self.required_items),
            "leftover_patterns": [dict(item) for item in self.leftover_patterns],
            "manual_checks": [
                "유구·출토유물 수량이 유물대장과 일치하는지 확인",
                "도면·도판 번호가 1부터 연속되는지 확인",
                "구측지계와 신측지계 좌표가 혼용되지 않았는지 확인",
                "동명이유적·복수 조사구역 표기가 구분되는지 확인",
            ],
            "profile": {
                "name": self.name,
                "required_terms": list(self.required_terms),
                "figure_kinds": list(self.figure_kinds),
            },
        }
        if reference_date:
            rules["reference_date"] = reference_date
        return rules

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "required_terms": list(self.required_terms),
            "required_items": list(self.required_items),
            "leftover_patterns": [dict(item) for item in self.leftover_patterns],
            "figure_kinds": list(self.figure_kinds),
            "metadata": dict(self.metadata),
        }


def load_profile(path: str | Path | None = None) -> HeritageProfile:
    """Load a profile override, falling back to the built-in defaults."""
    if path is None:
        return HeritageProfile()
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return HeritageProfile(
        name=str(payload.get("name", PROFILE_NAME)),
        required_terms=tuple(payload.get("required_terms", DEFAULT_REQUIRED_TERMS)),
        required_items=tuple(payload.get("required_items", DEFAULT_REQUIRED_ITEMS)),
        leftover_patterns=tuple(payload.get("leftover_patterns", DEFAULT_LEFTOVER_PATTERNS)),
        figure_kinds=tuple(payload.get("figure_kinds", ("도면", "도판"))),
        metadata=dict(payload.get("metadata", {})),
    )


def run_checks(
    paths: Iterable[str | Path],
    *,
    profile: HeritageProfile | None = None,
) -> list:
    """Run heritage checks with arch_qa_gate and return CheckResult objects."""
    from arch_qa_gate import hwpx_scanner

    active = profile or HeritageProfile()
    return hwpx_scanner.scan_paths(paths, required_terms=active.required_terms)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="매장유산 보고서 검수 프로파일")
    parser.add_argument("--write-rules", help="호환 규칙 JSON을 저장할 경로")
    parser.add_argument("--reference-date", help="기준일 YYYY-MM-DD")
    parser.add_argument("--check", nargs="+", help="검사할 문서 경로")
    parser.add_argument("--json", help="검사 결과 JSON 저장 경로")
    args = parser.parse_args(argv)

    profile = HeritageProfile()
    if args.write_rules:
        target = Path(args.write_rules)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(
                profile.to_rules(reference_date=args.reference_date),
                ensure_ascii=False,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        print(f"rules: {target}")

    if args.check:
        from arch_qa_gate.models import build_report

        results = run_checks(args.check, profile=profile)
        report = build_report(results)
        if args.json:
            target = Path(args.json)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"report: {target}")
        return 0 if report["summary"]["fatal"] == 0 else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
