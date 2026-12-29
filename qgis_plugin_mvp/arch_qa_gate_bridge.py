"""Headless bridge between the QGIS plugin and arch_qa_gate.

Kept free of QGIS imports so it can be tested without QGIS installed.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SUPPORTED_EPSG: tuple[int, ...] = (5179, 5185, 5186, 5187, 5188, 4326)


def run_validation(
    features: Iterable[tuple[str, float, float]],
    *,
    epsg: int = 5179,
    tolerance_m: float = 1.0,
) -> dict[str, Any]:
    """Validate ``(id, x, y)`` tuples and return a serialisable result."""
    from arch_qa_gate.gis_validator import Point, validate_points

    if epsg not in SUPPORTED_EPSG:
        raise ValueError(f"unsupported EPSG:{epsg}")
    points = [Point(str(point_id), float(x), float(y), epsg) for point_id, x, y in features]
    result = validate_points(points, duplicate_tolerance_m=tolerance_m)
    return result.to_dict()


def run_csv(
    csv_path: str | Path,
    *,
    epsg: int = 5179,
    out_dir: str | Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Invoke the arch_qa_gate CLI on a CSV file in a subprocess."""
    if epsg not in SUPPORTED_EPSG:
        raise ValueError(f"unsupported EPSG:{epsg}")
    command = [sys.executable, "-m", "arch_qa_gate", "gis", str(csv_path), "--epsg", str(epsg)]
    if out_dir is not None:
        command.extend(["--out", str(out_dir)])
    return subprocess.run(
        command,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
