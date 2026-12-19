"""Persisted application settings (JSON file inside the data directory).

The store is intentionally tiny: a flat JSON document with known keys.  Unknown
keys are preserved so that a newer version can read back settings written by an
older one, and a corrupt file never crashes the application - defaults are
returned and a warning is logged.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

__all__ = ["DEFAULT_SETTINGS", "SettingsStore"]

logger = logging.getLogger(__name__)

DEFAULT_SETTINGS: dict[str, Any] = {
    "user_puuid": None,
    "collector": "none",
}
_VALID_COLLECTORS = ("none", "mock", "lcu")


class SettingsStore:
    """Load/save the settings document atomically."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> dict[str, Any]:
        try:
            raw = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return dict(DEFAULT_SETTINGS)
        except OSError as exc:
            logger.warning("settings unreadable, using defaults", extra={"error": str(exc)})
            return dict(DEFAULT_SETTINGS)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("settings file is not valid JSON, using defaults")
            return dict(DEFAULT_SETTINGS)
        if not isinstance(data, dict):
            logger.warning("settings root is not an object, using defaults")
            return dict(DEFAULT_SETTINGS)

        merged: dict[str, Any] = {**DEFAULT_SETTINGS, **data}
        # Validate the fields we understand; anything else is passed through.
        if merged.get("user_puuid") is not None and not isinstance(merged["user_puuid"], str):
            merged["user_puuid"] = None
        if merged.get("collector") not in _VALID_COLLECTORS:
            logger.warning(
                "unknown collector configured, falling back to disabled",
                extra={"value": merged.get("collector")},
            )
            merged["collector"] = DEFAULT_SETTINGS["collector"]
        return merged

    def save(self, data: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(self._path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self._path)  # atomic within the same filesystem
