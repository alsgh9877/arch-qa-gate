"""Regression tests: CLI --json payload <-> arch_ops_dashboard_v0.3.html.

The reference dashboard HTML and report JSON are frozen copies from
``G:\\내 드라이브\\Arch-QA_Project_Materials`` used only as fixtures. The Node
runner executes the dashboard's own ``loadJsonPayload()`` and ``renderQA()``
inside a tiny fake DOM, so field changes in either direction fail the test.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from arch_qa_gate import v03

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
DASHBOARD = FIXTURES / "arch_ops_dashboard_v0.3.html"
REFERENCE_REPORT = FIXTURES / "arch_qa_report_v0.3.json"
RUNNER = HERE / "dashboard_parser_runner.cjs"


def _node() -> str:
    node = shutil.which("node")
    if not node:
        pytest.skip("node is required to execute the reference dashboard parser")
    return node


def _parse_with_dashboard(payload_path: Path) -> dict:
    proc = subprocess.run(
        [_node(), str(RUNNER), str(DASHBOARD), str(payload_path)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return json.loads(proc.stdout)


def _assert_schema_like_reference(payload: dict) -> None:
    reference = json.loads(REFERENCE_REPORT.read_text(encoding="utf-8"))
    assert set(payload) == set(reference)
    assert payload["version"] == reference["version"] == v03.VERSION
    assert set(payload["benchmark"]) == set(reference["benchmark"])
    assert isinstance(payload["reports"], list) and payload["reports"]
    reference_report_keys = set(reference["reports"][0])
    reference_issue_keys = set(reference["reports"][1]["issues"][0])
    for report in payload["reports"]:
        assert set(report) == reference_report_keys
        assert isinstance(report["passed"], bool)
        assert isinstance(report["error_count"], int)
        assert isinstance(report["warning_count"], int)
        assert isinstance(report["elapsed_ms"], (int, float))
        assert isinstance(report["manifest_sha256"], dict)
        assert isinstance(report["citation_cff"], str)
        assert isinstance(report["stratigraphy_order"], list)
        for issue in report["issues"]:
            assert set(issue) == reference_issue_keys
            assert issue["severity"] in ("ERROR", "WARNING")


def test_demo_payload_matches_reference_schema() -> None:
    payload = v03.build_demo_payload()
    _assert_schema_like_reference(payload)
    assert payload["benchmark"]["num_artifacts"] == 5000
    assert payload["benchmark"]["num_sites"] == 1000
    assert payload["benchmark"]["under_1s"] is True


def test_reference_report_is_parsed_by_reference_dashboard(tmp_path: Path) -> None:
    result = _parse_with_dashboard(REFERENCE_REPORT)
    assert result["toasts"][-1].endswith("로드 완료")
    assert result["currentScenario"] == "faulty"
    reference = json.loads(REFERENCE_REPORT.read_text(encoding="utf-8"))
    expected_issue_count = len(reference["reports"][1]["issues"])
    assert len(result["issues"]) == expected_issue_count
    assert "undefined" not in (result["resultsHtml"] or "")


def test_cli_demo_json_is_consumed_by_real_dashboard_parser(tmp_path: Path) -> None:
    out_file = tmp_path / "cli_demo.json"
    code = v03.main(["--demo", "--json", "--out", str(out_file)])
    assert code == 0
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    _assert_schema_like_reference(payload)

    result = _parse_with_dashboard(out_file)
    faulty = next(report for report in payload["reports"] if not report["passed"])
    assert result["toasts"] == ["payload.json 로드 완료"]
    assert result["kpiBench"] == f"{payload['benchmark']['elapsed_ms']} ms"
    assert result["currentScenario"] == "faulty"
    assert result["activeBundleName"] == faulty["bundle_name"]
    assert result["sourceLabel"] == (
        f"불러온 리포트: payload.json ({faulty['bundle_name']}, 탐지 {len(faulty['issues'])}건)"
    )
    assert len(result["issues"]) == len(faulty["issues"])
    assert result["errorCount"] == faulty["error_count"]
    assert result["warningCount"] == faulty["warning_count"]
    assert f"ERROR {faulty['error_count']}건 · WARNING {faulty['warning_count']}건" in result["badge"]
    html = result["resultsHtml"]
    assert html and "undefined" not in html
    for issue in faulty["issues"]:
        assert issue["code"] in html
        assert issue["severity"] in html
        assert issue["message"] in html


def test_cli_bundle_json_single_clean_report_is_parsed_by_dashboard(tmp_path: Path) -> None:
    bundle = tmp_path / "clean_bundle"
    v03.build_clean_fixture(bundle)
    out_file = tmp_path / "clean_report.json"
    code = v03.main(["--bundle", str(bundle), "--name", "정상 제출물 테스트", "--json", "--out", str(out_file)])
    assert code == 0
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    assert "benchmark" not in payload
    assert len(payload["reports"]) == 1 and payload["reports"][0]["passed"] is True

    result = _parse_with_dashboard(out_file)
    assert result["toasts"] == ["payload.json 로드 완료"]
    assert result["currentScenario"] == "clean"
    assert result["activeBundleName"] == "정상 제출물 테스트"
    assert result["badge"].startswith("PASS (납품 승인 가능)")
    assert result["kpiBench"] in (None, "")


def test_cli_bundle_json_faulty_exit_code_and_dashboard_fields(tmp_path: Path) -> None:
    bundle = tmp_path / "faulty_bundle"
    v03.build_faulty_fixture(bundle)
    out_file = tmp_path / "faulty_report.json"
    code = v03.main(["--bundle", str(bundle), "--json", "--out", str(out_file)])
    assert code == 1
    payload = json.loads(out_file.read_text(encoding="utf-8"))
    report = payload["reports"][0]
    assert report["passed"] is False
    result = _parse_with_dashboard(out_file)
    assert result["currentScenario"] == "faulty"
    assert result["errorCount"] == report["error_count"]
    assert "PRIVACY_MASK_REQUIRED" in result["resultsHtml"]
    assert "TABLE_METRIC_MISMATCH" in result["resultsHtml"]
