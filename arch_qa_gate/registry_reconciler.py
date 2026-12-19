"""Reconcile an artifact registry (유물대장) against a report table.

The reconciler is deliberately read-only and works on plain dictionaries so
it can be fed by CSV, Excel exports, or the universal-data-reconciler.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping

from .models import CheckResult, Severity

ARTIFACT_ID_RE = re.compile(r"^(?P<base>\d+)(?:\s*-\s*(?P<sub>\d+))?$")

FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "site_name": ("site_name", "site", "유적명", "유적", "유적명칭"),
    "zone": ("zone", "area", "조사구역", "구역", "조사지역"),
    "region": ("region", "adm_code", "행정구역", "지역", "시군"),
    "artifact_id": ("artifact_id", "id", "유물번호", "번호", "유물번호(가지번호포함)"),
    "artifact_name": ("artifact_name", "name", "유물명", "명칭"),
    "quantity": ("quantity", "count", "수량", "점수", "개수"),
    "layer": ("layer", "층위", "유구", "출토층"),
}

_DEFAULT = ""


@dataclass(frozen=True)
class ArtifactId:
    base: str
    sub: str | None

    @property
    def key(self) -> tuple[int, int]:
        return (int(self.base), -1 if self.sub is None else int(self.sub))

    @property
    def display(self) -> str:
        return self.base if self.sub is None else f"{self.base}-{self.sub}"


def parse_artifact_id(value: object) -> ArtifactId:
    """Parse ``001`` or ``001-1`` (가지번호) into base and sub parts."""
    text = str(value or "").strip()
    match = ARTIFACT_ID_RE.match(text)
    if not match:
        raise ValueError(f"invalid artifact id: {value!r}")
    return ArtifactId(base=match.group("base"), sub=match.group("sub"))


def normalize_row(row: Mapping[str, object]) -> dict[str, str]:
    """Map a raw row onto canonical field names."""
    normalized: dict[str, str] = {}
    for canonical, aliases in FIELD_ALIASES.items():
        value = ""
        for alias in aliases:
            if alias in row and str(row[alias]).strip() != "":
                value = str(row[alias]).strip()
                break
        normalized[canonical] = value
    return normalized


def load_rows_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        return [normalize_row(row) for row in csv.DictReader(handle)]


def _site_key(row: Mapping[str, str], require_region: bool) -> str:
    site = re.sub(r"\s+", " ", row.get("site_name", "")).strip()
    if require_region:
        region = row.get("region", "").strip()
        return f"{site}|{region}"
    return site


def _zone_key(row: Mapping[str, str]) -> str:
    return re.sub(r"\s+", " ", row.get("zone", "")).strip() or "(미지정)"


def _quantity(row: Mapping[str, str]) -> int | None:
    raw = row.get("quantity", "").strip()
    if not raw:
        return None
    try:
        return int(float(raw.replace(",", "")))
    except ValueError:
        return None


def _index(
    rows: Iterable[Mapping[str, str]],
    *,
    require_region: bool,
    result: CheckResult,
    side: str,
) -> dict[tuple[str, str, tuple[int, int]], Mapping[str, str]]:
    index: dict[tuple[str, str, tuple[int, int]], Mapping[str, str]] = {}
    seen_zones: dict[tuple[str, tuple[int, int]], str] = {}
    for position, row in enumerate(rows, start=1):
        location = f"{side}#{position}"
        raw_id = row.get("artifact_id", "")
        if not raw_id:
            result.add(
                "REGISTRY_MISSING_ID",
                Severity.FATAL,
                f"{side} 행에 유물번호가 없습니다.",
                location,
                site=row.get("site_name", ""),
            )
            continue
        try:
            artifact = parse_artifact_id(raw_id)
        except ValueError as exc:
            result.add(
                "REGISTRY_BAD_ID",
                Severity.FATAL,
                str(exc),
                location,
            )
            continue
        site = _site_key(row, require_region)
        zone = _zone_key(row)
        duplicate_key = (site, artifact.key)
        if duplicate_key in seen_zones:
            same_zone = seen_zones[duplicate_key] == zone
            result.add(
                "REGISTRY_DUPLICATE_IN_ZONE" if same_zone else "REGISTRY_DUPLICATE_ACROSS_ZONES",
                Severity.FATAL if same_zone else Severity.INFO,
                "같은 유물번호가 중복 등록되었습니다.",
                location,
                site=site,
                zone=zone,
                artifact_id=artifact.display,
            )
        else:
            seen_zones[duplicate_key] = zone
        index[(site, zone, artifact.key)] = row
    return index


def _ambiguous_sites(rows: Iterable[Mapping[str, str]]) -> list[str]:
    regions: dict[str, set[str]] = {}
    for row in rows:
        site = re.sub(r"\s+", " ", row.get("site_name", "")).strip()
        region = row.get("region", "").strip()
        if not site:
            continue
        regions.setdefault(site, set()).add(region)
    return sorted(site for site, values in regions.items() if len(values) > 1)


def _sub_number_gaps(rows: Iterable[Mapping[str, str]]) -> dict[str, list[int]]:
    groups: dict[str, list[int]] = {}
    for row in rows:
        try:
            artifact = parse_artifact_id(row.get("artifact_id", ""))
        except ValueError:
            continue
        if artifact.sub is None:
            continue
        groups.setdefault(f"{row.get('site_name', '')}|{artifact.base}", []).append(int(artifact.sub))
    gaps: dict[str, list[int]] = {}
    for key, subs in groups.items():
        expected = set(range(1, max(subs) + 1))
        missing = sorted(expected - set(subs))
        if missing:
            gaps[key] = missing
    return gaps


def reconcile(
    registry_rows: Iterable[Mapping[str, object]],
    report_rows: Iterable[Mapping[str, object]],
    *,
    require_region: bool = False,
    check_quantity: bool = True,
) -> CheckResult:
    """Compare registry and report rows and return delivery-blocking findings."""
    result = CheckResult("registry.reconcile")
    registry = [normalize_row(r) for r in registry_rows]
    report = [normalize_row(r) for r in report_rows]

    if not registry:
        result.add("REGISTRY_EMPTY", Severity.FATAL, "유물대장이 비어 있습니다.")
    if not report:
        result.add("REPORT_TABLE_EMPTY", Severity.FATAL, "보고서 유물표가 비어 있습니다.")
    if not registry or not report:
        return result

    if not require_region:
        for site in _ambiguous_sites(registry):
            result.add(
                "REGISTRY_SAME_NAME_SITE",
                Severity.WARN,
                "동명이유적 가능성이 있습니다. 행정구역을 포함해 대조하세요.",
                site,
                site=site,
            )

    registry_index = _index(registry, require_region=require_region, result=result, side="registry")
    report_index = _index(report, require_region=require_region, result=result, side="report")

    for key, row in registry_index.items():
        if key not in report_index:
            result.add(
                "REGISTRY_MISSING_IN_REPORT",
                Severity.FATAL,
                "유물대장에는 있으나 보고서 유물표에 없습니다.",
                key[0],
                site=key[0],
                zone=key[1],
                artifact_id=parse_artifact_id(row.get("artifact_id", "")).display,
            )
            continue
        if check_quantity:
            left = _quantity(row)
            right = _quantity(report_index[key])
            if left is not None and right is not None and left != right:
                result.add(
                    "REGISTRY_QUANTITY_MISMATCH",
                    Severity.WARN,
                    "유물대장과 보고서의 수량이 다릅니다.",
                    key[0],
                    site=key[0],
                    zone=key[1],
                    artifact_id=parse_artifact_id(row.get("artifact_id", "")).display,
                    registry_quantity=left,
                    report_quantity=right,
                )

    for key, row in report_index.items():
        if key not in registry_index:
            result.add(
                "REPORT_EXTRA_ARTIFACT",
                Severity.WARN,
                "보고서에는 있으나 유물대장에 없는 유물입니다.",
                key[0],
                site=key[0],
                zone=key[1],
                artifact_id=parse_artifact_id(row.get("artifact_id", "")).display,
            )

    for group, missing in _sub_number_gaps(registry).items():
        result.add(
            "REGISTRY_SUB_NUMBER_GAP",
            Severity.INFO,
            "가지번호 연속성에 빈 번호가 있습니다.",
            group,
            missing=missing,
        )
    return result
