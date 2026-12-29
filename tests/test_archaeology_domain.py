"""Regression tests for archaeology-specific false negatives and false positives."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from arch_qa_gate import harris_matrix, hwpx_scanner, hwpx_table, privacy_audit, v03

BODY = "조사개요 유구 유물 "
AID = "CN-2026-001"


def strat(tmp_path: Path, text: str):
    path = tmp_path / "stratigraphy.csv"
    path.write_text(text, encoding="utf-8")
    return path, v03.validate_harris_matrix(path)


def report(tmp_path: Path, body: str, rows=None, ids=(AID,), heights=None, **kwargs):
    path = tmp_path / "r.hwpx"
    v03.create_mock_hwpx(path, body, rows)
    issues = v03.scan_hwpx_report(path, set(ids), {AID: 12.5} if heights is None else heights, **kwargs)
    return [i.code for i in issues]


def privacy(text: str) -> dict[str, int]:
    return privacy_audit.find_pii_counts(text)


@pytest.mark.parametrize("header", ["상위유구,하위유구", "상위 유구,하위 유구", "상층,하층", "upper,lower"])
def test_cycle_is_found_and_only_its_members_are_blamed(tmp_path: Path, header: str) -> None:
    path, (issues, order) = strat(tmp_path, f"{header}\nA,B\nB,A\nB,C\nC,D\n")
    assert [i.code for i in issues] == ["STRAT_CYCLE_CONFLICT"]
    assert issues[0].message.endswith("관련 유구: A, B")
    assert order == []
    layers, edges = harris_matrix.load_matrix(path)
    assert layers == ["A", "B", "C", "D"]
    findings = harris_matrix.validate_matrix(layers, edges).findings
    finding = next(f for f in findings if f.code == "HARRIS_CYCLE")
    assert finding.location == "A, B"


def test_two_cycles_with_a_bridge_do_not_blame_the_bridge(tmp_path: Path) -> None:
    _, (issues, _) = strat(tmp_path, "상위유구,하위유구\nA,B\nB,A\nB,X\nX,C\nC,D\nD,C\n")
    assert issues[0].message.endswith("관련 유구: A, B, C, D")


def test_unchecked_stratigraphy_is_reported(tmp_path: Path) -> None:
    assert [i.code for i in v03.validate_harris_matrix(tmp_path / "none.csv")[0]] == ["STRAT_FILE_MISSING"]
    _, (issues, _) = strat(tmp_path, "가,나\nA,B\nB,A\n")
    assert [(i.severity, i.code) for i in issues] == [("ERROR", "STRAT_HEADER_UNKNOWN")]
    _, (issues, _) = strat(tmp_path, "상위유구,하위유구\nA,\n")
    assert [i.code for i in issues] == ["STRAT_BLANK_FEATURE"]


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([["유물번호", "잔존고(mm)"], [AID, "125"]], []),
        ([["유물번호", "잔존고(mm)"], [AID, "99"]], ["TABLE_METRIC_MISMATCH"]),
        ([["유물번호", "잔존고"], [AID, "125mm"]], []),
        ([["유물번호", "제원(cm)"], ["", "잔존고", "구경"], [AID, "12.5", "10"]], []),
        ([["유물번호", "제원(cm)"], ["", "잔존고", "구경"], [AID, "99", "10"]], ["TABLE_METRIC_MISMATCH"]),
        ([["유물번호", "제원(mm)"], ["", "잔존고", "구경"], [AID, "125", "10"]], []),
        ([["유물번호", "기고(cm)"], [AID, "99"]], ["TABLE_METRIC_NOT_CHECKED"]),
        ([["유물번호", "잔존고(cm)", "비고"], [AID, "12.5", "잔존높이 추정"]], []),
    ],
)
def test_measurement_tables(tmp_path: Path, rows, expected) -> None:
    assert report(tmp_path, BODY + AID, rows) == expected


def test_height_and_diameters_are_compared(tmp_path: Path) -> None:
    rows = [["유물번호", "잔존고", "기고", "구경", "저경"], [AID, "12.5", "13.0", "10.0", "6.0"]]
    extra = {"기고": {AID: 13.0}, "구경": {AID: 11.0}, "저경": {AID: 6.0}}
    assert report(tmp_path, BODY + AID, rows, extra_metrics=extra) == ["TABLE_METRIC_MISMATCH"]
    registry = tmp_path / "artifact_registry.csv"
    registry.write_text(f"유물번호,잔존고_cm,기고_cm,구경_cm,저경_cm\n{AID},12.5,13,11,6\n", encoding="utf-8")
    assert v03.load_registry_metrics(registry) == {"기고": {AID: 13.0}, "구경": {AID: 11.0}, "저경": {AID: 6.0}}


def test_merged_cells_keep_columns_aligned(tmp_path: Path) -> None:
    def tc(text: str, row: int, col: int, rows: int = 1, cols: int = 1) -> str:
        return (
            f'<hp:tc><hp:subList><hp:p><hp:run><hp:t>{text}</hp:t></hp:run></hp:p></hp:subList>'
            f'<hp:cellAddr colAddr="{col}" rowAddr="{row}"/>'
            f'<hp:cellSpan colSpan="{cols}" rowSpan="{rows}"/></hp:tc>'
        )

    xml = (
        '<s xmlns:hp="h"><hp:p><hp:run><hp:tbl>'
        f'<hp:tr>{tc("유구", 0, 0, 2)}{tc("유물번호", 0, 1, 2)}{tc("제원(cm)", 0, 2, 1, 2)}</hp:tr>'
        f'<hp:tr>{tc("구경", 1, 2)}{tc("잔존고", 1, 3)}</hp:tr>'
        f'<hp:tr>{tc("1호 주거지", 2, 0, 2)}{tc("A", 2, 1)}{tc("10", 2, 2)}{tc("5.0", 2, 3)}</hp:tr>'
        f'<hp:tr>{tc("B", 3, 1)}{tc("11", 3, 2)}{tc("6.0", 3, 3)}</hp:tr>'
        "</hp:tbl></hp:run></hp:p></s>"
    )
    path = tmp_path / "m.hwpx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Contents/section0.xml", xml)
    tables = hwpx_table.extract_tables_from_hwpx(path)
    assert tables[0][3] == ["1호 주거지", "B", "11", "6.0"]
    mismatches, compared = hwpx_table.compare_metric(tables, {"A": 5.0, "B": 7.0})
    assert compared == 2
    assert [(m.artifact_id, m.report_value) for m in mismatches] == [("B", 6.0)]


@pytest.mark.parametrize("kind", ["Polygon", "MultiPolygon", "LineString", "GeometryCollection"])
def test_swapped_non_point_geometry_is_found(tmp_path: Path, kind: str) -> None:
    ring = [[36.0, 127.0], [36.0, 127.1], [36.1, 127.1], [36.0, 127.0]]
    geometry = {
        "Polygon": {"type": kind, "coordinates": [ring]},
        "MultiPolygon": {"type": kind, "coordinates": [[ring]]},
        "LineString": {"type": kind, "coordinates": ring},
        "GeometryCollection": {"type": kind, "geometries": [{"type": "Polygon", "coordinates": [ring]}]},
    }[kind]
    path = tmp_path / "sites.geojson"
    feature = {"type": "Feature", "properties": {"site_id": "S"}, "geometry": geometry}
    path.write_text(json.dumps({"type": "FeatureCollection", "features": [feature]}), encoding="utf-8")
    assert [i.code for i in v03.validate_gis_bundle(tmp_path, path)] == ["GIS_SWAPPED_LATLON"]


def test_privacy_rules_fit_excavation_reports() -> None:
    assert privacy("소재지: 충청남도 부여군 부여읍 관북리 33-1번지") == {}
    assert privacy("토지소유자 주소: 부여읍 관북리 33-1") == {"PII_LAND_LOT_ADDRESS": 1}
    assert privacy("토지소유자: 박지원") == {"PII_LAND_OWNER_REVIEW": 1}
    assert privacy("토지소유자: 국유") == {}
    assert privacy("토지소유자: 김철수") == {"PII_LAND_OWNER_NAME": 1}
    assert privacy("901010-5234567") == {"PII_RRN": 1}


def test_number_split_across_character_styles_is_found(tmp_path: Path) -> None:
    path = tmp_path / "s.hwpx"
    xml = (
        '<s xmlns:hp="h"><hp:p><hp:run><hp:t>조사개요 유구 유물 901010-</hp:t></hp:run>'
        "<hp:run><hp:t>1234567</hp:t></hp:run></hp:p></s>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Contents/section0.xml", xml)
    assert "PII_RRN" in [i.code for i in v03.scan_hwpx_report(path, set(), {})]


def test_plain_artifact_numbers_and_spaced_headings(tmp_path: Path) -> None:
    body = "Ⅰ. 조사 개요 유구 유물 3번은 고배이다. 가-7도 있다."
    assert report(tmp_path, body, ids=("3", "가-7"), heights={}) == []
    assert report(tmp_path, body, ids=("30",), heights={}) == ["REPORT_UNCITED_ARTIFACT"]
    rows = [["유물번호", "기종"], ["12", "고배"]]
    assert report(tmp_path, BODY, rows, ids=("12",), heights={}) == []


def test_figure_citation_is_not_a_duplicate() -> None:
    text = "유구 출토유물\n도면 1. 전경\n도면 2. 주거지\n도판 1. 토기\n미정비 구간은 도면 1을 참조. XXII구역"
    assert [f.code for f in hwpx_scanner.scan_text(text).findings] == []
    repeated = text.replace("도면 2. 주거지", "도면 1. 주거지")
    assert "DOC_FIGURE_DUPLICATE" in [f.code for f in hwpx_scanner.scan_text(repeated).findings]
    assert "DOC_PLACEHOLDER_LEFT" in [f.code for f in hwpx_scanner.scan_text(text + " 연대: 미정").findings]


def test_citation_author_is_never_the_tool_author(tmp_path: Path) -> None:
    v03.build_clean_fixture(tmp_path)
    assert "저자 미기재" in v03.run_arch_qa_gate(tmp_path).citation_cff
    named = v03.run_arch_qa_gate(tmp_path, author='가상 "발굴" 기관').citation_cff
    assert '- name: "가상 \\"발굴\\" 기관"' in named
