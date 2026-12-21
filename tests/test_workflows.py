"""Static checks that the CI and tag-release workflows encode the v0.3 gates."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / ".github" / "workflows" / "ci.yml"
RELEASE = ROOT / ".github" / "workflows" / "release-qgis-plugin.yml"


def test_ci_runs_lint_pytest_and_benchmark_gate_on_v03_branch() -> None:
    text = CI.read_text(encoding="utf-8")
    assert '"feat/arch-qa-v0.3"' in text
    assert "python -m flake8" in text
    assert "python -m pytest" in text
    assert "python arch_qa_gate_v0.3.py --benchmark" in text
    assert "<1000 ms" in text
    assert "tools/build_qgis_zip.py" in text


def test_release_workflow_runs_on_tag_push_and_publishes_zip() -> None:
    text = RELEASE.read_text(encoding="utf-8")
    assert "push:" in text and "tags:" in text
    assert '"v*"' in text and '"qgis-v*"' in text
    assert "contents: write" in text
    assert "tools/build_qgis_zip.py --strict" in text
    assert 'PLUGIN_ZIP=qgis_arch_qa_mvp-{version}.zip' in text
    assert 'sha256sum "${PLUGIN_ZIP}"' in text
    assert "gh release create" in text
    assert '"${PLUGIN_ZIP}"' in text
    assert "qgis_arch_qa_mvp-0.3.0.zip" not in text
    assert "qgis_arch_qa_mvp/LICENSE" in text
    assert "qgis_arch_qa_mvp/metadata.txt" in text
