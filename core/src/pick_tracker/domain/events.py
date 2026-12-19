"""Typed internal event contracts.

These events are the vocabulary shared by collectors, ingestion services and
(soon) the desktop shell.  They are intentionally *not* Riot API payloads:
collectors map external formats onto these contracts so that the rest of the
system stays independent from Riot's wire format.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "CoreEvent",
    "MatchCompleted",
    "MatchDiscovered",
    "SwapRequestDetected",
    "SwapRequestResolved",
    "utc_now",
]


def utc_now() -> datetime:
    return datetime.now(UTC)


class _Event(BaseModel):
    """Common attributes for every core event."""

    model_config = ConfigDict(frozen=True)

    detected_at: datetime = Field(default_factory=utc_now)


class MatchDiscovered(_Event):
    """A match entered the tracker's scope."""

    type: Literal["match.discovered"]
    riot_match_id: str
    queue_id: int | None = None
    game_mode: str | None = None


class MatchCompleted(_Event):
    """A tracked match finished and its result is known."""

    type: Literal["match.completed"]
    riot_match_id: str
    player_win: bool
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_seconds: int | None = None


class SwapRequestDetected(_Event):
    """A pick-order swap request was observed during champion select."""

    type: Literal["swap.requested"]
    riot_match_id: str
    requester_position: str | None = None
    user_original_pick_order: int | None = None
    requester_original_pick_order: int | None = None
    champion_id: int | None = None


class SwapRequestResolved(_Event):
    """The user's response to a swap request became known."""

    type: Literal["swap.resolved"]
    riot_match_id: str
    accepted: bool
    user_final_pick_order: int | None = None
    requester_final_pick_order: int | None = None


CoreEvent = Annotated[
    MatchDiscovered | MatchCompleted | SwapRequestDetected | SwapRequestResolved,
    Field(discriminator="type"),
]
