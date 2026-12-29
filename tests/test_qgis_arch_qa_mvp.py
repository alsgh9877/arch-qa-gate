"""Official-spec tests for qgis_arch_qa_mvp (QGIS 3.28-3.99, GPL-3.0-or-later)."""
from __future__ import annotations

import configparser
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from arch_qa_gate import v03
from tools.build_qgis_zip import ROOT, png_size, validate

PLUGIN_DIR = ROOT / "qgis_arch_qa_mvp"


class DummyIface:
    def mainWindow(self):
        return None


def _metadata() -> dict[str, str]:
    parser = configparser.RawConfigParser()
    parser.optionxform = str
    parser.read(PLUGIN_DIR / "metadata.txt", encoding="utf-8")
    return dict(parser["general"])


def test_metadata_matches_official_review_requirements() -> None:
    meta = _metadata()
    assert meta["name"] == "Arch-QA Gate Korea"
    assert meta["version"] == "0.3.2"
    assert meta["qgisMinimumVersion"] == "3.28"
    assert meta["qgisMaximumVersion"] == "3.99"
    assert meta["icon"] == "icon.png"
    assert meta["category"] == "Vector"
    assert meta["experimental"] == "True"
    assert meta["deprecated"] == "False"
    assert "TABLE_METRIC_MISMATCH" in meta["changelog"]
    assert all(v in meta["changelog"] for v in ("0.3.2", "0.3.1", "0.3.0", "0.2.0"))
    assert "offline dashboard" in meta["about"]
    assert meta["email"] == "66027563+alsgh9877@users.noreply.github.com"
    assert meta["repository"] == "https://github.com/alsgh9877/arch-qa-gate"
    assert meta["tracker"] == "https://github.com/alsgh9877/arch-qa-gate/issues"
    assert meta["homepage"] == "https://minhoso.me/"


def test_unverified_real_report_limit_is_stated() -> None:
    limit = "실제 발굴보고서 HWPX 제원표로는 아직 검증하지 않음"
    for path in (ROOT / "README.md", PLUGIN_DIR / "README.md", PLUGIN_DIR / "CHANGELOG.md"):
        assert limit in path.read_text(encoding="utf-8"), path


def test_license_is_full_gpl3_and_headers_state_gpl3_or_later() -> None:
    text = (PLUGIN_DIR / "LICENSE").read_text(encoding="utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in text
    assert "Version 3, 29 June 2007" in text
    assert "END OF TERMS AND CONDITIONS" in text
    assert "GPL-3.0-or-later" in (PLUGIN_DIR / "__init__.py").read_text(encoding="utf-8")
    assert "License: GPL-3.0-or-later" in (
        PLUGIN_DIR / "arch_qa_plugin.py"
    ).read_text(encoding="utf-8")


def test_icons_exist_with_required_dimensions() -> None:
    assert png_size(PLUGIN_DIR / "icon.png") == (64, 64)
    assert png_size(PLUGIN_DIR / "icon_24.png") == (24, 24)


def test_core_has_no_qgis_imports_and_plugin_uses_cli_json_boundary() -> None:
    for core_file in sorted((ROOT / "arch_qa_gate").glob("*.py")):
        text = core_file.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(?:from|import)\s+(?:qgis|PyQt|PySide)", text, re.M), core_file
    plugin_text = (PLUGIN_DIR / "arch_qa_plugin.py").read_text(encoding="utf-8")
    assert not re.search(r"^\s*(?:from|import)\s+arch_qa_gate\b", plugin_text, re.M)
    assert "\"-m\", \"arch_qa_gate.v03\"" in plugin_text
    assert "\"--json\"" in plugin_text


def test_plugin_validation_passes_and_placeholders_are_reported() -> None:
    result = validate()
    assert result["icon_sizes"] == {"icon.png": [64, 64], "icon_24.png": [24, 24]}
    assert result["pending_placeholders"] == []


def test_plugin_class_factory_and_headless_cli_run(tmp_path: Path) -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import qgis_arch_qa_mvp

    plugin = qgis_arch_qa_mvp.classFactory(DummyIface())
    assert plugin.menu_name == "&Arch-QA Gate Korea"
    clean_dir = tmp_path / "clean"
    v03.build_clean_fixture(clean_dir)
    payload = plugin.run_headless(clean_dir)
    assert payload["version"] == "0.3.0"
    assert payload["reports"][0]["passed"] is True
    assert payload["reports"][0]["error_count"] == 0

    out_md = tmp_path / "clean_report.md"
    plugin.run_headless(clean_dir, out_md)
    markdown = out_md.read_text(encoding="utf-8")
    assert "PASS" in markdown and "탐지된 결함 없음" in markdown

    faulty_dir = tmp_path / "faulty"
    v03.build_faulty_fixture(faulty_dir)
    out_json = tmp_path / "faulty.json"
    payload = plugin.run_headless(faulty_dir, out_json, python_executable=sys.executable)
    assert payload["reports"][0]["passed"] is False
    codes = {issue["code"] for issue in payload["reports"][0]["issues"]}
    assert {"TABLE_METRIC_MISMATCH", "PRIVACY_MASK_REQUIRED", "STRAT_CYCLE_CONFLICT"} <= codes
    assert json.loads(out_json.read_text(encoding="utf-8")) == payload


def test_built_zip_matches_official_structure(tmp_path: Path) -> None:
    out_zip = tmp_path / "qgis_arch_qa_mvp-0.3.2.zip"
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "build_qgis_zip.py"), "--out", str(out_zip)],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
    )
    summary = json.loads(proc.stdout)
    assert summary["version"] == "0.3.2"
    assert summary["pending_placeholders"] == []
    with zipfile.ZipFile(out_zip) as archive:
        names = set(archive.namelist())
    root = "qgis_arch_qa_mvp"
    assert f"{root}/metadata.txt" in names
    assert f"{root}/LICENSE" in names
    assert f"{root}/__init__.py" in names
    assert f"{root}/icon.png" in names
    assert f"{root}/icon_24.png" in names
    assert f"{root}/arch_qa_gate/v03.py" in names
    assert f"{root}/arch_qa_gate/privacy_audit.py" in names
    assert all(name.startswith(root + "/") for name in names)


def test_strict_release_build_succeeds_without_placeholders(tmp_path: Path) -> None:
    out_zip = tmp_path / "strict_release.zip"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools" / "build_qgis_zip.py"),
            "--strict",
            "--out",
            str(out_zip),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert proc.returncode == 0
    assert out_zip.exists()
