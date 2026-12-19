"""Local League client (LCU) integration boundary.

What is implemented
-------------------
* Lockfile parsing: when the League client runs it writes ``lockfile`` next to
  the game installation with the content ``LeagueClient:<pid>:<port>:<password>:<protocol>``.
  Reading it is a plain local file read - no network traffic, no memory
  reading, no packet interception.
* :func:`probe_lockfile` powers the "League client connection" indicator in the
  Settings page.

What is deliberately NOT implemented
------------------------------------
* Authentication against the LCU REST/WebSocket endpoints.
* Champion-select session monitoring and swap-request detection.

The LCU API is an *unofficially supported* local interface: endpoints and
event names can change between patches, and Riot provides no stability
guarantee.  Before any detector is built, the open research questions must be
answered and recorded in ``docs/RIOT_COMPLIANCE.md``.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict

from pick_tracker.integrations.base import IntegrationError, IntegrationUnavailable

__all__ = [
    "LcuClient",
    "LcuConnectionInfo",
    "LcuConnectionProbe",
    "UnavailableLcuClient",
    "default_lockfile_path",
    "parse_lockfile",
    "probe_lockfile",
]


class LcuConnectionInfo(BaseModel):
    """Connection details read from the League client lockfile."""

    model_config = ConfigDict(extra="forbid")

    pid: int
    port: int
    password: str
    protocol: str

    @property
    def base_url(self) -> str:
        return f"{self.protocol}://127.0.0.1:{self.port}"


def parse_lockfile(content: str) -> LcuConnectionInfo:
    """Parse lockfile content.

    Raises:
        IntegrationError: if the content does not match the expected format.
    """
    parts = content.strip().split(":")
    if len(parts) != 5 or parts[0] != "LeagueClient":
        raise IntegrationError("unexpected lockfile format")
    try:
        pid = int(parts[1])
        port = int(parts[2])
    except ValueError as exc:
        raise IntegrationError("lockfile pid/port are not integers") from exc
    return LcuConnectionInfo(pid=pid, port=port, password=parts[3], protocol=parts[4])


def default_lockfile_path() -> Path | None:
    """Best-effort default lockfile location.

    ``LCU_LOCKFILE`` always wins.  A default Windows install path is used on
    Windows (overridable, not machine-specific); other platforms have no
    League client, so ``None`` is returned unless the variable is set.
    """
    override = os.environ.get("LCU_LOCKFILE")
    if override:
        return Path(override).expanduser()
    if sys.platform == "win32":
        program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        return Path(program_files) / "Riot Games" / "League of Legends" / "lockfile"
    return None


@dataclass(frozen=True, slots=True)
class LcuConnectionProbe:
    """Result of checking whether a League client appears to be running."""

    lockfile_path: str
    lockfile_found: bool
    running: bool


def probe_lockfile(path: Path | None = None) -> LcuConnectionProbe:
    """Check the lockfile without touching the network.

    A present-and-parseable lockfile means the client is running; a missing
    lockfile means it is not (Riot deletes it on shutdown).
    """
    target = path or default_lockfile_path()
    if target is None:
        return LcuConnectionProbe(
            lockfile_path="(not configured)", lockfile_found=False, running=False
        )
    try:
        content = target.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return LcuConnectionProbe(str(target), lockfile_found=False, running=False)
    try:
        parse_lockfile(content)
    except IntegrationError:
        return LcuConnectionProbe(str(target), lockfile_found=True, running=False)
    return LcuConnectionProbe(str(target), lockfile_found=True, running=True)


@runtime_checkable
class LcuClient(Protocol):
    """Typed boundary for future LCU access."""

    def is_available(self) -> bool:
        """Return True when a running League client was detected."""
        ...

    def champ_select_session(self) -> dict[str, object]:
        """Return the current champion-select session snapshot."""
        ...


class UnavailableLcuClient:
    """Stub that reports availability honestly and refuses to invent data."""

    def __init__(self, probe: LcuConnectionProbe | None = None) -> None:
        self._probe = probe or probe_lockfile()

    def is_available(self) -> bool:
        return False  # detection pipeline not implemented yet

    def champ_select_session(self) -> dict[str, object]:
        raise IntegrationUnavailable(
            "LCU champ-select monitoring is not implemented. Endpoint and event "
            "research is tracked in docs/RIOT_COMPLIANCE.md."
        )


def create_lcu_client() -> LcuClient:
    """Factory for the LCU client (stub in milestone 1)."""
    return UnavailableLcuClient()
