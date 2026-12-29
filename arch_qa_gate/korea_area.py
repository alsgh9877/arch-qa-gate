"""Rough Korean land area and inverse projection, standard library only.

Used to tell a swapped easting/northing pair from a valid southern site. The
outline is hand-drawn with a margin so that coastal and near-shore underwater
sites stay inside; it is not a survey boundary.
"""
from __future__ import annotations

import math

# (longitude, latitude)
_OUTLINE: tuple[tuple[float, float], ...] = (
    (124.4, 38.2), (124.4, 37.7), (125.7, 37.1), (125.3, 36.7), (125.5, 36.3), (125.9, 35.5),
    (124.9, 34.9), (124.9, 33.9), (126.0, 33.6), (126.0, 33.0), (127.1, 33.0), (127.1, 34.1),
    (127.6, 34.3), (128.0, 34.5), (128.4, 34.45), (128.9, 34.6), (129.4, 35.0),
    (129.7, 35.5), (129.8, 36.1),
    (129.6, 37.1), (129.2, 37.8), (128.6, 38.7), (127.8, 39.4), (128.0, 39.8), (129.9, 40.7),
    (130.9, 42.2), (130.1, 43.1), (128.0, 42.2), (126.6, 41.9), (124.1, 40.1), (124.5, 39.5),
)
# Ulleungdo, Dokdo, Geomundo and Hongdo (Tongyeong): (west, south, east, north)
_ISLANDS: tuple[tuple[float, float, float, float], ...] = (
    (130.7, 37.4, 131.0, 37.6),
    (131.8, 37.2, 131.95, 37.3),
    (127.2, 33.95, 127.7, 34.1),
    (128.7, 34.52, 128.76, 34.56),
)

# Central meridians of the 2010 belts; they share false easting and northing.
BELT_MERIDIANS: dict[int, float] = {5185: 125.0, 5186: 127.0, 5187: 129.0, 5188: 131.0}
_FALSE_EASTING = 200_000.0
_FALSE_NORTHING = 600_000.0
_LAT_ORIGIN = math.radians(38.0)

_A = 6378137.0
_F = 1 / 298.257222101
_E2 = _F * (2 - _F)
_EP2 = _E2 / (1 - _E2)


def _meridian_arc(phi: float) -> float:
    e2, e4, e6 = _E2, _E2**2, _E2**3
    return _A * (
        (1 - e2 / 4 - 3 * e4 / 64 - 5 * e6 / 256) * phi
        - (3 * e2 / 8 + 3 * e4 / 32 + 45 * e6 / 1024) * math.sin(2 * phi)
        + (15 * e4 / 256 + 45 * e6 / 1024) * math.sin(4 * phi)
        - (35 * e6 / 3072) * math.sin(6 * phi)
    )


def belt_to_lonlat(x: float, y: float, epsg: int) -> tuple[float, float]:
    """Inverse Transverse Mercator (Snyder series) for EPSG:5185-5188."""
    arc = _meridian_arc(_LAT_ORIGIN) + (y - _FALSE_NORTHING)
    mu = arc / (_A * (1 - _E2 / 4 - 3 * _E2**2 / 64 - 5 * _E2**3 / 256))
    e1 = (1 - math.sqrt(1 - _E2)) / (1 + math.sqrt(1 - _E2))
    phi1 = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
        + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
        + (151 * e1**3 / 96) * math.sin(6 * mu)
    )
    sin1, cos1, tan1 = math.sin(phi1), math.cos(phi1), math.tan(phi1)
    c1, t1 = _EP2 * cos1**2, tan1**2
    n1 = _A / math.sqrt(1 - _E2 * sin1**2)
    r1 = _A * (1 - _E2) / (1 - _E2 * sin1**2) ** 1.5
    d = (x - _FALSE_EASTING) / n1
    lat = phi1 - (n1 * tan1 / r1) * (
        d**2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * _EP2) * d**4 / 24
    )
    lon = (d - (1 + 2 * t1 + c1) * d**3 / 6) / cos1
    return BELT_MERIDIANS[epsg] + math.degrees(lon), math.degrees(lat)


def in_korea(lon: float, lat: float) -> bool:
    """Return True when the position is on or near Korean land."""
    if any(w <= lon <= e and s <= lat <= n for w, s, e, n in _ISLANDS):
        return True
    inside = False
    previous = _OUTLINE[-1]
    for current in _OUTLINE:
        (x1, y1), (x2, y2) = previous, current
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
        previous = current
    return inside


def looks_swapped(x: float, y: float, epsg: int) -> bool:
    """True when (x, y) is at sea but (y, x) is on Korean land."""
    if epsg not in BELT_MERIDIANS:
        return False
    return not in_korea(*belt_to_lonlat(x, y, epsg)) and in_korea(*belt_to_lonlat(y, x, epsg))
