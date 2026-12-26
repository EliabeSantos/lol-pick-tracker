"""Collector factory."""

from __future__ import annotations

from pick_tracker.collectors.base import (
    Collector,
    CollectorStatus,
    DisabledCollector,
    EventCallback,
)
from pick_tracker.collectors.lcu import LcuCollector
from pick_tracker.collectors.mock import MockCollector

__all__ = [
    "Collector",
    "CollectorStatus",
    "DisabledCollector",
    "EventCallback",
    "LcuCollector",
    "MockCollector",
    "create_collector",
]


def create_collector(name: str, **kwargs: object) -> Collector:
    """Build a collector by configuration name.

    Raises:
        ValueError: for unknown collector names (fail loudly, never silently
            fall back to a different behaviour).
    """
    normalized = (name or "none").strip().lower()
    if normalized == "none":
        return DisabledCollector()
    if normalized == "mock":
        events = kwargs.get("events", ())
        return MockCollector(events)  # type: ignore[arg-type]
    if normalized == "lcu":
        return LcuCollector(
            recovery_game_ids=kwargs.get("recovery_game_ids", ()),  # type: ignore[arg-type]
            timeline_game_ids=kwargs.get("timeline_game_ids", ()),  # type: ignore[arg-type]
        )
    raise ValueError(f"unknown collector: {name!r}")
