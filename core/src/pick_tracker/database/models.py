"""ORM models for the LoL Pick Tracker data model.

These entities are deliberately independent from Riot API response payloads:
ingestion code is responsible for mapping external formats onto these shapes
(see ``docs/DATA_MODEL.md``).

Conventions:

* every table exposes ``id`` as its primary key;
* timestamps use :class:`UTCDateTime` (timezone-aware UTC);
* nullable columns represent genuinely missing information - the application
  never fabricates values it does not have.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from pick_tracker.database.types import UTCDateTime

__all__ = [
    "Base",
    "LanePerformance",
    "Match",
    "MatchContextSnapshot",
    "MatchDraftPick",
    "MatchReviewSnapshot",
    "MatchTimelineSnapshot",
    "Player",
    "SwapRequest",
    "SwapRequestReview",
    "utc_now",
]


def utc_now() -> datetime:
    """Current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base shared by all ORM models."""


class Match(Base):
    """A single League of Legends match observed by the tracker."""

    __tablename__ = "matches"

    # Riot match IDs are globally unique - this constraint prevents duplicates.
    __table_args__ = (
        UniqueConstraint("riot_match_id", name="uq_matches_riot_match_id"),
        Index("ix_matches_started_at", "started_at"),
        Index("ix_matches_player_win", "player_win"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    riot_match_id: Mapped[str] = mapped_column(String(64), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    game_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    queue_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    player_win: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )

    swap_requests: Mapped[list[SwapRequest]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    draft_picks: Mapped[list[MatchDraftPick]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
        order_by="(MatchDraftPick.phase_order, MatchDraftPick.slot_in_phase)",
    )
    players: Mapped[list[Player]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    lane_performances: Mapped[list[LanePerformance]] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )
    review: Mapped[MatchReviewSnapshot | None] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        uselist=False,
        lazy="selectin",
    )
    timeline: Mapped[MatchTimelineSnapshot | None] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        uselist=False,
        lazy="selectin",
    )
    context: Mapped[MatchContextSnapshot | None] = relationship(
        back_populates="match",
        cascade="all, delete-orphan",
        uselist=False,
        lazy="selectin",
    )


class MatchDraftPick(Base):
    """One completed champion pick observed in the League draft."""

    __tablename__ = "match_draft_picks"

    __table_args__ = (
        UniqueConstraint("match_id", "action_key", name="uq_match_draft_picks_action"),
        Index("ix_match_draft_picks_sequence", "match_id", "phase_order", "slot_in_phase"),
        Index("ix_match_draft_picks_match_position", "match_id", "final_position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
    )
    action_key: Mapped[str] = mapped_column(String(64), nullable=False)
    team_side: Mapped[str] = mapped_column(String(8), nullable=False)
    phase_order: Mapped[int] = mapped_column(Integer, nullable=False)
    slot_in_phase: Mapped[int] = mapped_column(Integer, nullable=False)
    cell_id: Mapped[int] = mapped_column(Integer, nullable=False)
    champion_id: Mapped[int] = mapped_column(Integer, nullable=False)
    position_at_pick: Mapped[str | None] = mapped_column(String(16), nullable=True)
    final_position: Mapped[str | None] = mapped_column(String(16), nullable=True)

    match: Mapped[Match] = relationship(back_populates="draft_picks")


class SwapRequest(Base):
    """A pick-order swap request observed during champion select.

    ``accepted`` is ``None`` while the outcome is unknown (e.g. the request was
    detected but the response never observed).  Position/pick-order fields are
    nullable because they depend on client data availability.
    """

    __tablename__ = "swap_requests"

    __table_args__ = (
        Index("ix_swap_requests_match_id", "match_id"),
        Index("ix_swap_requests_accepted", "accepted"),
        Index("ix_swap_requests_requester_position", "requester_position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
    )
    requester_position: Mapped[str | None] = mapped_column(String(16), nullable=True)
    user_original_pick_order: Mapped[int | None] = mapped_column(Integer, nullable=True)
    requester_original_pick_order: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_final_pick_order: Mapped[int | None] = mapped_column(Integer, nullable=True)
    requester_final_pick_order: Mapped[int | None] = mapped_column(Integer, nullable=True)
    accepted: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    champion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opponent_champion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lane_result: Mapped[str | None] = mapped_column(String(16), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )

    match: Mapped[Match] = relationship(back_populates="swap_requests")
    review: Mapped[SwapRequestReview | None] = relationship(
        back_populates="swap_request",
        cascade="all, delete-orphan",
        uselist=False,
        lazy="selectin",
    )


class SwapRequestReview(Base):
    """Request direction and the local player's position for review display."""

    __tablename__ = "swap_request_reviews"

    swap_request_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("swap_requests.id", ondelete="CASCADE"),
        primary_key=True,
    )
    request_direction: Mapped[str | None] = mapped_column(String(12), nullable=True)
    user_position: Mapped[str | None] = mapped_column(String(16), nullable=True)

    swap_request: Mapped[SwapRequest] = relationship(back_populates="review")


