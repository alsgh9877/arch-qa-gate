"""Haversine spatial adapter for universal-data-reconciler.

The reconciler matches records by key fields. This adapter adds a spatial
dimension: each left record is matched to the nearest right record, and the
distance is reported in metres. It emits plain dictionaries so it can be used
without importing the reconciler package.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from arch_qa_gate.gis_validator import Point, compare_proximity


@dataclass(frozen=True)
class SpatialMatch:
    left_id: str
    right_id: str
    distance_m: float
    within_tolerance: bool

    def to_reconciler_record(self) -> dict[str, Any]:
        return {
            "type": "SPATIAL_MATCH" if self.within_tolerance else "SPATIAL_FAR",
            "left_key": self.left_id,
            "right_key": self.right_id,
            "distance_m": round(self.distance_m, 3),
            "severity": "info" if self.within_tolerance else "warn",
        }


class SpatialReconcilerAdapter:
    """Match two tables by nearest coordinate within a tolerance."""

    def __init__(
        self,
        *,
        epsg: int = 5179,
        tolerance_m: float = 10.0,
        id_field: str = "id",
        x_field: str = "x",
        y_field: str = "y",
    ) -> None:
        self.epsg = epsg
        self.tolerance_m = tolerance_m
        self.id_field = id_field
        self.x_field = x_field
        self.y_field = y_field

    def points_from_rows(self, rows: Iterable[Mapping[str, Any]]) -> list[Point]:
        points: list[Point] = []
        for index, row in enumerate(rows, start=1):
            point_id = str(row.get(self.id_field, f"row{index}"))
            try:
                x = float(str(row[self.x_field]).replace(",", "").strip())
                y = float(str(row[self.y_field]).replace(",", "").strip())
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"row {point_id}: invalid coordinates") from exc
            points.append(Point(point_id, x, y, self.epsg))
        return points

    def match(
        self,
        left_rows: Iterable[Mapping[str, Any]],
        right_rows: Iterable[Mapping[str, Any]],
    ) -> list[SpatialMatch]:
        left = self.points_from_rows(left_rows)
        right = self.points_from_rows(right_rows)
        matches = compare_proximity(left, right, tolerance_m=self.tolerance_m)
        return [
            SpatialMatch(
                left_id=match.source_id,
                right_id=match.target_id,
                distance_m=match.distance_m,
                within_tolerance=match.within_tolerance,
            )
            for match in matches
        ]

    def reconcile_records(
        self,
        left_rows: Iterable[Mapping[str, Any]],
        right_rows: Iterable[Mapping[str, Any]],
    ) -> list[dict[str, Any]]:
        """Return only rows outside tolerance, shaped like reconciler records."""
        return [
            match.to_reconciler_record()
            for match in self.match(left_rows, right_rows)
            if not match.within_tolerance
        ]


def adapter_from_config(config: Mapping[str, Any]) -> SpatialReconcilerAdapter:
    """Build an adapter from a JSON/YAML config block."""
    spatial = config.get("spatial", config)
    return SpatialReconcilerAdapter(
        epsg=int(spatial.get("epsg", 5179)),
        tolerance_m=float(spatial.get("tolerance_m", 10.0)),
        id_field=str(spatial.get("id_field", "id")),
        x_field=str(spatial.get("x_field", "x")),
        y_field=str(spatial.get("y_field", "y")),
    )
