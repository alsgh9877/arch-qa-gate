from __future__ import annotations

import csv

import pytest

from arch_qa_gate import registry_reconciler as reg


def codes(result) -> set[str]:
    return {finding.code for finding in result.findings}


def test_parse_artifact_id() -> None:
    assert reg.parse_artifact_id("001").key == (1, -1)
    assert reg.parse_artifact_id("001-1").key == (1, 1)
    assert reg.parse_artifact_id("001 - 2").display == "001-2"
    with pytest.raises(ValueError):
        reg.parse_artifact_id("A-1")


def test_reconcile_matching_rows_passes() -> None:
    rows = [
        {"site_name": "가야고분군", "zone": "1구역", "artifact_id": "001", "quantity": "3"},
    ]
    result = reg.reconcile(rows, rows)
    assert result.passed
    assert result.fatal == 0


def test_missing_in_report_is_fatal() -> None:
    registry = [{"site_name": "유적A", "zone": "1구역", "artifact_id": "001"}]
    report = [{"site_name": "유적A", "zone": "1구역", "artifact_id": "002"}]
    result = reg.reconcile(registry, report)
    assert "REGISTRY_MISSING_IN_REPORT" in codes(result)
    assert "REPORT_EXTRA_ARTIFACT" in codes(result)
    assert not result.passed


def test_duplicate_in_same_zone_is_fatal() -> None:
    registry = [
        {"site_name": "유적A", "zone": "1구역", "artifact_id": "001"},
        {"site_name": "유적A", "zone": "1구역", "artifact_id": "001"},
    ]
    result = reg.reconcile(registry, registry)
    assert "REGISTRY_DUPLICATE_IN_ZONE" in codes(result)
    assert not result.passed


def test_duplicate_across_zones_is_informational() -> None:
    registry = [
        {"site_name": "유적A", "zone": "1구역", "artifact_id": "001"},
        {"site_name": "유적A", "zone": "2구역", "artifact_id": "001"},
    ]
    result = reg.reconcile(registry, registry)
    assert "REGISTRY_DUPLICATE_ACROSS_ZONES" in codes(result)
    assert result.passed


def test_same_site_name_ambiguous_warns() -> None:
    registry = [
        {"site_name": "동명유적", "region": "김해", "zone": "1구역", "artifact_id": "001"},
        {"site_name": "동명유적", "region": "함안", "zone": "1구역", "artifact_id": "001"},
    ]
    result = reg.reconcile(registry, registry)
    assert "REGISTRY_SAME_NAME_SITE" in codes(result)


def test_require_region_disambiguates() -> None:
    registry = [
        {"site_name": "동명유적", "region": "김해", "zone": "1구역", "artifact_id": "001"},
        {"site_name": "동명유적", "region": "함안", "zone": "1구역", "artifact_id": "001"},
    ]
    result = reg.reconcile(registry, registry, require_region=True)
    assert "REGISTRY_SAME_NAME_SITE" not in codes(result)
    assert result.passed


def test_sub_number_gap_is_info() -> None:
    registry = [
        {"site_name": "유적A", "zone": "1구역", "artifact_id": "001-1"},
        {"site_name": "유적A", "zone": "1구역", "artifact_id": "001-3"},
    ]
    result = reg.reconcile(registry, registry)
    assert "REGISTRY_SUB_NUMBER_GAP" in codes(result)


def test_quantity_mismatch_warns() -> None:
    registry = [{"site_name": "유적A", "zone": "1구역", "artifact_id": "001", "quantity": "3"}]
    report = [{"site_name": "유적A", "zone": "1구역", "artifact_id": "001", "quantity": "2"}]
    result = reg.reconcile(registry, report)
    assert "REGISTRY_QUANTITY_MISMATCH" in codes(result)
    assert result.passed


def test_empty_registry_is_fatal() -> None:
    result = reg.reconcile([], [{"artifact_id": "001"}])
    assert "REGISTRY_EMPTY" in codes(result)
    assert not result.passed


def test_load_rows_csv_normalizes_aliases(tmp_path) -> None:
    path = tmp_path / "registry.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["유적명", "조사구역", "유물번호", "수량"])
        writer.writerow(["유적A", "1구역", "001-1", "2"])
    rows = reg.load_rows_csv(path)
    assert rows[0]["site_name"] == "유적A"
    assert rows[0]["artifact_id"] == "001-1"
    assert rows[0]["quantity"] == "2"
