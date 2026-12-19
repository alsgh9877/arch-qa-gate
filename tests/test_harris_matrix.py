from __future__ import annotations

import json

from arch_qa_gate import harris_matrix as harris


def codes(result) -> set[str]:
    return {finding.code for finding in result.findings}


def test_valid_matrix_passes_and_orders() -> None:
    edges = [("L1", "L2"), ("L2", "L3"), ("L2", "L4"), ("L3", "L5"), ("L4", "L5")]
    result = harris.validate_matrix([], edges)
    assert result.passed
    order_finding = next(f for f in result.findings if f.code == "HARRIS_ORDER")
    assert order_finding.evidence["order"][0] == "L1"
    assert order_finding.evidence["order"][-1] == "L5"


def test_cycle_is_fatal() -> None:
    edges = [("L1", "L2"), ("L2", "L3"), ("L3", "L1")]
    result = harris.validate_matrix(["L1", "L2", "L3"], edges)
    assert "HARRIS_CYCLE" in codes(result)
    assert not result.passed


def test_self_loop_is_fatal() -> None:
    result = harris.validate_matrix(["L1"], [("L1", "L1")])
    assert "HARRIS_SELF_LOOP" in codes(result)
    assert not result.passed


def test_unknown_layer_is_fatal() -> None:
    result = harris.validate_matrix(["L1"], [("L1", "L9")])
    assert "HARRIS_UNKNOWN_LAYER" in codes(result)
    assert not result.passed


def test_duplicate_edge_warns() -> None:
    result = harris.validate_matrix(["L1", "L2"], [("L1", "L2"), ("L1", "L2")])
    assert "HARRIS_DUPLICATE_EDGE" in codes(result)
    assert result.passed


def test_empty_matrix_is_fatal() -> None:
    result = harris.validate_matrix([], [])
    assert "HARRIS_EMPTY" in codes(result)


def test_no_edges_is_fatal() -> None:
    result = harris.validate_matrix(["L1"], [])
    assert "HARRIS_NO_EDGES" in codes(result)


def test_load_json_matrix(tmp_path) -> None:
    path = tmp_path / "matrix.json"
    path.write_text(json.dumps({"layers": ["L1", "L2"], "edges": [["L1", "L2"]]}), encoding="utf-8")
    layers, edges = harris.load_matrix(path)
    assert layers == ["L1", "L2"]
    assert edges == [("L1", "L2")]


def test_load_csv_matrix_skips_header(tmp_path) -> None:
    path = tmp_path / "matrix.csv"
    path.write_text("upper,lower\nL1,L2\nL2,L3\n", encoding="utf-8")
    layers, edges = harris.load_matrix(path)
    assert "upper" not in layers
    assert edges == [("L1", "L2"), ("L2", "L3")]


def test_matrix_from_edges_preserves_order() -> None:
    layers, edges = harris.matrix_from_edges([("L1", "L2"), ("L2", "L3")])
    assert layers == ["L1", "L2", "L3"]
    assert len(edges) == 2
