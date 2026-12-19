"""Command-line entry point for arch_qa_gate."""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Sequence

from . import gis_validator, harris_matrix, hwpx_scanner, registry_reconciler, repro_exporter
from .models import CheckResult, build_report


def _load_csv_rows(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _collect_documents(paths: Sequence[str]) -> list[Path]:
    documents: list[Path] = []
    for raw in paths:
        target = Path(raw)
        if target.is_dir():
            documents.extend(sorted(target.glob("*.hwpx")))
            documents.extend(sorted(target.glob("*.txt")))
        elif target.is_file():
            documents.append(target)
    return documents


def _finish(results: list[CheckResult], out_dir: str | None, stem: str) -> int:
    report = build_report(
        results,
        extra={"environment": repro_exporter.environment()},
    )
    if out_dir:
        paths = repro_exporter.export_all(report, out_dir, stem=stem)
        print(f"report: {paths['json']}")
        print(f"report: {paths['markdown']}")
        print(f"report: {paths['html']}")
    summary = report["summary"]
    print(
        f"checks={summary['checks']} passed={summary['passed']} failed={summary['failed']} "
        f"fatal={summary['fatal']} warn={summary['warn']} info={summary['info']}"
    )
    return 0 if summary["fatal"] == 0 else 1


def _demo_results() -> list[CheckResult]:
    good = [
        gis_validator.Point("A-1", 953_412.5, 1_952_318.2, 5179),
        gis_validator.Point("A-2", 953_455.1, 1_952_402.7, 5179),
        gis_validator.Point("A-3", 953_510.8, 1_952_377.0, 5179),
    ]
    swapped = [
        gis_validator.Point("B-1", 1_952_318.2, 953_412.5, 5179),
        gis_validator.Point("B-2", 1_952_402.7, 953_455.1, 5179),
    ]
    registry = [
        {"site_name": "가야고분군", "zone": "1구역", "region": "김해", "artifact_id": "001", "quantity": "3"},
        {"site_name": "가야고분군", "zone": "1구역", "region": "김해", "artifact_id": "001-1", "quantity": "1"},
        {"site_name": "가야고분군", "zone": "1구역", "region": "김해", "artifact_id": "002", "quantity": "2"},
    ]
    report_rows = [
        {"site_name": "가야고분군", "zone": "1구역", "region": "김해", "artifact_id": "001", "quantity": "3"},
        {"site_name": "가야고분군", "zone": "1구역", "region": "김해", "artifact_id": "001-1", "quantity": "1"},
    ]
    document = (
        "Ⅰ. 조사 개요\n"
        "본 조사에서는 유구 12기를 확인하였고 출토유물은 토기 30점이다.\n"
        "도면 1. 조사구역 전경\n도면 2. 1호 주거지\n도면 4. 3호 수혈\n"
        "도판 1. 출토 토기\n"
    )
    matrix_edges = [("L1", "L2"), ("L2", "L3"), ("L2", "L4"), ("L3", "L5"), ("L4", "L5")]
    return [
        gis_validator.validate_points(good),
        gis_validator.validate_points(swapped),
        registry_reconciler.reconcile(registry, report_rows),
        hwpx_scanner.scan_text(document, location="demo_report.txt"),
        harris_matrix.validate_matrix([], matrix_edges),
    ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="arch_qa_gate",
        description="매장유산 보고서·유물대장·GIS 납품 사전 검수 게이트",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    gis_parser = subparsers.add_parser("gis", help="좌표계·범위·중복 지점 검사")
    gis_parser.add_argument("points", help="x/y(또는 lon/lat) 열이 있는 CSV")
    gis_parser.add_argument("--epsg", type=int, default=5179, help="기본 좌표계 (기본 5179)")
    gis_parser.add_argument("--max-gap", type=float, default=None, help="지점 간 최대 허용 거리(m)")
    gis_parser.add_argument("--out", help="리포트 출력 폴더")

    registry_parser = subparsers.add_parser("registry", help="유물대장·보고서 유물표 대조")
    registry_parser.add_argument("registry", help="유물대장 CSV")
    registry_parser.add_argument("report", help="보고서 유물표 CSV")
    registry_parser.add_argument("--require-region", action="store_true", help="행정구역을 대조 키에 포함")
    registry_parser.add_argument("--out", help="리포트 출력 폴더")

    hwpx_parser = subparsers.add_parser("hwpx", help="HWPX/TXT 필수 항목·자리표시자·도면 번호 검사")
    hwpx_parser.add_argument("paths", nargs="+", help="문서 파일 또는 폴더")
    hwpx_parser.add_argument(
        "--require",
        default=",".join(hwpx_scanner.DEFAULT_REQUIRED_TERMS),
        help="필수 항목(쉼표 구분)",
    )
    hwpx_parser.add_argument("--out", help="리포트 출력 폴더")

    harris_parser = subparsers.add_parser("harris", help="층위 행렬 순환·중복 검사")
    harris_parser.add_argument("matrix", help="층위 행렬 JSON 또는 CSV")
    harris_parser.add_argument("--out", help="리포트 출력 폴더")

    demo_parser = subparsers.add_parser("demo", help="합성 데이터로 전체 검사 시연")
    demo_parser.add_argument("--out", default="reports", help="리포트 출력 폴더")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    args = build_parser().parse_args(argv)

    if args.command == "gis":
        points = gis_validator.load_points_csv(args.points, epsg=args.epsg)
        result = gis_validator.validate_points(points, max_gap_m=args.max_gap)
        return _finish([result], args.out, "gis_report")

    if args.command == "registry":
        registry = registry_reconciler.load_rows_csv(args.registry)
        report = registry_reconciler.load_rows_csv(args.report)
        result = registry_reconciler.reconcile(registry, report, require_region=args.require_region)
        return _finish([result], args.out, "registry_report")

    if args.command == "hwpx":
        required = tuple(term.strip() for term in args.require.split(",") if term.strip())
        documents = _collect_documents(args.paths)
        if not documents:
            print("no documents found", file=sys.stderr)
            return 2
        results = hwpx_scanner.scan_paths(documents, required_terms=required)
        return _finish(results, args.out, "hwpx_report")

    if args.command == "harris":
        layers, edges = harris_matrix.load_matrix(args.matrix)
        result = harris_matrix.validate_matrix(layers, edges)
        return _finish([result], args.out, "harris_report")

    if args.command == "demo":
        return _finish(_demo_results(), args.out, "arch_qa_demo")

    return 2
