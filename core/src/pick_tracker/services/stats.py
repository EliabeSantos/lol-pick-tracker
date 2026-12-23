"""Aggregate statistics derived exclusively from database records.

All win rates are computed over matches whose ``player_win`` is known (not
``NULL``); groups are disjoint so that the numbers can be compared directly:

* **accepted** - matches with at least one accepted swap request;
* **rejected only** - matches with rejected requests and no accepted ones;
* **no requests** - matches without any recorded swap request.

When a group is empty the rate is ``0.0`` (never ``NaN``), which keeps the JSON
payload valid and the UI showing zeros instead of errors.
"""

from __future__ import annotations

from sqlalchemy import case, exists, func, select
from sqlalchemy.orm import Session

from pick_tracker.database.models import Match, MatchReviewSnapshot, SwapRequest, SwapRequestReview
from pick_tracker.services.dto import OverviewStats, PositionStat, PositionStats, SwapStats
from pick_tracker.services.matches import MatchService

__all__ = ["StatsService", "rate"]

#: Subquery: the match has at least one accepted swap request.
_HAS_ACCEPTED = exists().where(SwapRequest.match_id == Match.id, SwapRequest.accepted.is_(True))
#: Subquery: the match has at least one swap request at all.
_HAS_ANY_REQUEST = exists().where(SwapRequest.match_id == Match.id)
#: Subquery: the match has at least one rejected request.
_HAS_REJECTED = exists().where(SwapRequest.match_id == Match.id, SwapRequest.accepted.is_(False))


def rate(numerator: int, denominator: int) -> float:
    """Return ``numerator / denominator`` rounded to 4 decimals, or ``0.0``."""
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 4)


def _count(session: Session, *conditions: object) -> int:
    stmt = select(func.count()).select_from(Match).where(*conditions)
    return int(session.scalar(stmt) or 0)


