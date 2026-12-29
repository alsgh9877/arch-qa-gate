"""Shared helpers for stratigraphic edge tables (header names, cycle members)."""
from __future__ import annotations

import re
from typing import Iterable, Sequence

UPPER_HEADERS = frozenset({"상위유구", "상위", "상부", "상층", "상부유구", "상위층", "upper"})
LOWER_HEADERS = frozenset({"하위유구", "하위", "하부", "하층", "하부유구", "하위층", "lower"})


def normalize_header(value: object) -> str:
    return re.sub(r"[\s_]+", "", str(value or "").lstrip("\ufeff")).lower()


def find_edge_columns(fieldnames: Sequence[str] | None) -> tuple[str, str] | None:
    """Return the original ``(upper, lower)`` column names, or ``None``."""
    upper = next((n for n in fieldnames or () if normalize_header(n) in UPPER_HEADERS), None)
    lower = next((n for n in fieldnames or () if normalize_header(n) in LOWER_HEADERS), None)
    return (upper, lower) if upper is not None and lower is not None else None


def is_header_row(first: str, second: str) -> bool:
    return normalize_header(first) in UPPER_HEADERS and normalize_header(second) in LOWER_HEADERS


def cycle_members(edges: Iterable[tuple[str, str]]) -> list[str]:
    """Return only nodes that lie on a cycle (iterative Tarjan SCC).

    Kahn's algorithm alone also leaves every node *below* a cycle unresolved,
    which would blame features whose own relations are sound.
    """
    graph: dict[str, list[str]] = {}
    for upper, lower in edges:
        graph.setdefault(upper, []).append(lower)
        graph.setdefault(lower, [])
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    members: set[str] = set()
    for root in graph:
        if root in index:
            continue
        work = [(root, iter(graph[root]))]
        index[root] = low[root] = len(index)
        stack.append(root)
        on_stack.add(root)
        while work:
            node, children = work[-1]
            advanced = False
            for child in children:
                if child not in index:
                    index[child] = low[child] = len(index)
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, iter(graph[child])))
                    advanced = True
                    break
                if child in on_stack:
                    low[node] = min(low[node], index[child])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                component = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                if len(component) > 1 or node in graph[node]:
                    members.update(component)
    return sorted(members)
