"""Verify localization PR files before review.

Checks: syntax, key parity, placeholder parity, empty/identical translations,
duplicate keys. Supports JSON, PO, Go i18n struct literals, and JS locale maps.

Examples::

    python tools/verify_localization.py --format go --base english.go --target korean.go \
        --struct english.go --json reports/lazydocker.json
    python tools/verify_localization.py --format json --base en-US.json --target ko-KR.json
    python tools/verify_localization.py --format js --target ko-locales.js
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

PLACEHOLDER_RE = re.compile(
    r"\{\{[A-Za-z0-9_.\-]+\}\}|\{[A-Za-z0-9_.\-]*\}|%\([^)]+\)[sd]|%\d+\$[sd]|%[sd]"
)
GO_ASSIGN_RE = re.compile(r'^\s*([A-Za-z0-9_]+)\s*:\s*"((?:[^"\\]|\\.)*)"', re.MULTILINE)
GO_FIELD_RE = re.compile(r"^\s*([A-Za-z0-9_]+)\s+string\s*$", re.MULTILINE)
JS_PAIR_RE = re.compile(r'"((?:[^"\\]|\\.)*)"\s*:\s*"((?:[^"\\]|\\.)*)"')


@dataclass
class Finding:
    code: str
    severity: str
    message: str
    key: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "severity": self.severity, "message": self.message, "key": self.key}


@dataclass
class LocaleData:
    entries: dict[str, str] = field(default_factory=dict)
    duplicates: list[str] = field(default_factory=list)
    parse_error: str | None = None


def _unescape_go(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        char = text[i]
        if char != "\\" or i + 1 >= len(text):
            out.append(char)
            i += 1
            continue
        nxt = text[i + 1]
        simple = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}
        if nxt in simple:
            out.append(simple[nxt])
            i += 2
        elif nxt == "u" and i + 5 < len(text):
            out.append(chr(int(text[i + 2:i + 6], 16)))
            i += 6
        else:
            out.append(nxt)
            i += 2
    return "".join(out)


def load_go_i18n(path: str | Path) -> LocaleData:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    data = LocaleData()
    for match in GO_ASSIGN_RE.finditer(text):
        key = match.group(1)
        if key in data.entries:
            data.duplicates.append(key)
        data.entries[key] = _unescape_go(match.group(2))
    if not data.entries:
        data.parse_error = "no Field: \"value\" assignments found"
    return data


def go_struct_fields(path: str | Path) -> list[str]:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    start = text.find("type TranslationSet struct {")
    if start < 0:
        return []
    end = text.find("\n}", start)
    block = text[start:end if end >= 0 else len(text)]
    return GO_FIELD_RE.findall(block)


def load_json_locale(path: str | Path) -> LocaleData:
    data = LocaleData()
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        data.parse_error = str(exc)
        return data

    def walk(node: Any, prefix: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, f"{prefix}.{key}" if prefix else str(key))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{prefix}[{index}]")
        else:
            data.entries[prefix] = "" if node is None else str(node)

    walk(payload, "")
    return data


def load_js_locale(path: str | Path) -> LocaleData:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    data = LocaleData()
    for match in JS_PAIR_RE.finditer(text):
        key = _unescape_go(match.group(1))
        value = _unescape_go(match.group(2))
        if key in data.entries:
            data.duplicates.append(key)
        data.entries[key] = value
    if not data.entries:
        data.parse_error = "no double-quoted key/value pairs found"
    return data


def load_po(path: str | Path) -> LocaleData:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    data = LocaleData()
    current: dict[str, str] = {}
    key: str | None = None

    def flush() -> None:
        nonlocal current, key
        msgid = current.get("msgid", "")
        msgstr = current.get("msgstr", "")
        if msgid and not msgid.startswith("Last-Translator"):
            if msgid in data.entries:
                data.duplicates.append(msgid)
            data.entries[msgid] = msgstr
        current, key = {}, None

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            flush()
            continue
        if stripped.startswith("#"):
            continue
        if stripped.startswith("msgid "):
            key = "msgid"
            current[key] = _po_unquote(stripped[6:])
        elif stripped.startswith("msgstr "):
            key = "msgstr"
            current[key] = _po_unquote(stripped[7:])
        elif stripped.startswith('"') and key:
            current[key] = current.get(key, "") + _po_unquote(stripped)
    flush()
    if not data.entries:
        data.parse_error = "no msgid/msgstr entries found"
    return data


def _po_unquote(text: str) -> str:
    value = text.strip()
    if value.startswith('"') and value.endswith('"'):
        value = value[1:-1]
    return value.replace('\\n', '\n').replace('\\t', '\t').replace('\\"', '"').replace('\\\\', '\\')


def placeholders(text: str) -> set[str]:
    return {match.group(0) for match in PLACEHOLDER_RE.finditer(text)}


def _looks_untranslated(base: str, target: str) -> bool:
    if base != target or len(base) < 4:
        return False
    return bool(re.search(r"[A-Za-z]{4,}", base))


def compare_locales(
    base: LocaleData,
    target: LocaleData,
    *,
    require_parity: bool = True,
    ignore_identical: Iterable[str] = (),
) -> list[Finding]:
    findings: list[Finding] = []
    if base.parse_error:
        findings.append(Finding("BASE_PARSE_ERROR", "fatal", base.parse_error))
    if target.parse_error:
        findings.append(Finding("TARGET_PARSE_ERROR", "fatal", target.parse_error))
    if base.parse_error or target.parse_error:
        return findings

    for key in target.duplicates:
        findings.append(Finding("DUPLICATE_KEY", "warn", "중복 키가 있습니다.", key))

    ignore = set(ignore_identical)
    for key, base_value in base.entries.items():
        if key not in target.entries:
            if require_parity:
                findings.append(Finding("MISSING_KEY", "fatal", "번역 키가 없습니다.", key))
            continue
        target_value = target.entries[key]
        if not target_value.strip():
            findings.append(Finding("EMPTY_TRANSLATION", "warn", "번역이 비어 있습니다.", key))
            continue
        if key in ignore:
            continue
        base_ph = placeholders(base_value)
        target_ph = placeholders(target_value)
        if base_ph != target_ph:
            findings.append(
                Finding(
                    "PLACEHOLDER_MISMATCH",
                    "fatal",
                    f"치환 변수 불일치: {sorted(base_ph)} != {sorted(target_ph)}",
                    key,
                )
            )
        if _looks_untranslated(base_value, target_value):
            findings.append(Finding("UNTRANSLATED", "warn", "원문과 동일합니다.", key))

    if require_parity:
        for key in target.entries:
            if key not in base.entries:
                findings.append(Finding("EXTRA_KEY", "warn", "기준 언어에 없는 키입니다.", key))
    return findings


def summarize(findings: Sequence[Finding]) -> dict[str, Any]:
    return {
        "total": len(findings),
        "fatal": sum(1 for f in findings if f.severity == "fatal"),
        "warn": sum(1 for f in findings if f.severity == "warn"),
        "passed": not any(f.severity == "fatal" for f in findings),
        "findings": [f.to_dict() for f in findings],
    }


def load_locale(path: str | Path, fmt: str) -> LocaleData:
    fmt = fmt.lower()
    if fmt == "go":
        return load_go_i18n(path)
    if fmt == "json":
        return load_json_locale(path)
    if fmt == "po":
        return load_po(path)
    if fmt == "js":
        return load_js_locale(path)
    raise ValueError(f"unknown format: {fmt}")


def self_check(locale: LocaleData) -> list[Finding]:
    """Check placeholder consistency between a template key and its value."""
    findings: list[Finding] = []
    for key, value in locale.entries.items():
        if not value.strip():
            findings.append(Finding("EMPTY_TRANSLATION", "warn", "번역이 비어 있습니다.", key))
            continue
        key_ph = placeholders(key)
        if key_ph:
            value_ph = placeholders(value)
            if key_ph != value_ph:
                findings.append(
                    Finding(
                        "SELF_PLACEHOLDER_MISMATCH",
                        "fatal",
                        f"키의 치환 변수와 번역이 다릅니다: {sorted(key_ph)} != {sorted(value_ph)}",
                        key,
                    )
                )
    return findings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="번역 PR 사전 검증")
    parser.add_argument("--format", required=True, choices=["go", "json", "po", "js"])
    parser.add_argument("--base", help="기준 언어 파일")
    parser.add_argument("--target", required=True, help="검증할 번역 파일")
    parser.add_argument("--struct", help="Go TranslationSet 구조체 파일(선택)")
    parser.add_argument("--json", help="결과 JSON 저장 경로")
    parser.add_argument("--ignore-identical", default="", help="원문 동일 허용 키(쉼표 구분)")
    parser.add_argument("--self-check", action="store_true", help="키-값 치환 변수 일치 검사")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)

    findings: list[Finding] = []
    target = load_locale(args.target, args.format)
    if args.format == "go" and args.struct:
        struct_fields = go_struct_fields(args.struct)
        if struct_fields:
            for name in struct_fields:
                if name not in target.entries:
                    findings.append(Finding("MISSING_FIELD", "warn", "구조체 필드가 번역에 없습니다.", name))
            for name in target.entries:
                if name not in struct_fields:
                    findings.append(Finding("UNKNOWN_FIELD", "fatal", "구조체에 없는 필드입니다.", name))

    if args.base:
        base = load_locale(args.base, args.format)
        ignore = [item.strip() for item in args.ignore_identical.split(",") if item.strip()]
        findings.extend(compare_locales(base, target, ignore_identical=ignore))
    else:
        for key in target.duplicates:
            findings.append(Finding("DUPLICATE_KEY", "warn", "중복 키가 있습니다.", key))
        if target.parse_error:
            findings.append(Finding("TARGET_PARSE_ERROR", "fatal", target.parse_error))
    if args.self_check:
        findings.extend(self_check(target))

    summary = summarize(findings)
    summary["format"] = args.format
    summary["target"] = str(args.target)
    summary["base"] = str(args.base or "")
    summary["keys"] = len(target.entries)
    if args.json:
        output = Path(args.json)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"report: {output}")
    print(
        f"keys={summary['keys']} findings={summary['total']} "
        f"fatal={summary['fatal']} warn={summary['warn']} passed={summary['passed']}"
    )
    for finding in findings[:30]:
        print(f"- [{finding.severity}] {finding.code} {finding.key}: {finding.message}")
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
