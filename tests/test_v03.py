"""Modular v0.3 tests: HWPX table parser, grid hashing, benchmark CLI."""
from __future__ import annotations

import json
from pathlib import Path

from arch_qa_gate import hwpx_table, spatial_hash, v03


def test_extract_tables_reads_hp_tbl_cells(tmp_path: Path) -> None:
    hwpx = tmp_path / "table.hwpx"
    v03.create_mock_hwpx(
        hwpx,
        "본문",
        table_rows=[
            ["유물번호", "기종", "잔존고(cm)"],
            ["CN-2026-001", "고배", "12.5cm"],
        ],
    )
    text, tables = hwpx_table.parse_hwpx(hwpx)
    assert "본문" in text
    assert tables == [
        [
            ["유물번호", "기종", "잔존고(cm)"],
            ["CN-2026-001", "고배", "12.5cm"],
        ]
    ]


def test_find_metric_mismatches_reads_estimated_and_honours_tolerance() -> None:
    tables = [
        [
            ["유물번호", "기종", "잔존고(cm)"],
            ["CN-2026-001", "고배", "12.4cm"],
            ["CN-2026-002", "수막새", "(8.4cm)"],
            ["CN-2026-003", "토기", "9.0cm"],
            ["CN-2026-004", "와당", "비상"],
        ]
    ]
    heights = {"CN-2026-001": 12.42, "CN-2026-002": 8.4, "CN-2026-003": 12.5}
    mismatches = hwpx_table.find_metric_mismatches(tables, heights, metric="잔존고")
    assert [item.artifact_id for item in mismatches] == ["CN-2026-003"]
    assert mismatches[0].metric == "잔존고"
    assert mismatches[0].raw_report_value == "9.0cm"
    estimated_tables = [
        [
            ["유물번호", "잔존고(cm)"],
            ["CN-2026-001", "(12.4cm)"],
        ]
    ]
    estimated = hwpx_table.find_metric_mismatches(estimated_tables, {"CN-2026-001": 12.5})
    assert len(estimated) == 1 and estimated[0].estimated is True


def test_grid_spatial_hashing_returns_each_near_pair_once() -> None:
    points = [
        spatial_hash.SitePoint("S1", "A", 126.9125, 36.2804, 0),
        spatial_hash.SitePoint("S2", "A2", 126.9126, 36.2805, 1),
        spatial_hash.SitePoint("S3", "B", 127.1265, 36.4633, 2),
        spatial_hash.SitePoint("S4", "A3", 126.9127, 36.2806, 3),
    ]
    pairs = spatial_hash.near_duplicate_pairs(points, radius_m=50.0)
    found = {(pair.first.site_id, pair.second.site_id) for pair in pairs}
    assert found == {("S1", "S2"), ("S1", "S4"), ("S2", "S4")}
    assert all(0 < pair.distance_m <= 50.0 for pair in pairs)
    assert spatial_hash.near_duplicate_pairs(points[:1]) == []


