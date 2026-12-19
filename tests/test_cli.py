from __future__ import annotations

import csv
import json

from arch_qa_gate.cli import main


def test_demo_writes_reports_and_fails_on_fatal(tmp_path) -> None:
    code = main(["demo", "--out", str(tmp_path)])
    assert code == 1
    payload = json.loads((tmp_path / "arch_qa_demo.json").read_text(encoding="utf-8"))
    assert payload["summary"]["checks"] == 5
    assert payload["summary"]["fatal"] >= 1


def test_gis_command_passes_clean_csv(tmp_path) -> None:
    points = tmp_path / "points.csv"
    with points.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "x", "y"])
        writer.writerow(["P-1", "953412.5", "1952318.2"])
        writer.writerow(["P-2", "953455.1", "1952402.7"])
    code = main(["gis", str(points), "--epsg", "5179", "--out", str(tmp_path / "out")])
    assert code == 0
    payload = json.loads((tmp_path / "out" / "gis_report.json").read_text(encoding="utf-8"))
    assert payload["summary"]["fatal"] == 0


def test_registry_command_fails_on_missing_row(tmp_path) -> None:
    registry = tmp_path / "registry.csv"
    report = tmp_path / "report.csv"
    registry.write_text("site_name,zone,artifact_id\n유적A,1구역,001\n", encoding="utf-8")
    report.write_text("site_name,zone,artifact_id\n유적A,1구역,002\n", encoding="utf-8")
    code = main(["registry", str(registry), str(report)])
    assert code == 1


def test_hwpx_command_reports_missing_documents(tmp_path) -> None:
    code = main(["hwpx", str(tmp_path / "none")])
    assert code == 2
