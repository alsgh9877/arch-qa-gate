"""Build the official-spec QGIS plugin ZIP for qgis_arch_qa_mvp.

Validates metadata.txt, GPL-3.0 LICENSE, icon dimensions, the core/QGIS import
boundary, and stages the bundled core package into::

    qgis_arch_qa_mvp/
      metadata.txt
      LICENSE
      icon.png (64x64)
      icon_24.png (24x24)
      __init__.py
      arch_qa_plugin.py
      README.md
      CHANGELOG.md
      THIRD_PARTY_LICENSES.md
      arch_qa_gate/...   (bundled GPL distribution copy of the MIT core)

Usage::

    python tools/build_qgis_zip.py [--out dist/qgis_arch_qa_mvp-0.3.0.zip] [--strict]
"""
from __future__ import annotations

import argparse
import configparser
import hashlib
import json
import re
import struct
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "qgis_arch_qa_mvp"
CORE_DIR = ROOT / "arch_qa_gate"
PLUGIN_NAME = "qgis_arch_qa_mvp"
REQUIRED_METADATA = (
    "name",
    "qgisMinimumVersion",
    "qgisMaximumVersion",
    "description",
    "version",
    "author",
    "email",
    "about",
    "repository",
    "tracker",
    "category",
    "tags",
    "icon",
    "changelog",
)
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:[.-][0-9A-Za-z]+)*$")
PLACEHOLDER_RE = re.compile(r"REPLACE_WITH|example\.com")
PLUGIN_FILES = (
    "metadata.txt",
    "LICENSE",
    "icon.png",
    "icon_24.png",
    "__init__.py",
    "arch_qa_plugin.py",
    "README.md",
    "CHANGELOG.md",
)
CORE_IMPORT_RE = re.compile(r"^\s*(?:from|import)\s+(?:qgis|PyQt|PySide)", re.MULTILINE)
PLUGIN_CORE_IMPORT_RE = re.compile(r"^\s*(?:from|import)\s+arch_qa_gate\b", re.MULTILINE)


def read_metadata() -> dict[str, str]:
    parser = configparser.RawConfigParser()
    parser.optionxform = str
    parser.read(PLUGIN_DIR / "metadata.txt", encoding="utf-8")
    if not parser.has_section("general"):
        raise ValueError("metadata.txt has no [general] section")
    return dict(parser["general"])


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError(f"{path.name} is not a PNG file")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def pending_placeholders(metadata: dict[str, str]) -> list[str]:
    pending = []
    for key in ("email", "repository", "tracker", "homepage"):
        value = metadata.get(key, "")
        if not value or PLACEHOLDER_RE.search(value):
            pending.append(key)
    return pending


