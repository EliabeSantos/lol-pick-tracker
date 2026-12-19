"""Domain layer: typed event contracts shared across the core."""

from pick_tracker.domain.events import (
    CoreEvent,
    MatchCompleted,
    MatchDiscovered,
    SwapRequestDetected,
    SwapRequestResolved,
)

__all__ = [
    "CoreEvent",
    "MatchCompleted",
    "MatchDiscovered",
    "SwapRequestDetected",
    "SwapRequestResolved",
]
