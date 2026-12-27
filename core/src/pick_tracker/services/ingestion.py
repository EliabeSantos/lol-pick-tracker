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

from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pick_tracker.database.models import (
    Match,
    MatchContextSnapshot,
    MatchDraftPick,
    MatchReviewSnapshot,
    MatchTimelineSnapshot,
    Player,
    SwapRequest,
    SwapRequestReview,
    utc_now,
)
from pick_tracker.domain.events import (
    CoreEvent,
    DraftPicksRecorded,
    MatchCompleted,
    MatchDiscarded,
    MatchDiscovered,
    MatchReviewRecorded,
    MatchTimelineRecorded,
    ReviewParticipant,
    SwapRequestDetected,
    SwapRequestResolved,
)
from pick_tracker.domain.positions import normalize_position
from pick_tracker.domain.rules import REMAKE_MAX_DURATION_SECONDS

__all__ = [
    "EventIngestor",
    "backfill_stored_draft_pick_positions",
    "matches_missing_review_game_ids",
    "matches_missing_timeline_game_ids",
    "matches_needing_recovery_game_ids",
    "purge_abandoned_lcu_matches",
    "purge_remake_matches",
    "sanitize_legacy_swaps",
]

logger = logging.getLogger(__name__)


def purge_remake_matches(session: Session) -> int:
    """Delete legacy remake rows (very short games) and their child records."""
    matches = session.scalars(
        select(Match).where(
            Match.duration_seconds.is_not(None),
            Match.duration_seconds < REMAKE_MAX_DURATION_SECONDS,
        )
    ).all()
    for match in matches:
        session.delete(match)
    if matches:
        session.flush()
    return len(matches)


def purge_abandoned_lcu_matches(
    session: Session, *, preserve_riot_match_id: str | None = None
) -> int:
    """Delete provisional LCU rows left behind by unconsummated drafts.

    Older builds persisted swap requests as soon as champion select started,
    so dodges, cancels and closed clients left hidden ``LCU-*`` rows and their
    swap children in the database. Finished matches always carry a result,
    duration, end time or review and are never touched. The game currently
    open in the client (if any) is preserved so restarting the app mid-game
    keeps the swaps already collected for it.
    """
    conditions = [
        Match.riot_match_id.like("LCU-%"),
        Match.ended_at.is_(None),
        Match.player_win.is_(None),
        Match.duration_seconds.is_(None),
        ~Match.review.has(),
    ]
    if preserve_riot_match_id:
        conditions.append(Match.riot_match_id != preserve_riot_match_id)
    matches = session.scalars(select(Match).where(*conditions)).all()
    for match in matches:
        session.delete(match)
    if matches:
        session.flush()
    return len(matches)


def matches_missing_review_game_ids(session: Session, *, limit: int = 20) -> list[str]:
    """LCU game IDs of finished tracked matches still lacking a review.

    Lets the collector retroactively recover scoreboards from the local
    League history after an update/restart, instead of leaving old rows with
    a result but no post-game statistics.
    """
    rows = session.scalars(
        select(Match.riot_match_id)
        .where(
            Match.riot_match_id.like("LCU-%"),
            ~Match.review.has(),
            or_(
                Match.ended_at.is_not(None),
                Match.player_win.is_not(None),
                Match.duration_seconds.is_not(None),
            ),
        )
        .order_by(Match.started_at.desc().nullslast(), Match.id.desc())
        .limit(limit)
    ).all()
    game_ids: list[str] = []
    for riot_match_id in rows:
        game_id = riot_match_id[4:].strip()
        if game_id and game_id not in game_ids:
            game_ids.append(game_id)
    return game_ids


def matches_missing_timeline_game_ids(session: Session, *, limit: int = 20) -> list[str]:
    """LCU game IDs of reviewed matches whose timeline was not captured yet.

    Allows the collector to backfill stored reviews after an update/restart
    without changing the separate review-recovery queue.
    """
    rows = session.scalars(
        select(Match.riot_match_id)
        .where(
            Match.riot_match_id.like("LCU-%"),
            Match.review.has(),
            ~Match.timeline.has(),
        )
        .order_by(Match.started_at.desc().nullslast(), Match.id.desc())
        .limit(limit)
    ).all()
    game_ids: list[str] = []
    for riot_match_id in rows:
        game_id = riot_match_id[4:].strip()
        if game_id and game_id not in game_ids:
            game_ids.append(game_id)
    return game_ids


def _review_participants_incomplete(participants: object) -> bool:
    """Whether a stored scoreboard only holds a partial (e.g. local-only) team."""
    if not isinstance(participants, list):
        return True
    rows = [row for row in participants if isinstance(row, dict)]
    if len(rows) < 2:
        return True
    team_ids = {row.get("team_id") for row in rows if row.get("team_id") is not None}
    return len(team_ids) < 2


