"""Grid spatial hashing for near-duplicate site detection (v0.3).

The v0.3 reference script projected degree coordinates into cells using a
fixed cell size in degrees. This module projects lon/lat into local metres
first so the grid cell is square at the survey latitude, then verifies every
candidate with the Haversine distance. Duplicate candidates are found in
O(N) expected time instead of O(N^2) pairwise comparisons.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from .gis_validator import haversine_m

METRES_PER_DEGREE_LAT = 111_320.0
CONSERVATIVE_METRES_PER_DEGREE_LON = 85_000.0


@dataclass(frozen=True)
class SitePoint:
    site_id: str
    name: str
    lon: float
    lat: float
    index: int = 0


@dataclass(frozen=True)
class NearDuplicate:
    first: SitePoint
    second: SitePoint
    distance_m: float

    def to_dict(self) -> dict[str, object]:
        return {
            "first_id": self.first.site_id,
            "first_name": self.first.name,
            "second_id": self.second.site_id,
            "second_name": self.second.name,
            "distance_m": round(self.distance_m, 3),
        }


def near_duplicate_pairs(
    points: Iterable[SitePoint],
    *,
    radius_m: float = 50.0,
) -> list[NearDuplicate]:
    """Return pairs of distinct sites within ``radius_m`` of each other.

    Each unordered pair is emitted once, ordered by input index. The grid
    cell side is ``max(radius_m, 1.0)`` metres, so only the 3x3 neighbouring
    cells need to be checked; all candidates are confirmed with Haversine.
    """
    if radius_m <= 0:
        raise ValueError("radius_m must be positive")
    items = list(points)
    if len(items) < 2:
        return []
    max_abs_lat = max(abs(item.lat) for item in items)
    metres_per_degree_lon = min(
        METRES_PER_DEGREE_LAT * max(math.cos(math.radians(max_abs_lat)), 0.01),
        CONSERVATIVE_METRES_PER_DEGREE_LON,
    )
    cell = max(float(radius_m), 1.0)

    grid: dict[tuple[int, int], list[tuple[SitePoint, float, float]]] = {}
    pairs: list[NearDuplicate] = []
    for item in items:
        x = item.lon * metres_per_degree_lon
        y = item.lat * METRES_PER_DEGREE_LAT
        gx, gy = int(math.floor(x / cell)), int(math.floor(y / cell))
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for other, _, _ in grid.get((gx + dx, gy + dy), ()):
                    if other.index >= item.index:
                        continue
                    distance = haversine_m(other.lat, other.lon, item.lat, item.lon)
                    if distance <= radius_m:
                        pairs.append(NearDuplicate(first=other, second=item, distance_m=distance))
        grid.setdefault((gx, gy), []).append((item, x, y))
    return pairs
