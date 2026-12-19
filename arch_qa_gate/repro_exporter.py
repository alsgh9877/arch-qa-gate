"""Reproducibility manifest and report exporters (JSON / Markdown / HTML)."""
from __future__ import annotations

import hashlib
import html
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .models import TOOL_NAME, TOOL_VERSION

_SEVERITY_LABEL = {"fatal": "치명", "warn": "주의", "info": "정보"}


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(paths: Iterable[str | Path], *, base: str | Path | None = None) -> list[dict[str, Any]]:
    """Return size and SHA-256 for every readable input file."""
    root = Path(base) if base is not None else None
    manifest: list[dict[str, Any]] = []
    for path in paths:
        target = Path(path)
        if not target.is_file():
            continue
        try:
            relative = str(target.resolve().relative_to(root.resolve())) if root else str(target)
        except ValueError:
            relative = str(target)
        manifest.append(
            {
                "path": relative,
                "size": target.stat().st_size,
                "sha256": sha256_file(target),
            }
        )
    return manifest


def environment() -> dict[str, str]:
    return {
        "tool": f"{TOOL_NAME} {TOOL_VERSION}",
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def write_json(report: dict[str, Any], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def write_markdown(report: dict[str, Any], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    summary = report.get("summary", {})
    lines = [
        f"# {report.get('tool', TOOL_NAME)} 검수 리포트",
        "",
        f"- 생성: {report.get('generated_at', '')}",
        f"- 버전: {report.get('version', TOOL_VERSION)}",
        f"- 검사: {summary.get('checks', 0)} / 통과: {summary.get('passed', 0)} / 실패: {summary.get('failed', 0)}",
        f"- 치명: {summary.get('fatal', 0)} / 주의: {summary.get('warn', 0)} / 정보: {summary.get('info', 0)}",
        "",
    ]
    for result in report.get("results", []):
        status = "PASS" if result.get("passed") else "FAIL"
        lines.append(f"## [{status}] {result.get('name', '')}")
        lines.append("")
        findings = result.get("findings", [])
        if not findings:
            lines.append("- 특이사항 없음")
        for finding in findings:
            label = _SEVERITY_LABEL.get(finding.get("severity", ""), finding.get("severity", ""))
            location = f" (`{finding['location']}`)" if finding.get("location") else ""
            lines.append(f"- [{label}] {finding.get('code', '')}: {finding.get('message', '')}{location}")
        lines.append("")
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def write_html(report: dict[str, Any], path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    summary = report.get("summary", {})
    rows: list[str] = []
    for result in report.get("results", []):
        status = "PASS" if result.get("passed") else "FAIL"
        css = "pass" if result.get("passed") else "fail"
        items = []
        for finding in result.get("findings", []):
            label = _SEVERITY_LABEL.get(finding.get("severity", ""), finding.get("severity", ""))
            location = ""
            if finding.get("location"):
                location = f" <code>{html.escape(str(finding.get('location', '')))}</code>"
            items.append(
                f"<li class=\"{html.escape(str(finding.get('severity', '')))}\">"
                f"<b>[{html.escape(label)}] {html.escape(str(finding.get('code', '')))}</b> "
                f"{html.escape(str(finding.get('message', '')))}{location}</li>"
            )
        body = "<ul>" + "".join(items) + "</ul>" if items else "<p>특이사항 없음</p>"
        rows.append(
            f"<section class=\"{css}\"><h2>[{status}] "
            f"{html.escape(str(result.get('name', '')))}</h2>{body}</section>"
        )
    document = f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(str(report.get('tool', TOOL_NAME)))} 검수 리포트</title>
<style>
:root {{ color-scheme: light dark; }}
body {{ font-family: system-ui, -apple-system, "Malgun Gothic", sans-serif;
       margin: 2rem auto; max-width: 960px; padding: 0 1rem; line-height: 1.55; }}
h1 {{ font-size: 1.5rem; }}
.summary {{ display: flex; gap: 1rem; flex-wrap: wrap; margin: 1rem 0 2rem; }}
.card {{ border: 1px solid #8884; border-radius: 10px; padding: .6rem 1rem; min-width: 8rem; }}
.card b {{ display: block; font-size: 1.4rem; }}
section {{ border-left: 4px solid #8884; padding: .2rem 1rem; margin: 1rem 0; }}
section.pass {{ border-color: #2e7d32; }}
section.fail {{ border-color: #c62828; }}
li.fatal {{ color: #c62828; }}
li.warn {{ color: #a15c00; }}
code {{ background: #8882; padding: 0 .25rem; border-radius: 4px; }}
</style>
</head>
<body>
<h1>{html.escape(str(report.get('tool', TOOL_NAME)))} 검수 리포트</h1>
<p>생성 {html.escape(str(report.get('generated_at', '')))} ·
버전 {html.escape(str(report.get('version', TOOL_VERSION)))}</p>
<div class="summary">
<div class="card">검사<b>{summary.get('checks', 0)}</b></div>
<div class="card">통과<b>{summary.get('passed', 0)}</b></div>
<div class="card">실패<b>{summary.get('failed', 0)}</b></div>
<div class="card">치명<b>{summary.get('fatal', 0)}</b></div>
<div class="card">주의<b>{summary.get('warn', 0)}</b></div>
</div>
{''.join(rows)}
</body>
</html>
"""
    target.write_text(document, encoding="utf-8")
    return target


def export_all(report: dict[str, Any], out_dir: str | Path, stem: str = "arch_qa_report") -> dict[str, str]:
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    return {
        "json": str(write_json(report, directory / f"{stem}.json")),
        "markdown": str(write_markdown(report, directory / f"{stem}.md")),
        "html": str(write_html(report, directory / f"{stem}.html")),
    }
