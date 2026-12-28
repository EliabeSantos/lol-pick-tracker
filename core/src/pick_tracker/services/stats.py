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

import math
from collections import defaultdict

from sqlalchemy import case, exists, func, select
from sqlalchemy.orm import Session

from pick_tracker.database.models import (
    Match,
    MatchDraftPick,
    MatchReviewSnapshot,
    SwapRequest,
    SwapRequestReview,
)
from pick_tracker.domain.positions import normalize_position
from pick_tracker.services.dto import (
    ChampionWinRateStat,
    DraftStats,
    OverviewStats,
    PickOrderStat,
    PickTimingStats,
    PositionPickTimingStat,
    PositionStat,
    PositionStats,
    PositionWinRateStat,
    SwapLaneCheckpointStat,
    SwapLaneImpactCoverage,
    SwapLaneMatchReport,
    SwapLanePickImpact,
    SwapStats,
    TimeBucketWinRateStat,
    TimelineMetric,
    TimelineParticipantSeries,
    TimingBreakdown,
)
from pick_tracker.services.matches import MatchService

__all__ = ["StatsService", "rate"]

_DRAFT_POSITIONS = ("TOP", "JUNGLE", "MID", "BOTTOM", "SUPPORT")
_TIMING_KEYS = ("before", "same_phase", "after")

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


def _canonical_position(value: object) -> str | None:
    position = normalize_position(value)
    return position if position in _DRAFT_POSITIONS else None


def _positive_id(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _timing_breakdown(games: int, wins: int) -> TimingBreakdown:
    return TimingBreakdown(games=games, wins=wins, win_rate=rate(wins, games))


def _timing_stats(counts: dict[str, list[int]]) -> PickTimingStats:
    return PickTimingStats(
        before=_timing_breakdown(*counts["before"]),
        same_phase=_timing_breakdown(*counts["same_phase"]),
        after=_timing_breakdown(*counts["after"]),
    )


def _wilson_interval(wins: int, games: int, *, z: float = 1.96) -> tuple[float, float]:
    """Return the 95% Wilson interval for a win proportion."""
    if games <= 0:
        return 0.0, 0.0
    proportion = wins / games
    denominator = 1 + z * z / games
    center = (proportion + z * z / (2 * games)) / denominator
    margin = (
        z
        * math.sqrt((proportion * (1 - proportion) / games) + (z * z / (4 * games * games)))
        / denominator
    )
    return round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4)


def _impact_bucket() -> dict[str, int]:
    bucket = {
        "games": 0,
        "wins": 0,
        "gold_lead_games": 0,
        "gold_lead_wins": 0,
        "plates_14_sum": 0,
        "plates_14_samples": 0,
        "outer_towers_20_sum": 0,
        "outer_towers_20_samples": 0,
    }
    for minute in (10, 15, 20):
        for metric in ("gold", "cs", "xp"):
            bucket[f"{metric}_{minute}_sum"] = 0
            bucket[f"{metric}_{minute}_samples"] = 0
    return bucket


def _user_identity_from_snapshot(
    snapshot: MatchReviewSnapshot | None,
) -> tuple[str | None, int | None]:
    if snapshot is None:
        return None, None
    participants = snapshot.participants if isinstance(snapshot.participants, list) else []
    user_row = next(
        (row for row in participants if isinstance(row, dict) and row.get("is_user") is True),
        None,
    )
    position = _canonical_position(snapshot.user_position)
    if position is None and user_row is not None:
        position = _canonical_position(user_row.get("team_position"))
    champion_id = _positive_id(snapshot.user_champion_id)
    if champion_id is None and user_row is not None:
        champion_id = _positive_id(user_row.get("champion_id"))
    return position, champion_id


