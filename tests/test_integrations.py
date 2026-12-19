from __future__ import annotations

from integrations.submission_document_checker.archaeology_heritage_profile import (
    HeritageProfile,
    load_profile,
    run_checks,
)
from integrations.universal_data_reconciler.spatial_adapter import (
    SpatialReconcilerAdapter,
    adapter_from_config,
)


def test_profile_rules_are_checker_compatible() -> None:
    rules = HeritageProfile().to_rules(reference_date="2026-12-31")
    assert rules["reference_date"] == "2026-12-31"
    assert "유구" in rules["required_items"]
    assert any(item["regex"] == "OOO+" for item in rules["leftover_patterns"])
    assert rules["profile"]["name"] == "archaeology-heritage"


def test_profile_round_trip(tmp_path) -> None:
    source = HeritageProfile()
    path = tmp_path / "profile.json"
    path.write_text(__import__("json").dumps(source.to_dict(), ensure_ascii=False), encoding="utf-8")
    loaded = load_profile(path)
    assert loaded.required_terms == source.required_terms


def test_run_checks_flags_missing_terms(tmp_path) -> None:
    document = tmp_path / "report.txt"
    document.write_text("유구 1기, 도면 1", encoding="utf-8")
    results = run_checks([document])
    assert results[0].fatal >= 1


def test_spatial_adapter_matches_near_and_flags_far() -> None:
    left = [
        {"id": "L-1", "x": 953_412.5, "y": 1_952_318.2},
        {"id": "L-2", "x": 953_900.0, "y": 1_952_900.0},
    ]
    right = [
        {"id": "R-1", "x": 953_413.0, "y": 1_952_318.5},
        {"id": "R-2", "x": 953_412.0, "y": 1_952_318.0},
    ]
    adapter = SpatialReconcilerAdapter(tolerance_m=2.0)
    matches = adapter.match(left, right)
    assert matches[0].within_tolerance
    assert not matches[1].within_tolerance
    records = adapter.reconcile_records(left, right)
    assert [record["left_key"] for record in records] == ["L-2"]
    assert records[0]["type"] == "SPATIAL_FAR"


def test_adapter_from_config() -> None:
    adapter = adapter_from_config({"spatial": {"epsg": 5186, "tolerance_m": 5}})
    assert adapter.epsg == 5186
    assert adapter.tolerance_m == 5.0