def matches_needing_recovery_game_ids(session: Session, *, limit: int = 20) -> list[str]:
    """Finished LCU matches missing a review or carrying a partial scoreboard.

    The match-history list endpoint can expose only the local participant;
    matches recovered from such an entry used to be stored as a completed
    review with a single player (and therefore no final positions for the
    other draft picks). They are queued again so the single-game endpoint
    can replace the snapshot with the complete scoreboard.
    """
    stmt = (
        select(Match.riot_match_id, MatchReviewSnapshot.participants)
        .outerjoin(MatchReviewSnapshot, MatchReviewSnapshot.match_id == Match.id)
        .where(
            Match.riot_match_id.like("LCU-%"),
            or_(
                Match.ended_at.is_not(None),
                Match.player_win.is_not(None),
                Match.duration_seconds.is_not(None),
                MatchReviewSnapshot.match_id.is_not(None),
            ),
        )
        .order_by(Match.started_at.desc().nullslast(), Match.id.desc())
    )
    game_ids: list[str] = []
    for riot_match_id, participants in session.execute(stmt):
        if participants is not None and not _review_participants_incomplete(participants):
            continue
        game_id = riot_match_id[4:].strip()
        if game_id and game_id not in game_ids:
            game_ids.append(game_id)
        if len(game_ids) >= limit:
            break
    return game_ids


def _snapshot_review_participants(
    snapshot: MatchReviewSnapshot | None,
) -> list[ReviewParticipant]:
    if snapshot is None or not isinstance(snapshot.participants, list):
        return []
    participants: list[ReviewParticipant] = []
    for row in snapshot.participants:
        if not isinstance(row, dict):
            continue
        try:
            participants.append(ReviewParticipant.model_validate(row))
        except ValidationError:
            continue
    return participants


def _apply_draft_pick_positions(match: Match, participants: list[ReviewParticipant]) -> None:
    """Attach post-game lane positions to the champions in draft order."""
    user = next((row for row in participants if row.is_user), None)
    if user is None or user.team_id is None:
        return
    enemy_team_ids = {
        row.team_id
        for row in participants
        if row.team_id is not None and row.team_id != user.team_id
    }
    for pick in match.draft_picks:
        team_ids = {user.team_id} if pick.team_side == "ally" else enemy_team_ids
        participant = next(
            (
                row
                for row in participants
                if row.team_id in team_ids
                and row.champion_id == pick.champion_id
                and row.team_position
            ),
            None,
        )
        if participant is not None:
            pick.final_position = normalize_position(participant.team_position)


def backfill_stored_draft_pick_positions(session: Session) -> int:
    """Fill stored draft-pick positions from already saved review snapshots."""
    changed = 0
    matches = session.scalars(select(Match).where(Match.draft_picks.any())).all()
    for match in matches:
        snapshot = match.review
        if snapshot is None or not match.draft_picks:
            continue
        participants = _snapshot_review_participants(snapshot)
        if not participants:
            continue
        before = {pick.id: pick.final_position for pick in match.draft_picks}
        _apply_draft_pick_positions(match, participants)
        changed += sum(1 for pick in match.draft_picks if pick.final_position != before[pick.id])
    if changed:
        session.flush()
    return changed


