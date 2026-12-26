"""Local League client (LCU) integration boundary.

What is implemented
-------------------
* Lockfile discovery: when the League client runs it writes ``lockfile`` next to
  the game installation with the content ``LeagueClient:<pid>:<port>:<password>:<protocol>``.
  Reading it is a plain local file read - no network traffic, no memory
  reading, no packet interception.  Install roots are probed on Windows and,
  for development, on Windows drives mounted under ``/mnt`` inside WSL.
* :func:`probe_lockfile` powers the "League client connection" indicator in the
  Settings page.
* :class:`LocalLcuClient` performs read-only REST requests using lockfile
  credentials. The collector consumes the session and swap endpoints.

Note: the LCU API binds to the **Windows loopback only**, so it is reachable
from a natively running Windows build - not from WSL2's NAT network.  See
``docs/RIOT_COMPLIANCE.md``.

The LCU API is an *unofficially supported* local interface: endpoints and
event names can change between patches, and Riot provides no stability
guarantee.  Before any detector is built, the open research questions must be
answered and recorded in ``docs/RIOT_COMPLIANCE.md``.
"""

from __future__ import annotations

import base64
import json
import os
import ssl
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict

from pick_tracker.integrations.base import IntegrationError, IntegrationUnavailable

__all__ = [
    "RIOT_INSTALL_PARTS",
    "WSL_MOUNT_ROOT",
    "LcuClient",
    "LcuConnectionInfo",
    "LcuConnectionProbe",
    "LocalLcuClient",
    "UnavailableLcuClient",
    "current_active_game_id",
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
        """Loopback base URL of the LCU API.

        The client binds to ``127.0.0.1`` on Windows only: from WSL2 (NAT
        networking) this address is *not* the Windows loopback and the
        connection is refused.  Run the app natively on Windows to use it.
        """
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


#: Install folder Riot's own launcher creates (``...\Riot Games\League of Legends``).
RIOT_INSTALL_PARTS = ("Riot Games", "League of Legends")

#: Where WSL auto-mounts Windows drives (``/mnt/c``, ``/mnt/d``, ...).
#: Module-level so tests can point it at a temporary directory.
WSL_MOUNT_ROOT = Path("/mnt")


def _windows_candidates() -> list[Path]:
    """Lockfile locations on a Windows install, most likely first.

    Reads only well-known install roots and environment variables - never a
    machine-specific path.
    """
    roots: list[Path] = []
    for variable in ("PROGRAMFILES", "PROGRAMFILES(X86)"):
        value = os.environ.get(variable)
        if value:
            roots.append(Path(value))
    # Riot's launcher default for a fresh install today.
    # (os.environ is case-insensitive on Windows, so the capitalised name works.)
    system_drive = os.environ.get("SYSTEMDRIVE", "C:")
    roots.append(Path(system_drive + "\\"))

    candidates: list[Path] = []
    for root in roots:
        candidate = root.joinpath(*RIOT_INSTALL_PARTS, "lockfile")
        if candidate not in candidates:
            candidates.append(candidate)
    return candidates


def _wsl_candidates() -> list[Path]:
    """Lockfile locations on Windows drives mounted inside WSL.

    WSL cannot reach the LCU API (it only binds to the Windows loopback), but
    reading the lockfile over ``/mnt/<drive>`` is a plain local file read and
    lets the Settings indicator report the client honestly during development.
    """
    try:
        drives = sorted(entry for entry in WSL_MOUNT_ROOT.iterdir() if entry.is_dir())
    except OSError:
        return []
    return [drive.joinpath(*RIOT_INSTALL_PARTS, "lockfile") for drive in drives]


def default_lockfile_path() -> Path | None:
    """Best-effort lockfile location.

    Resolution order:

    1. ``LCU_LOCKFILE`` always wins;
    2. on Windows, the first existing install root (Program Files, then the
       Riot launcher default ``<SystemDrive>\\Riot Games\\League of Legends``);
    3. elsewhere, a Windows drive mounted under ``/mnt`` (WSL) - so a dev run
       inside WSL still detects the client;
    4. if the client is not running the lockfile is gone, but an existing
       *install* directory is still reported so Settings can show a concrete
       path instead of ``(not configured)``.

    Returns ``None`` only when no install could be located at all.
    """
    override = os.environ.get("LCU_LOCKFILE")
    if override:
        return Path(override).expanduser()

    on_windows = sys.platform == "win32"
    candidates = _windows_candidates() if on_windows else _wsl_candidates()
    if not candidates:
        return None

    for candidate in candidates:
        if candidate.exists():
            return candidate

    # Nothing running: still report where it would be.
    if on_windows:
        return candidates[-1]
    for candidate in candidates:
        if candidate.parent.exists():
            return candidate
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

    def gameflow_phase(self) -> str | None:
        """Return the current gameflow phase exposed by the local client."""
        ...

    def gameflow_session(self) -> dict[str, object]:
        """Return current game and queue metadata when the client exposes it."""
        ...

    def end_of_game_stats(self) -> dict[str, object]:
        """Return the local post-game stats block when it is ready."""
        ...

    def current_summoner(self) -> dict[str, object]:
        """Return the logged-in player's local identity fields."""
        ...

    def match_history(self) -> dict[str, object]:
        """Return a recent page from the logged-in player's match history."""
        ...

    def match_details(self, game_id: str) -> dict[str, object]:
        """Return one complete match-history entry by its game ID."""
        ...

    def game_timeline(self, game_id: str) -> dict[str, object]:
        """Return the timeline frames for one finished game, when exposed."""
        ...

    def pick_order_swaps(self) -> list[dict[str, object]]:
        """Return the current pick-order swap contracts, or an empty list."""
        ...


class UnavailableLcuClient:
    """Stub that reports availability honestly and refuses to invent data."""

    def __init__(self, probe: LcuConnectionProbe | None = None) -> None:
        self._probe = probe or probe_lockfile()

    def is_available(self) -> bool:
        return False

    def champ_select_session(self) -> dict[str, object]:
        raise IntegrationUnavailable(
            "LCU champ-select monitoring is not implemented. Endpoint and event "
            "research is tracked in docs/RIOT_COMPLIANCE.md."
        )

    def current_summoner(self) -> dict[str, object]:
        raise IntegrationUnavailable("League client is unavailable")

    def match_history(self) -> dict[str, object]:
        raise IntegrationUnavailable("League client is unavailable")

    def match_details(self, _game_id: str) -> dict[str, object]:
        raise IntegrationUnavailable("League client is unavailable")

    def game_timeline(self, _game_id: str) -> dict[str, object]:
        raise IntegrationUnavailable("League client is unavailable")

    def pick_order_swaps(self) -> list[dict[str, object]]:
        raise IntegrationUnavailable("League client is unavailable")


class LocalLcuClient:
    """Read-only LCU REST client authenticated with the running lockfile."""

    def __init__(self, lockfile_path: Path | None = None, timeout: float = 2.0) -> None:
        self._lockfile_path = lockfile_path
        self._timeout = timeout

    def _connection(self) -> LcuConnectionInfo:
        path = self._lockfile_path or default_lockfile_path()
        if path is None:
            raise IntegrationUnavailable("League client lockfile was not found")
        try:
            return parse_lockfile(path.read_text(encoding="utf-8", errors="replace"))
        except OSError as exc:
            raise IntegrationUnavailable("League client is not running") from exc

    def get(self, endpoint: str) -> object:
        info = self._connection()
        token = base64.b64encode(f"riot:{info.password}".encode()).decode("ascii")
        request = Request(info.base_url + endpoint, headers={"Authorization": f"Basic {token}"})
        try:
            with urlopen(
                request,
                timeout=self._timeout,
                context=_lcu_ssl_context(),
            ) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code == 404:
                return None
            raise IntegrationUnavailable(f"LCU returned HTTP {exc.code}") from exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise IntegrationUnavailable("Could not read the League client API") from exc

    def is_available(self) -> bool:
        try:
            self.get("/lol-gameflow/v1/gameflow-phase")
            return True
        except IntegrationUnavailable:
            return False

    def champ_select_session(self) -> dict[str, object]:
        for endpoint in (
            "/lol-lobby-team-builder/champ-select/v1/session",
            "/lol-champ-select/v1/session",
        ):
            value = self.get(endpoint)
            if isinstance(value, dict):
                return value
        return {}

    def gameflow_phase(self) -> str | None:
        value = self.get("/lol-gameflow/v1/gameflow-phase")
        return value if isinstance(value, str) else None

    def gameflow_session(self) -> dict[str, object]:
        value = self.get("/lol-gameflow/v1/session")
        return value if isinstance(value, dict) else {}

    def end_of_game_stats(self) -> dict[str, object]:
        value = self.get("/lol-end-of-game/v1/eog-stats-block")
        return value if isinstance(value, dict) else {}

    def current_summoner(self) -> dict[str, object]:
        value = self.get("/lol-summoner/v1/current-summoner")
        return value if isinstance(value, dict) else {}

    def match_history(self) -> dict[str, object]:
        value = self.get(
            "/lol-match-history/v1/products/lol/current-summoner/matches?begIndex=0&endIndex=20"
        )
        return value if isinstance(value, dict) else {}

    def match_details(self, game_id: str) -> dict[str, object]:
        # The list endpoint can briefly expose an incomplete entry right after
        # a game; the single-game endpoint carries the full scoreboard once
        # the client has processed it.
        value = self.get(f"/lol-match-history/v1/games/{quote(str(game_id), safe='')}")
        return value if isinstance(value, dict) else {}

    def game_timeline(self, game_id: str) -> dict[str, object]:
        # Per-minute participant frames plus CHAMPION_KILL/WARD_PLACED events.
        # The endpoint is game-scoped and returns 404 until the client has
        # written the timeline; the collector retries while recovery is open.
        value = self.get(f"/lol-match-history/v1/game-timelines/{quote(str(game_id), safe='')}")
        return value if isinstance(value, dict) else {}

    def pick_order_swaps(self) -> list[dict[str, object]]:
        for endpoint in (
            "/lol-lobby-team-builder/champ-select/v1/session/pick-order-swaps",
            "/lol-champ-select/v1/session/pick-order-swaps",
        ):
            value = self.get(endpoint)
            if isinstance(value, list):
                return [row for row in value if isinstance(row, dict)]
        return []


def _lcu_ssl_context() -> ssl.SSLContext:
    """Create the unverified TLS context needed for the local LCU API.

    Some managed Python runtimes patch ``SSLContext.__new__`` to load an
    additional CA file. That file is not present in a PyInstaller one-file
    bundle, so the patched constructor raises ``FileNotFoundError`` before a
    request can be made. The LCU uses a self-signed loopback certificate and
    is intentionally accessed without CA verification; in that specific case
    instantiate the underlying context directly and configure it equivalently.
    """
    try:
        return ssl._create_unverified_context()
    except FileNotFoundError:

        class _LcuSSLContext(ssl.SSLContext):
            def __new__(cls, protocol: int) -> ssl.SSLContext:
                return ssl._SSLContext.__new__(cls, protocol)

        context = _LcuSSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        context.set_alpn_protocols(["http/1.1"])
        return context


def create_lcu_client() -> LcuClient:
    """Create a client that only reads the local LCU REST API."""
    return LocalLcuClient()


def current_active_game_id(client: LcuClient | None = None) -> str | None:
    """Return the game/draft ID currently open in the client, if any.

    Used at startup to keep swap rows of a game that is still in progress
    when the app restarts mid-match. Read-only and best-effort: any client
    error simply yields ``None``.
    """
    active = client or create_lcu_client()
    try:
        phase = active.gameflow_phase()
        if phase == "ChampSelect":
            session = active.champ_select_session()
            game_id = session.get("gameId")
        elif phase in {
            "InProgress",
            "Reconnect",
            "PreEndOfGame",
            "EndOfGame",
            "WaitingForStats",
        }:
            flow = active.gameflow_session()
            game_data = flow.get("gameData")
            game_id = game_data.get("gameId") if isinstance(game_data, dict) else None
        else:
            return None
        if isinstance(game_id, (int, str)) and str(game_id).strip() not in {"", "0"}:
            return str(game_id).strip()
        return None
    except (IntegrationError, OSError):
        return None
