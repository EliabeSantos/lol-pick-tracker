"""Allow ``python -m pick_tracker``."""

from __future__ import annotations

import sys

from pick_tracker.cli import main

if __name__ == "__main__":
    sys.exit(main())
