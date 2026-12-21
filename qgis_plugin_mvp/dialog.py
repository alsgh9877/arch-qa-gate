"""Minimal QGIS dialog: coordinate-system choice + arch_qa_gate run button."""
from __future__ import annotations

from .arch_qa_gate_bridge import SUPPORTED_EPSG, run_validation

try:  # QGIS runtime
    from qgis.PyQt.QtWidgets import (
        QAction,
        QComboBox,
        QDialog,
        QDoubleSpinBox,
        QLabel,
        QPlainTextEdit,
        QPushButton,
        QVBoxLayout,
    )
    from qgis.core import QgsWkbTypes

    QT_AVAILABLE = True
except ImportError:  # allows import and testing outside QGIS
    QT_AVAILABLE = False


if QT_AVAILABLE:

    class ArchQaGateDialog(QDialog):
        """Select a CRS, run the validation on the active layer, show a summary."""

        def __init__(self, iface, parent=None) -> None:
            super().__init__(parent)
            self.iface = iface
            self.setWindowTitle("Arch QA Gate (MVP)")
            self.resize(460, 340)

            self.epsg_combo = QComboBox()
            for code in SUPPORTED_EPSG:
                self.epsg_combo.addItem(f"EPSG:{code}", code)

            self.tolerance_spin = QDoubleSpinBox()
            self.tolerance_spin.setRange(0.01, 10_000.0)
            self.tolerance_spin.setDecimals(2)
            self.tolerance_spin.setValue(1.0)
            self.tolerance_spin.setSuffix(" m")
            self.tolerance_spin.setToolTip("이 거리 이내의 서로 다른 지점을 중복으로 봅니다.")

            self.run_button = QPushButton("현재 레이어 검수 실행")
            self.run_button.clicked.connect(self.run_gate)

            self.output = QPlainTextEdit()
            self.output.setReadOnly(True)

            layout = QVBoxLayout(self)
            layout.addWidget(QLabel("대상 좌표계 (레이어 CRS와 같아야 합니다)"))
            layout.addWidget(self.epsg_combo)
            layout.addWidget(QLabel("중복 판정 거리"))
            layout.addWidget(self.tolerance_spin)
            layout.addWidget(self.run_button)
            layout.addWidget(self.output)

        def _collect_features(self) -> list[tuple[str, float, float]]:
            layer = self.iface.activeLayer()
            if layer is None:
                raise ValueError("활성 레이어가 없습니다. 점 레이어를 선택하세요.")
            epsg = int(self.epsg_combo.currentData())
            authid = layer.crs().authid() if layer.crs() else ""
            if authid != f"EPSG:{epsg}":
                raise ValueError(
                    f"레이어 CRS({authid or '없음'})가 선택한 EPSG:{epsg}와 다릅니다."
                )
            if QgsWkbTypes.geometryType(layer.wkbType()) != QgsWkbTypes.PointGeometry:
                raise ValueError("점 레이어만 지원합니다 (MVP).")
            features: list[tuple[str, float, float]] = []
            for index, feature in enumerate(layer.getFeatures(), start=1):
                geometry = feature.geometry()
                if geometry is None or geometry.isEmpty():
                    continue
                point = geometry.asPoint()
                features.append((str(feature.id() or index), point.x(), point.y()))
            return features

        def run_gate(self) -> None:
            try:
                epsg = int(self.epsg_combo.currentData())
                features = self._collect_features()
                result = run_validation(
                    features,
                    epsg=epsg,
                    tolerance_m=float(self.tolerance_spin.value()),
                )
            except Exception as exc:  # noqa: BLE001 (show a short message in the dialog)
                self.output.setPlainText(f"검수 실패: {exc}")
                return
            status = "PASS" if result["passed"] else "FAIL"
            lines = [
                f"[{status}] 지점 {len(features)}개 · EPSG:{epsg}",
                f"치명 {result['fatal']} / 주의 {result['warn']} / 정보 {result['info']}",
            ]
            for finding in result["findings"][:20]:
                lines.append(
                    f"- [{finding['severity']}] {finding['code']} "
                    f"{finding.get('location', '')}: {finding['message']}"
                )
            self.output.setPlainText("\n".join(lines))


class ArchQaGatePlugin:
    """Register a toolbar button that opens the validation dialog."""

    def __init__(self, iface) -> None:
        self.iface = iface
        self.action = None

    def initGui(self) -> None:  # noqa: N802 (QGIS naming convention)
        if not QT_AVAILABLE:
            raise RuntimeError("이 플러그인을 실행하려면 QGIS PyQt 환경이 필요합니다.")
        self.action = QAction("Arch QA Gate", self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("Arch QA Gate (MVP)", self.action)

    def unload(self) -> None:
        if not QT_AVAILABLE or self.action is None:
            return
        self.iface.removeToolBarIcon(self.action)
        self.iface.removePluginMenu("Arch QA Gate (MVP)", self.action)

    def run(self) -> None:
        if not QT_AVAILABLE:
            raise RuntimeError("이 플러그인을 실행하려면 QGIS PyQt 환경이 필요합니다.")
        dialog = ArchQaGateDialog(self.iface, self.iface.mainWindow())
        exec_fn = getattr(dialog, "exec", None) or getattr(dialog, "exec_")
        exec_fn()
