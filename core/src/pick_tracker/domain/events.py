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
    "DraftPickSelection",
    "DraftPicksRecorded",
    "MatchCompleted",
    "MatchDiscarded",
    "MatchDiscovered",
    "MatchReviewRecorded",
    "MatchTimelineRecorded",
    "ReviewParticipant",
    "ReviewTeam",
    "SwapRequestDetected",
    "SwapRequestResolved",
    "TimelineEvent",
    "TimelineFrame",
    "TimelineParticipantFrame",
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
    started_at: datetime | None = None


class MatchCompleted(_Event):
    """A tracked match finished and its result is known."""

    type: Literal["match.completed"]
    riot_match_id: str
    player_win: bool
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_seconds: int | None = None


class MatchDiscarded(_Event):
    """A tracked match must be removed (remakes and aborted starts)."""

    type: Literal["match.discarded"]
    riot_match_id: str


class ReviewParticipant(BaseModel):
    """Privacy-safe participant data used by a local match review."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    participant_id: int | None = None
    team_id: int | None = None
    team_position: str | None = None
    champion_id: int | None = None
    is_user: bool = False
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    cs: int = 0
    gold_earned: int = 0
    damage_to_champions: int = 0
    vision_score: int = 0
    wards_placed: int = 0
    items: list[int] = Field(default_factory=list)
    win: bool | None = None


class ReviewTeam(BaseModel):
    """Aggregated team result and objective data."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    team_id: int | None = None
    is_user_team: bool = False
    win: bool | None = None
    kills: int = 0
    towers: int = 0
    inhibitors: int = 0
    dragons: int = 0
    barons: int = 0
    heralds: int = 0


class MatchReviewRecorded(_Event):
    """A local post-game snapshot was collected from the League client."""

    type: Literal["match.reviewed"]
    riot_match_id: str
    queue_id: int | None = None
    game_mode: str | None = None
    patch_version: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_seconds: int | None = None
    player_win: bool | None = None
    participants: list[ReviewParticipant] = Field(default_factory=list)
    teams: list[ReviewTeam] = Field(default_factory=list)


class TimelineParticipantFrame(BaseModel):
    """One participant's cumulative progression at a timeline frame."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    participant_id: int = Field(gt=0)
    total_gold: int | None = Field(default=None, ge=0)
    current_gold: int | None = Field(default=None, ge=0)
    xp: int | None = Field(default=None, ge=0)
    level: int | None = Field(default=None, ge=0)
    minions_killed: int | None = Field(default=None, ge=0)
    jungle_minions_killed: int | None = Field(default=None, ge=0)


class TimelineEvent(BaseModel):
    """Normalised timeline event relevant to cumulative statistics."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    timestamp_ms: int = Field(ge=0)
    type: Literal[
        "CHAMPION_KILL",
        "WARD_PLACED",
        "TURRET_PLATE_DESTROYED",
        "BUILDING_KILL",
    ]
    participant_id: int | None = None
    killer_id: int | None = None
    victim_id: int | None = None
    assisting_ids: list[int] = Field(default_factory=list)
    team_id: int | None = None
    lane_type: str | None = None
    building_type: str | None = None
    tower_type: str | None = None


class TimelineFrame(BaseModel):
    """A point in match time with participant frames and notable events."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    timestamp_ms: int = Field(ge=0)
    participants: list[TimelineParticipantFrame] = Field(default_factory=list)
    events: list[TimelineEvent] = Field(default_factory=list)


class MatchTimelineRecorded(_Event):
    """LCU match timeline frames captured for a finished match."""

    type: Literal["match.timeline_recorded"]
    riot_match_id: str
    source: Literal["lcu"] = "lcu"
    frames: list[TimelineFrame] = Field(min_length=1)


class DraftPickSelection(BaseModel):
    """One completed champion pick in champion-select order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    action_key: str = Field(min_length=1, max_length=64)
    team_side: Literal["ally", "enemy"]
    phase_order: int = Field(ge=1)
    slot_in_phase: int = Field(ge=1)
    cell_id: int = Field(ge=0)
    champion_id: int = Field(gt=0)
    position_at_pick: str | None = None


class DraftPicksRecorded(_Event):
    """Completed picks from both teams, persisted only after game start."""

    type: Literal["draft.picks_recorded"]
    riot_match_id: str
    picks: list[DraftPickSelection] = Field(default_factory=list)


class SwapRequestDetected(_Event):
    """A pick-order swap request was observed during champion select."""

    type: Literal["swap.requested"]
    riot_match_id: str
    requester_position: str | None = None
    request_direction: Literal["incoming", "outgoing"] | None = None
    user_position: str | None = None
    user_original_pick_order: int | None = None
    requester_original_pick_order: int | None = None
    champion_id: int | None = None
    counterpart_champion_id: int | None = None


class SwapRequestResolved(_Event):
    """The user's response to a swap request became known."""

    type: Literal["swap.resolved"]
    riot_match_id: str
    accepted: bool
    user_final_pick_order: int | None = None
    requester_final_pick_order: int | None = None
    user_champion_id: int | None = None
    counterpart_champion_id: int | None = None


CoreEvent = Annotated[
    MatchDiscovered
    | MatchCompleted
    | MatchDiscarded
    | DraftPicksRecorded
    | MatchReviewRecorded
    | MatchTimelineRecorded
    | SwapRequestDetected
    | SwapRequestResolved,
    Field(discriminator="type"),
]
