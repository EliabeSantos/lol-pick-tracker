"""LCU-based collector placeholder.

Milestone 1 deliberately ships this as a no-op: detecting pick-order swap
requests from the League client requires research that has not been completed
(see ``docs/RIOT_COMPLIANCE.md``).  Starting it is allowed - it simply emits
no events and reports its state honestly, so the UI can show "connected but
not detecting" instead of pretending a detector exists.

Explicitly out of scope, permanently, unless Riot changes its stance:
reading game process memory, packet interception, bypassing authentication.
"""

from __future__ import annotations

import logging

from pick_tracker.collectors.base import Collector, CollectorStatus, EventCallback
from pick_tracker.integrations.lcu import probe_lockfile

__all__ = ["LcuCollector"]

logger = logging.getLogger(__name__)


class LcuCollector(Collector):
    """Passive placeholder that performs no detection yet."""

    def __init__(self) -> None:
        self._callback: EventCallback | None = None

    def start(self, on_event: EventCallback) -> None:
        self._callback = on_event
        probe = probe_lockfile()
        logger.warning(
            "LCU collector started in passive mode: swap detection is not implemented",
            extra={"lockfile": probe.lockfile_path, "client_running": probe.running},
        )

    def stop(self) -> None:
        self._callback = None

    def status(self) -> CollectorStatus:
        probe = probe_lockfile()
        running = self._callback is not None
        detail = (
            "passive mode - detection not implemented (docs/RIOT_COMPLIANCE.md)"
            if running
            else "not running"
        )
        if running and not probe.running:
            detail = "running, but League client not detected"
        return CollectorStatus(name="lcu", running=running, detail=detail)
