"""Match history queries with filtering and pagination."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from pick_tracker.database.models import Match, Player, SwapRequest
from pick_tracker.ipc.payloads import MatchesListPayload
from pick_tracker.services.dto import MatchPage, MatchSummary, SwapStatus

__all__ = ["MatchService"]

logger = logging.getLogger(__name__)

_POSITION_FILTER_NOTICE = (
    "Position filter requires a configured user PUUID in Settings; no rows matched."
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
            if self._user_puuid is None:
                return MatchPage(
                    items=[],
                    total=0,
                    page=params.page,
                    page_size=params.page_size,
                    pages=0,
                    notice=_POSITION_FILTER_NOTICE,
                )
            stmt = stmt.where(
                exists().where(
                    Player.match_id == Match.id,
                    Player.riot_puuid == self._user_puuid,
                    Player.team_position == params.position.upper(),
                )
            )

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

    # -- helpers ------------------------------------------------------------
    def _to_summary(self, match: Match) -> MatchSummary:
        user_position: str | None = None
        user_champion_id: int | None = None
        if self._user_puuid is not None:
            for player in match.players:
                if player.riot_puuid == self._user_puuid:
                    user_position = player.team_position
                    user_champion_id = player.champion_id
                    break

        opponent_champion_id: int | None = None
        if match.lane_performances:
            opponent_champion_id = match.lane_performances[0].opponent_champion_id
        if opponent_champion_id is None:
            for request in match.swap_requests:
                if request.opponent_champion_id is not None:
                    opponent_champion_id = request.opponent_champion_id
                    break

        has_accepted = any(r.accepted is True for r in match.swap_requests)
        has_rejected = any(r.accepted is False for r in match.swap_requests)
        has_any = bool(match.swap_requests)

        return MatchSummary(
            match_id=match.id,
            riot_match_id=match.riot_match_id,
            started_at=match.started_at,
            user_position=user_position,
            user_champion_id=user_champion_id,
            opponent_champion_id=opponent_champion_id,
            swap_status=_derive_swap_status(has_accepted, has_rejected, has_any),
            player_win=match.player_win,
        )
