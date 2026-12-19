"""Generate deterministic QGIS plugin icons (24x24 and 64x64 PNG, stdlib only).

Usage::

    python tools/build_qgis_icon.py [--out-dir qgis_arch_qa_mvp]

The generated icon is a rounded heritage-green square with a white check
mark, matching the Arch-QA Gate brand used in the dashboard and README.
"""
from __future__ import annotations

import argparse
import math
import struct
import zlib
from pathlib import Path

GREEN = (31, 111, 74)
WHITE = (255, 255, 255)


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(kind + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", crc)


def encode_rgba_png(width: int, height: int, pixels: list[tuple[int, int, int, int]]) -> bytes:
    """Encode raw RGBA rows into a valid PNG byte string."""
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            raw.extend(pixels[y * width + x])
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )


def _inside_rounded_rect(x: float, y: float, size: float) -> bool:
    margin = size * 0.08
    radius = size * 0.18
    left, top, right, bottom = margin, margin, size - margin, size - margin
    if not (left <= x <= right and top <= y <= bottom):
        return False
    cx = min(max(x, left + radius), right - radius)
    cy = min(max(y, top + radius), bottom - radius)
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2


def _distance_to_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    if dx == 0 and dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _on_check(x: float, y: float, size: float) -> bool:
    stroke = size * 0.085
    segments = (
        ((size * 0.27, size * 0.52), (size * 0.43, size * 0.68)),
        ((size * 0.43, size * 0.68), (size * 0.74, size * 0.34)),
    )
    return any(
        _distance_to_segment(x, y, ax, ay, bx, by) <= stroke for (ax, ay), (bx, by) in segments
    )


def render_icon(size: int) -> bytes:
    """Render an anti-aliased RGBA icon at ``size`` x ``size`` pixels."""
    samples = 4
    pixels: list[tuple[int, int, int, int]] = []
    for py in range(size):
        for px in range(size):
            bg_hits = 0
            fg_hits = 0
            for sy in range(samples):
                for sx in range(samples):
                    x = px + (sx + 0.5) / samples
                    y = py + (sy + 0.5) / samples
                    if _inside_rounded_rect(x, y, size):
                        bg_hits += 1
                        if _on_check(x, y, size):
                            fg_hits += 1
            total = samples * samples
            alpha = round(255 * bg_hits / total)
            if bg_hits == 0:
                pixels.append((0, 0, 0, 0))
                continue
            ratio = fg_hits / bg_hits
            rgb = tuple(
                round(GREEN[index] * (1 - ratio) + WHITE[index] * ratio) for index in range(3)
            )
            pixels.append((rgb[0], rgb[1], rgb[2], alpha))
    return encode_rgba_png(size, size, pixels)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build QGIS plugin icons")
    parser.add_argument("--out-dir", default=str(Path(__file__).resolve().parents[1] / "qgis_arch_qa_mvp"))
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "icon.png").write_bytes(render_icon(64))
    (out_dir / "icon_24.png").write_bytes(render_icon(24))
    print(f"wrote {out_dir / 'icon.png'} (64x64) and {out_dir / 'icon_24.png'} (24x24)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