def test_grid_spatial_hashing_scales_linearly_for_1000_sites() -> None:
    points = [
        spatial_hash.SitePoint(f"S{i:04d}", f"유적_{i}", 126.5 + (i % 40) * 0.05, 35.0 + (i // 40) * 0.05, i)
        for i in range(1000)
    ]
    assert spatial_hash.near_duplicate_pairs(points, radius_m=50.0) == []


def test_faulty_fixture_catches_14_reference_classes_and_privacy_gate(tmp_path: Path) -> None:
    v03.build_faulty_fixture(tmp_path)
    report = v03.run_arch_qa_gate(tmp_path, "Faulty_v0.3")
    codes = {issue.code for issue in report.issues}
    assert v03.EXPECTED_FAULTY_CODES.issubset(codes)
    assert "PRIVACY_MASK_REQUIRED" in codes
    assert report.passed is False


def test_benchmark_cli_under_one_second(capsys) -> None:
    code = v03.main(["--benchmark"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["num_artifacts"] == 5000
    assert payload["num_sites"] == 1000
    assert payload["passed"] is True
    assert payload["under_1s"] is True
    assert payload["elapsed_ms"] < 1000.0


def test_self_test_command_passes(capsys) -> None:
    code = v03.main(["--test"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["clean_passes"] is True
    assert payload["faulty_catches_14_classes"] is True
    assert payload["benchmark_under_1s"] is True


def test_hwpx_table_parser_tolerates_bad_zip(tmp_path: Path) -> None:
    bad = tmp_path / "broken.hwpx"
    bad.write_bytes(b"not a zip")
    report = v03.run_arch_qa_gate(tmp_path, "broken")
    assert "HWPX_UNREADABLE" in {issue.code for issue in report.issues}


def test_dbf_utf8_check_skips_binary_header(tmp_path: Path) -> None:
    gis_dir = tmp_path / "gis"
    gis_dir.mkdir()
    sites_geojson = tmp_path / "sites.geojson"
    sites_geojson.write_text(json.dumps({"type": "FeatureCollection", "features": []}), encoding="utf-8")

    # Build a synthetic DBF with 65-byte binary header containing non-UTF-8 bytes (0x80, 0xC9, 0xFF)
    header_len = 65
    binary_header = bytearray(header_len)
    binary_header[0] = 0x03  # dBASE III version
    binary_header[8:10] = header_len.to_bytes(2, "little")
    binary_header[10:12] = (32).to_bytes(2, "little")
    binary_header[29] = 0xC9  # LDID non-UTF-8 byte
    binary_header[32] = 0x80
    binary_header[33] = 0xFF
    binary_header[64] = 0x0D  # header terminator

    # 1) Valid UTF-8 record payload -> must NOT trigger GIS_ENCODING_MISMATCH
    (gis_dir / "valid_hdr.shp").write_bytes(b"SHP")
    (gis_dir / "valid_hdr.prj").write_text('PROJCS["Korea_2000_Unified_CS",EPSG:5179]', encoding="utf-8")
    (gis_dir / "valid_hdr.cpg").write_text("UTF-8", encoding="utf-8")
    (gis_dir / "valid_hdr.dbf").write_bytes(bytes(binary_header) + " 부여 관북리 유적".encode("utf-8") + b"\x1a")

    issues_ok = v03.validate_gis_bundle(gis_dir, sites_geojson)
    assert "GIS_ENCODING_MISMATCH" not in {i.code for i in issues_ok}

    # 2) CP949 record payload after binary header -> MUST trigger GIS_ENCODING_MISMATCH
    (gis_dir / "bad_cp949.shp").write_bytes(b"SHP")
    (gis_dir / "bad_cp949.prj").write_text('PROJCS["Korea_2000_Unified_CS",EPSG:5179]', encoding="utf-8")
    (gis_dir / "bad_cp949.cpg").write_text("UTF-8", encoding="utf-8")
    (gis_dir / "bad_cp949.dbf").write_bytes(bytes(binary_header) + " 부여유적".encode("cp949") + b"\x1a")

    issues_bad = v03.validate_gis_bundle(gis_dir, sites_geojson)
    mismatch_targets = {i.target for i in issues_bad if i.code == "GIS_ENCODING_MISMATCH"}
    assert mismatch_targets == {"bad_cp949.dbf"}


def test_dashboard_fixture_has_no_external_cdn() -> None:
    html = (Path(__file__).resolve().parent / "fixtures" / "arch_ops_dashboard_v0.3.html").read_text(
        encoding="utf-8"
    )
    assert "cdn.tailwindcss.com" not in html
    assert '<script src="http' not in html


def test_drop_in_wrapper_script_runs_benchmark() -> None:
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    wrapper = root / "arch_qa_gate_v0.3.py"
    assert wrapper.exists()
    proc = subprocess.run(
        [sys.executable, str(wrapper), "--benchmark"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    payload = json.loads(proc.stdout)
    assert payload["passed"] is True and payload["under_1s"] is True
