"""QGIS plugin entry point (MVP).

QGIS loads this module and calls ``classFactory(iface)``.
"""
from __future__ import annotations


def classFactory(iface):  # noqa: N802 (QGIS naming convention)
    from .dialog import ArchQaGatePlugin

    return ArchQaGatePlugin(iface)
