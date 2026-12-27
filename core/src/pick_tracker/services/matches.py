"""Match history queries with filtering and pagination."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError
from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session

from pick_tracker.database.models import Match, Player, SwapRequest
from pick_tracker.domain.events import TimelineFrame
from pick_tracker.domain.positions import normalize_position
from pick_tracker.ipc.payloads import MatchesListPayload
from pick_tracker.services.dto import (
    MatchPage,
    MatchReview,
    MatchReviewDraftPick,
    MatchReviewParticipant,
    MatchReviewSwap,
    MatchReviewTeam,
    MatchSummary,
    MatchTimelineAnalysis,
    RecentMatch,
    SwapStatus,
    TimelineMetricPoint,
    TimelineParticipantSeries,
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


def _finished_match_condition() -> Any:
    """Only finished matches belong in history.

    A row may exist before the game ends (champion-select swap requests), and
    older builds created one as soon as the game started. Until there is any
    evidence of completion (review, result, end time or duration) the match
    must stay out of the history and recent-matches feeds.
    """
    from sqlalchemy import or_

    return or_(
        Match.ended_at.is_not(None),
        Match.player_win.is_not(None),
        Match.duration_seconds.is_not(None),
        Match.review.has(),
    )


def _positive_or_none(value: int | None) -> int | None:
    """Placeholder zeros from older builds mean "unknown", not a real id."""
    return value if value is not None and value > 0 else None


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


_UNAVAILABLE_TIMELINE_METRICS = ["damage_to_champions", "vision_score", "items"]


def _non_negative_or_none(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _parse_timeline_frames(raw_frames: object) -> list[TimelineFrame]:
    if not isinstance(raw_frames, list):
        return []
    frames: list[TimelineFrame] = []
    for row in raw_frames:
        if not isinstance(row, dict):
            continue
        try:
            frames.append(TimelineFrame.model_validate(row))
        except ValidationError:
            continue
    frames.sort(key=lambda frame: frame.timestamp_ms)
    return frames


def _timeline_duration_seconds(frames: list[TimelineFrame]) -> float:
    timestamps = [frame.timestamp_ms for frame in frames]
    timestamps.extend(event.timestamp_ms for frame in frames for event in frame.events)
    return round(max(timestamps, default=0) / 1000, 3)


def _map_participants_to_timeline(
    participants: list[dict[str, object]], frames: list[TimelineFrame]
) -> dict[int, int]:
    """Join stored review rows to timeline participant IDs.

    New snapshots carry ``participant_id`` directly. Legacy snapshots built
    before that field existed are matched only when the post-game gold/CS
    totals identify exactly one participant in the final timeline frame;
    ambiguous rows stay unmapped instead of being guessed.
    """
    timeline_ids = {
        participant.participant_id for frame in frames for participant in frame.participants
    }
    mapping: dict[int, int] = {}
    used: set[int] = set()
    unresolved: list[int] = []
    for index, row in enumerate(participants):
        participant_id = _positive_or_none(row.get("participant_id"))
        if (
            participant_id is not None
            and participant_id in timeline_ids
            and participant_id not in used
        ):
            mapping[index] = participant_id
            used.add(participant_id)
        else:
            unresolved.append(index)
    if not unresolved or not frames:
        return mapping

    final_participants = {p.participant_id: p for p in frames[-1].participants}
    for index in unresolved:
        row = participants[index]
        gold_earned = _positive_or_none(row.get("gold_earned"))
        cs = _non_negative_or_none(row.get("cs"))
        if gold_earned is None or cs is None:
            continue
        candidates: list[int] = []
        for participant_id in sorted(timeline_ids - used):
            frame_participant = final_participants.get(participant_id)
            if frame_participant is None or frame_participant.total_gold is None:
                continue
            if (
                frame_participant.minions_killed is None
                or frame_participant.jungle_minions_killed is None
            ):
                continue
            if (
                frame_participant.total_gold == gold_earned
                and frame_participant.minions_killed + frame_participant.jungle_minions_killed == cs
            ):
                candidates.append(participant_id)
        if len(candidates) == 1 and candidates[0] not in used:
            mapping[index] = candidates[0]
            used.add(candidates[0])
    return mapping


def _timeline_event_lane(value: str | None) -> str | None:
    lane = (value or "").upper()
    if lane in {"BOTTOM_LANE", "BOT_LANE"}:
        return "BOTTOM"
    return normalize_position(lane.removesuffix("_LANE"))


def _timeline_metrics(
    frames: list[TimelineFrame],
    participant_id: int,
    team_id: int | None,
    team_position: str | None,
) -> dict[str, list[TimelineMetricPoint]]:
    events = sorted(
        (event for frame in frames for event in frame.events),
        key=lambda event: event.timestamp_ms,
    )
    available_event_types = {event.type for event in events}
    counters = {
        "kills": 0,
        "deaths": 0,
        "assists": 0,
        "wards_placed": 0,
        "plates_destroyed": 0,
        "outer_towers_destroyed": 0,
    }
    lane_position = normalize_position(team_position)
    if lane_position == "SUPPORT":
        lane_position = "BOTTOM"
    metrics: dict[str, list[TimelineMetricPoint]] = {
        "gold": [],
        "current_gold": [],
        "xp": [],
        "level": [],
        "cs": [],
        "kills": [],
        "deaths": [],
        "assists": [],
        "wards_placed": [],
        "plates_destroyed": [],
        "outer_towers_destroyed": [],
    }
    event_index = 0
    for frame in frames:
        while event_index < len(events) and events[event_index].timestamp_ms <= frame.timestamp_ms:
            event = events[event_index]
            if event.type == "CHAMPION_KILL":
                if event.killer_id == participant_id:
                    counters["kills"] += 1
                if event.victim_id == participant_id:
                    counters["deaths"] += 1
                if participant_id in event.assisting_ids:
                    counters["assists"] += 1
            elif event.type == "WARD_PLACED" and event.participant_id == participant_id:
                counters["wards_placed"] += 1
            elif (
                event.type == "TURRET_PLATE_DESTROYED"
                and event.team_id == team_id
                and _timeline_event_lane(event.lane_type) == lane_position
            ):
                counters["plates_destroyed"] += 1
            elif (
                event.type == "BUILDING_KILL"
                and event.team_id == team_id
                and event.building_type == "TOWER_BUILDING"
                and event.tower_type == "OUTER_TURRET"
                and _timeline_event_lane(event.lane_type) == lane_position
            ):
                counters["outer_towers_destroyed"] += 1
            event_index += 1

        frame_participant = next(
            (p for p in frame.participants if p.participant_id == participant_id), None
        )
        time_seconds = round(frame.timestamp_ms / 1000, 3)
        cs: int | None = None
        if (
            frame_participant is not None
            and frame_participant.minions_killed is not None
            and frame_participant.jungle_minions_killed is not None
        ):
            cs = frame_participant.minions_killed + frame_participant.jungle_minions_killed
        values = {
            "gold": frame_participant.total_gold if frame_participant is not None else None,
            "current_gold": (
                frame_participant.current_gold if frame_participant is not None else None
            ),
            "xp": frame_participant.xp if frame_participant is not None else None,
            "level": frame_participant.level if frame_participant is not None else None,
            "cs": cs,
            "kills": counters["kills"],
            "deaths": counters["deaths"],
            "assists": counters["assists"],
            "wards_placed": counters["wards_placed"],
            "plates_destroyed": (
                counters["plates_destroyed"]
                if "TURRET_PLATE_DESTROYED" in available_event_types
                else None
            ),
            "outer_towers_destroyed": (
                counters["outer_towers_destroyed"]
                if "BUILDING_KILL" in available_event_types
                else None
            ),
        }
        for metric, value in values.items():
            metrics[metric].append(TimelineMetricPoint(time_seconds=time_seconds, value=value))
    return metrics


def _build_timeline_series(
    row: dict[str, object], participant_id: int, frames: list[TimelineFrame]
) -> TimelineParticipantSeries:
    return TimelineParticipantSeries(
        participant_id=participant_id,
        team_id=_integer_or_none(row.get("team_id")),
        team_position=normalize_position(row.get("team_position")),
        champion_id=_positive_or_none(row.get("champion_id")),
        is_user=row.get("is_user") is True,
        metrics=_timeline_metrics(
            frames,
            participant_id,
            _integer_or_none(row.get("team_id")),
            normalize_position(row.get("team_position")),
        ),
    )


def _integer_or_none(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _most_recent_accepted_swap(match: Match) -> SwapRequest | None:
    accepted = [request for request in match.swap_requests if request.accepted is True]
    if not accepted:
        return None
    return max(accepted, key=lambda request: request.id or 0)


def _most_recent_rejected_swap(match: Match) -> SwapRequest | None:
    rejected = [request for request in match.swap_requests if request.accepted is False]
    if not rejected:
        return None
    return max(rejected, key=lambda request: request.id or 0)


def _resolve_swap_partner(
    participants: list[dict[str, object]],
    user_row: dict[str, object],
    swap: SwapRequest,
) -> dict[str, object] | None:
    """Find the teammate who swapped with the user.

    Incoming requests name the requester's position directly. Outgoing
    requests identify the counterpart by their authoritative post-game
    champion, because the requester was the user themselves.
    """
    user_team_id = user_row.get("team_id")
    if user_team_id is None:
        return None
    teammates = [
        row
        for row in participants
        if row.get("is_user") is not True and row.get("team_id") == user_team_id
    ]
    direction = swap.review.request_direction if swap.review is not None else None
    requester_position = normalize_position(swap.requester_position)
    counterpart_champion_id = _positive_or_none(swap.opponent_champion_id)

    if direction in {"incoming", None} and requester_position is not None:
        user_position = normalize_position(user_row.get("team_position"))
        if direction == "incoming" or requester_position != user_position:
            partner = next(
                (
                    row
                    for row in teammates
                    if normalize_position(row.get("team_position")) == requester_position
                ),
                None,
            )
            if partner is not None:
                return partner
    if counterpart_champion_id is not None:
        return next(
            (
                row
                for row in teammates
                if _positive_or_none(row.get("champion_id")) == counterpart_champion_id
            ),
            None,
        )
    return None


class MatchService:
    """Read queries backing the Match History table."""

    def __init__(self, session: Session, *, user_puuid: str | None) -> None:
        self._session = session
        self._user_puuid = user_puuid

    def list_matches(self, params: MatchesListPayload) -> MatchPage:
        session = self._session
        stmt = select(Match).where(_finished_match_condition())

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
        participants = snapshot.participants if snapshot is not None else []
        user_participant = next(
            (row for row in participants if isinstance(row, dict) and row.get("is_user")),
            None,
        )
        user_champion = _positive_or_none(
            user_participant.get("champion_id") if user_participant is not None else None
        ) or _positive_or_none(snapshot.user_champion_id if snapshot is not None else None)
        user_team = (
            snapshot.user_team_id
            if snapshot is not None and snapshot.user_team_id is not None
            else user_participant.get("team_id")
            if user_participant is not None
            else None
        )
        swaps: list[MatchReviewSwap] = []
        for request in match.swap_requests:
            direction = request.review.request_direction if request.review is not None else None
            user_position = normalize_position(
                request.review.user_position if request.review is not None else None
            )
            requester_position = normalize_position(request.requester_position)
            champion_id = _positive_or_none(request.champion_id) or user_champion
            counterpart_champion_id = _positive_or_none(request.opponent_champion_id)
            if direction == "incoming":
                counterpart = next(
                    (
                        row
                        for row in participants
                        if isinstance(row, dict)
                        and not row.get("is_user")
                        and row.get("team_id") == user_team
                        and normalize_position(row.get("team_position")) == requester_position
                    ),
                    None,
                )
                if counterpart is not None:
                    # The final participant snapshot is authoritative. Older
                    # collector versions could save the user's champion here
                    # after the LCU exchanged cell IDs on an accepted swap.
                    counterpart_champion_id = _positive_or_none(counterpart.get("champion_id")) or (
                        counterpart_champion_id
                    )
            swaps.append(
                MatchReviewSwap(
                    request_direction=direction,
                    user_position=user_position,
                    requester_position=requester_position,
                    user_original_pick_order=_positive_or_none(request.user_original_pick_order),
                    requester_original_pick_order=_positive_or_none(
                        request.requester_original_pick_order
                    ),
                    user_final_pick_order=_positive_or_none(request.user_final_pick_order),
                    requester_final_pick_order=_positive_or_none(
                        request.requester_final_pick_order
                    ),
                    user_champion_id=champion_id,
                    counterpart_champion_id=counterpart_champion_id,
                    accepted=request.accepted,
                    created_at=request.created_at,
                )
            )
        return MatchReview(
            match_id=match.id,
            riot_match_id=match.riot_match_id,
            started_at=match.started_at,
            ended_at=match.ended_at,
            duration_seconds=match.duration_seconds,
            queue_id=match.queue_id,
            game_mode=match.game_mode,
            patch_version=(match.context.patch_version if match.context is not None else None),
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
            draft_picks=[
                MatchReviewDraftPick(
                    team_side=pick.team_side,
                    phase_order=pick.phase_order,
                    slot_in_phase=pick.slot_in_phase,
                    champion_id=pick.champion_id,
                    position_at_pick=normalize_position(pick.position_at_pick),
                    final_position=normalize_position(pick.final_position),
                )
                for pick in sorted(
                    match.draft_picks,
                    key=lambda row: (row.phase_order, row.slot_in_phase, row.id),
                )
            ],
            swap_requests=swaps,
            timeline=self._timeline_analysis(
                match,
                [row for row in participants if isinstance(row, dict)],
            ),
        )

    def _timeline_analysis(
        self,
        match: Match,
        participants: list[dict[str, object]],
    ) -> MatchTimelineAnalysis | None:
        timeline = match.timeline
        if timeline is None:
            return None
        frames = _parse_timeline_frames(timeline.frames)
        if not frames:
            return None
        event_types = {event.type for frame in frames for event in frame.events}
        unavailable_metrics = list(_UNAVAILABLE_TIMELINE_METRICS)
        if "TURRET_PLATE_DESTROYED" not in event_types:
            unavailable_metrics.append("plates_destroyed")
        if "BUILDING_KILL" not in event_types:
            unavailable_metrics.append("outer_towers_destroyed")

        mapping = _map_participants_to_timeline(participants, frames)
        user_index = next(
            (index for index, row in enumerate(participants) if row.get("is_user") is True),
            None,
        )
        user_row = participants[user_index] if user_index is not None else None
        notice: str | None = None
        partner_series: TimelineParticipantSeries | None = None
        target_series: TimelineParticipantSeries | None = None
        swap = _most_recent_accepted_swap(match) or _most_recent_rejected_swap(match)
        partner: dict[str, object] | None = None
        direction: str | None = None
        if swap is None:
            notice = "no_accepted_swap"
        else:
            direction = swap.review.request_direction if swap.review is not None else None
            if user_row is None:
                notice = "participant_mapping_unresolved"
            else:
                partner = _resolve_swap_partner(participants, user_row, swap)
                partner_position = (
                    normalize_position(partner.get("team_position"))
                    if partner is not None
                    else None
                )
                if partner is None or partner_position is None or user_row.get("team_id") is None:
                    notice = "swap_partner_unresolved"
                else:
                    partner_index = next(
                        (index for index, row in enumerate(participants) if row is partner),
                        None,
                    )
                    target_index = next(
                        (
                            index
                            for index, row in enumerate(participants)
                            if row is not partner
                            and row.get("team_id") is not None
                            and row.get("team_id") != user_row.get("team_id")
                            and normalize_position(row.get("team_position")) == partner_position
                        ),
                        None,
                    )
                    partner_participant_id = (
                        mapping.get(partner_index) if partner_index is not None else None
                    )
                    if partner_participant_id is None:
                        notice = "participant_mapping_unresolved"
                    else:
                        partner_series = _build_timeline_series(
                            partner, partner_participant_id, frames
                        )
                    if target_index is None:
                        notice = "opponent_not_found"
                    else:
                        target_participant_id = mapping.get(target_index)
                        if target_participant_id is None:
                            notice = "participant_mapping_unresolved"
                        else:
                            target_series = _build_timeline_series(
                                participants[target_index], target_participant_id, frames
                            )
        if partner_series is None and notice is None:
            notice = "participant_mapping_unresolved"

        return MatchTimelineAnalysis(
            duration_seconds=_timeline_duration_seconds(frames),
            swap_partner=partner_series,
            comparison_target=target_series,
            swap_direction=(
                direction if direction in {"incoming", "outgoing"} else None  # type: ignore[arg-type]
            ),
            swap_accepted=swap.accepted if swap is not None else None,
            swap_partner_position=(
                normalize_position(partner.get("team_position")) if partner is not None else None
            ),
            swap_partner_champion_id=(
                _positive_or_none(partner.get("champion_id")) if partner is not None else None
            ),
            unavailable_metrics=unavailable_metrics,
            notice=notice,  # type: ignore[arg-type]
        )

    def recent_matches(self, limit: int = 5) -> list[RecentMatch]:
        rows = self._session.execute(
            select(Match)
            .where(_finished_match_condition())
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
