"""Deterministic collector used by automated tests and local demos.

It never talks to the League client: events are scripted by the caller and
emitted on ``start()``.  This is the seam that lets the whole pipeline
(collector -> ingestion -> database -> statistics -> IPC) be tested end to end.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

from pick_tracker.collectors.base import Collector, CollectorStatus, EventCallback
from pick_tracker.domain.events import CoreEvent

__all__ = ["MockCollector"]


class MockCollector(Collector):
    """Replays a fixed list of events to the callback provided on start()."""

    def __init__(self, events: Sequence[CoreEvent] = ()) -> None:
        self._events: list[CoreEvent] = list(events)
        self._callback: EventCallback | None = None
        self._last_event_at: datetime | None = None

    def start(self, on_event: EventCallback) -> None:
        self._callback = on_event
        for event in self._events:
            self.emit(event)

    def stop(self) -> None:
        self._callback = None

    def status(self) -> CollectorStatus:
        running = self._callback is not None
        return CollectorStatus(
            name="mock",
            running=running,
            detail=f"{len(self._events)} scripted event(s)",
            last_event_at=self._last_event_at,
        )

    # -- test helpers -------------------------------------------------------
    def emit(self, event: CoreEvent) -> None:
        """Push a single event; raises when the collector is not running."""
        if self._callback is None:
            raise RuntimeError("MockCollector is not running")
        self._callback(event)
        self._last_event_at = datetime.now(UTC)
