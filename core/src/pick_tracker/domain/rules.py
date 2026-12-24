"""Rules deciding which League games are relevant to the tracker."""

from __future__ import annotations

__all__ = ["REMAKE_MAX_DURATION_SECONDS", "is_remake_duration"]

#: Games shorter than this are remakes or aborted starts, not research data.
REMAKE_MAX_DURATION_SECONDS = 300


def is_remake_duration(duration_seconds: int | None) -> bool:
    """Return True when a game length is short enough to be a remake/abort."""
    return duration_seconds is not None and duration_seconds < REMAKE_MAX_DURATION_SECONDS
