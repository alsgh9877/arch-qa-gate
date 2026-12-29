"""Identify Korean coordinate systems from ``.prj`` (WKT1) text.

Matching on a loose keyword such as ``GRS_1980`` or ``WGS_1984`` accepts any CRS
built on that ellipsoid (NAD83, UTM, ...). Projection parameters are compared
instead; names and EPSG codes are only used when the text carries no parameters.
"""
from __future__ import annotations

import re

# epsg: (false_easting, false_northing, central_meridian, scale_factor)
# All of them: Transverse Mercator, GRS80, latitude of origin 38.
_KOREA_TM: dict[int, tuple[float, float, float, float]] = {
    5179: (1_000_000.0, 2_000_000.0, 127.5, 0.9996),
    5185: (200_000.0, 600_000.0, 125.0, 1.0),
    5186: (200_000.0, 600_000.0, 127.0, 1.0),
    5187: (200_000.0, 600_000.0, 129.0, 1.0),
    5188: (200_000.0, 600_000.0, 131.0, 1.0),
    # Korea 2000 belts from before the 2010 false-northing change.
    5180: (200_000.0, 500_000.0, 125.0, 1.0),
    5181: (200_000.0, 500_000.0, 127.0, 1.0),
    5182: (200_000.0, 550_000.0, 127.0, 1.0),
    5183: (200_000.0, 500_000.0, 129.0, 1.0),
    5184: (200_000.0, 500_000.0, 131.0, 1.0),
}
SUPPORTED_PRJ_EPSG: tuple[int, ...] = (5179, 5185, 5186, 5187, 5188, 4326)

_PARAM_RE = re.compile(r'PARAMETER\s*\[\s*"([^"]+)"\s*,\s*([-+0-9.eE]+)\s*\]', re.IGNORECASE)
_SPHEROID_RE = re.compile(
    r'(?:SPHEROID|ELLIPSOID)\s*\[\s*"([^"]*)"\s*,\s*([-+0-9.eE]+)\s*,\s*([-+0-9.eE]+)', re.IGNORECASE
)
_AUTHORITY_RE = re.compile(r'AUTHORITY\s*\[\s*"EPSG"\s*,\s*"?(\d+)"?\s*\]\s*\]\s*$', re.IGNORECASE)
_EPSG_RE = re.compile(r"EPSG\s*[:_]\s*(\d{4,5})", re.IGNORECASE)
_NAMES: tuple[tuple[str, int], ...] = (
    ("unified_c", 5179),
    ("central_belt_2010", 5186),
    ("west_belt_2010", 5185),
    ("east_sea_belt_2010", 5188),
    ("east_belt_2010", 5187),
)


def _normalise(text: str) -> str:
    return re.sub(r"[\s/]+", "_", text.lower())


def _is_grs80(text: str) -> bool:
    """Match GRS80 by axis and flattening first, then by its usual spellings."""
    match = _SPHEROID_RE.search(text)
    if match is None:
        return False
    name = re.sub(r"[^a-z0-9]", "", match.group(1).lower())
    try:
        axis, inverse_flattening = float(match.group(2)), float(match.group(3))
    except ValueError:
        return False
    if abs(axis - 6378137.0) > 0.001 or name.startswith("wgs"):
        return False
    return abs(inverse_flattening - 298.257222101) < 5e-7 or name in ("grs1980", "grs80")


def identify_epsg(prj_text: str) -> int | None:
    """Return the EPSG code described by WKT1 text, or ``None`` if unknown."""
    text = prj_text.strip().lstrip("\ufeff")
    norm = _normalise(text)
    if norm.startswith("geogcs"):
        if "wgs_1984" in norm or "wgs_84" in norm or "wgs84" in norm:
            return 4326
        if "kgd2002" in norm or "korea_2000" in norm or "korea_geodetic_datum_2002" in norm:
            return 4737
        return None

    params = {_normalise(name): float(value) for name, value in _PARAM_RE.findall(text)}
    if params:
        if "transverse_mercator" not in norm or not _is_grs80(text):
            return None
        if abs(params.get("latitude_of_origin", 0.0) - 38.0) > 1e-6:
            return None
        actual = (
            params.get("false_easting", 0.0),
            params.get("false_northing", 0.0),
            params.get("central_meridian", 0.0),
            params.get("scale_factor", 1.0),
        )
        for epsg, expected in _KOREA_TM.items():
            if all(abs(a - b) <= tol for a, b, tol in zip(actual, expected, (0.01, 0.01, 1e-6, 1e-8))):
                return epsg
        return None

    match = _AUTHORITY_RE.search(text) or _EPSG_RE.search(text)
    if match:
        return int(match.group(1))
    if "korea_2000" in norm or "kgd2002" in norm:
        for name, epsg in _NAMES:
            if name in norm:
                return epsg
    return None
