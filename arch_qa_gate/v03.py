"""Arch-QA Gate v0.3 engine: HWPX tables, grid hashing, and JSON report.

This module reproduces the v0.3 report schema used by
``arch_ops_dashboard_v0.3.html`` while reusing the modular parsers in
:mod:`arch_qa_gate.hwpx_table` and :mod:`arch_qa_gate.spatial_hash`.
Only the Python standard library is required.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import tempfile
import time
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping, Sequence

from .crs import SUPPORTED_PRJ_EPSG, identify_epsg
from .hwpx_table import find_metric_mismatches, parse_hwpx
from .privacy_audit import audit_privacy_texts, read_hwpx_metadata_text
from .spatial_hash import SitePoint, near_duplicate_pairs
from .hwpx_table import METRIC_REGISTRY_COLUMNS, count_compared, table_artifact_ids
from .stratigraphy import cycle_members, find_edge_columns

VERSION = "0.3.0"
UNKNOWN_AUTHOR = "저자 미기재"

LEGACY_BESSEL_KEYWORDS = ["Bessel", "5174", "Tokyo"]
MEDIA_NAME_REGEX = re.compile(r"^[A-Z]{2,4}-\d{4}-\d{3,5}(?:-\d+)?_(DRAW|PHOTO)\.(pdf|jpg|png|tif)$")
STANDARD_ID_REGEX = re.compile(r"^[A-Z]{2,4}-\d{4}-\d{3,5}(?:-\d+)?$")
PII_PATTERNS = {
    "PII_RRN": re.compile(r"\b\d{6}-[1-8]\d{6}\b"),
    "PII_PHONE": re.compile(r"\b01[016789]-\d{3,4}-\d{4}\b"),
    "PII_EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "PII_LAND_OWNER_NAME": re.compile(r"(?:토지\s*소유자|소유자\s*성명)\s*[:：]\s*([가-힣]{2,4})"),
    "PII_LAND_LOT_ADDRESS": re.compile(r"(?:지번\s*주소|지번)\s*[:：]\s*([^\n,;]{2,40})"),
}
REQUIRED_SECTIONS = ["조사개요", "유구", "유물"]
PII_LABELS = {
    "PII_RRN": "주민등록번호",
    "PII_PHONE": "휴대전화번호",
    "PII_EMAIL": "이메일 주소",
    "PII_LAND_OWNER_NAME": "토지소유자 성명",
    "PII_LAND_LOT_ADDRESS": "지번 주소",
}


@dataclass
class QAIssue:
    category: str
    severity: str  # ERROR or WARNING
    code: str
    message: str
    target: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class QAReport:
    bundle_name: str
    passed: bool
    error_count: int
    warning_count: int
    elapsed_ms: float = 0.0
    issues: list[QAIssue] = field(default_factory=list)
    manifest_sha256: dict[str, str] = field(default_factory=dict)
    citation_cff: str = ""
    stratigraphy_order: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# 1. GIS bundle validation with grid spatial hashing
# ---------------------------------------------------------------------------
def _positions(geometry: Mapping[str, Any]) -> list[Any]:
    """Flatten every coordinate position of any GeoJSON geometry."""
    if geometry.get("type") == "GeometryCollection":
        return [p for g in geometry.get("geometries") or [] for p in _positions(g or {})]
    found: list[Any] = []

    def walk(value: Any) -> None:
        if not isinstance(value, (list, tuple)):
            return
        if value and not isinstance(value[0], (list, tuple)):
            found.append(value)
            return
        for item in value:
            walk(item)

    walk(geometry.get("coordinates"))
    return found


def _position_problem(position: Sequence[Any]) -> tuple[str, str] | None:
    """Return ``(code, message)`` for a bad lon/lat position."""
    if len(position) < 2:
        return "GIS_OUT_OF_BOUNDS", f"좌표 값이 부족합니다: {list(position)}"
    lon, lat = position[0], position[1]
    try:
        lon_f, lat_f = float(lon), float(lat)
    except (TypeError, ValueError):
        return "GIS_OUT_OF_BOUNDS", f"숫자가 아닌 좌표: ({lon}, {lat})"
    if 33.0 <= lon_f <= 39.0 and 124.0 <= lat_f <= 132.0:
        return "GIS_SWAPPED_LATLON", f"위도/경도 반전 좌표 감지: ({lon_f}, {lat_f})"
    if not (33.0 <= lat_f <= 38.9 and 124.5 <= lon_f <= 131.9):
        return "GIS_OUT_OF_BOUNDS", f"대한민국 영역 밖 좌표: (lon={lon_f}, lat={lat_f})"
    return None


def validate_gis_bundle(
    gis_dir: Path,
    sites_geojson: Path,
    duplicate_radius_m: float = 50.0,
) -> list[QAIssue]:
    issues: list[QAIssue] = []
    if not gis_dir.exists():
        return [QAIssue("GIS", "ERROR", "GIS_DIR_MISSING", "gis 디렉토리가 존재하지 않습니다.", str(gis_dir.name))]

    for shp in sorted(gis_dir.glob("*.shp")):
        prj, cpg, dbf = shp.with_suffix(".prj"), shp.with_suffix(".cpg"), shp.with_suffix(".dbf")
        if not prj.exists():
            issues.append(QAIssue("GIS", "ERROR", "GIS_MISSING_PRJ", "좌표계 정의 파일(.prj)이 누락되었습니다.", shp.name))
        else:
            prj_text = prj.read_text(encoding="utf-8", errors="ignore")
            if any(k in prj_text for k in LEGACY_BESSEL_KEYWORDS):
                issues.append(
                    QAIssue(
                        "GIS",
                        "WARNING",
                        "GIS_LEGACY_BESSEL",
                        "구측지계(Bessel/EPSG:5174) 감지 — GRS80(EPSG:5179/5185~5188) 변환 권장.",
                        prj.name,
                    )
                )
            else:
                prj_epsg = identify_epsg(prj_text)
                if prj_epsg in (4737, 5180, 5181, 5182, 5183, 5184):
                    issues.append(
                        QAIssue(
                            "GIS",
                            "WARNING",
                            "GIS_NONTARGET_CRS",
                            f"EPSG:{prj_epsg} 감지 — 한국 측지계이지만 납품 권장 목록"
                            "(EPSG:5179/5185~5188/4326) 밖입니다. 과업지시서를 확인하세요.",
                            prj.name,
                        )
                    )
                elif prj_epsg not in SUPPORTED_PRJ_EPSG:
                    issues.append(
                        QAIssue(
                            "GIS",
                            "ERROR",
                            "GIS_UNKNOWN_CRS",
                            "지원하는 좌표계(EPSG:5179/5185/5186/5187/5188/4326)와 일치하지 않는 PRJ입니다.",
                            prj.name,
                        )
                    )

        if not cpg.exists():
            issues.append(
                QAIssue(
                    "GIS",
                    "WARNING",
                    "GIS_MISSING_CPG",
                    "인코딩 파일(.cpg) 누락 — QGIS/ArcGIS 간 한글 깨짐 위험.",
                    shp.name,
                )
            )
        elif dbf.exists():
            declared_enc = cpg.read_text(encoding="utf-8", errors="ignore").strip().upper()
            if declared_enc in ("UTF-8", "UTF8"):
                raw_dbf = dbf.read_bytes()
                if len(raw_dbf) >= 32:
                    header_len = int.from_bytes(raw_dbf[8:10], "little")
                    dbf_records = (
                        raw_dbf[header_len:]
                        if 32 <= header_len <= len(raw_dbf)
                        else raw_dbf
                    )
                else:
                    dbf_records = raw_dbf
                try:
                    dbf_records.decode("utf-8")
                except UnicodeDecodeError:
                    issues.append(
                        QAIssue(
                            "GIS",
                            "ERROR",
                            "GIS_ENCODING_MISMATCH",
                            f".cpg({declared_enc})와 실제 .dbf 바이트 불일치(CP949/EUC-KR 혼용 의심).",
                            dbf.name,
                        )
                    )

    if sites_geojson.exists():
        try:
            data = json.loads(sites_geojson.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            issues.append(
                QAIssue(
                    "GIS",
                    "ERROR",
                    "GIS_GEOJSON_INVALID",
                    f"GeoJSON을 읽을 수 없습니다: {exc}",
                    sites_geojson.name,
                )
            )
            return issues

        points: list[SitePoint] = []
        for idx, feat in enumerate(data.get("features", [])):
            props = feat.get("properties", {})
            site_id = str(props.get("site_id", f"SITE_{idx}"))
            site_name = str(props.get("name", ""))
            geom = feat.get("geometry") or {}
            positions = _positions(geom)
            if not positions:
                issues.append(
                    QAIssue("GIS", "WARNING", "GIS_EMPTY_GEOMETRY", "좌표가 없는 도형입니다.", site_id)
                )
                continue
            problem = next((found for found in map(_position_problem, positions) if found), None)
            if problem:
                issues.append(QAIssue("GIS", "ERROR", problem[0], problem[1], site_id))
                continue
            if geom.get("type") != "Point":
                continue
            lon_f, lat_f = float(positions[0][0]), float(positions[0][1])
            points.append(SitePoint(site_id=site_id, name=site_name, lon=lon_f, lat=lat_f, index=idx))

        for pair in near_duplicate_pairs(points, radius_m=duplicate_radius_m):
            issues.append(
                QAIssue(
                    "GIS",
                    "WARNING",
                    "GIS_NEAR_DUPLICATE_SITE",
                    f"유적 '{pair.first.name}'({pair.first.site_id}) ↔ '{pair.second.name}'"
                    f"({pair.second.site_id}) 거리 {pair.distance_m:.1f}m (중복 등록 의심).",
                    f"{pair.first.site_id}<->{pair.second.site_id}",
                )
            )
    return issues


# ---------------------------------------------------------------------------
# 2. Artifact registry <-> media cross-check
# ---------------------------------------------------------------------------
def reconcile_artifacts_and_media(
    registry_csv: Path,
    media_dir: Path,
) -> tuple[list[QAIssue], set[str], dict[str, float]]:
    issues: list[QAIssue] = []
    seen_ids: set[str] = set()
    referenced_files: set[str] = set()
    seq_by_prefix: dict[str, list[int]] = {}
    height_map: dict[str, float] = {}
    actual_files = {p.name for p in media_dir.iterdir() if p.is_file()} if media_dir.exists() else set()

    if not registry_csv.exists():
        issues.append(
            QAIssue("REGISTRY", "ERROR", "REGISTRY_MISSING_FILE", "유물대장 파일이 없습니다.", registry_csv.name)
        )
        return issues, seen_ids, height_map

    with registry_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            art_id = (row.get("유물번호") or "").strip()
            if not art_id:
                issues.append(QAIssue("REGISTRY", "ERROR", "REG_MISSING_ID", "유물번호가 비어 있습니다.", "(blank)"))
                continue
            if art_id in seen_ids:
                issues.append(QAIssue("REGISTRY", "ERROR", "REG_DUPLICATE_ID", f"유물번호 중복: {art_id}", art_id))
            seen_ids.add(art_id)

            raw_h = (row.get("잔존고_cm") or "").strip()
            if raw_h:
                try:
                    height_map[art_id] = float(raw_h)
                except ValueError:
                    issues.append(
                        QAIssue(
                            "REGISTRY",
                            "WARNING",
                            "REG_INVALID_METRIC",
                            f"{art_id} 잔존고 수치 형식 오류: {raw_h}",
                            art_id,
                        )
                    )

            match = re.match(r"^([A-Z]{2,4}-\d{4})-(\d+)(?:-\d+)?$", art_id)
            if match:
                seq_by_prefix.setdefault(match.group(1), []).append(int(match.group(2)))

            for col in ("도면파일명", "사진파일명"):
                fname = (row.get(col) or "").strip()
                if not fname:
                    issues.append(
                        QAIssue("MEDIA", "WARNING", "MEDIA_UNSPECIFIED", f"{art_id}의 {col} 공란.", art_id)
                    )
                    continue
                referenced_files.add(fname)
                if not MEDIA_NAME_REGEX.match(fname):
                    issues.append(
                        QAIssue("MEDIA", "WARNING", "MEDIA_NAMING_RULE", f"파일명 명명규칙 위반: {fname}", fname)
                    )
                if fname not in actual_files:
                    issues.append(
                        QAIssue("MEDIA", "ERROR", "MEDIA_FILE_MISSING", f"대장 기재 파일 누락: {fname}", fname)
                    )

    for prefix, nums in sorted(seq_by_prefix.items()):
        unique_nums = sorted(set(nums))
        if unique_nums:
            gaps = sorted(set(range(min(unique_nums), max(unique_nums) + 1)) - set(unique_nums))
            for gap in gaps:
                artifact_id = f"{prefix}-{gap:03d}"
                issues.append(
                    QAIssue(
                        "REGISTRY",
                        "WARNING",
                        "REG_SEQUENCE_GAP",
                        f"유물번호 결번 감지: {artifact_id}",
                        artifact_id,
                    )
                )

    for orphan in sorted(actual_files - referenced_files):
        issues.append(
            QAIssue("MEDIA", "WARNING", "MEDIA_ORPHAN_FILE", f"유물대장 미연결 고아 파일: {orphan}", orphan)
        )
    return issues, seen_ids, height_map


def load_registry_metrics(registry_csv: Path) -> dict[str, dict[str, float]]:
    """Read 기고/구경/저경 (cm) columns; 잔존고 is read by the reconciler."""
    metrics: dict[str, dict[str, float]] = {}
    if not registry_csv.exists():
        return metrics
    with registry_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            art_id = (row.get("유물번호") or "").strip()
            for metric, column in METRIC_REGISTRY_COLUMNS.items():
                raw = (row.get(column) or "").strip()
                if not art_id or not raw or metric == "잔존고":
                    continue
                try:
                    metrics.setdefault(metric, {})[art_id] = float(raw)
                except ValueError:
                    continue
    return metrics


def _is_cited(art_id: str, text: str) -> bool:
    """Find a non-standard artifact number (``12``, ``가-3``) in body text."""
    escaped = re.escape(art_id)
    if art_id.isdigit():
        pattern = (
            rf"(?:유물\s*(?:번호)?|번호|No\.?)\s*[:：]?\s*0*{escaped}(?!\d)"
            rf"|(?<!\d)0*{escaped}\s*번(?!\s*(?:지|째))"
        )
        return re.search(pattern, text) is not None
    return re.search(rf"(?<![0-9A-Za-z가-힣-]){escaped}(?![0-9A-Za-z]|-\d)", text) is not None


# ---------------------------------------------------------------------------
# 3. HWPX text/PII and <hp:tbl> measurement cross-check
# ---------------------------------------------------------------------------
def scan_hwpx_report(
    hwpx_path: Path,
    registered_artifact_ids: set[str],
    height_map: Mapping[str, float],
    *,
    pii_patterns: Mapping[str, re.Pattern[str]] | None = None,
    extra_metrics: Mapping[str, Mapping[str, float]] | None = None,
) -> list[QAIssue]:
    issues: list[QAIssue] = []
    try:
        full_text, all_tables = parse_hwpx(hwpx_path)
    except (OSError, ValueError, SyntaxError, zipfile.BadZipFile) as exc:
        issues.append(
            QAIssue("HWPX_PII", "ERROR", "HWPX_UNREADABLE", f"HWPX를 읽을 수 없습니다: {exc}", hwpx_path.name)
        )
        return issues

    if pii_patterns is not None:
        for code, pat in pii_patterns.items():
            matches = pat.findall(full_text)
            if matches:
                label = PII_LABELS.get(code, code)
                issues.append(
                    QAIssue(
                        "HWPX_PII",
                        "ERROR",
                        code,
                        f"미마스킹 개인정보({code}, {label}) {len(matches)}건 감지.",
                        hwpx_path.name,
                    )
                )
    else:
        metadata_text = read_hwpx_metadata_text(hwpx_path)
        audit = audit_privacy_texts(full_text, metadata_text, hwpx_path.name)
        for finding in audit.findings:
            issues.append(
                QAIssue("HWPX_PII", finding.severity, finding.code, finding.message, finding.target)
            )

    compact_text = re.sub(r"\s+", "", full_text)
    for section in REQUIRED_SECTIONS:
        if section not in compact_text:
            issues.append(
                QAIssue(
                    "HWPX_PII",
                    "WARNING",
                    "REPORT_MISSING_SECTION",
                    f"필수 보고서 목차 '{section}' 미확인.",
                    hwpx_path.name,
                )
            )

    for metric, values in {"잔존고": height_map, **(extra_metrics or {})}.items():
        if not values:
            continue
        for mismatch in find_metric_mismatches(all_tables, values, metric=metric):
            issues.append(
                QAIssue(
                    "HWPX_TABLE",
                    "ERROR",
                    "TABLE_METRIC_MISMATCH",
                    f"HWPX 표 제원 불일치({mismatch.artifact_id}, {metric}): "
                    f"대장 {mismatch.registry_value}cm vs 보고서 표 {mismatch.report_value}cm.",
                    mismatch.artifact_id,
                )
            )
        if not count_compared(all_tables, values, metric=metric):
            issues.append(
                QAIssue(
                    "HWPX_TABLE",
                    "WARNING",
                    "TABLE_METRIC_NOT_CHECKED",
                    f"대장의 {metric} {len(values)}건을 보고서 표에서 찾지 못해 대조하지 못했습니다. "
                    "표 머리글(유물번호, 제원)을 확인하세요.",
                    hwpx_path.name,
                )
            )

    cited_ids = set(re.findall(r"\b[A-Z]{2,4}-\d{4}-\d{3,5}(?:-\d+)?\b", full_text))
    cited_ids |= table_artifact_ids(all_tables)
    for art_id in sorted(registered_artifact_ids - cited_ids):
        if not STANDARD_ID_REGEX.match(art_id) and _is_cited(art_id, full_text):
            continue
        issues.append(
            QAIssue(
                "RECONCILIATION",
                "WARNING",
                "REPORT_UNCITED_ARTIFACT",
                f"유물대장 '{art_id}' 본문 미인용.",
                art_id,
            )
        )
    return issues


# ---------------------------------------------------------------------------
# 4. Harris Matrix stratigraphy cycle validation
# ---------------------------------------------------------------------------
def validate_harris_matrix(strat_csv: Path | None) -> tuple[list[QAIssue], list[str]]:
    issues: list[QAIssue] = []
    if not strat_csv or not strat_csv.exists():
        issues.append(
            QAIssue(
                "STRATIGRAPHY",
                "WARNING",
                "STRAT_FILE_MISSING",
                "층위 관계 파일(stratigraphy.csv)이 없어 층위를 검사하지 못했습니다.",
                "stratigraphy.csv",
            )
        )
        return issues, []

    nodes: set[str] = set()
    edges: set[tuple[str, str]] = set()
    adj: dict[str, list[str]] = {}
    in_degree: dict[str, int] = {}
    with strat_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = find_edge_columns(reader.fieldnames)
        if columns is None:
            issues.append(
                QAIssue(
                    "STRATIGRAPHY",
                    "ERROR",
                    "STRAT_HEADER_UNKNOWN",
                    "층위 관계 머리글을 알 수 없습니다. '상위유구, 하위유구' 열이 필요합니다.",
                    strat_csv.name,
                )
            )
            return issues, []
        for line, row in enumerate(reader, start=2):
            upper = (row.get(columns[0]) or "").strip()
            lower = (row.get(columns[1]) or "").strip()
            if not upper and not lower:
                continue
            if not upper or not lower:
                issues.append(
                    QAIssue(
                        "STRATIGRAPHY",
                        "WARNING",
                        "STRAT_BLANK_FEATURE",
                        f"{line}행에 상위 또는 하위 유구가 비어 있어 제외했습니다.",
                        strat_csv.name,
                    )
                )
                continue
            if (upper, lower) in edges:
                continue
            edges.add((upper, lower))
            nodes.update([upper, lower])
            adj.setdefault(upper, []).append(lower)
            in_degree.setdefault(upper, 0)
            in_degree[lower] = in_degree.get(lower, 0) + 1

    queue = sorted(node for node in nodes if in_degree.get(node, 0) == 0)
    order: list[str] = []
    while queue:
        current = queue.pop(0)
        order.append(current)
        for nxt in adj.get(current, []):
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)
                queue.sort()

    if len(order) < len(nodes):
        cyclic = cycle_members(edges)
        issues.append(
            QAIssue(
                "STRATIGRAPHY",
                "ERROR",
                "STRAT_CYCLE_CONFLICT",
                f"Harris Matrix 층위 모순(순환 관계) 감지 — 관련 유구: {', '.join(cyclic)}",
                strat_csv.name,
            )
        )
        return issues, []
    return issues, order


# ---------------------------------------------------------------------------
# 5. Reproducibility manifest and CITATION.cff
# ---------------------------------------------------------------------------
def build_reproducibility_outputs(
    root_dir: Path,
    project_title: str,
    author_name: str,
    version: str = VERSION,
) -> tuple[dict[str, str], str]:
    manifest: dict[str, str] = {}
    for path in sorted(root_dir.rglob("*")):
        if path.is_file():
            manifest[path.relative_to(root_dir).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    citation_cff = (
        "cff-version: 1.2.0\n"
        f"title: {json.dumps(project_title, ensure_ascii=False)}\n"
        f'version: "{version}"\n'
        "authors:\n"
        f"  - name: {json.dumps(author_name, ensure_ascii=False)}\n"
        'message: "If you use this archaeological QA bundle or dataset, please cite it as below."\n'
    )
    return manifest, citation_cff


def run_arch_qa_gate(
    bundle_dir: Path,
    bundle_name: str = "Submission",
    compute_hashes: bool = True,
    author: str | None = None,
) -> QAReport:
    t0 = time.perf_counter()
    issues: list[QAIssue] = []
    issues.extend(validate_gis_bundle(bundle_dir / "gis", bundle_dir / "gis" / "sites.geojson"))
    registry_issues, artifact_ids, height_map = reconcile_artifacts_and_media(
        bundle_dir / "artifact_registry.csv",
        bundle_dir / "media",
    )
    issues.extend(registry_issues)
    issues.extend(
        scan_hwpx_report(
            bundle_dir / "report.hwpx",
            artifact_ids,
            height_map,
            extra_metrics=load_registry_metrics(bundle_dir / "artifact_registry.csv"),
        )
    )
    strat_issues, strat_order = validate_harris_matrix(bundle_dir / "stratigraphy.csv")
    issues.extend(strat_issues)

    if compute_hashes:
        manifest, cff = build_reproducibility_outputs(
            bundle_dir,
            f"Arch-QA Bundle: {bundle_name}",
            author or UNKNOWN_AUTHOR,
        )
    else:
        manifest, cff = {}, ""
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    error_count = sum(1 for issue in issues if issue.severity == "ERROR")
    warning_count = sum(1 for issue in issues if issue.severity == "WARNING")
    return QAReport(
        bundle_name=bundle_name,
        passed=(error_count == 0),
        error_count=error_count,
        warning_count=warning_count,
        elapsed_ms=elapsed_ms,
        issues=issues,
        manifest_sha256=manifest,
        citation_cff=cff,
        stratigraphy_order=strat_order,
    )


# ---------------------------------------------------------------------------
# Fixture builders (shared with tests and the --demo payload)
# ---------------------------------------------------------------------------
def create_mock_hwpx(
    path: Path,
    body_text: str,
    table_rows: list[list[str]] | None = None,
) -> None:
    tbl_xml = ""
    if table_rows:
        tr_parts = []
        for row in table_rows:
            tc_parts = [f"<hp:tc><hp:p><hp:t>{cell}</hp:t></hp:p></hp:tc>" for cell in row]
            tr_parts.append("<hp:tr>" + "".join(tc_parts) + "</hp:tr>")
        tbl_xml = "<hp:tbl>" + "".join(tr_parts) + "</hp:tbl>"

    xml_content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<hs:sec xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
        'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph">'
        f"<hp:p><hp:t>{body_text}</hp:t></hp:p>"
        f"{tbl_xml}"
        "</hs:sec>"
    )
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Contents/section0.xml", xml_content.encode("utf-8"))


def build_clean_fixture(root: Path) -> None:
    (root / "gis").mkdir(parents=True, exist_ok=True)
    (root / "media").mkdir(parents=True, exist_ok=True)
    (root / "gis" / "excavation_area.shp").write_bytes(b"SHP_MOCK")
    (root / "gis" / "excavation_area.prj").write_text(
        'PROJCS["Korea_2000_Unified_CS",DATUM["D_Korea_2000",'
        'SPHEROID["GRS_1980",6378137.0,298.257222101]]]',
        encoding="utf-8",
    )
    (root / "gis" / "excavation_area.cpg").write_text("UTF-8", encoding="utf-8")
    (root / "gis" / "excavation_area.dbf").write_bytes("충남 부여 관북리 유적".encode("utf-8"))
    (root / "gis" / "sites.geojson").write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"site_id": "S01", "name": "부여 관북리 유적"},
                        "geometry": {"type": "Point", "coordinates": [126.9125, 36.2804]},
                    },
                    {
                        "type": "Feature",
                        "properties": {"site_id": "S02", "name": "공주 공산성 유적"},
                        "geometry": {"type": "Point", "coordinates": [127.1265, 36.4633]},
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with (root / "artifact_registry.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["유물번호", "유적명", "잔존고_cm", "도면파일명", "사진파일명"])
        writer.writerow(["CN-2026-001", "부여 관북리", "12.5", "CN-2026-001_DRAW.pdf", "CN-2026-001_PHOTO.jpg"])
        writer.writerow(["CN-2026-002", "부여 관북리", "8.4", "CN-2026-002_DRAW.pdf", "CN-2026-002_PHOTO.jpg"])

    for filename in [
        "CN-2026-001_DRAW.pdf",
        "CN-2026-001_PHOTO.jpg",
        "CN-2026-002_DRAW.pdf",
        "CN-2026-002_PHOTO.jpg",
    ]:
        (root / "media" / filename).write_bytes(b"MOCK_MEDIA")

    with (root / "stratigraphy.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["상위유구", "하위유구", "관계유형"])
        writer.writerow(["표토층", "1호_주거지", "복토"])
        writer.writerow(["1호_주거지", "2호_수혈", "파괴"])
        writer.writerow(["2호_수혈", "생토층", "기반"])

    create_mock_hwpx(
        root / "report.hwpx",
        "1. 조사개요 2. 유구 현황 3. 출토 유물: CN-2026-001 토기, CN-2026-002 와당.",
        table_rows=[
            ["유물번호", "기종", "잔존고(cm)"],
            ["CN-2026-001", "고배", "12.5cm"],
            ["CN-2026-002", "수막새", "8.4cm"],
        ],
    )


def build_faulty_fixture(root: Path) -> None:
    (root / "gis").mkdir(parents=True, exist_ok=True)
    (root / "media").mkdir(parents=True, exist_ok=True)
    (root / "gis" / "site.shp").write_bytes(b"SHP_MOCK")
    (root / "gis" / "site.prj").write_text('PROJCS["Bessel_1841_EPSG_5174"]', encoding="utf-8")
    (root / "gis" / "site.cpg").write_text("UTF-8", encoding="utf-8")
    (root / "gis" / "site.dbf").write_bytes("부여유적".encode("cp949"))
    (root / "gis" / "sites.geojson").write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"site_id": "S01", "name": "유적A"},
                        "geometry": {"type": "Point", "coordinates": [126.9125, 36.2804]},
                    },
                    {
                        "type": "Feature",
                        "properties": {"site_id": "S02", "name": "유적A_중복"},
                        "geometry": {"type": "Point", "coordinates": [126.9126, 36.2805]},
                    },
                    {
                        "type": "Feature",
                        "properties": {"site_id": "S03", "name": "좌표반전유적"},
                        "geometry": {"type": "Point", "coordinates": [36.2804, 126.9125]},
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with (root / "artifact_registry.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["유물번호", "유적명", "잔존고_cm", "도면파일명", "사진파일명"])
        writer.writerow(["CN-2026-001", "유적A", "12.5", "CN-2026-001_DRAW.pdf", "CN-2026-001_PHOTO.jpg"])
        writer.writerow(["CN-2026-001", "유적A", "12.5", "bad_name.png", "MISSING_PHOTO.jpg"])
        writer.writerow(["CN-2026-003", "유적A", "9.2", "CN-2026-003_DRAW.pdf", "CN-2026-003_PHOTO.jpg"])

    for filename in [
        "CN-2026-001_DRAW.pdf",
        "CN-2026-001_PHOTO.jpg",
        "bad_name.png",
        "CN-2026-003_DRAW.pdf",
        "CN-2026-003_PHOTO.jpg",
        "orphan_extra.jpg",
    ]:
        (root / "media" / filename).write_bytes(b"MOCK_MEDIA")

    with (root / "stratigraphy.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["상위유구", "하위유구", "관계유형"])
        writer.writerow(["1호_주거지", "2호_수혈", "파괴"])
        writer.writerow(["2호_수혈", "3호_구상유구", "파괴"])
        writer.writerow(["3호_구상유구", "1호_주거지", "파괴"])

    create_mock_hwpx(
        root / "report.hwpx",
        "조사개요 및 유구, 유물 설명. 담당자 홍길동(010-1234-5678, 900101-1234567). CN-2026-001 확인.",
        table_rows=[
            ["유물번호", "기종", "잔존고(cm)"],
            ["CN-2026-001", "고배", "125.0cm"],
        ],
    )


# ---------------------------------------------------------------------------
# Benchmark and demo payload
# ---------------------------------------------------------------------------
def run_benchmark(num_artifacts: int = 5000, num_sites: int = 1000) -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "gis").mkdir()
        (root / "media").mkdir()

        features = []
        for i in range(num_sites):
            lat = 35.0 + (i // 40) * 0.05
            lon = 126.5 + (i % 40) * 0.05
            features.append(
                {
                    "type": "Feature",
                    "properties": {"site_id": f"S{i:04d}", "name": f"유적_{i}"},
                    "geometry": {"type": "Point", "coordinates": [lon, lat]},
                }
            )
        (root / "gis" / "sites.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "features": features}),
            encoding="utf-8",
        )

        artifact_ids = []
        with (root / "artifact_registry.csv").open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["유물번호", "유적명", "잔존고_cm", "도면파일명", "사진파일명"])
            for i in range(1, num_artifacts + 1):
                artifact_id = f"CN-2026-{i:04d}"
                artifact_ids.append(artifact_id)
                draw_name, photo_name = f"{artifact_id}_DRAW.pdf", f"{artifact_id}_PHOTO.jpg"
                writer.writerow([artifact_id, "대규모유적", "10.0", draw_name, photo_name])
                (root / "media" / draw_name).touch()
                (root / "media" / photo_name).touch()

        create_mock_hwpx(root / "report.hwpx", "조사개요 유구 유물 " + " ".join(artifact_ids))
        report = run_arch_qa_gate(
            root,
            f"Benchmark_{num_artifacts}art_{num_sites}sites",
            compute_hashes=False,
        )
        return {
            "num_artifacts": num_artifacts,
            "num_sites": num_sites,
            "elapsed_ms": report.elapsed_ms,
            "passed": report.passed,
            "under_1s": report.elapsed_ms < 1000.0,
        }


def build_demo_payload() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp:
        clean_dir, faulty_dir = Path(tmp) / "clean", Path(tmp) / "faulty"
        build_clean_fixture(clean_dir)
        build_faulty_fixture(faulty_dir)
        reports = [
            run_arch_qa_gate(clean_dir, "정상 제출물 (충남 부여 관북리 v0.3)"),
            run_arch_qa_gate(faulty_dir, "결함 제출물 (HWPX 표 제원 오타 포함 14종)"),
        ]
        benchmark = run_benchmark(5000, 1000)
    return {
        "version": VERSION,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "benchmark": benchmark,
        "reports": [asdict(report) for report in reports],
    }


def build_payload_for_bundle(
    bundle_dir: Path,
    bundle_name: str | None = None,
    *,
    benchmark: Mapping[str, Any] | None = None,
    author: str | None = None,
) -> dict[str, Any]:
    report = run_arch_qa_gate(bundle_dir, bundle_name or bundle_dir.name, author=author)
    payload: dict[str, Any] = {
        "version": VERSION,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "reports": [asdict(report)],
    }
    if benchmark is not None:
        payload["benchmark"] = dict(benchmark)
    return payload


def render_markdown_report(reports: Sequence[QAReport]) -> str:
    """Render reports as Markdown for the QGIS headless wrapper."""
    lines = ["# Arch-QA Gate v0.3 검수 리포트", ""]
    for report in reports:
        status = "PASS" if report.passed else "FAIL"
        lines.extend(
            [
                f"## [{status}] {report.bundle_name}",
                "",
                f"- ERROR: {report.error_count}",
                f"- WARNING: {report.warning_count}",
                f"- 처리 시간: {report.elapsed_ms} ms",
                "",
            ]
        )
        if not report.issues:
            lines.append("- 탐지된 결함 없음")
        for issue in report.issues:
            lines.append(
                f"- [{issue.severity}] {issue.category} `{issue.code}` "
                f"({issue.target}): {issue.message}"
            )
        lines.append("")
    return "\n".join(lines)


EXPECTED_FAULTY_CODES = frozenset(
    {
        "GIS_LEGACY_BESSEL",
        "GIS_ENCODING_MISMATCH",
        "GIS_SWAPPED_LATLON",
        "GIS_NEAR_DUPLICATE_SITE",
        "REG_DUPLICATE_ID",
        "REG_SEQUENCE_GAP",
        "MEDIA_NAMING_RULE",
        "MEDIA_FILE_MISSING",
        "MEDIA_ORPHAN_FILE",
        "PII_RRN",
        "PII_PHONE",
        "TABLE_METRIC_MISMATCH",
        "REPORT_UNCITED_ARTIFACT",
        "STRAT_CYCLE_CONFLICT",
    }
)


def _self_test() -> bool:
    """Run the three reference checks without needing the upstream file."""
    with tempfile.TemporaryDirectory() as tmp:
        clean_dir, faulty_dir = Path(tmp) / "clean", Path(tmp) / "faulty"
        build_clean_fixture(clean_dir)
        build_faulty_fixture(faulty_dir)
        clean = run_arch_qa_gate(clean_dir, "Clean_v0.3")
        faulty = run_arch_qa_gate(faulty_dir, "Faulty_v0.3")
        codes = {issue.code for issue in faulty.issues}
        benchmark = run_benchmark(5000, 1000)
    results = {
        "clean_passes": clean.passed and clean.error_count == 0,
        "faulty_catches_14_classes": EXPECTED_FAULTY_CODES.issubset(codes),
        "benchmark_under_1s": bool(benchmark["passed"]) and bool(benchmark["under_1s"]),
        "benchmark_elapsed_ms": benchmark["elapsed_ms"],
    }
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return all(bool(value) for key, value in results.items() if key != "benchmark_elapsed_ms")


def _write_or_print(payload: Mapping[str, Any], out_path: str | None) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if out_path:
        Path(out_path).write_text(text, encoding="utf-8")
        print(f"JSON report written to: {out_path}")
    else:
        print(text)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI compatible with ``arch_qa_gate_v0.3.py`` plus ``--bundle``.

    ``--json`` is accepted for CLI parity; every machine-readable mode emits
    the payload consumed by ``arch_ops_dashboard_v0.3.html``.
    """
    parser = argparse.ArgumentParser(description="Arch-QA Gate v0.3.0")
    parser.add_argument("--test", action="store_true", help="내장 자체 테스트 + 5,000건 벤치마크 실행")
    parser.add_argument("--benchmark", action="store_true", help="5,000 유물 / 1,000 유적 벤치마크 실행")
    parser.add_argument("--demo", action="store_true", help="정상·결함 데모 리포트 생성")
    parser.add_argument("--bundle", type=str, help="검수할 납품물 폴더 경로")
    parser.add_argument("--name", type=str, help="--bundle 검수 시 표시할 이름")
    parser.add_argument("--author", type=str, help="CITATION.cff에 적을 납품물 저자·기관")
    parser.add_argument("--json", action="store_true", help="대시보드 호환 JSON 출력")
    parser.add_argument("--out", type=str, help="리포트 저장 경로")
    parser.add_argument("--artifacts", type=int, default=5000, help="벤치마크 유물 수")
    parser.add_argument("--sites", type=int, default=1000, help="벤치마크 유적 수")
    args = parser.parse_args(argv)

    if args.test:
        return 0 if _self_test() else 1

    if args.benchmark:
        result = run_benchmark(args.artifacts, args.sites)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["under_1s"] and result["passed"] else 1

    if args.bundle:
        payload = build_payload_for_bundle(Path(args.bundle), args.name, author=args.author)
        _write_or_print(payload, args.out)
        passed = all(report["passed"] for report in payload["reports"])
        return 0 if passed else 1

    if args.demo:
        _write_or_print(build_demo_payload(), args.out)
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
