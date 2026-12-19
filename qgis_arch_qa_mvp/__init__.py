"""Arch-QA Gate Korea QGIS plugin entry point (GPL-3.0-or-later).

QGIS loads this module and calls ``classFactory(iface)``.
"""
from __future__ import annotations

__version__ = "0.3.0"
__license__ = "GPL-3.0-or-later"


def classFactory(iface):  # noqa: N802 (QGIS naming convention)
    """Return the plugin instance expected by the QGIS plugin loader."""
    from .arch_qa_plugin import ArchQAGatePlugin

    return ArchQAGatePlugin(iface)
