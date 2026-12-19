#!/usr/bin/env python3
"""Capture a screenshot of the application window via X11.

Development helper: verifies that the Tauri window actually renders its UI
and that pages show real database-derived state (zeros/empty when the DB
is empty). Requires an X display (WSLg provides DISPLAY=:0).

Usage:
    python scripts/screenshot_window.py [output.png] [--window SUBSTRING]

Optional mouse clicks (XTest) let you capture a specific page:
    python scripts/screenshot_window.py out.png --click 120,168
"""

from __future__ import annotations

import sys
import time

from PIL import Image
from Xlib import X, display
from Xlib.ext import xtest


def find_window(root, needle: str):
    """Depth-first search for a top-level window whose name contains needle."""
    stack = [root]
    while stack:
        win = stack.pop(0)
        try:
            children = win.query_tree().children
        except Exception:
            continue
        for child in children:
            try:
                name = str(child.get_wm_name() or "")
            except Exception:
                name = ""
            if needle.lower() in name.lower():
                return child
            stack.append(child)
    return None


def main() -> int:
    args = sys.argv[1:]
    out_path = "/tmp/opencode/shot.png"
    needle = "LoL Pick Tracker"
    clicks: list[tuple[int, int]] = []

    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--window":
            i += 1
            needle = args[i]
        elif arg == "--click":
            i += 1
            x_str, y_str = args[i].split(",")
            clicks.append((int(x_str), int(y_str)))
        elif not arg.startswith("-"):
            out_path = arg
        i += 1

    d = display.Display()
    root = d.screen().root

    target = find_window(root, needle)
    if target is None:
        print(f"no window matches: {needle!r}")
        return 2

    if clicks:
        target.set_input_focus(X.RevertToParent, X.CurrentTime)
        # XTEST coordinates live in the root window's coordinate space, so
        # shift the window-relative click by the window's root position.
        origin = root.translate_coords(target, 0, 0)
        for rel_x, rel_y in clicks:
            x = origin.x + rel_x
            y = origin.y + rel_y
            xtest.fake_input(d, X.MotionNotify, root=root, x=x, y=y)
            xtest.fake_input(d, X.ButtonPress, detail=1, root=root, x=x, y=y)
            xtest.fake_input(d, X.ButtonRelease, detail=1, root=root, x=x, y=y)
            d.sync()
            time.sleep(0.6)

    time.sleep(0.4)
    geom = target.get_geometry()
    print(f"capturing {geom.width}x{geom.height} from window id={target.id}")

    raw = target.get_image(0, 0, geom.width, geom.height, X.ZPixmap, 0xFFFFFFFF)
    img = Image.frombytes("RGB", (geom.width, geom.height), raw.data, "raw", "BGRX")
    img.save(out_path)
    print(f"saved {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
