"""Harris matrix (stratigraphic sequence) validation.

An edge ``(upper, lower)`` means ``upper`` is stratigraphically above
``lower``. Cycles are contradictions and block a report.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict, deque
from pathlib import Path
from typing import Iterable, Sequence

from .models import CheckResult, Severity
from .stratigraphy import cycle_members, is_header_row


def load_matrix(path: str | Path) -> tuple[list[str], list[tuple[str, str]]]:
    """Load a matrix from JSON (``layers``/``edges``) or a CSV edge list."""
    target = Path(path)
    if target.suffix.lower() == ".json":
        payload = json.loads(target.read_text(encoding="utf-8"))
        layers = [str(item) for item in payload.get("layers", [])]
        edges = [(str(u), str(v)) for u, v in payload.get("edges", [])]
        return layers, edges

    layers = []
    edges = []
    with target.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.reader(handle):
            if not row or not row[0].strip() or row[0].strip().startswith("#"):
                continue
            if len(row) < 2:
                raise ValueError(f"edge row needs two columns: {row!r}")
            upper, lower = row[0].strip(), row[1].strip()
            if is_header_row(upper, lower):
                continue
            edges.append((upper, lower))
            for node in (upper, lower):
                if node not in layers:
                    layers.append(node)
    return layers, edges


def validate_matrix(
    layers: Iterable[str],
    edges: Iterable[tuple[str, str]],
) -> CheckResult:
    """Detect self-loops, unknown nodes, duplicates, and stratigraphic cycles."""
    result = CheckResult("harris.matrix")
    layer_list = [str(item).strip() for item in layers if str(item).strip()]
    edge_list = [(str(u).strip(), str(v).strip()) for u, v in edges]
    known = set(layer_list)

    if not layer_list and not edge_list:
        result.add("HARRIS_EMPTY", Severity.FATAL, "층위 행렬이 비어 있습니다.")
        return result
    if not edge_list:
        result.add("HARRIS_NO_EDGES", Severity.FATAL, "층위 관계(간선)가 없습니다.")
        return result

    seen_edges: set[tuple[str, str]] = set()
    graph: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = defaultdict(int)
    nodes: set[str] = set(layer_list)

    for upper, lower in edge_list:
        if not upper or not lower:
            result.add("HARRIS_BLANK_NODE", Severity.FATAL, "빈 층위 이름이 있습니다.")
            continue
        nodes.update((upper, lower))
        if known and (upper not in known or lower not in known):
            unknown = sorted({node for node in (upper, lower) if node not in known})
            result.add(
                "HARRIS_UNKNOWN_LAYER",
                Severity.FATAL,
                "선언되지 않은 층위가 간선에 있습니다.",
                f"{upper} -> {lower}",
                unknown=unknown,
            )
        if upper == lower:
            result.add(
                "HARRIS_SELF_LOOP",
                Severity.FATAL,
                "층위가 자기 자신보다 위에 있을 수 없습니다.",
                upper,
            )
            continue
        if (upper, lower) in seen_edges:
            result.add(
                "HARRIS_DUPLICATE_EDGE",
                Severity.WARN,
                "중복된 층위 관계입니다.",
                f"{upper} -> {lower}",
            )
            continue
        seen_edges.add((upper, lower))
        graph[upper].append(lower)
        indegree[lower] += 1

    for node in nodes:
        indegree.setdefault(node, 0)

    queue = deque(sorted(node for node in nodes if indegree[node] == 0))
    order: list[str] = []
    level: dict[str, int] = {node: 0 for node in nodes}
    while queue:
        node = queue.popleft()
        order.append(node)
        for child in sorted(graph.get(node, [])):
            level[child] = max(level[child], level[node] + 1)
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)

    if len(order) != len(nodes):
        remaining = cycle_members(seen_edges)
        result.add(
            "HARRIS_CYCLE",
            Severity.FATAL,
            "층위 순서에 순환(모순)이 있습니다.",
            ", ".join(remaining),
            cycle_nodes=remaining,
        )
        return result

    result.add(
        "HARRIS_ORDER",
        Severity.INFO,
        "상위→하위 층위 순서를 계산했습니다.",
        "",
        order=order,
        levels={node: level[node] for node in order},
    )
    return result


def matrix_from_edges(edges: Sequence[tuple[str, str]]) -> tuple[list[str], list[tuple[str, str]]]:
    nodes: list[str] = []
    for upper, lower in edges:
        for node in (upper, lower):
            if node not in nodes:
                nodes.append(node)
    return nodes, list(edges)
