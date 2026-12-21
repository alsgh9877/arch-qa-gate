"""QGIS wrapper for the dependency-free Arch-QA Gate v0.3 core.

License: GPL-3.0-or-later (see LICENSE). The core engine stays MIT and is
invoked only through its CLI plus JSON output (no QGIS import from the core
and no direct Python import of the core by this wrapper).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

try:  # QGIS runtime
    from qgis.PyQt.QtGui import QIcon
    from qgis.PyQt.QtWidgets import QAction, QFileDialog, QMessageBox

    HAS_QGIS = True
except ImportError:  # headless CI / unit tests
    HAS_QGIS = False

PLUGIN_DIR = Path(__file__).resolve().parent
MENU_NAME = "&Arch-QA Gate Korea"
ICON_PATH = PLUGIN_DIR / "icon.png"


def _core_root() -> Path:
    """Return the directory that contains the ``arch_qa_gate`` package."""
    bundled = PLUGIN_DIR / "arch_qa_gate"
    if (bundled / "v03.py").is_file():
        return PLUGIN_DIR
    repo_root = PLUGIN_DIR.parent
    if (repo_root / "arch_qa_gate" / "v03.py").is_file():
        return repo_root
    raise FileNotFoundError(
        "arch_qa_gate 코어 패키지를 찾을 수 없습니다. 공식 플러그인 ZIP을 설치하거나 PYTHONPATH를 설정하세요."
    )


def _find_python(python_executable: str | None = None) -> str:
    """Locate a Python interpreter able to run ``python -m arch_qa_gate.v03``."""
    candidates: list[str] = []
    if python_executable:
        candidates.append(str(python_executable))
    for env_name in ("ARCH_QA_PYTHON", "QGIS_PYTHON"):
        value = os.environ.get(env_name)
        if value:
            candidates.append(value)
    sys_exe = Path(sys.executable)
    if sys_exe.name.lower().startswith("python"):
        candidates.append(str(sys_exe))
    for name in ("python3", "python"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    prefix = Path(sys.prefix)
    candidates.extend(
        [
            str(prefix / "python.exe"),
            str(prefix / "bin" / "python3"),
            str(prefix / "bin" / "python"),
            str(prefix / "apps" / "Python312" / "python.exe"),
            str(prefix.parent / "apps" / "Python312" / "python.exe"),
        ]
    )
    seen: set[str] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        path = Path(candidate)
        if path.is_file():
            return str(path)
    raise FileNotFoundError(
        "Python 실행 파일을 찾을 수 없습니다. ARCH_QA_PYTHON 환경 변수에 Python 3.10+ 경로를 지정하세요."
    )


def run_gate_cli(
    bundle_dir: str | Path,
    *,
    out_json: str | Path | None = None,
    python_executable: str | None = None,
    timeout: int = 600,
) -> dict[str, Any]:
    """Run ``arch_qa_gate.v03 --bundle ... --json`` and return the payload."""
    bundle = Path(bundle_dir)
    if not bundle.is_dir():
        raise ValueError(f"검수할 폴더가 아닙니다: {bundle}")
    core_root = _core_root()
    python = _find_python(python_executable)
    command = [python, "-m", "arch_qa_gate.v03", "--bundle", str(bundle), "--json"]
    if out_json is not None:
        out_path = Path(out_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        command.extend(["--out", str(out_path)])
    env = os.environ.copy()
    current_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{core_root}{os.pathsep}{current_pythonpath}" if current_pythonpath else str(core_root)
    )
    env.setdefault("PYTHONIOENCODING", "utf-8")
    proc = subprocess.run(
        command,
        cwd=str(core_root),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    # Exit code 1 means the gate ran and found ERRORs; anything else is a crash.
    if proc.returncode not in (0, 1):
        detail = (proc.stderr or proc.stdout or "").strip()[-500:]
        raise RuntimeError(f"arch_qa_gate CLI 실행 실패 (종료 코드 {proc.returncode}): {detail}")
    try:
        if out_json is not None:
            payload = json.loads(Path(out_json).read_text(encoding="utf-8"))
        else:
            payload = json.loads(proc.stdout)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"arch_qa_gate CLI가 올바른 JSON을 반환하지 않았습니다: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("reports"), list):
        raise RuntimeError("arch_qa_gate CLI JSON 결과에 reports 배열이 없습니다.")
    return payload


def summarize_payload(payload: Mapping[str, Any]) -> tuple[bool, str]:
    """Return ``(passed, short Korean summary)`` for GUI message boxes."""
    reports = list(payload.get("reports") or [])
    if not reports:
        return False, "리포트가 비어 있습니다."
    target = next((report for report in reports if not report.get("passed")), reports[0])
    passed = bool(target.get("passed"))
    status = (
        "PASS (납품 승인 가능)"
        if passed
        else f"FAIL (ERROR {target.get('error_count', 0)}건)"
    )
    lines = [
        f"판정: {status}",
        f"묶음: {target.get('bundle_name', '')}",
        f"WARNING: {target.get('warning_count', 0)}건",
        f"처리 시간: {target.get('elapsed_ms', 0)} ms",
    ]
    issues = list(target.get("issues") or [])
    for issue in issues[:12]:
        lines.append(
            f"- [{issue.get('severity')}] {issue.get('category')} "
            f"{issue.get('code')} ({issue.get('target')}): {issue.get('message')}"
        )
    if len(issues) > 12:
        lines.append(f"… 외 {len(issues) - 12}건")
    return passed, "\n".join(lines)


def render_markdown(payload: Mapping[str, Any]) -> str:
    """Render CLI JSON payload as a Markdown report."""
    lines = ["# Arch-QA Gate Korea 검수 리포트", ""]
    for report in payload.get("reports") or []:
        status = "PASS" if report.get("passed") else "FAIL"
        lines.extend(
            [
                f"## [{status}] {report.get('bundle_name', '')}",
                "",
                f"- ERROR: {report.get('error_count', 0)}",
                f"- WARNING: {report.get('warning_count', 0)}",
                f"- 처리 시간: {report.get('elapsed_ms', 0)} ms",
                "",
            ]
        )
        issues = report.get("issues") or []
        if not issues:
            lines.append("- 탐지된 결함 없음")
        for issue in issues:
            lines.append(
                f"- [{issue.get('severity')}] {issue.get('category')} `{issue.get('code')}` "
                f"({issue.get('target')}): {issue.get('message')}"
            )
        lines.append("")
    return "\n".join(lines)


class ArchQAGatePlugin:
    """Register the Arch-QA Gate Korea action in QGIS."""

    def __init__(self, iface) -> None:
        self.iface = iface
        self.action = None
        self.menu_name = MENU_NAME

    def initGui(self) -> None:  # noqa: N802 (QGIS naming convention)
        if not HAS_QGIS:
            return
        icon = QIcon(str(ICON_PATH)) if ICON_PATH.is_file() else QIcon()
        self.action = QAction(icon, "매장유산 납품물 검수 실행", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu(self.menu_name, self.action)

    def unload(self) -> None:
        if HAS_QGIS and self.action is not None:
            self.iface.removeToolBarIcon(self.action)
            self.iface.removePluginMenu(self.menu_name, self.action)
            self.action = None

    def run_headless(
        self,
        bundle_dir: str | Path,
        out_report: str | Path | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Run the gate without QGIS GUI; optional .json or .md output."""
        out_json: Path | None = None
        out_markdown: Path | None = None
        if out_report is not None:
            target = Path(out_report)
            if target.suffix.lower() == ".json":
                out_json = target
            else:
                out_markdown = target
        payload = run_gate_cli(bundle_dir, out_json=out_json, **kwargs)
        if out_markdown is not None:
            out_markdown.parent.mkdir(parents=True, exist_ok=True)
            out_markdown.write_text(render_markdown(payload), encoding="utf-8")
        return payload

    def run(self) -> None:
        if not HAS_QGIS:
            raise RuntimeError(
                "QGIS GUI 환경을 사용할 수 없습니다. CLI/CI에서는 run_headless()를 사용하세요."
            )
        folder = QFileDialog.getExistingDirectory(
            self.iface.mainWindow(), "검수할 매장유산 납품물 폴더 선택"
        )
        if not folder:
            return
        try:
            payload = self.run_headless(Path(folder))
            passed, message = summarize_payload(payload)
        except Exception as exc:  # noqa: BLE001 (surface a readable GUI error)
            QMessageBox.critical(self.iface.mainWindow(), "Arch-QA Gate Korea 오류", str(exc))
            return
        if passed:
            QMessageBox.information(self.iface.mainWindow(), "Arch-QA Gate Korea 검수 결과", message)
        else:
            QMessageBox.warning(self.iface.mainWindow(), "Arch-QA Gate Korea 검수 결과", message)