class Player(Base):
    """A participant in a tracked match."""

    __tablename__ = "players"

    __table_args__ = (
        Index("ix_players_match_id", "match_id"),
        Index("ix_players_riot_puuid", "riot_puuid"),
        Index("ix_players_team_position", "team_position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
    )
    riot_puuid: Mapped[str | None] = mapped_column(String(78), nullable=True)
    champion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    team_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    team_position: Mapped[str | None] = mapped_column(String(16), nullable=True)
    win: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    match: Mapped[Match] = relationship(back_populates="players")


class LanePerformance(Base):
    """Aggregated lane statistics for the tracked player in a match."""

    __tablename__ = "lane_performances"

    __table_args__ = (
        Index("ix_lane_performances_match_id", "match_id"),
        Index(
            "ix_lane_performances_champions",
            "user_champion_id",
            "opponent_champion_id",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_champion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opponent_champion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    result: Mapped[str | None] = mapped_column(String(16), nullable=True)
    gold_difference: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cs_difference: Mapped[int | None] = mapped_column(Integer, nullable=True)
    kill_difference: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )

    match: Mapped[Match] = relationship(back_populates="lane_performances")


class MatchReviewSnapshot(Base):
    """One normalized, privacy-safe post-game snapshot per match.

    This is a new table so existing user databases need no ALTER migration.
    Participant and team payloads contain only numeric game stats, roles,
    champion IDs and item IDs. Player names and account identifiers are omitted.
    """

    __tablename__ = "match_review_snapshots"

    match_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_champion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_position: Mapped[str | None] = mapped_column(String(16), nullable=True)
    opponent_champion_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    user_team_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    participants: Mapped[list[dict[str, object]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    teams: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False, default=list)
    captured_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )

    match: Mapped[Match] = relationship(back_populates="review")


class MatchContextSnapshot(Base):
    """Optional version metadata captured for one match.

    Kept in a separate table so existing user databases gain this data through
    CREATE TABLE IF NOT EXISTS without altering an existing table.
    """

    __tablename__ = "match_context_snapshots"

    match_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        primary_key=True,
    )
    patch_version: Mapped[str | None] = mapped_column(String(16), nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )

    match: Mapped[Match] = relationship(back_populates="context")


class MatchTimelineSnapshot(Base):
    """Normalized per-minute LCU match timeline for one finished match.

    Stored separately from ``match_review_snapshots`` so existing databases
    gain timeline support by creating a new table only.  ``frames`` contains
    numeric per-participant cumulative progression and the timeline events
    needed to derive K/D/A without inventing missing metrics.
    """

    __tablename__ = "match_timeline_snapshots"

    match_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("matches.id", ondelete="CASCADE"),
        primary_key=True,
    )
    frames: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False, default=list)
    captured_at: Mapped[datetime] = mapped_column(
        UTCDateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )

    match: Mapped[Match] = relationship(back_populates="timeline")