def validate(strict: bool = False) -> dict[str, object]:
    metadata = read_metadata()
    missing = [key for key in REQUIRED_METADATA if not metadata.get(key)]
    if missing:
        raise ValueError(f"metadata.txt missing required keys: {missing}")
    if not SEMVER_RE.match(metadata["version"]):
        raise ValueError(f"invalid plugin version format: {metadata['version']}")
    if float(metadata["qgisMaximumVersion"]) < 3.99:
        raise ValueError("qgisMaximumVersion must be at least 3.99")

    license_text = (PLUGIN_DIR / "LICENSE").read_text(encoding="utf-8")
    if (
        "GNU GENERAL PUBLIC LICENSE" not in license_text
        or "Version 3, 29 June 2007" not in license_text
    ):
        raise ValueError("LICENSE must contain the full GNU GPL version 3 text")
    if "GPL-3.0-or-later" not in (PLUGIN_DIR / "__init__.py").read_text(encoding="utf-8"):
        raise ValueError("__init__.py must state GPL-3.0-or-later")

    sizes = {
        "icon.png": png_size(PLUGIN_DIR / "icon.png"),
        "icon_24.png": png_size(PLUGIN_DIR / "icon_24.png"),
    }
    if sizes["icon.png"] != (64, 64):
        raise ValueError(f"icon.png must be 64x64, got {sizes['icon.png']}")
    if sizes["icon_24.png"] != (24, 24):
        raise ValueError(f"icon_24.png must be 24x24, got {sizes['icon_24.png']}")
    if metadata.get("icon") != "icon.png":
        raise ValueError("metadata icon must point to icon.png")

    for core_file in sorted(CORE_DIR.glob("*.py")):
        text = core_file.read_text(encoding="utf-8")
        if CORE_IMPORT_RE.search(text):
            raise ValueError(f"core module imports QGIS/PyQt: {core_file.name}")
    wrapper_text = (PLUGIN_DIR / "arch_qa_plugin.py").read_text(encoding="utf-8")
    if PLUGIN_CORE_IMPORT_RE.search(wrapper_text):
        raise ValueError("arch_qa_plugin.py must call the core only through CLI + JSON")
    for plugin_file in PLUGIN_DIR.glob("*.py"):
        text = plugin_file.read_text(encoding="utf-8")
        if not text.lstrip().startswith(('"""', "#!")) and plugin_file.name.endswith(".py"):
            if "GPL-3.0-or-later" not in text and plugin_file.name != "arch_qa_plugin.py":
                raise ValueError(f"{plugin_file.name} missing GPL-3.0-or-later header")
    pending = pending_placeholders(metadata)
    if strict and pending:
        raise ValueError(
            "metadata.txt still has placeholder owner values: "
            + ", ".join(pending)
            + " (confirm with 민호 before tagging a release)"
        )
    return {
        "metadata": metadata,
        "icon_sizes": {name: list(size) for name, size in sizes.items()},
        "pending_placeholders": pending,
    }


def build_zip(out_path: Path) -> dict[str, object]:
    validation = validate()
    metadata = read_metadata()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    entries: list[tuple[str, bytes]] = []
    for name in PLUGIN_FILES:
        entries.append((f"{PLUGIN_NAME}/{name}", (PLUGIN_DIR / name).read_bytes()))
    third_party = ROOT / "THIRD_PARTY_LICENSES.md"
    if third_party.is_file():
        entries.append((f"{PLUGIN_NAME}/THIRD_PARTY_LICENSES.md", third_party.read_bytes()))
    for core_file in sorted(CORE_DIR.glob("*.py")):
        entries.append((f"{PLUGIN_NAME}/arch_qa_gate/{core_file.name}", core_file.read_bytes()))

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for arcname, data in entries:
            info = zipfile.ZipInfo(arcname, date_time=(2026, 12, 19, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)

    with zipfile.ZipFile(out_path) as archive:
        names = set(archive.namelist())
    required = {
        f"{PLUGIN_NAME}/metadata.txt",
        f"{PLUGIN_NAME}/LICENSE",
        f"{PLUGIN_NAME}/__init__.py",
        f"{PLUGIN_NAME}/icon.png",
        f"{PLUGIN_NAME}/arch_qa_gate/v03.py",
    }
    if not required.issubset(names):
        raise ValueError(f"ZIP missing required entries: {sorted(required - names)}")
    digest = hashlib.sha256(out_path.read_bytes()).hexdigest()
    return {
        "zip": str(out_path),
        "version": metadata["version"],
        "files": len(entries),
        "bytes": out_path.stat().st_size,
        "sha256": digest,
        "pending_placeholders": validation["pending_placeholders"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build qgis_arch_qa_mvp plugin ZIP")
    parser.add_argument("--out", type=str, default=None)
    parser.add_argument("--strict", action="store_true", help="fail if owner placeholders remain")
    args = parser.parse_args(argv)
    if args.strict:
        validation = validate(strict=True)
        summary = {"strict": True, "pending_placeholders": validation["pending_placeholders"]}
        print(json.dumps(summary, ensure_ascii=False))
    metadata = read_metadata()
    out_path = Path(args.out) if args.out else ROOT / "dist" / f"{PLUGIN_NAME}-{metadata['version']}.zip"
    summary = build_zip(out_path)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
