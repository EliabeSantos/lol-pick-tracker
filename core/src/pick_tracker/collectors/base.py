"""Collector interface: the contract every event source must implement.

Collectors translate external observations (LCU events, Riot API polls, manual
imports, test scripts) into :class:`~pick_tracker.domain.events.CoreEvent`
objects and hand them to a callback.  The rest of the application only ever
sees typed internal events, which keeps collectors mockable and testable
without a running League client.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from pick_tracker.domain.events import CoreEvent

__all__ = ["Collector", "CollectorStatus", "DisabledCollector", "EventCallback"]

EventCallback = Callable[[CoreEvent], None]


class CollectorStatus(BaseModel):
    """Snapshot of a collector's state (serialisable over IPC)."""

    model_config = ConfigDict(extra="forbid")

    name: str
    running: bool
    detail: str | None = None
    last_event_at: datetime | None = None


class Collector(ABC):
    """Base class for event sources."""

    @abstractmethod
    def start(self, on_event: EventCallback) -> None:
        """Begin emitting events to ``on_event``."""

    @abstractmethod
    def stop(self) -> None:
        """Stop emitting; must be safe to call when already stopped."""

    @abstractmethod
    def status(self) -> CollectorStatus:
        """Return the current status for diagnostics/UI."""


class DisabledCollector(Collector):
    """A collector that never emits anything (default configuration)."""

    def start(self, _on_event: EventCallback) -> None:
        return None

    def stop(self) -> None:
        return None

    def status(self) -> CollectorStatus:
        return CollectorStatus(name="none", running=False, detail="collector disabled")
