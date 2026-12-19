from __future__ import annotations

import json

from arch_qa_gate import repro_exporter as exporter
from arch_qa_gate.models import CheckResult, Severity, build_report


def test_sha256_known_value(tmp_path) -> None:
    path = tmp_path / "abc.txt"
    path.write_bytes(b"abc")
    assert exporter.sha256_file(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_build_manifest_skips_missing(tmp_path) -> None:
    present = tmp_path / "a.txt"
    present.write_text("hello", encoding="utf-8")
    manifest = exporter.build_manifest([present, tmp_path / "missing.txt"], base=tmp_path)
    assert len(manifest) == 1
    assert manifest[0]["path"] == "a.txt"
    assert manifest[0]["size"] == 5


def test_export_all_creates_three_files(tmp_path) -> None:
    result = CheckResult("demo")
    result.add("DEMO", Severity.WARN, "테스트 <경고>", "loc")
    report = build_report([result])
    exporter.export_all(report, tmp_path, stem="demo")
    for name in ("demo.json", "demo.md", "demo.html"):
        assert (tmp_path / name).exists()
    html = (tmp_path / "demo.html").read_text(encoding="utf-8")
    assert "&lt;경고&gt;" in html
    payload = json.loads((tmp_path / "demo.json").read_text(encoding="utf-8"))
    assert payload["summary"]["warn"] == 1


def test_write_markdown_contains_status(tmp_path) -> None:
    passing = CheckResult("ok")
    failing = CheckResult("bad")
    failing.add("X", Severity.FATAL, "실패")
    report = build_report([passing, failing])
    path = exporter.write_markdown(report, tmp_path / "r.md")
    text = path.read_text(encoding="utf-8")
    assert "[PASS] ok" in text
    assert "[FAIL] bad" in text