class StatsService:
    """Read-only statistics queries."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # -- overview -----------------------------------------------------------
    def overview(self) -> OverviewStats:
        session = self._session
        total_matches = _count(session)
        total_requests = int(session.scalar(select(func.count()).select_from(SwapRequest)) or 0)
        accepted = int(
            session.scalar(
                select(func.count()).select_from(SwapRequest).where(SwapRequest.accepted.is_(True))
            )
            or 0
        )
        rejected = int(
            session.scalar(
                select(func.count()).select_from(SwapRequest).where(SwapRequest.accepted.is_(False))
            )
            or 0
        )
        unknown = max(total_requests - accepted - rejected, 0)

        with_accepted = _count(session, _HAS_ACCEPTED)
        without_accepted = _count(session, ~_HAS_ACCEPTED)
        wins_after_accept = _count(session, _HAS_ACCEPTED, Match.player_win.is_(True))
        known_after_accept = _count(session, _HAS_ACCEPTED, Match.player_win.is_not(None))
        wins_without = _count(session, ~_HAS_ACCEPTED, Match.player_win.is_(True))
        known_without = _count(session, ~_HAS_ACCEPTED, Match.player_win.is_not(None))

        wins = _count(session, Match.player_win.is_(True))
        losses = _count(session, Match.player_win.is_(False))
        known_results = wins + losses
        average_duration = session.scalar(
            select(func.avg(Match.duration_seconds)).where(Match.duration_seconds.is_not(None))
        )
        incoming_known = int(
            session.scalar(
                select(func.count())
                .select_from(SwapRequestReview)
                .join(SwapRequest, SwapRequest.id == SwapRequestReview.swap_request_id)
                .where(
                    SwapRequestReview.request_direction == "incoming",
                    SwapRequest.accepted.is_not(None),
                )
            )
            or 0
        )
        outgoing_known = int(
            session.scalar(
                select(func.count())
                .select_from(SwapRequestReview)
                .join(SwapRequest, SwapRequest.id == SwapRequestReview.swap_request_id)
                .where(
                    SwapRequestReview.request_direction == "outgoing",
                    SwapRequest.accepted.is_not(None),
                )
            )
            or 0
        )
        incoming_accepted = int(
            session.scalar(
                select(func.count())
                .select_from(SwapRequestReview)
                .join(SwapRequest, SwapRequest.id == SwapRequestReview.swap_request_id)
                .where(
                    SwapRequestReview.request_direction == "incoming",
                    SwapRequest.accepted.is_(True),
                )
            )
            or 0
        )
        outgoing_accepted = int(
            session.scalar(
                select(func.count())
                .select_from(SwapRequestReview)
                .join(SwapRequest, SwapRequest.id == SwapRequestReview.swap_request_id)
                .where(
                    SwapRequestReview.request_direction == "outgoing",
                    SwapRequest.accepted.is_(True),
                )
            )
            or 0
        )
        top_champion = session.execute(
            select(MatchReviewSnapshot.user_champion_id, func.count())
            .where(MatchReviewSnapshot.user_champion_id.is_not(None))
            .group_by(MatchReviewSnapshot.user_champion_id)
            .order_by(func.count().desc(), MatchReviewSnapshot.user_champion_id)
            .limit(1)
        ).first()
        top_position = session.execute(
            select(MatchReviewSnapshot.user_position, func.count())
            .where(MatchReviewSnapshot.user_position.is_not(None))
            .group_by(MatchReviewSnapshot.user_position)
            .order_by(func.count().desc(), MatchReviewSnapshot.user_position)
            .limit(1)
        ).first()

        return OverviewStats(
            total_matches=total_matches,
            total_swap_requests=total_requests,
            accepted_swaps=accepted,
            rejected_swaps=rejected,
            unknown_swap_outcomes=unknown,
            win_rate_after_accept=rate(wins_after_accept, known_after_accept),
            win_rate_without_swap=rate(wins_without, known_without),
            matches_with_accepted_swap=with_accepted,
            matches_without_accepted_swap=without_accepted,
            wins=wins,
            losses=losses,
            unknown_results=max(total_matches - known_results, 0),
            overall_win_rate=rate(wins, known_results),
            average_duration_seconds=int(average_duration or 0),
            incoming_swap_requests=int(
                session.scalar(
                    select(func.count())
                    .select_from(SwapRequestReview)
                    .where(SwapRequestReview.request_direction == "incoming")
                )
                or 0
            ),
            outgoing_swap_requests=int(
                session.scalar(
                    select(func.count())
                    .select_from(SwapRequestReview)
                    .where(SwapRequestReview.request_direction == "outgoing")
                )
                or 0
            ),
            incoming_acceptance_rate=rate(incoming_accepted, incoming_known),
            outgoing_acceptance_rate=rate(outgoing_accepted, outgoing_known),
            most_played_champion_id=int(top_champion[0]) if top_champion else None,
            most_played_champion_games=int(top_champion[1]) if top_champion else 0,
            most_played_position=str(top_position[0]) if top_position else None,
            most_played_position_games=int(top_position[1]) if top_position else 0,
            recent_matches=MatchService(session, user_puuid=None).recent_matches(limit=5),
        )

    # -- swap statistics ----------------------------------------------------
    def swap_stats(self) -> SwapStats:
        session = self._session
        total_requests = int(session.scalar(select(func.count()).select_from(SwapRequest)) or 0)
        accepted = int(
            session.scalar(
                select(func.count()).select_from(SwapRequest).where(SwapRequest.accepted.is_(True))
            )
            or 0
        )
        rejected = int(
            session.scalar(
                select(func.count()).select_from(SwapRequest).where(SwapRequest.accepted.is_(False))
            )
            or 0
        )

        rejected_only = _HAS_REJECTED & ~_HAS_ACCEPTED
        no_requests = ~_HAS_ANY_REQUEST

        def _wins_and_known(*conditions: object) -> tuple[int, int]:
            wins = _count(session, *conditions, Match.player_win.is_(True))
            known = _count(session, *conditions, Match.player_win.is_not(None))
            return wins, known

        wins_acc, known_acc = _wins_and_known(_HAS_ACCEPTED)
        wins_rej, known_rej = _wins_and_known(rejected_only)
        wins_none, known_none = _wins_and_known(no_requests)

        return SwapStats(
            total_requests=total_requests,
            accepted=accepted,
            rejected=rejected,
            unknown=max(total_requests - accepted - rejected, 0),
            matches_with_accepted=_count(session, _HAS_ACCEPTED),
            matches_with_rejected_only=_count(session, rejected_only),
            matches_without_requests=_count(session, no_requests),
            win_rate_when_accepted=rate(wins_acc, known_acc),
            win_rate_when_rejected=rate(wins_rej, known_rej),
            win_rate_without_requests=rate(wins_none, known_none),
        )

    # -- position statistics ------------------------------------------------
    def position_stats(self) -> PositionStats:
        session = self._session
        rows = session.execute(
            select(
                SwapRequest.requester_position,
                func.count(SwapRequest.id),
                func.sum(case((SwapRequest.accepted.is_(True), 1), else_=0)),
                func.sum(case((SwapRequest.accepted.is_(False), 1), else_=0)),
            ).group_by(SwapRequest.requester_position)
        ).all()

        items: list[PositionStat] = []
        for position, total, accepted, rejected in rows:
            accepted_i = int(accepted or 0)
            rejected_i = int(rejected or 0)
            known = accepted_i + rejected_i
            position_filter = (
                SwapRequest.requester_position.is_(None)
                if position is None
                else SwapRequest.requester_position == position
            )
            base = exists().where(
                SwapRequest.match_id == Match.id,
                SwapRequest.accepted.is_(True),
                position_filter,
            )
            wins = _count(session, base, Match.player_win.is_(True))
            known_result = _count(session, base, Match.player_win.is_not(None))
            items.append(
                PositionStat(
                    position=position,
                    requests=int(total),
                    accepted=accepted_i,
                    rejected=rejected_i,
                    unknown=max(int(total) - accepted_i - rejected_i, 0),
                    acceptance_rate=rate(accepted_i, known),
                    win_rate_when_accepted=rate(wins, known_result),
                )
            )
        items.sort(key=lambda item: (-item.requests, item.position or ""))
        return PositionStats(items=items)
