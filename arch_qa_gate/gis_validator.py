"""Coordinate-system validation and spatial proximity helpers.

Supported EPSG codes are the Korea 2000 systems used by Korean heritage GIS
deliverables plus WGS84 for exchange files:

* ``4326``  WGS84 geographic (lon/lat)
* ``5179``  Korea 2000 / Unified CS (easting/northing)
* ``5185``-``5188``  Korea 2000 / West, Central, East, East Sea Belt 2010
"""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

from .korea_area import looks_swapped
from .models import CheckResult, Severity

EARTH_RADIUS_M = 6371008.8

# Conservative envelopes for the Korean peninsula. They are intentionally
# wide enough to include Jeju and the northern border area, and narrow
# enough to catch swapped axes or a mismatched datum.
# The four 2010 belts share false easting/northing, so plane coordinates alone
# cannot tell them apart; ``detect_epsg`` reports the Central Belt for all four.
# Southern sites have small northings (Gimhae ~294 km, Jeju ~101 km), so a swapped
# pair can stay inside the envelope; ``looks_swapped`` checks land position too.
# When both orders fall on land the pair is accepted: one point cannot settle it.
_BELT_BOUNDS = {"x": (50_000.0, 450_000.0), "y": (40_000.0, 800_000.0)}
EPSG_BOUNDS: dict[int, dict[str, tuple[float, float]]] = {
    4326: {"x": (124.0, 132.5), "y": (33.0, 39.5)},
    # Eastern limit covers Ulleungdo (~1,300,572) and Dokdo (~1,387,701).
    5179: {"x": (700_000.0, 1_400_000.0), "y": (1_300_000.0, 2_300_000.0)},
    5186: _BELT_BOUNDS,
    5185: _BELT_BOUNDS,
    5187: _BELT_BOUNDS,
    5188: _BELT_BOUNDS,
}
# Remote islands written in the Central Belt (EPSG:5186) fall outside its envelope.
# Only these two sea areas are downgraded to a warning; the belt envelope stays as is.
_CENTRAL_BELT_ISLAND_AREAS: tuple[dict[str, tuple[float, float]], ...] = (
    {"x": (-50_000.0, 50_000.0), "y": (100_000.0, 620_000.0)},  # Yellow Sea islands
    {"x": (500_000.0, 660_000.0), "y": (500_000.0, 580_000.0)},  # Ulleungdo and Dokdo
)
SUPPORTED_EPSG: tuple[int, ...] = tuple(EPSG_BOUNDS)

_X_KEYS = ("x", "lon", "longitude", "경도", "동향")
_Y_KEYS = ("y", "lat", "latitude", "위도", "북향")
_ID_KEYS = ("id", "point_id", "번호", "지점번호", "명칭", "name")

_DMS_RE = re.compile(r"[°˚'\"′″]")


@dataclass(frozen=True)
class Point:
    point_id: str
    x: float
    y: float
    epsg: int = 5179
    label: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "point_id": self.point_id,
            "x": self.x,
            "y": self.y,
            "epsg": self.epsg,
            "label": self.label,
        }


@dataclass(frozen=True)
class ProximityMatch:
    source_id: str
    target_id: str
    distance_m: float
    within_tolerance: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "distance_m": round(self.distance_m, 3),
            "within_tolerance": self.within_tolerance,
        }


def parse_number(value: object) -> float:
    """Parse a coordinate value, accepting thousands separators and spaces."""
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(" ", "")
    if not text:
        raise ValueError("empty coordinate")
    if _DMS_RE.search(text):
        raise ValueError(f"DMS coordinate is not supported: {value!r}")
    if text.count(",") == 1 and "." in text:
        # "127,123.456" style; a lone comma is a thousands separator.
        text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", "")
    return float(text)


def detect_epsg(x: float, y: float) -> int | None:
    """Return the EPSG code whose envelope contains the pair, if any."""
    for epsg, bounds in EPSG_BOUNDS.items():
        if bounds["x"][0] <= x <= bounds["x"][1] and bounds["y"][0] <= y <= bounds["y"][1]:
            return epsg
    return None


def _is_central_belt_island(point: Point) -> bool:
    return point.epsg == 5186 and any(
        area["x"][0] <= point.x <= area["x"][1] and area["y"][0] <= point.y <= area["y"][1]
        for area in _CENTRAL_BELT_ISLAND_AREAS
    )


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres between two WGS84 points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def distance_m(a: Point, b: Point) -> float:
    """Planar distance for projected CRS, haversine for WGS84."""
    if a.epsg != b.epsg:
        raise ValueError(f"cannot compare {a.epsg} with {b.epsg}")
    if a.epsg == 4326:
        return haversine_m(a.y, a.x, b.y, b.x)
    return math.hypot(a.x - b.x, a.y - b.y)


def _row_value(row: dict[str, str], keys: Sequence[str]) -> str | None:
    for key in keys:
        if key in row and str(row[key]).strip() != "":
            return str(row[key]).strip()
    lowered = {str(k).strip().lower(): v for k, v in row.items()}
    for key in keys:
        value = lowered.get(key.lower())
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return None


