from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from qgis_plugin_mvp import classFactory  # noqa: E402
from qgis_plugin_mvp.arch_qa_gate_bridge import SUPPORTED_EPSG, run_csv, run_validation  # noqa: E402


def test_metadata_has_required_fields() -> None:
    text = (ROOT / "qgis_plugin_mvp" / "metadata.txt").read_text(encoding="utf-8")
    for field in ("name=", "qgisMinimumVersion=", "description=", "version=", "author="):
        assert field in text


def test_class_factory_returns_plugin() -> None:
    plugin = classFactory(None)
    assert plugin.__class__.__name__ == "ArchQaGatePlugin"


def test_supported_epsg() -> None:
    assert SUPPORTED_EPSG == (5179, 5185, 5186, 5187, 5188, 4326)


def test_bridge_validates_5179_points() -> None:
    result = run_validation(
        [("A-1", 953_412.5, 1_952_318.2), ("A-2", 953_455.1, 1_952_402.7)],
        epsg=5179,
    )
    assert result["passed"]


def test_bridge_rejects_swapped_axis() -> None:
    result = run_validation([("B-1", 1_952_318.2, 953_412.5)], epsg=5179)
    assert not result["passed"]
    assert {f["code"] for f in result["findings"]} >= {"GIS_AXIS_SWAPPED"}


def test_bridge_rejects_unsupported_epsg() -> None:
    try:
        run_validation([], epsg=9999)
    except ValueError as exc:
        assert "9999" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_run_csv_end_to_end(tmp_path) -> None:
    csv_path = tmp_path / "points.csv"
    csv_path.write_text("id,x,y\nP-1,953412.5,1952318.2\nP-2,953455.1,1952402.7\n", encoding="utf-8")
    completed = run_csv(csv_path, epsg=5179, out_dir=tmp_path / "out")
    assert completed.returncode == 0, completed.stderr
    assert (tmp_path / "out" / "gis_report.json").exists()
