#!/usr/bin/env python3
"""Generate the application icon source PNG (1024x1024) using only stdlib.

The icon is a rounded square with an indigo→teal gradient and a white
"swap order" glyph (two opposing arrows).  Output:

    scripts/assets/app-icon-1024.png

Downstream sizes (32/128/256, .ico, .icns) are produced by the official
Tauri tool:

    cd apps/desktop/src-tauri && npx tauri icon ../../scripts/assets/app-icon-1024.png

Run this script only when the icon design changes.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

SIZE = 1024
CORNER_RADIUS = 210
OUT = Path(__file__).resolve().parent / "assets" / "app-icon-1024.png"

# Gradient endpoints (indigo → teal).
START = (79, 110, 247)  # #4F6EF7
END = (45, 212, 191)  # #2DD4BF

# Glyph geometry (fractions of the icon size).
ARROW_Y_TOP = 0.40
ARROW_Y_BOTTOM = 0.60
ARROW_T = 0.058  # stroke thickness
HEAD_LEN = 0.115  # arrowhead barb length
HEAD_ANGLE = math.radians(42)


def segment_distance(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    """Distance from point to segment."""
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    length_sq = vx * vx + vy * vy
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, (wx * vx + wy * vy) / length_sq))
    cx, cy = ax + t * vx, ay + t * vy
    return math.hypot(px - cx, py - cy)


def in_rounded_rect(x: float, y: float) -> bool:
    r = CORNER_RADIUS
    cx = min(max(x, r), SIZE - r)
    cy = min(max(y, r), SIZE - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def glyph_mask(x: float, y: float) -> bool:
    """True when the pixel belongs to the two-arrow swap glyph."""
    half = ARROW_T * SIZE / 2
    stroke = half

    # Upper arrow: line to the right, head at its right end.
    ax0, ax1 = 0.26 * SIZE, 0.74 * SIZE
    ay = ARROW_Y_TOP * SIZE
    if segment_distance(x, y, ax0, ay, ax1, ay) <= stroke:
        return True
    tip_x, tip_y = ax1, ay
    for sign in (-1, 1):
        barb_x = tip_x - HEAD_LEN * SIZE * math.cos(HEAD_ANGLE)
        barb_y = tip_y + sign * HEAD_LEN * SIZE * math.sin(HEAD_ANGLE)
        if segment_distance(x, y, tip_x, tip_y, barb_x, barb_y) <= stroke:
            return True

    # Lower arrow: line to the left, head at its left end.
    bx0, bx1 = 0.74 * SIZE, 0.26 * SIZE
    by = ARROW_Y_BOTTOM * SIZE
    if segment_distance(x, y, bx0, by, bx1, by) <= stroke:
        return True
    tip_x, tip_y = bx1, by
    for sign in (-1, 1):
        barb_x = tip_x + HEAD_LEN * SIZE * math.cos(HEAD_ANGLE)
        barb_y = tip_y + sign * HEAD_LEN * SIZE * math.sin(HEAD_ANGLE)
        if segment_distance(x, y, tip_x, tip_y, barb_x, barb_y) <= stroke:
            return True
    return False


def build_pixels() -> bytes:
    rows = bytearray()
    diagonal = SIZE * 2
    for y in range(SIZE):
        rows.append(0)  # PNG filter: None
        for x in range(SIZE):
            if not in_rounded_rect(x + 0.5, y + 0.5):
                rows.extend((0, 0, 0, 0))
                continue
            t = (x + y) / diagonal
            r = int(START[0] + (END[0] - START[0]) * t)
            g = int(START[1] + (END[1] - START[1]) * t)
            b = int(START[2] + (END[2] - START[2]) * t)
            # Subtle top-left light for depth.
            light = max(0.0, 1.0 - math.hypot(x - SIZE * 0.25, y - SIZE * 0.2) / (SIZE * 0.9))
            r = min(255, int(r + 34 * light))
            g = min(255, int(g + 34 * light))
            b = min(255, int(b + 34 * light))
            if glyph_mask(x + 0.5, y + 0.5):
                r, g, b = 255, 255, 255
            rows.extend((r, g, b, 255))
    return bytes(rows)


def write_png(path: Path, size: int, raw: bytes) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def main() -> None:
    write_png(OUT, SIZE, build_pixels())
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