def load_points_csv(path: str | Path, *, epsg: int | None = None) -> list[Point]:
    """Load points from a CSV with x/y (or lon/lat) columns."""
    points: list[Point] = []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for index, row in enumerate(reader, start=2):
            x_raw = _row_value(row, _X_KEYS)
            y_raw = _row_value(row, _Y_KEYS)
            if x_raw is None or y_raw is None:
                raise ValueError(f"row {index}: missing x/y or lon/lat column")
            point_id = _row_value(row, _ID_KEYS) or f"row{index}"
            point_epsg = epsg or 5179
            if epsg is None:
                raw_epsg = _row_value(row, ("epsg", "crs", "좌표계"))
                if raw_epsg is not None:
                    point_epsg = int(raw_epsg)
            points.append(
                Point(
                    point_id=point_id,
                    x=parse_number(x_raw),
                    y=parse_number(y_raw),
                    epsg=point_epsg,
                )
            )
    return points


def validate_points(
    points: Iterable[Point],
    *,
    duplicate_tolerance_m: float = 0.05,
    max_gap_m: float | None = None,
) -> CheckResult:
    """Validate each point and pairwise distances within one dataset."""
    result = CheckResult("gis.points")
    point_list = list(points)
    if not point_list:
        result.add("GIS_EMPTY", Severity.FATAL, "검증할 좌표가 없습니다.")
        return result

    for point in point_list:
        location = f"{point.point_id}"
        if point.epsg not in EPSG_BOUNDS:
            result.add(
                "GIS_UNSUPPORTED_EPSG",
                Severity.FATAL,
                f"지원하지 않는 좌표계입니다: EPSG:{point.epsg}",
                location,
                epsg=point.epsg,
            )
            continue
        bounds = EPSG_BOUNDS[point.epsg]
        inside = (
            bounds["x"][0] <= point.x <= bounds["x"][1]
            and bounds["y"][0] <= point.y <= bounds["y"][1]
        )
        land_swap = looks_swapped(point.x, point.y, point.epsg)
        if not inside and not land_swap and _is_central_belt_island(point):
            result.add(
                "GIS_OUT_OF_BOUNDS",
                Severity.WARN,
                "중부원점에서 먼 섬이므로 원점(서해 5185, 울릉도·독도 5188)이나 "
                "전국 자료용 5179가 맞는지 확인하세요.",
                location,
                x=point.x,
                y=point.y,
                epsg=point.epsg,
            )
            continue
        if not inside or land_swap:
            swapped = land_swap or (
                bounds["x"][0] <= point.y <= bounds["x"][1]
                and bounds["y"][0] <= point.x <= bounds["y"][1]
            )
            other = detect_epsg(point.x, point.y)
            if swapped:
                result.add(
                    "GIS_AXIS_SWAPPED",
                    Severity.FATAL,
                    "x/y 축이 뒤바뀐 것으로 보입니다.",
                    location,
                    x=point.x,
                    y=point.y,
                    epsg=point.epsg,
                )
            elif other is not None and other != point.epsg:
                result.add(
                    "GIS_CRS_MISMATCH",
                    Severity.FATAL,
                    f"선언 좌표계(EPSG:{point.epsg})와 좌표 범위(EPSG:{other})가 다릅니다.",
                    location,
                    declared_epsg=point.epsg,
                    detected_epsg=other,
                )
            else:
                result.add(
                    "GIS_OUT_OF_BOUNDS",
                    Severity.FATAL,
                    f"좌표가 EPSG:{point.epsg} 한반도 범위를 벗어났습니다.",
                    location,
                    x=point.x,
                    y=point.y,
                )
            continue
        if point.epsg == 4326 and (point.x == 0 or point.y == 0):
            result.add(
                "GIS_NULL_ISLAND",
                Severity.FATAL,
                "0,0 좌표(널 아일랜드)입니다.",
                location,
            )

    # Pairwise checks; capped to keep runtime predictable for large tables.
    if len(point_list) <= 5000:
        for i, first in enumerate(point_list):
            for second in point_list[i + 1:]:
                if first.epsg != second.epsg:
                    continue
                dist = distance_m(first, second)
                if dist <= duplicate_tolerance_m:
                    result.add(
                        "GIS_DUPLICATE_POINT",
                        Severity.WARN,
                        "두 지점의 좌표가 사실상 동일합니다.",
                        f"{first.point_id} / {second.point_id}",
                        distance_m=round(dist, 3),
                    )
                elif max_gap_m is not None and dist > max_gap_m:
                    result.add(
                        "GIS_PROXIMITY_GAP",
                        Severity.INFO,
                        f"지점 간 거리가 기준({max_gap_m}m)을 넘습니다.",
                        f"{first.point_id} / {second.point_id}",
                        distance_m=round(dist, 3),
                    )
    return result


def compare_proximity(
    source: Iterable[Point],
    target: Iterable[Point],
    *,
    tolerance_m: float = 10.0,
) -> list[ProximityMatch]:
    """Match each source point to the nearest target point.

    Used by the universal-data-reconciler adapter. Both sides must share the
    same EPSG code; mixed inputs raise ``ValueError`` so the caller can split
    them first.
    """
    source_list = list(source)
    target_list = list(target)
    if not target_list:
        raise ValueError("target point list is empty")
    epsg_codes = {p.epsg for p in source_list} | {p.epsg for p in target_list}
    if len(epsg_codes) > 1:
        raise ValueError(f"mixed EPSG codes: {sorted(epsg_codes)}")

    matches: list[ProximityMatch] = []
    for point in source_list:
        best: Point | None = None
        best_distance = math.inf
        for candidate in target_list:
            dist = distance_m(point, candidate)
            if dist < best_distance:
                best, best_distance = candidate, dist
        if best is None:
            continue
        matches.append(
            ProximityMatch(
                source_id=point.point_id,
                target_id=best.point_id,
                distance_m=best_distance,
                within_tolerance=best_distance <= tolerance_m,
            )
        )
    return matches
