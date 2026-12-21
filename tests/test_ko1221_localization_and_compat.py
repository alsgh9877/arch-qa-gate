"""KO-1221: Korean UI translation, placeholder parity, and QGIS packaging tests."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import build_qgis_zip, verify_localization  # noqa: E402

TRANSLATION_PAIRS = [
    (
        "arch_qa_gate core not found. Install the official plugin ZIP or set PYTHONPATH.",
        "arch_qa_gate 코어 패키지를 찾을 수 없습니다. 공식 플러그인 ZIP을 설치하거나 PYTHONPATH를 설정하세요.",
    ),
    (
        "Python interpreter not found. Set ARCH_QA_PYTHON to a Python 3.10+ executable.",
        "Python 실행 파일을 찾을 수 없습니다. ARCH_QA_PYTHON 환경 변수에 Python 3.10+ 경로를 지정하세요.",
    ),
    (
        "arch_qa_gate CLI failed ({proc.returncode}): {detail}",
        "arch_qa_gate CLI 실행 실패 (종료 코드 {proc.returncode}): {detail}",
    ),
    (
        "arch_qa_gate CLI returned invalid JSON: {exc}",
        "arch_qa_gate CLI가 올바른 JSON을 반환하지 않았습니다: {exc}",
    ),
    (
        "arch_qa_gate CLI JSON does not contain a reports array.",
        "arch_qa_gate CLI JSON 결과에 reports 배열이 없습니다.",
    ),
    (
        "QGIS GUI is not available; use run_headless() in CLI/CI.",
        "QGIS GUI 환경을 사용할 수 없습니다. CLI/CI에서는 run_headless()를 사용하세요.",
    ),
    (
        "QGIS PyQt environment is required to run this plugin.",
        "이 플러그인을 실행하려면 QGIS PyQt 환경이 필요합니다.",
    ),
]


def test_ko1221_ui_messages_localized_and_placeholders_preserved() -> None:
    plugin_src = (ROOT / "qgis_arch_qa_mvp" / "arch_qa_plugin.py").read_text(encoding="utf-8")
    dialog_src = (ROOT / "qgis_plugin_mvp" / "dialog.py").read_text(encoding="utf-8")
    combined = plugin_src + "\n" + dialog_src

    base = verify_localization.LocaleData(
        entries={f"k{i}": en for i, (en, _) in enumerate(TRANSLATION_PAIRS)}
    )
    target = verify_localization.LocaleData(
        entries={f"k{i}": ko for i, (_, ko) in enumerate(TRANSLATION_PAIRS)}
    )
    findings = verify_localization.compare_locales(base, target)
    summary = verify_localization.summarize(findings)
    assert summary["passed"] is True, summary
    assert summary["fatal"] == 0 and summary["warn"] == 0, summary

    for en, ko in TRANSLATION_PAIRS:
        assert en not in combined, f"untranslated UI string remains: {en}"
        assert ko in combined, f"localized UI string missing: {ko}"


def test_ko1221_runtime_error_formatting_in_korean(tmp_path: Path) -> None:
    import qgis_arch_qa_mvp

    plugin = qgis_arch_qa_mvp.classFactory(None)
    with pytest.raises(RuntimeError, match="QGIS GUI 환경을 사용할 수 없습니다"):
        plugin.run()

    from qgis_arch_qa_mvp import arch_qa_plugin

    with pytest.raises(ValueError, match="검수할 폴더가 아닙니다"):
        arch_qa_plugin.run_gate_cli(tmp_path / "missing-dir")


def test_ko1221_pyqt6_exec_compat_in_dialog() -> None:
    dialog_src = (ROOT / "qgis_plugin_mvp" / "dialog.py").read_text(encoding="utf-8")
    assert not re.search(r"\bdialog\.exec_\s*\(", dialog_src)
    assert 'getattr(dialog, "exec", None)' in dialog_src


def test_ko1221_dynamic_semver_and_workflow_zip_name() -> None:
    build_src = (ROOT / "tools" / "build_qgis_zip.py").read_text(encoding="utf-8")
    assert 'metadata["version"] != "0.3.0"' not in build_src
    assert build_qgis_zip.SEMVER_RE.match("0.3.0")
    assert build_qgis_zip.SEMVER_RE.match("0.3.1")
    assert not build_qgis_zip.SEMVER_RE.match("v0.3.0")

    wf_src = (ROOT / ".github" / "workflows" / "release-qgis-plugin.yml").read_text(
        encoding="utf-8"
    )
    assert "qgis_arch_qa_mvp-0.3.0.zip" not in wf_src
    assert 'PLUGIN_ZIP=qgis_arch_qa_mvp-{version}.zip' in wf_src
