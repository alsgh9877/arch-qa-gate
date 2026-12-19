"""HWPX ``<hp:tbl>`` table parser and artifact measurement cross-check.

Extracted from ``arch_qa_gate_v0.3.py`` so the table parser can be tested
without QGIS or the v0.3 monolithic script. Only the Python standard library
is used.
"""
from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

SUPPORTED_METRICS: tuple[str, ...] = ("잔존고",)
METRIC_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "잔존고": ("잔존고", "잔존고_cm", "잔존고(cm)"),
}
NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")
ESTIMATE_RE = re.compile(r"[(\[{（【]|추정|복원|≈|~|±|\?")


def local_tag(tag: str) -> str:
    """Return an XML local name without its namespace."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def extract_tables(root: ET.Element) -> list[list[list[str]]]:
    """Extract every ``<hp:tbl>`` as ``rows -> cells -> text``.

    Each ``<hp:tc>`` cell collects all descendant ``<hp:t>`` text nodes and
    joins them with a single space. Empty rows and empty tables are skipped.
    """
    tables: list[list[list[str]]] = []
    for elem in root.iter():
        if local_tag(elem.tag) != "tbl":
            continue
        rows: list[list[str]] = []
        for tr in elem:
            if local_tag(tr.tag) != "tr":
                continue
            cells: list[str] = []
            for tc in tr:
                if local_tag(tc.tag) != "tc":
                    continue
                cell_txt = " ".join(
                    t.text.strip()
                    for t in tc.iter()
                    if local_tag(t.tag) == "t" and t.text and t.text.strip()
                )
                cells.append(cell_txt)
            if cells:
                rows.append(cells)
        if rows:
            tables.append(rows)
    return tables


def parse_hwpx(path: str | Path) -> tuple[str, list[list[list[str]]]]:
    """Return ``(full_text, tables)`` from an HWPX archive.

    Reads ``Contents/section*.xml`` in sorted order. Raises ``ValueError`` if
    the archive contains no section XML and lets ``zipfile.BadZipFile``
    propagate for unreadable archives.
    """
    target = Path(path)
    texts: list[str] = []
    tables: list[list[list[str]]] = []
    with zipfile.ZipFile(target) as archive:
        names = sorted(
            name
            for name in archive.namelist()
            if name.startswith("Contents/section") and name.endswith(".xml")
        )
        if not names:
            raise ValueError(f"no Contents/section*.xml in {target.name}")
        for name in names:
            root = ET.fromstring(archive.read(name))
            tables.extend(extract_tables(root))
            for elem in root.iter():
                if elem.text and elem.text.strip():
                    texts.append(elem.text.strip())
    return "\n".join(texts), tables


def extract_tables_from_hwpx(path: str | Path) -> list[list[list[str]]]:
    """Return only the tables parsed from an HWPX archive."""
    return parse_hwpx(path)[1]


@dataclass(frozen=True)
class MetricMismatch:
    artifact_id: str
    metric: str
    registry_value: float
    report_value: float
    raw_report_value: str
    table_index: int
    row_index: int
    estimated: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "artifact_id": self.artifact_id,
            "metric": self.metric,
            "registry_value": self.registry_value,
            "report_value": self.report_value,
            "raw_report_value": self.raw_report_value,
            "table_index": self.table_index,
            "row_index": self.row_index,
            "estimated": self.estimated,
        }


def _find_column(header: Sequence[str], keywords: Iterable[str]) -> int | None:
    for index, cell in enumerate(header):
        if any(keyword in cell for keyword in keywords):
            return index
    return None


def find_metric_mismatches(
    tables: Iterable[Sequence[Sequence[str]]],
    height_map: Mapping[str, float],
    *,
    metric: str = "잔존고",
    tolerance: float | None = None,
) -> list[MetricMismatch]:
    """Compare a metric column in HWPX tables with registry values.

    ``tolerance`` defaults to ``0.05`` (0.1 cm reporting precision). Only
    tables whose first row has both a ``유물번호`` column and the metric
    column are inspected.
    """
    if metric not in SUPPORTED_METRICS:
        raise ValueError(f"unsupported metric: {metric}")
    allowed_tolerance = 0.05 if tolerance is None else tolerance
    aliases = METRIC_COLUMN_ALIASES[metric]
    mismatches: list[MetricMismatch] = []
    for table_index, tbl in enumerate(tables):
        if len(tbl) < 2:
            continue
        header = tbl[0]
        id_col = _find_column(header, ("유물번호",))
        h_col = _find_column(header, aliases)
        if id_col is None or h_col is None:
            continue
        for row_index, row in enumerate(tbl[1:], start=1):
            if max(id_col, h_col) >= len(row):
                continue
            art_id = row[id_col].strip()
            raw_value = row[h_col].strip()
            match = NUM_RE.search(raw_value)
            if art_id not in height_map or not match:
                continue
            tbl_val = float(match.group(1))
            reg_val = float(height_map[art_id])
            if abs(tbl_val - reg_val) > allowed_tolerance:
                mismatches.append(
                    MetricMismatch(
                        artifact_id=art_id,
                        metric=metric,
                        registry_value=reg_val,
                        report_value=tbl_val,
                        raw_report_value=raw_value,
                        table_index=table_index,
                        row_index=row_index,
                        estimated=bool(ESTIMATE_RE.search(raw_value)),
                    )
                )
    return mismatches
