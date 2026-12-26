"""Runtime configuration for the core process.

No machine-specific paths are hard-coded: the data directory is resolved from
``PICK_TRACKER_DATA_DIR`` when set, otherwise from platform conventions
(``%APPDATA%`` on Windows, ``$XDG_DATA_HOME`` or ``~/.local/share`` elsewhere).
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

__all__ = ["CoreConfig", "default_data_dir"]

APP_DIR_NAME = "LoLPickTracker"
DB_FILE_NAME = "pick_tracker.db"
SETTINGS_FILE_NAME = "settings.json"


def default_data_dir() -> Path:
    """Return the platform-appropriate data directory (not created yet)."""
    override = os.environ.get("PICK_TRACKER_DATA_DIR")
    if override:
        return Path(override).expanduser()
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / APP_DIR_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
    return base / "lol-pick-tracker"


@dataclass(slots=True)
class CoreConfig:
    """Resolved runtime configuration for a core instance."""

    data_dir: Path = field(default_factory=default_data_dir)
    db_url: str | None = None
    log_level: str = "INFO"
    app_version: str = "0.1.7"

    @property
    def database_path(self) -> Path:
        """Filesystem path of the SQLite database (informational when db_url is custom)."""
        return self.data_dir / DB_FILE_NAME

    @property
    def settings_path(self) -> Path:
        return self.data_dir / SETTINGS_FILE_NAME

    @property
    def resolved_db_url(self) -> str:
        """SQLAlchemy database URL, defaulting to SQLite inside the data directory."""
        if self.db_url:
            return self.db_url
        return f"sqlite+pysqlite:///{self.database_path}"
