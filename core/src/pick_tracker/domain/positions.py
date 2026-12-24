"""Canonical position vocabulary shared by the collector and read services."""

from __future__ import annotations

__all__ = ["normalize_position"]

_POSITION_ALIASES = {
    "TOP": "TOP",
    "JG": "JUNGLE",
    "JUG": "JUNGLE",
    "JUGGLE": "JUNGLE",
    "JUNGLE": "JUNGLE",
    "MID": "MID",
    "MIDDLE": "MID",
    "BOT": "BOTTOM",
    "BOTTOM": "BOTTOM",
    "ADC": "BOTTOM",
    "SUP": "SUPPORT",
    "SUPPORT": "SUPPORT",
    "UTILITY": "SUPPORT",
}


def normalize_position(value: object) -> str | None:
    """Map every LCU position spelling onto the app's vocabulary."""
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw:
        return None
    return _POSITION_ALIASES.get(raw.upper(), raw.upper())
