"""LoL Pick Tracker core package.

The core runs as a child process of the desktop shell and communicates over
stdin/stdout using newline-delimited JSON messages (see ``pick_tracker.ipc``).
"""

__version__ = "0.3.5"

__all__ = ["__version__"]
