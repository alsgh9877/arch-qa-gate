"""Scan HWPX/TXT deliverables for required heritage sections and leftovers."""
from __future__ import annotations

import html
import re
import zipfile
from pathlib import Path
from typing import Iterable, Sequence

from .models import CheckResult, Severity

DEFAULT_REQUIRED_TERMS: tuple[str, ...] = ("유구", "출토유물", "도면", "도판")
DEFAULT_PLACEHOLDERS: tuple[tuple[str, str], ...] = (
    (r"OOO+", "OOO"),
    (r"○{2,}", "○"),
    (r"TODO", "TODO"),
    (r"미정(?!비|리|형|착|제|련|돈)", "미정"),
    (r"작성\s*예정", "작성 예정"),
    (r"ㅇㅇㅇ", "ㅇㅇㅇ"),
    (r"(?<![IVXLC])XX+(?![IVXLC])", "XX"),
)
_SOFT_PLACEHOLDER = "000"
_TAG_RE = re.compile(r"<[^>]+>")
_BREAK_RE = re.compile(r"</(?:\w+:)?p>|<(?:\w+:)?lineBreak\s*/?>")
_SPACE_RE = re.compile(r"[ \t\u00a0]+")


def extract_text(path: str | Path) -> str:
    """Return plain text from an HWPX archive or a UTF-8 text file."""
    target = Path(path)
    suffix = target.suffix.lower()
    if suffix in {".txt", ".md"}:
        return target.read_text(encoding="utf-8", errors="replace")
    if suffix != ".hwpx":
        raise ValueError(f"unsupported document type: {target.name}")

    chunks: list[str] = []
    with zipfile.ZipFile(target) as archive:
        names = sorted(
            name
            for name in archive.namelist()
            if re.match(r"Contents/section\d+\.xml$", name)
        )
        if not names:
            raise ValueError(f"no Contents/section*.xml in {target.name}")
        for name in names:
            xml = archive.read(name).decode("utf-8", errors="replace")
            text = _TAG_RE.sub(" ", _BREAK_RE.sub("\n", xml))
            text = html.unescape(text)
            chunks.append(text)
    return "\n".join(chunks)


def _normalize(text: str) -> str:
    return _SPACE_RE.sub(" ", text)


def _figure_numbers(text: str, kind: str) -> list[int]:
    return [int(value) for value in re.findall(rf"{kind}\s*(\d+)", text)]


def _caption_numbers(text: str, kind: str) -> list[int]:
    """Numbers of caption lines only (``도면 1. ...``), not in-text citations."""
    pattern = rf"^[ \t]*[\[<〈【(]?\s*{kind}\s*(\d+)\s*[.．:：\]>〉】)]"
    return [int(value) for value in re.findall(pattern, text, flags=re.MULTILINE)]


def scan_text(
    text: str,
    *,
    required_terms: Sequence[str] = DEFAULT_REQUIRED_TERMS,
    placeholders: Sequence[tuple[str, str]] = DEFAULT_PLACEHOLDERS,
    figure_kinds: Sequence[str] = ("도면", "도판"),
    location: str = "",
) -> CheckResult:
    """Check required terms, leftover placeholders, and figure numbering."""
    result = CheckResult("hwpx.scan")
    normalized = _normalize(text)
    if not normalized.strip():
        result.add("DOC_EMPTY", Severity.FATAL, "문서 본문이 비어 있습니다.", location)
        return result

    for term in required_terms:
        if term not in normalized:
            result.add(
                "DOC_MISSING_SECTION",
                Severity.FATAL,
                f"필수 항목이 없습니다: {term}",
                location,
                term=term,
            )

    for pattern, label in placeholders:
        for match in re.finditer(pattern, normalized):
            result.add(
                "DOC_PLACEHOLDER_LEFT",
                Severity.WARN,
                f"미완성 자리표시자로 보입니다: {label}",
                location,
                placeholder=label,
                context=normalized[max(0, match.start() - 20): match.end() + 20],
            )

    for label in (_SOFT_PLACEHOLDER,):
        if re.search(rf"(?<!\d){label}(?!\d)", normalized):
            result.add(
                "DOC_SOFT_PLACEHOLDER",
                Severity.WARN,
                f"0으로 채워진 자리표시자일 수 있습니다: {label}",
                location,
            )

    for kind in figure_kinds:
        captions = _caption_numbers(normalized, kind)
        numbers = captions or _figure_numbers(normalized, kind)
        if not numbers:
            continue
        if numbers[0] != 1:
            result.add(
                "DOC_FIGURE_START",
                Severity.WARN,
                f"{kind} 번호가 1부터 시작하지 않습니다.",
                location,
                kind=kind,
                first=numbers[0],
            )
        seen: set[int] = set()
        for number in numbers:
            # Without caption lines the numbers include in-text citations, so repeats are normal.
            if captions and number in seen:
                result.add(
                    "DOC_FIGURE_DUPLICATE",
                    Severity.WARN,
                    f"{kind} 번호가 중복됩니다: {number}",
                    location,
                    kind=kind,
                    number=number,
                )
            seen.add(number)
        expected = set(range(1, max(numbers) + 1))
        missing = sorted(expected - seen)
        if missing:
            result.add(
                "DOC_FIGURE_GAP",
                Severity.WARN,
                f"{kind} 번호가 연속되지 않습니다.",
                location,
                kind=kind,
                missing=missing,
            )
    return result


def scan_paths(
    paths: Iterable[str | Path],
    *,
    required_terms: Sequence[str] = DEFAULT_REQUIRED_TERMS,
) -> list[CheckResult]:
    results: list[CheckResult] = []
    for path in paths:
        target = Path(path)
        try:
            text = extract_text(target)
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            failure = CheckResult("hwpx.scan")
            failure.add(
                "DOC_UNREADABLE",
                Severity.FATAL,
                f"문서를 읽지 못했습니다: {exc}",
                str(target),
            )
            results.append(failure)
            continue
        results.append(scan_text(text, required_terms=required_terms, location=str(target)))
    return results
