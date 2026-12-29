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

SUPPORTED_METRICS: tuple[str, ...] = ("잔존고", "기고", "구경", "저경")
METRIC_COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "잔존고": ("잔존고", "잔존기고", "잔존높이"),
    "기고": ("기고", "높이"),
    "구경": ("구경", "입지름"),
    "저경": ("저경", "밑지름"),
}
# Registry CSV columns, always in centimetres.
METRIC_REGISTRY_COLUMNS: dict[str, str] = {name: f"{name}_cm" for name in SUPPORTED_METRICS}
MAX_HEADER_ROWS = 3
_UNIT_TO_CM: dict[str, float] = {"mm": 0.1, "㎜": 0.1, "cm": 1.0, "㎝": 1.0, "m": 100.0, "ｍ": 100.0}
_UNIT_RE = re.compile(r"(?<![A-Za-z])(mm|㎜|cm|㎝|m|ｍ)(?![A-Za-z²³23])", re.IGNORECASE)
NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")
ESTIMATE_RE = re.compile(r"[(\[{（【]|추정|복원|≈|~|±|\?")


def local_tag(tag: str) -> str:
    """Return an XML local name without its namespace."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _own_paragraphs(root: ET.Element) -> list[str]:
    """Return text per paragraph, joining runs without inserting breaks.

    HWPX splits a paragraph into runs whenever the character style changes, so
    ``901010-`` and ``1234567`` may sit in different ``<hp:t>`` nodes. Text of
    a paragraph nested in a table cell is kept apart from its host paragraph.
    """
    paragraphs: list[list[str]] = []

    def visit(elem: ET.Element, buffer: list[str]) -> None:
        tag = local_tag(elem.tag)
        if tag == "p":
            buffer = []
            paragraphs.append(buffer)
        elif tag == "lineBreak":
            buffer.append("\n")
        elif tag == "tab":
            buffer.append("\t")
        if elem.text and (tag == "t" or elem.text.strip()):
            buffer.append(elem.text)
        for child in elem:
            visit(child, buffer)
            if child.tail and (tag == "t" or child.tail.strip()):
                buffer.append(child.tail)

    loose: list[str] = []
    paragraphs.append(loose)
    visit(root, loose)
    return [text for text in ("".join(parts).strip() for parts in paragraphs) if text]


def _int_attr(cell: ET.Element, child_tag: str, attr: str) -> int | None:
    for child in cell:
        if local_tag(child.tag) == child_tag:
            try:
                return int(child.get(attr, ""))
            except ValueError:
                return None
    return None


def extract_tables(root: ET.Element) -> list[list[list[str]]]:
    """Extract every ``<hp:tbl>`` as ``rows -> cells -> text``.

    Merged cells (``cellAddr``/``cellSpan``) are expanded so that a column
    index means the same column in every row. Tables without addresses are
    returned as written. Empty rows and empty tables are skipped.
    """
    tables: list[list[list[str]]] = []
    for elem in root.iter():
        if local_tag(elem.tag) != "tbl":
            continue
        rows: list[list[str]] = []
        grid: dict[tuple[int, int], str] = {}
        addressed = True
        for tr in elem:
            if local_tag(tr.tag) != "tr":
                continue
            cells: list[str] = []
            for tc in tr:
                if local_tag(tc.tag) != "tc":
                    continue
                cell_txt = " ".join(_own_paragraphs(tc))
                cells.append(cell_txt)
                col, row = _int_attr(tc, "cellAddr", "colAddr"), _int_attr(tc, "cellAddr", "rowAddr")
                if col is None or row is None:
                    addressed = False
                    continue
                for r in range(row, row + (_int_attr(tc, "cellSpan", "rowSpan") or 1)):
                    for c in range(col, col + (_int_attr(tc, "cellSpan", "colSpan") or 1)):
                        grid[(r, c)] = cell_txt
            if cells:
                rows.append(cells)
        if rows and addressed and grid:
            height = max(r for r, _ in grid) + 1
            width = max(c for _, c in grid) + 1
            rows = [[grid.get((r, c), "") for c in range(width)] for r in range(height)]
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
            texts.extend(_own_paragraphs(root))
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


def _matches_metric(cell: str, metric: str) -> bool:
    text = re.sub(r"\s+", "", cell)
    if metric == "기고" and "잔존" in text:
        return False
    return any(alias in text for alias in METRIC_COLUMN_ALIASES[metric])


def _id_column(row: Sequence[str]) -> int | None:
    return next((c for c, cell in enumerate(row) if "유물번호" in re.sub(r"\s+", "", cell)), None)


def _unit_factor(*texts: str) -> float | None:
    for text in texts:
        match = _UNIT_RE.search(text)
        if match:
            return _UNIT_TO_CM[match.group(1).lower()]
    return None


def _locate(table: Sequence[Sequence[str]], metric: str) -> tuple[int, int, int, float] | None:
    """Return ``(first data row, id column, metric column, factor to cm)``."""
    head = table[:MAX_HEADER_ROWS]
    id_cell = next(((r, c) for r, row in enumerate(head) if (c := _id_column(row)) is not None), None)
    if id_cell is None:
        return None
    # A header row has the id header (or a blank under it) in the id column;
    # this keeps notes such as "높이 추정" in a data row from being a header.
    metric_cells = [
        (r, c)
        for r, row in enumerate(head)
        if r <= id_cell[0]
        or _id_column(row) is not None
        or not "".join(row[id_cell[1]:id_cell[1] + 1]).strip()
        for c, cell in enumerate(row)
        if _matches_metric(cell, metric)
    ]
    if not metric_cells:
        return None
    metric_row, metric_col = metric_cells[-1]
    last_header = max(id_cell[0], metric_row)
    above = [row[metric_col] for row in reversed(head[: last_header + 1]) if metric_col < len(row)]
    parents = [cell for row in head[:metric_row] for cell in row if "제원" in cell or "단위" in cell]
    factor = _unit_factor(*above, *parents)
    return last_header + 1, id_cell[1], metric_col, 1.0 if factor is None else factor


def table_artifact_ids(tables: Iterable[Sequence[Sequence[str]]]) -> set[str]:
    """Return every value in a ``유물번호`` column."""
    found: set[str] = set()
    for table in tables:
        for r, row in enumerate(table[:MAX_HEADER_ROWS]):
            column = _id_column(row)
            if column is not None:
                found.update(line[column].strip() for line in table[r + 1:] if column < len(line))
                break
    found.discard("")
    return found


def compare_metric(
    tables: Iterable[Sequence[Sequence[str]]],
    registry_values: Mapping[str, float],
    *,
    metric: str = "잔존고",
    tolerance: float | None = None,
) -> tuple[list[MetricMismatch], int]:
    """Compare one metric and also return how many rows were compared.

    Report values are converted to centimetres with the unit written in the
    cell, its header, or the parent header; without a unit, cm is assumed.
    """
    if metric not in SUPPORTED_METRICS:
        raise ValueError(f"unsupported metric: {metric}")
    allowed = 0.05 if tolerance is None else tolerance
    mismatches: list[MetricMismatch] = []
    compared = 0
    for table_index, table in enumerate(tables):
        located = _locate(table, metric)
        if located is None:
            continue
        first, id_col, metric_col, column_factor = located
        for row_index, row in enumerate(table[first:], start=first):
            if max(id_col, metric_col) >= len(row):
                continue
            art_id, raw_value = row[id_col].strip(), row[metric_col].strip()
            match = NUM_RE.search(raw_value)
            if art_id not in registry_values or not match:
                continue
            factor = _unit_factor(raw_value)
            value = round(float(match.group(1)) * (column_factor if factor is None else factor), 4)
            expected = float(registry_values[art_id])
            compared += 1
            if abs(value - expected) > allowed + 1e-9:
                mismatches.append(
                    MetricMismatch(
                        artifact_id=art_id,
                        metric=metric,
                        registry_value=expected,
                        report_value=value,
                        raw_report_value=raw_value,
                        table_index=table_index,
                        row_index=row_index,
                        estimated=bool(ESTIMATE_RE.search(raw_value)),
                    )
                )
    return mismatches, compared


def find_metric_mismatches(
    tables: Iterable[Sequence[Sequence[str]]],
    height_map: Mapping[str, float],
    *,
    metric: str = "잔존고",
    tolerance: float | None = None,
) -> list[MetricMismatch]:
    """Return only the mismatches found by :func:`compare_metric`."""
    return compare_metric(tables, height_map, metric=metric, tolerance=tolerance)[0]


def count_compared(
    tables: Iterable[Sequence[Sequence[str]]],
    registry_values: Mapping[str, float],
    *,
    metric: str = "잔존고",
) -> int:
    """Return how many table rows could be compared with the registry."""
    return compare_metric(tables, registry_values, metric=metric)[1]
