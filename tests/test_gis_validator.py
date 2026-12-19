from __future__ import annotations

import csv
import math

import pytest

from arch_qa_gate import gis_validator as gis
from arch_qa_gate.models import Severity


def codes(result) -> set[str]:
    return {finding.code for finding in result.findings}


def test_valid_seoul_points_pass() -> None:
    points = [
        gis.Point("A-1", 953_412.5, 1_952_318.2, 5179),
        gis.Point("A-2", 953_455.1, 1_952_402.7, 5179),
    ]
    result = gis.validate_points(points)
    assert result.passed
    assert "GIS_OUT_OF_BOUNDS" not in codes(result)


def test_swapped_axis_is_fatal() -> None:
    points = [gis.Point("B-1", 1_952_318.2, 953_412.5, 5179)]
    result = gis.validate_points(points)
    assert not result.passed
    assert "GIS_AXIS_SWAPPED" in codes(result)


def test_crs_mismatch_is_detected() -> None:
    # 5179-shaped coordinates declared as 5186.
    points = [gis.Point("C-1", 953_412.5, 1_952_318.2, 5186)]
    result = gis.validate_points(points)
    assert "GIS_CRS_MISMATCH" in codes(result)


def test_out_of_bounds_is_fatal() -> None:
    points = [gis.Point("D-1", 10.0, 10.0, 5179)]
    result = gis.validate_points(points)
    assert "GIS_OUT_OF_BOUNDS" in codes(result)


def test_duplicate_points_warn() -> None:
    points = [
        gis.Point("E-1", 953_412.5, 1_952_318.2, 5179),
        gis.Point("E-2", 953_412.5, 1_952_318.2, 5179),
    ]
    result = gis.validate_points(points)
    assert "GIS_DUPLICATE_POINT" in codes(result)
    assert result.passed  # a duplicate is a warning, not fatal


def test_haversine_one_degree_latitude() -> None:
    distance = gis.haversine_m(37.0, 127.0, 38.0, 127.0)
    assert math.isclose(distance, 111_195, rel_tol=0.01)


def test_parse_number_with_thousands_separator() -> None:
    assert gis.parse_number("953,412.5") == 953_412.5
    assert gis.parse_number(" 37.5 ") == 37.5


def test_parse_number_rejects_dms() -> None:
    with pytest.raises(ValueError):
        gis.parse_number("37°33'12\"")


def test_detect_epsg() -> None:
    assert gis.detect_epsg(953_412.5, 1_952_318.2) == 5179
    assert gis.detect_epsg(200_000.0, 550_000.0) == 5186
    assert gis.detect_epsg(127.0, 37.5) == 4326
    assert gis.detect_epsg(1.0, 1.0) is None


def test_compare_proximity_matches_nearest() -> None:
    source = [gis.Point("S-1", 953_412.5, 1_952_318.2, 5179)]
    target = [
        gis.Point("T-1", 953_413.0, 1_952_318.5, 5179),
        gis.Point("T-2", 953_500.0, 1_952_400.0, 5179),
    ]
    matches = gis.compare_proximity(source, target, tolerance_m=2.0)
    assert len(matches) == 1
    assert matches[0].target_id == "T-1"
    assert matches[0].within_tolerance


def test_compare_proximity_rejects_mixed_crs() -> None:
    source = [gis.Point("S-1", 953_412.5, 1_952_318.2, 5179)]
    target = [gis.Point("T-1", 127.0, 37.5, 4326)]
    with pytest.raises(ValueError):
        gis.compare_proximity(source, target)


def test_load_points_csv(tmp_path) -> None:
    path = tmp_path / "points.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "x", "y"])
        writer.writerow(["P-1", "953412.5", "1952318.2"])
    points = gis.load_points_csv(path, epsg=5179)
    assert points[0].point_id == "P-1"
    assert points[0].epsg == 5179


def test_load_points_csv_missing_columns(tmp_path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("id,foo\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        gis.load_points_csv(path)


def test_empty_dataset_is_fatal() -> None:
    result = gis.validate_points([])
    assert not result.passed
    assert result.findings[0].severity is Severity.FATAL
