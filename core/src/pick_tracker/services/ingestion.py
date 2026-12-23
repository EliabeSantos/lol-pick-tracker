"""Event ingestion: turns typed core events into database records.

Rules:

* a match is identified by ``riot_match_id`` - re-discovery never creates a
  duplicate row (the unique constraint is the safety net, this is the UX);
* fields that were not observed stay ``NULL``;
* ``swap.resolved`` updates the most recent still-unresolved request for the
  match; if none exists, a new request row is created with only the known
  fields.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from pick_tracker.database.models import (
    Match,
    MatchReviewSnapshot,
    Player,
    SwapRequest,
    SwapRequestReview,
    utc_now,
)
from pick_tracker.domain.events import (
    CoreEvent,
    MatchCompleted,
    MatchDiscovered,
    MatchReviewRecorded,
    SwapRequestDetected,
    SwapRequestResolved,
)

__all__ = ["EventIngestor"]

logger = logging.getLogger(__name__)


class EventIngestor:
    """Persist core events within an existing session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def handle_all(self, events: list[CoreEvent]) -> int:
        for event in events:
            self.handle(event)
        return len(events)

    def handle(self, event: CoreEvent) -> None:
        match event:
            case MatchDiscovered():
                self._match_discovered(event)
            case MatchCompleted():
                self._match_completed(event)
            case MatchReviewRecorded():
                self._match_reviewed(event)
            case SwapRequestDetected():
                self._swap_detected(event)
            case SwapRequestResolved():
                self._swap_resolved(event)

    # -- handlers -----------------------------------------------------------
    def _get_or_create_match(self, riot_match_id: str) -> Match:
        match = self._session.scalar(select(Match).where(Match.riot_match_id == riot_match_id))
        if match is None:
            match = Match(riot_match_id=riot_match_id)
            self._session.add(match)
            self._session.flush()
        return match

    def _match_discovered(self, event: MatchDiscovered) -> None:
        existing = self._session.scalar(
            select(Match).where(Match.riot_match_id == event.riot_match_id)
        )
        if existing is not None:
            if event.queue_id is not None:
                existing.queue_id = event.queue_id
            if event.game_mode is not None:
                existing.game_mode = event.game_mode
            if event.started_at is not None:
                existing.started_at = event.started_at
            logger.debug("match already tracked", extra={"riot_match_id": event.riot_match_id})
            return
        match = Match(
            riot_match_id=event.riot_match_id,
            queue_id=event.queue_id,
            game_mode=event.game_mode,
            started_at=event.started_at or event.detected_at,
        )
        self._session.add(match)

    def _match_completed(self, event: MatchCompleted) -> None:
        match = self._get_or_create_match(event.riot_match_id)
        match.player_win = event.player_win
        if event.started_at is not None:
            match.started_at = event.started_at
        if event.ended_at is not None:
            match.ended_at = event.ended_at
        if event.duration_seconds is not None:
            match.duration_seconds = event.duration_seconds
        if match.created_at is None:  # pragma: no cover - default always fills it
            match.created_at = utc_now()

    def _match_reviewed(self, event: MatchReviewRecorded) -> None:
        match = self._get_or_create_match(event.riot_match_id)
        if event.queue_id is not None:
            match.queue_id = event.queue_id
        if event.game_mode is not None:
            match.game_mode = event.game_mode
        if event.started_at is not None:
            match.started_at = event.started_at
        if event.ended_at is not None:
            match.ended_at = event.ended_at
        if event.duration_seconds is not None:
            match.duration_seconds = event.duration_seconds
        if event.player_win is not None:
            match.player_win = event.player_win

        snapshot = match.review
        if snapshot is None:
            snapshot = MatchReviewSnapshot(match=match, participants=[], teams=[])
            self._session.add(snapshot)
        user = next((row for row in event.participants if row.is_user), None)
        opponent = next(
            (
                row
                for row in event.participants
                if user is not None
                and row.team_id != user.team_id
                and row.team_position == user.team_position
            ),
            None,
        )
        snapshot.user_champion_id = user.champion_id if user is not None else None
        snapshot.user_position = user.team_position if user is not None else None
        snapshot.opponent_champion_id = opponent.champion_id if opponent is not None else None
        snapshot.user_team_id = user.team_id if user is not None else None
        snapshot.participants = [row.model_dump(mode="json") for row in event.participants]
        snapshot.teams = [row.model_dump(mode="json") for row in event.teams]

        for participant in event.participants:
            existing = next(
                (
                    player
                    for player in match.players
                    if player.team_id == participant.team_id
                    and player.team_position == participant.team_position
                    and player.champion_id == participant.champion_id
                ),
                None,
            )
            if existing is None:
                match.players.append(
                    Player(
                        team_id=participant.team_id,
                        team_position=participant.team_position,
                        champion_id=participant.champion_id,
                        win=participant.win,
                    )
                )
            else:
                existing.win = participant.win

    def _swap_detected(self, event: SwapRequestDetected) -> None:
        match = self._get_or_create_match(event.riot_match_id)
        match.swap_requests.append(
            SwapRequest(
                requester_position=event.requester_position,
                user_original_pick_order=event.user_original_pick_order,
                requester_original_pick_order=event.requester_original_pick_order,
                champion_id=event.champion_id,
                opponent_champion_id=event.counterpart_champion_id,
                accepted=None,  # outcome not known yet
            )
        )
        if event.request_direction is not None or event.user_position is not None:
            request = match.swap_requests[-1]
            request.review = SwapRequestReview(
                request_direction=event.request_direction,
                user_position=event.user_position,
            )

    def _swap_resolved(self, event: SwapRequestResolved) -> None:
        match = self._get_or_create_match(event.riot_match_id)
        pending = next(
            (r for r in reversed(match.swap_requests) if r.accepted is None),
            None,
        )
        if pending is None:
            pending = SwapRequest(accepted=None)
            match.swap_requests.append(pending)
        pending.accepted = event.accepted
        if event.user_final_pick_order is not None:
            pending.user_final_pick_order = event.user_final_pick_order
        if event.requester_final_pick_order is not None:
            pending.requester_final_pick_order = event.requester_final_pick_order
