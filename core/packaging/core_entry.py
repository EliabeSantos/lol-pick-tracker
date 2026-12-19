"""PyInstaller entry point for the standalone core executable.

Kept outside the package on purpose: PyInstaller is given this file plus
``core/src`` on ``pathex``, so the frozen program starts exactly like
``python -m pick_tracker`` would, without depending on an installed
distribution.
"""

from __future__ import annotations

from pick_tracker.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