def _find_user_pick(
    ally_picks: list[MatchDraftPick],
    *,
    champion_id: int | None,
    position: str | None,
) -> MatchDraftPick | None:
    if champion_id is not None:
        by_champion = [pick for pick in ally_picks if pick.champion_id == champion_id]
        if len(by_champion) == 1:
            return by_champion[0]
        if len(by_champion) > 1 and position is not None:
            by_position = [
                pick for pick in by_champion if _canonical_position(pick.final_position) == position
            ]
            if len(by_position) == 1:
                return by_position[0]
    if position is not None:
        by_position = [
            pick for pick in ally_picks if _canonical_position(pick.final_position) == position
        ]
        if len(by_position) == 1:
            return by_position[0]
    return None


def _metric_delta_at_minute(
    ally: TimelineParticipantSeries,
    enemy: TimelineParticipantSeries,
    metric: TimelineMetric,
    minute: int,
) -> int | None:
    ally_points = {
        point.time_seconds: point.value for point in ally.metrics[metric] if point.value is not None
    }
    enemy_points = {
        point.time_seconds: point.value
        for point in enemy.metrics[metric]
        if point.value is not None
    }
    shared_times = ally_points.keys() & enemy_points.keys()
    if not shared_times:
        return None
    target_seconds = minute * 60
    at_time = min(shared_times, key=lambda value: abs(value - target_seconds))
    if abs(at_time - target_seconds) > 90:
        return None
    return int(ally_points[at_time]) - int(enemy_points[at_time])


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
            known_results_with_accepted_swap=known_after_accept,
            known_results_without_accepted_swap=known_without,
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
            known_results_when_accepted=known_acc,
            known_results_when_rejected=known_rej,
            known_results_without_requests=known_none,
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
                    known_results_when_accepted=known_result,
                    win_rate_when_accepted=rate(wins, known_result),
                )
            )
        items.sort(key=lambda item: (-item.requests, item.position or ""))
        return PositionStats(items=items)

    # -- draft statistics ---------------------------------------------------
    def draft_stats(self) -> DraftStats:
        """Aggregate draft outcomes and play-time win rates.

        Every win-rate group requires a known match result. Draft and lane
        metrics also require their respective post-game records. Play-time
        buckets use the match start time converted to the computer's local
        timezone; missing start times are excluded from those buckets.
        """
        session = self._session
        position_totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        champion_totals: dict[int, list[int]] = defaultdict(lambda: [0, 0])
        weekday_totals = [[0, 0] for _ in range(7)]
        hour_totals = [[0, 0] for _ in range(24)]

        # Match start timestamps are stored in UTC. Convert them to the
        # computer's local timezone so the buckets match the player's routine.
        for started_at, player_win in session.execute(
            select(Match.started_at, Match.player_win).where(
                Match.started_at.is_not(None),
                Match.player_win.is_not(None),
            )
        ):
            if started_at is None:
                continue
            local_start = started_at.astimezone()
            for totals, bucket in (
                (weekday_totals, local_start.weekday()),
                (hour_totals, local_start.hour),
            ):
                totals[bucket][0] += 1
                totals[bucket][1] += int(bool(player_win))

        weekday_win_rates = [
            TimeBucketWinRateStat(
                bucket=bucket,
                games=games,
                wins=wins,
                win_rate=rate(wins, games) if games else None,
            )
            for bucket, (games, wins) in enumerate(weekday_totals)
        ]
        hour_win_rates = [
            TimeBucketWinRateStat(
                bucket=bucket,
                games=games,
                wins=wins,
                win_rate=rate(wins, games) if games else None,
            )
            for bucket, (games, wins) in enumerate(hour_totals)
        ]

        snapshot_rows = session.execute(
            select(
                MatchReviewSnapshot.user_position,
                MatchReviewSnapshot.user_champion_id,
                MatchReviewSnapshot.participants,
                Match.player_win,
            )
            .join(Match, Match.id == MatchReviewSnapshot.match_id)
            .where(Match.player_win.is_not(None))
        ).all()
        for raw_position, raw_champion, participants, player_win in snapshot_rows:
            win = bool(player_win)
            user_row = None
            if isinstance(participants, list):
                user_row = next(
                    (
                        row
                        for row in participants
                        if isinstance(row, dict) and row.get("is_user") is True
                    ),
                    None,
                )
            position = _canonical_position(raw_position)
            if position is None and user_row is not None:
                position = _canonical_position(user_row.get("team_position"))
            champion_id = _positive_id(raw_champion)
            if champion_id is None and user_row is not None:
                champion_id = _positive_id(user_row.get("champion_id"))
            if position is not None:
                position_totals[position][0] += 1
                position_totals[position][1] += int(win)
            if champion_id is not None:
                champion_totals[champion_id][0] += 1
                champion_totals[champion_id][1] += int(win)

        pick_order_totals: dict[int, list[int]] = defaultdict(lambda: [0, 0])
        timing_totals: dict[str, dict[str, list[int]]] = {
            position: {key: [0, 0] for key in _TIMING_KEYS} for position in _DRAFT_POSITIONS
        }
        timing_overall: dict[str, list[int]] = {key: [0, 0] for key in _TIMING_KEYS}

        matches = session.scalars(
            select(Match).where(
                Match.player_win.is_not(None),
                Match.draft_picks.any(),
            )
        ).all()
        for match in matches:
            win = bool(match.player_win)
            snapshot_position, snapshot_champion = _user_identity_from_snapshot(match.review)
            picks = list(match.draft_picks)
            ally_picks = [pick for pick in picks if pick.team_side == "ally"]
            user_pick = _find_user_pick(
                ally_picks,
                champion_id=snapshot_champion,
                position=snapshot_position,
            )
            if user_pick is None:
                continue

            tied_ally = any(
                pick.id != user_pick.id and pick.phase_order == user_pick.phase_order
                for pick in ally_picks
            )
            if not tied_ally:
                pick_order = 1 + sum(
                    1 for pick in ally_picks if pick.phase_order < user_pick.phase_order
                )
                pick_order_totals[pick_order][0] += 1
                pick_order_totals[pick_order][1] += int(win)

            pick_position = _canonical_position(user_pick.final_position)
            position = snapshot_position or pick_position
            if position is None:
                continue
            if (
                snapshot_position is not None
                and pick_position is not None
                and snapshot_position != pick_position
            ):
                continue
            enemy_picks = [
                pick
                for pick in picks
                if pick.team_side == "enemy"
                and _canonical_position(pick.final_position) == position
            ]
            if len(enemy_picks) != 1:
                continue
            enemy_pick = enemy_picks[0]
            if user_pick.phase_order < enemy_pick.phase_order:
                comparison = "before"
            elif user_pick.phase_order > enemy_pick.phase_order:
                comparison = "after"
            else:
                comparison = "same_phase"
            for bucket in (timing_totals[position][comparison], timing_overall[comparison]):
                bucket[0] += 1
                bucket[1] += int(win)

        # Compare accepted swaps with rejected requests. Rejected requests use
        # the same intended ally lane, but the original pick order remained.
        impact_totals: dict[
            tuple[str, str, str, str | None, int, int, str | None, int | None], dict[str, int]
        ] = defaultdict(_impact_bucket)
        impact_rows: list[SwapLaneMatchReport] = []
        accepted_swap_matches = int(
            session.scalar(select(func.count()).select_from(Match).where(_HAS_ACCEPTED)) or 0
        )
        known_result_matches = int(
            session.scalar(
                select(func.count())
                .select_from(Match)
                .where(_HAS_ACCEPTED, Match.player_win.is_not(None))
            )
            or 0
        )
        resolved_lane_pairs = 0
        rejected_swap_matches = int(
            session.scalar(
                select(func.count()).select_from(Match).where(_HAS_REJECTED, ~_HAS_ACCEPTED)
            )
            or 0
        )
        rejected_known_result_matches = int(
            session.scalar(
                select(func.count())
                .select_from(Match)
                .where(_HAS_REJECTED, ~_HAS_ACCEPTED, Match.player_win.is_not(None))
            )
            or 0
        )
        rejected_resolved_lane_pairs = 0
        match_service = MatchService(session, user_puuid=None)
        for match in matches:
            has_accepted_swap = any(swap.accepted is True for swap in match.swap_requests)
            has_rejected_swap = any(swap.accepted is False for swap in match.swap_requests)
            if not has_accepted_swap and not has_rejected_swap:
                continue
            swap_outcome = "accepted" if has_accepted_swap else "rejected"
            review = match_service.review(match.id)
            timeline = review.timeline
            if (
                timeline is None
                or timeline.swap_partner is None
                or timeline.comparison_target is None
            ):
                continue
            if timeline.swap_accepted is not has_accepted_swap:
                continue
            position = _canonical_position(timeline.swap_partner.team_position)
            if position is None:
                continue
            if swap_outcome == "accepted":
                resolved_lane_pairs += 1
            else:
                rejected_resolved_lane_pairs += 1
            partner_picks = [
                pick
                for pick in review.draft_picks
                if pick.team_side == "ally"
                and _canonical_position(pick.final_position) == position
                and pick.champion_id == timeline.swap_partner.champion_id
            ]
            enemy_picks = [
                pick
                for pick in review.draft_picks
                if pick.team_side == "enemy"
                and _canonical_position(pick.final_position) == position
            ]
            if len(partner_picks) != 1 or len(enemy_picks) != 1:
                continue
            partner_pick = partner_picks[0]
            enemy_pick = enemy_picks[0]
            if partner_pick.phase_order > enemy_pick.phase_order:
                pick_timing = "ally_after"
            elif partner_pick.phase_order < enemy_pick.phase_order:
                pick_timing = "ally_before"
            else:
                pick_timing = "same_phase"

            deltas = {
                (metric, minute): _metric_delta_at_minute(
                    timeline.swap_partner, timeline.comparison_target, metric, minute
                )
                for metric in ("gold", "cs", "xp")
                for minute in (10, 15, 20)
            }
            deltas[("plates_destroyed", 14)] = (
                None
                if "plates_destroyed" in timeline.unavailable_metrics
                else _metric_delta_at_minute(
                    timeline.swap_partner,
                    timeline.comparison_target,
                    "plates_destroyed",
                    14,
                )
            )
            deltas[("outer_towers_destroyed", 20)] = (
                None
                if "outer_towers_destroyed" in timeline.unavailable_metrics
                else _metric_delta_at_minute(
                    timeline.swap_partner,
                    timeline.comparison_target,
                    "outer_towers_destroyed",
                    20,
                )
            )
            patch_version = match.context.patch_version if match.context is not None else None
            team_side = {100: "blue", 200: "red"}.get(timeline.swap_partner.team_id)
            impact_rows.append(
                SwapLaneMatchReport(
                    riot_match_id=match.riot_match_id,
                    started_at=match.started_at,
                    queue_id=match.queue_id,
                    team_side=team_side,  # type: ignore[arg-type]
                    position=position,
                    swap_outcome=swap_outcome,  # type: ignore[arg-type]
                    ally_champion_id=timeline.swap_partner.champion_id or partner_pick.champion_id,
                    enemy_champion_id=timeline.comparison_target.champion_id
                    or enemy_pick.champion_id,
                    patch_version=patch_version,
                    timing=pick_timing,  # type: ignore[arg-type]
                    ally_pick_phase=partner_pick.phase_order,
                    enemy_pick_phase=enemy_pick.phase_order,
                    player_win=bool(match.player_win),
                    plates_diff_14=deltas[("plates_destroyed", 14)],
                    outer_towers_diff_20=deltas[("outer_towers_destroyed", 20)],
                    gold_diff_10=deltas[("gold", 10)],
                    gold_diff_15=deltas[("gold", 15)],
                    gold_diff_20=deltas[("gold", 20)],
                    cs_diff_10=deltas[("cs", 10)],
                    cs_diff_15=deltas[("cs", 15)],
                    cs_diff_20=deltas[("cs", 20)],
                    xp_diff_10=deltas[("xp", 10)],
                    xp_diff_15=deltas[("xp", 15)],
                    xp_diff_20=deltas[("xp", 20)],
                )
            )
            ally_champion_id = timeline.swap_partner.champion_id or partner_pick.champion_id
            enemy_champion_id = timeline.comparison_target.champion_id or enemy_pick.champion_id
            bucket = impact_totals[
                (
                    position,
                    swap_outcome,
                    pick_timing,
                    patch_version,
                    ally_champion_id,
                    enemy_champion_id,
                    team_side,
                    match.queue_id,
                )
            ]
            bucket["games"] += 1
            bucket["wins"] += int(bool(match.player_win))
            gold_diff_15 = deltas[("gold", 15)]
            if gold_diff_15 is not None:
                bucket["gold_lead_games"] += 1
                bucket["gold_lead_wins"] += int(gold_diff_15 > 0)
            for (metric, minute), delta in deltas.items():
                if delta is not None:
                    if metric in {"gold", "cs", "xp"}:
                        bucket[f"{metric}_{minute}_sum"] += delta
                        bucket[f"{metric}_{minute}_samples"] += 1
                    elif metric == "plates_destroyed":
                        bucket["plates_14_sum"] += delta
                        bucket["plates_14_samples"] += 1
                    elif metric == "outer_towers_destroyed":
                        bucket["outer_towers_20_sum"] += delta
                        bucket["outer_towers_20_samples"] += 1

        position_order = {position: index for index, position in enumerate(_DRAFT_POSITIONS)}
        position_win_rates = [
            PositionWinRateStat(
                position=position,
                games=games,
                wins=wins,
                win_rate=rate(wins, games),
            )
            for position, (games, wins) in sorted(
                position_totals.items(), key=lambda item: position_order[item[0]]
            )
            if games > 0
        ]
        pick_order_stats = [
            PickOrderStat(
                pick_order=pick_order,
                games=games,
                wins=wins,
                win_rate=rate(wins, games),
            )
            for pick_order, (games, wins) in sorted(pick_order_totals.items())
            if games > 0
        ]
        timing_by_position = [
            PositionPickTimingStat(
                position=position,
                **_timing_stats(timing_totals[position]).model_dump(),
            )
            for position in _DRAFT_POSITIONS
            if sum(timing_totals[position][key][0] for key in _TIMING_KEYS) > 0
        ]
        champion_win_rates: list[ChampionWinRateStat] = []
        for champion_id, (games, wins) in sorted(
            champion_totals.items(), key=lambda item: (-item[1][0], item[0])
        ):
            if games <= 0:
                continue
            ci_low, ci_high = _wilson_interval(wins, games)
            champion_win_rates.append(
                ChampionWinRateStat(
                    champion_id=champion_id,
                    games=games,
                    wins=wins,
                    win_rate=rate(wins, games),
                    win_rate_ci_low=ci_low,
                    win_rate_ci_high=ci_high,
                )
            )
        pick_timing_order = {"ally_after": 0, "same_phase": 1, "ally_before": 2}
        swap_outcome_order = {"accepted": 0, "rejected": 1}
        swap_lane_pick_impact: list[SwapLanePickImpact] = []
        for (
            position,
            swap_outcome,
            timing,
            patch_version,
            ally_champion_id,
            enemy_champion_id,
            team_side,
            queue_id,
        ), totals in sorted(
            impact_totals.items(),
            key=lambda item: (
                position_order[item[0][0]],
                swap_outcome_order[item[0][1]],
                pick_timing_order[item[0][2]],
                item[0][3] or "",
                item[0][4],
                item[0][5],
                item[0][6] or "",
                item[0][7] or 0,
            ),
        ):
            games = totals["games"]
            wins = totals["wins"]
            ci_low, ci_high = _wilson_interval(wins, games)
            gold_lead_samples = totals["gold_lead_games"]
            gold_leads = totals["gold_lead_wins"]
            gold_lead_ci_low, gold_lead_ci_high = _wilson_interval(gold_leads, gold_lead_samples)
            checkpoints = [
                SwapLaneCheckpointStat(
                    minute=minute,  # type: ignore[arg-type]
                    gold_samples=totals[f"gold_{minute}_samples"],
                    avg_gold_diff=(
                        round(
                            totals[f"gold_{minute}_sum"] / totals[f"gold_{minute}_samples"],
                            1,
                        )
                        if totals[f"gold_{minute}_samples"]
                        else None
                    ),
                    cs_samples=totals[f"cs_{minute}_samples"],
                    avg_cs_diff=(
                        round(totals[f"cs_{minute}_sum"] / totals[f"cs_{minute}_samples"], 1)
                        if totals[f"cs_{minute}_samples"]
                        else None
                    ),
                    xp_samples=totals[f"xp_{minute}_samples"],
                    avg_xp_diff=(
                        round(totals[f"xp_{minute}_sum"] / totals[f"xp_{minute}_samples"], 1)
                        if totals[f"xp_{minute}_samples"]
                        else None
                    ),
                )
                for minute in (10, 15, 20)
            ]
            at_15 = checkpoints[1]
            swap_lane_pick_impact.append(
                SwapLanePickImpact(
                    position=position,
                    team_side=team_side,  # type: ignore[arg-type]
                    queue_id=queue_id,
                    swap_outcome=swap_outcome,  # type: ignore[arg-type]
                    timing=timing,  # type: ignore[arg-type]
                    patch_version=patch_version,
                    ally_champion_id=ally_champion_id,
                    enemy_champion_id=enemy_champion_id,
                    games=games,
                    wins=wins,
                    win_rate=rate(wins, games),
                    win_rate_ci_low=ci_low,
                    win_rate_ci_high=ci_high,
                    gold_lead_samples=gold_lead_samples,
                    gold_lead_rate_15=(
                        rate(gold_leads, gold_lead_samples) if gold_lead_samples else None
                    ),
                    gold_lead_ci_low_15=gold_lead_ci_low,
                    gold_lead_ci_high_15=gold_lead_ci_high,
                    plates_samples=totals["plates_14_samples"],
                    avg_plates_diff_14=(
                        round(totals["plates_14_sum"] / totals["plates_14_samples"], 2)
                        if totals["plates_14_samples"]
                        else None
                    ),
                    outer_towers_samples=totals["outer_towers_20_samples"],
                    avg_outer_towers_diff_20=(
                        round(
                            totals["outer_towers_20_sum"] / totals["outer_towers_20_samples"],
                            2,
                        )
                        if totals["outer_towers_20_samples"]
                        else None
                    ),
                    gold_samples=at_15.gold_samples,
                    avg_gold_diff_15=at_15.avg_gold_diff,
                    cs_samples=at_15.cs_samples,
                    avg_cs_diff_15=at_15.avg_cs_diff,
                    xp_samples=at_15.xp_samples,
                    avg_xp_diff_15=at_15.avg_xp_diff,
                    checkpoints=checkpoints,
                )
            )
        impact_rows.sort(
            key=lambda row: row.started_at.isoformat() if row.started_at is not None else "",
            reverse=True,
        )
        return DraftStats(
            position_win_rates=position_win_rates,
            pick_order_stats=pick_order_stats,
            weekday_win_rates=weekday_win_rates,
            hour_win_rates=hour_win_rates,
            timing_overall=_timing_stats(timing_overall),
            timing_by_position=timing_by_position,
            champion_win_rates=champion_win_rates,
            swap_lane_pick_impact=swap_lane_pick_impact,
            swap_lane_matches=impact_rows,
            swap_lane_coverage=SwapLaneImpactCoverage(
                accepted_swap_matches=accepted_swap_matches,
                with_known_result=known_result_matches,
                with_resolved_lane_pair=resolved_lane_pairs,
                analyzed_matches=sum(1 for row in impact_rows if row.swap_outcome == "accepted"),
                rejected_swap_matches=rejected_swap_matches,
                rejected_with_known_result=rejected_known_result_matches,
                rejected_with_resolved_lane_pair=rejected_resolved_lane_pairs,
                rejected_analyzed_matches=sum(
                    1 for row in impact_rows if row.swap_outcome == "rejected"
                ),
            ),
        )