def _positive_champion(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _counterpart_champion_from_snapshot(swap: SwapRequest) -> int | None:
    """Authoritative teammate champion for an incoming request, if reviewed."""
    match = swap.match
    snapshot = match.review if match is not None else None
    review = swap.review
    if (
        snapshot is None
        or review is None
        or review.request_direction != "incoming"
        or swap.requester_position is None
    ):
        return None
    requester_position = normalize_position(swap.requester_position)
    user_team_id = snapshot.user_team_id
    for row in snapshot.participants or []:
        if not isinstance(row, dict) or row.get("is_user"):
            continue
        if user_team_id is not None and row.get("team_id") != user_team_id:
            continue
        if normalize_position(row.get("team_position")) != requester_position:
            continue
        return _positive_champion(row.get("champion_id"))
    return None


def sanitize_legacy_swaps(session: Session) -> int:
    """Replace placeholder zeros and raw LCU spellings from older builds.

    Also repairs stale swap champions from already stored post-game review
    snapshots (older collectors could attribute the requester champion to the
    local player's cell after LCU exchanged cell IDs on an accepted swap).
    """
    changed = 0
    swap_fields = (
        "user_original_pick_order",
        "requester_original_pick_order",
        "user_final_pick_order",
        "requester_final_pick_order",
        "champion_id",
        "opponent_champion_id",
    )
    for swap in session.scalars(select(SwapRequest)).all():
        for field in swap_fields:
            value = getattr(swap, field)
            if value is not None and value <= 0:
                setattr(swap, field, None)
                changed += 1
        if swap.requester_position is not None:
            normalized = normalize_position(swap.requester_position)
            if normalized != swap.requester_position:
                swap.requester_position = normalized
                changed += 1
        snapshot = swap.match.review if swap.match is not None else None
        user_champion_id = _positive_champion(
            snapshot.user_champion_id if snapshot is not None else None
        )
        if user_champion_id is not None and swap.champion_id != user_champion_id:
            swap.champion_id = user_champion_id
            changed += 1
        counterpart_champion_id = _counterpart_champion_from_snapshot(swap)
        if (
            counterpart_champion_id is not None
            and swap.opponent_champion_id != counterpart_champion_id
        ):
            swap.opponent_champion_id = counterpart_champion_id
            changed += 1
    for review in session.scalars(select(SwapRequestReview)).all():
        if review.user_position is not None:
            normalized = normalize_position(review.user_position)
            if normalized != review.user_position:
                review.user_position = normalized
                changed += 1
    if changed:
        session.flush()
    return changed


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
            case MatchDiscarded():
                self._match_discarded(event)
            case MatchReviewRecorded():
                self._match_reviewed(event)
            case MatchTimelineRecorded():
                self._match_timeline_recorded(event)
            case DraftPicksRecorded():
                self._draft_picks_recorded(event)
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

    def _match_discarded(self, event: MatchDiscarded) -> None:
        """Remove a match entirely (remake/abort): history, swaps and stats."""
        match = self._session.scalar(
            select(Match).where(Match.riot_match_id == event.riot_match_id)
        )
        if match is not None:
            self._session.delete(match)
            self._session.flush()
            logger.info("discarded match", extra={"riot_match_id": event.riot_match_id})
        else:
            logger.debug(
                "discarded event for untracked match", extra={"riot_match_id": event.riot_match_id}
            )

    def _draft_picks_recorded(self, event: DraftPicksRecorded) -> None:
        """Upsert the completed champion picks for a consummated draft."""
        match = self._get_or_create_match(event.riot_match_id)
        existing_picks = {pick.action_key: pick for pick in match.draft_picks}
        for selection in event.picks:
            pick = existing_picks.get(selection.action_key)
            if pick is None:
                pick = MatchDraftPick(
                    action_key=selection.action_key,
                    team_side=selection.team_side,
                    phase_order=selection.phase_order,
                    slot_in_phase=selection.slot_in_phase,
                    cell_id=selection.cell_id,
                    champion_id=selection.champion_id,
                    position_at_pick=normalize_position(selection.position_at_pick),
                )
                match.draft_picks.append(pick)
                existing_picks[selection.action_key] = pick
                continue
            pick.team_side = selection.team_side
            pick.phase_order = selection.phase_order
            pick.slot_in_phase = selection.slot_in_phase
            pick.cell_id = selection.cell_id
            pick.champion_id = selection.champion_id
            pick.position_at_pick = normalize_position(selection.position_at_pick)
        if match.review is not None:
            participants = _snapshot_review_participants(match.review)
            if participants:
                _apply_draft_pick_positions(match, participants)

    def _match_reviewed(self, event: MatchReviewRecorded) -> None:
        match = self._get_or_create_match(event.riot_match_id)
        if event.queue_id is not None:
            match.queue_id = event.queue_id
        if event.game_mode is not None:
            match.game_mode = event.game_mode
        if event.patch_version is not None:
            if match.context is None:
                match.context = MatchContextSnapshot(patch_version=event.patch_version)
            else:
                match.context.patch_version = event.patch_version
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
        self._backfill_swap_champions(match, event.participants, snapshot.user_champion_id)
        _apply_draft_pick_positions(match, event.participants)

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

    def _match_timeline_recorded(self, event: MatchTimelineRecorded) -> None:
        match = self._get_or_create_match(event.riot_match_id)
        snapshot = match.timeline
        if snapshot is None:
            snapshot = MatchTimelineSnapshot(match=match, frames=[])
            self._session.add(snapshot)
        snapshot.frames = [frame.model_dump(mode="json") for frame in event.frames]
        snapshot.captured_at = utc_now()

    def _backfill_swap_champions(
        self,
        match: Match,
        participants: list[ReviewParticipant],
        user_champion_id: int | None,
    ) -> None:
        """Sync swap champions with the authoritative post-game participants.

        The review snapshot wins over values captured during champion select:
        older collectors could store the requester champion from the wrong
        cell after LCU exchanged cell IDs on an accepted pick-order swap.
        """
        if not match.swap_requests:
            return
        user = next((row for row in participants if row.is_user), None)
        for request in match.swap_requests:
            if user_champion_id and user_champion_id > 0:
                request.champion_id = user_champion_id
            if (
                user is not None
                and request.review is not None
                and request.review.request_direction == "incoming"
                and request.requester_position is not None
            ):
                requester_position = normalize_position(request.requester_position)
                counterpart = next(
                    (
                        row
                        for row in participants
                        if not row.is_user
                        and row.team_id == user.team_id
                        and normalize_position(row.team_position) == requester_position
                    ),
                    None,
                )
                if counterpart is not None and counterpart.champion_id > 0:
                    request.opponent_champion_id = counterpart.champion_id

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
        if event.user_champion_id is not None:
            pending.champion_id = event.user_champion_id
        if event.counterpart_champion_id is not None:
            pending.opponent_champion_id = event.counterpart_champion_id
