"""Korean CRS regression tests.

Expected coordinates were computed with pyproj (EPSG:4326 -> target).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from arch_qa_gate import crs, gis_validator as gis, v03
from arch_qa_gate.models import Severity

TM = (
    'PROJCS["{name}",GEOGCS["{geo}",DATUM["D",SPHEROID["{sph}",6378137.0,298.257]],'
    'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],'
    'PARAMETER["False_Easting",{fe}],PARAMETER["False_Northing",{fn}],'
    'PARAMETER["Central_Meridian",{cm}],PARAMETER["Scale_Factor",{k}],'
    'PARAMETER["Latitude_Of_Origin",{lat}],UNIT["Meter",1.0]]'
)


def tm(fe: float, fn: float, cm: float, k: float = 1.0, lat: float = 38.0, sph: str = "GRS_1980") -> str:
    return TM.format(name="any", geo="any", sph=sph, fe=fe, fn=fn, cm=cm, k=k, lat=lat)


UTM52 = tm(500000.0, 0.0, 129.0, 0.9996, 0.0, "WGS_1984")
NAD83 = 'GEOGCS["GCS_North_American_1983",DATUM["D_North_American_1983",SPHEROID["GRS_1980",6378137.0,298]]]'
WGS84 = 'GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]]]'


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (tm(1000000.0, 2000000.0, 127.5, 0.9996), 5179),
        (tm(200000.0, 600000.0, 125.0), 5185),
        (tm(200000.0, 600000.0, 127.0), 5186),
        (tm(200000.0, 600000.0, 129.0), 5187),
        (tm(200000.0, 600000.0, 131.0), 5188),
        (tm(200000.0, 500000.0, 127.0), 5181),
        (WGS84, 4326),
        (UTM52, None),
        (NAD83, None),
        ('PROJCS["Korea_2000_Unified_CS",EPSG:5179]', 5179),
        ('PROJCS["Korea_2000_Korea_East_Belt_2010"]', 5187),
        ("", None),
    ],
)
def test_identify_epsg(text: str, expected: int | None) -> None:
    assert crs.identify_epsg(text) == expected


@pytest.mark.parametrize(
    ("text", "code"),
    [
        (tm(200000.0, 600000.0, 129.0), None),
        (tm(200000.0, 500000.0, 127.0), "GIS_NONTARGET_CRS"),
        (UTM52, "GIS_UNKNOWN_CRS"),
        (NAD83, "GIS_UNKNOWN_CRS"),
    ],
)
def test_bundle_prj_check(tmp_path: Path, text: str, code: str | None) -> None:
    (tmp_path / "a.shp").write_bytes(b"SHP")
    (tmp_path / "a.prj").write_text(text, encoding="utf-8")
    (tmp_path / "a.cpg").write_text("UTF-8", encoding="utf-8")
    issues = v03.validate_gis_bundle(tmp_path, tmp_path / "none.geojson")
    assert [i.code for i in issues] == ([code] if code else [])


@pytest.mark.parametrize(
    ("name", "epsg", "x", "y"),
    [
        ("Gimhae", 5186, 371_151.0, 294_232.0),
        ("Haman", 5186, 328_296.0, 297_961.0),
        ("Haenam", 5186, 163_295.0, 219_465.0),
        ("Jeju", 5186, 156_326.0, 100_803.0),
        ("Gyeongju", 5187, 218_973.0, 360_312.0),
        ("Ulleung", 5188, 191_157.0, 544_509.0),
        ("Sinan", 5185, 236_911.0, 167_328.0),
    ],
)
def test_real_locations_pass(name: str, epsg: int, x: float, y: float) -> None:
    result = gis.validate_points([gis.Point(name, x, y, epsg)])
    assert result.passed
    assert not result.findings


def test_swapped_seoul_in_central_belt_is_still_detected() -> None:
    result = gis.validate_points([gis.Point("Seoul", 552_273.0, 198_233.0, 5186)])
    assert "GIS_AXIS_SWAPPED" in {f.code for f in result.findings}


@pytest.mark.parametrize("name", ["GRS80", "GRS 80", "GRS_1980", "GRS 1980"])
def test_grs80_spellings_are_the_same_ellipsoid(name: str) -> None:
    text = tm(200000.0, 600000.0, 127.0, sph=name).replace("298.257]", "298.257222101]")
    assert crs.identify_epsg(text) == 5186


def test_other_ellipsoid_is_not_grs80() -> None:
    assert crs.identify_epsg(tm(200000.0, 600000.0, 127.0, sph="WGS_1984")) is None
    bessel = tm(200000.0, 600000.0, 127.0, sph="GRS80").replace("6378137.0", "6377397.155")
    assert crs.identify_epsg(bessel) is None


@pytest.mark.parametrize(
    ("name", "epsg", "x", "y"),
    [
        ("Daejeon", 5186, 234_559.0, 417_061.0),
        ("Jeonju", 5186, 213_374.0, 358_526.0),
        ("Gyeongju", 5187, 220_324.0, 362_090.0),
        ("Busan", 5187, 206_832.0, 287_067.0),
    ],
)
def test_swapped_pair_inside_envelope_is_detected_by_land(name: str, epsg: int, x: float, y: float) -> None:
    assert not gis.validate_points([gis.Point(name, x, y, epsg)]).findings
    codes = {f.code for f in gis.validate_points([gis.Point(name, y, x, epsg)]).findings}
    assert codes == {"GIS_AXIS_SWAPPED"}


def test_pair_on_land_both_ways_is_accepted() -> None:
    """Known limit: swapped Suncheon is also a land position, so it is not flagged."""
    assert not gis.validate_points([gis.Point("Suncheon", 261_656.0, 244_485.0, 5186)]).findings


# --- 5179: Ulleungdo and Dokdo ---


@pytest.mark.parametrize(
    ("name", "x", "y"),
    [("Ulleung", 1_300_572.0, 1_949_959.0), ("Dokdo", 1_387_701.0, 1_924_639.0)],
)
def test_east_sea_islands_pass_in_5179(name: str, x: float, y: float) -> None:
    assert not gis.validate_points([gis.Point(name, x, y, 5179)]).findings
    swapped = gis.validate_points([gis.Point(name, y, x, 5179)])
    assert [f.code for f in swapped.findings] == ["GIS_AXIS_SWAPPED"]
    assert not swapped.passed


def test_5179_east_limit_is_1_400_000() -> None:
    assert gis.validate_points([gis.Point("edge", 1_400_000.0, 1_924_639.0, 5179)]).passed
    result = gis.validate_points([gis.Point("over", 1_400_001.0, 1_924_639.0, 5179)])
    assert [f.code for f in result.findings] == ["GIS_OUT_OF_BOUNDS"]
    assert not result.passed


@pytest.mark.parametrize(
    ("name", "x", "y"),
    [("Seoul", 953_412.5, 1_952_318.2), ("Jeju", 912_000.0, 1_500_000.0)],
)
def test_swapped_mainland_and_jeju_are_still_detected_in_5179(name: str, x: float, y: float) -> None:
    assert gis.validate_points([gis.Point(name, x, y, 5179)]).passed
    result = gis.validate_points([gis.Point(name, y, x, 5179)])
    assert [f.code for f in result.findings] == ["GIS_AXIS_SWAPPED"]


# --- 5186: remote islands are a warning, nothing else is relaxed ---


@pytest.mark.parametrize(
    ("name", "x", "y"),
    [
        ("Baengnyeong", -2_165.0, 596_946.0),
        ("Gageo", 26_448.0, 165_523.0),
        ("Ulleung", 544_929.0, 551_657.0),
        ("Dokdo", 632_261.0, 526_780.0),
    ],
)
def test_remote_islands_in_central_belt_are_a_warning(name: str, x: float, y: float) -> None:
    result = gis.validate_points([gis.Point(name, x, y, 5186)])
    assert [(f.code, f.severity) for f in result.findings] == [("GIS_OUT_OF_BOUNDS", Severity.WARN)]
    assert result.passed
    message = result.findings[0].message
    assert all(word in message for word in ("중부원점에서 먼 섬", "5185", "5188", "5179"))


def test_seoul_in_central_belt_is_clean_and_swapped_seoul_is_fatal() -> None:
    assert not gis.validate_points([gis.Point("Seoul", 200_000.0, 550_000.0, 5186)]).findings
    result = gis.validate_points([gis.Point("Seoul", 550_000.0, 200_000.0, 5186)])
    assert [(f.code, f.severity) for f in result.findings] == [("GIS_AXIS_SWAPPED", Severity.FATAL)]


@pytest.mark.parametrize(
    ("x", "y", "epsg"),
    [
        (-50_001.0, 300_000.0, 5186),
        (-2_165.0, 620_001.0, 5186),
        (499_999.0, 551_657.0, 5186),
        (660_001.0, 551_657.0, 5186),
        (544_929.0, 499_999.0, 5186),
        (544_929.0, 580_001.0, 5186),
        (-2_165.0, 596_946.0, 5185),
        (544_929.0, 551_657.0, 5187),
        (632_261.0, 526_780.0, 5188),
    ],
)
def test_outside_the_two_areas_or_other_belts_stays_fatal(x: float, y: float, epsg: int) -> None:
    result = gis.validate_points([gis.Point("P", x, y, epsg)])
    assert not result.passed
    assert not any(f.severity is Severity.WARN for f in result.findings)
