"""Match history queries with filtering and pagination."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from pick_tracker.database.models import Match, Player, SwapRequest
from pick_tracker.ipc.payloads import MatchesListPayload
from pick_tracker.services.dto import (
    MatchPage,
    MatchReview,
    MatchReviewParticipant,
    MatchReviewSwap,
    MatchReviewTeam,
    MatchSummary,
    RecentMatch,
    SwapStatus,
)

__all__ = ["MatchService"]

logger = logging.getLogger(__name__)

_POSITION_FILTER_NOTICE = (
    "Position filtering uses post-game data; without a configured PUUID, "
    "older matches without a review may be omitted."
)


def _swap_status_expression() -> Any:
    """SQL expression classifying a match into accepted / rejected / pending / none."""
    from sqlalchemy import case

    has_accepted = exists().where(SwapRequest.match_id == Match.id, SwapRequest.accepted.is_(True))
    has_rejected = exists().where(SwapRequest.match_id == Match.id, SwapRequest.accepted.is_(False))
    has_any = exists().where(SwapRequest.match_id == Match.id)
    return case(
        (has_accepted, "accepted"),
        (has_rejected, "rejected"),
        (has_any, "pending"),
        else_="none",
    )


def _derive_swap_status(
    row_has_accepted: bool, row_has_rejected: bool, row_has_any: bool
) -> SwapStatus:
    if row_has_accepted:
        return "accepted"
    if row_has_rejected:
        return "rejected"
    if row_has_any:
        return "pending"
    return "none"


class MatchService:
    """Read queries backing the Match History table."""

    def __init__(self, session: Session, *, user_puuid: str | None) -> None:
        self._session = session
        self._user_puuid = user_puuid

    def list_matches(self, params: MatchesListPayload) -> MatchPage:
        session = self._session
        stmt = select(Match)

        # -- swap status filter -------------------------------------------
        status_expr = _swap_status_expression()
        if params.swap_status != "any":
            stmt = stmt.where(status_expr == params.swap_status)

        # -- result filter -------------------------------------------------
        if params.result == "win":
            stmt = stmt.where(Match.player_win.is_(True))
        elif params.result == "loss":
            stmt = stmt.where(Match.player_win.is_(False))

        # -- position filter (requires the configured user PUUID) ----------
        notice: str | None = None
        if params.position:
            position_checks = [Match.review.has(user_position=params.position.upper())]
            if self._user_puuid is not None:
                position_checks.append(
                    exists().where(
                        Player.match_id == Match.id,
                        Player.riot_puuid == self._user_puuid,
                        Player.team_position == params.position.upper(),
                    )
                )
            else:
                notice = _POSITION_FILTER_NOTICE
            stmt = stmt.where(or_(*position_checks))

        total = int(session.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
        pages = (total + params.page_size - 1) // params.page_size
        offset = (params.page - 1) * params.page_size

        rows = session.execute(
            stmt.order_by(Match.started_at.desc().nullslast(), Match.id.desc())
            .offset(offset)
            .limit(params.page_size)
        ).scalars()

        items = [self._to_summary(match) for match in rows]
        return MatchPage(
            items=items,
            total=total,
            page=params.page,
            page_size=params.page_size,
            pages=pages,
            notice=notice,
        )

    def review(self, match_id: int) -> MatchReview:
        match = self._session.get(Match, match_id)
        if match is None:
            raise ValueError("Match not found")

        snapshot = match.review
        swaps = [
            MatchReviewSwap(
                request_direction=request.review.request_direction
                if request.review is not None
                else None,
                user_position=request.review.user_position if request.review is not None else None,
                requester_position=request.requester_position,
                user_original_pick_order=request.user_original_pick_order,
                requester_original_pick_order=request.requester_original_pick_order,
                user_final_pick_order=request.user_final_pick_order,
                requester_final_pick_order=request.requester_final_pick_order,
                user_champion_id=request.champion_id,
                counterpart_champion_id=request.opponent_champion_id,
                accepted=request.accepted,
                created_at=request.created_at,
            )
            for request in match.swap_requests
        ]
        return MatchReview(
            match_id=match.id,
            riot_match_id=match.riot_match_id,
            started_at=match.started_at,
            ended_at=match.ended_at,
            duration_seconds=match.duration_seconds,
            queue_id=match.queue_id,
            game_mode=match.game_mode,
            player_win=match.player_win,
            participants=(
                [MatchReviewParticipant.model_validate(row) for row in snapshot.participants]
                if snapshot is not None
                else []
            ),
            teams=(
                [MatchReviewTeam.model_validate(row) for row in snapshot.teams]
                if snapshot is not None
                else []
            ),
            swap_requests=swaps,
        )

    def recent_matches(self, limit: int = 5) -> list[RecentMatch]:
        rows = self._session.execute(
            select(Match)
            .order_by(Match.started_at.desc().nullslast(), Match.id.desc())
            .limit(limit)
        ).scalars()
        return [
            RecentMatch(
                match_id=match.id,
                riot_match_id=match.riot_match_id,
                started_at=match.started_at,
                queue_id=match.queue_id,
                game_mode=match.game_mode,
                duration_seconds=match.duration_seconds,
                user_position=(
                    match.review.user_position
                    if match.review is not None
                    else self._user_position(match)
                ),
                user_champion_id=(
                    match.review.user_champion_id
                    if match.review is not None
                    else self._user_champion(match)
                ),
                opponent_champion_id=(
                    match.review.opponent_champion_id if match.review is not None else None
                ),
                swap_status=self._match_swap_status(match),
                player_win=match.player_win,
            )
            for match in rows
        ]

    # -- helpers ------------------------------------------------------------
    def _to_summary(self, match: Match) -> MatchSummary:
        user_position = (
            match.review.user_position if match.review is not None else self._user_position(match)
        )
        user_champion_id = (
            match.review.user_champion_id
            if match.review is not None
            else self._user_champion(match)
        )

        opponent_champion_id = (
            match.review.opponent_champion_id if match.review is not None else None
        )
        if match.lane_performances:
            opponent_champion_id = (
                opponent_champion_id or match.lane_performances[0].opponent_champion_id
            )
        if opponent_champion_id is None:
            for request in match.swap_requests:
                if request.opponent_champion_id is not None:
                    opponent_champion_id = request.opponent_champion_id
                    break

        return MatchSummary(
            match_id=match.id,
            riot_match_id=match.riot_match_id,
            started_at=match.started_at,
            queue_id=match.queue_id,
            user_position=user_position,
            user_champion_id=user_champion_id,
            opponent_champion_id=opponent_champion_id,
            swap_status=self._match_swap_status(match),
            player_win=match.player_win,
        )

    def _user_position(self, match: Match) -> str | None:
        return next(
            (
                player.team_position
                for player in match.players
                if player.riot_puuid == self._user_puuid
            ),
            None,
        )

    def _user_champion(self, match: Match) -> int | None:
        return next(
            (
                player.champion_id
                for player in match.players
                if player.riot_puuid == self._user_puuid
            ),
            None,
        )

    @staticmethod
    def _match_swap_status(match: Match) -> SwapStatus:
        has_accepted = any(r.accepted is True for r in match.swap_requests)
        has_rejected = any(r.accepted is False for r in match.swap_requests)
        return _derive_swap_status(has_accepted, has_rejected, bool(match.swap_requests))
