"""Event ingestion: collectors -> typed events -> database records."""

from __future__ import annotations

import pytest

from pick_tracker.collectors import MockCollector, create_collector
from pick_tracker.database import session_scope
from pick_tracker.database.models import (
    Match,
    MatchDraftPick,
    MatchReviewSnapshot,
    MatchTimelineSnapshot,
    SwapRequest,
    SwapRequestReview,
)
from pick_tracker.domain.events import (
    DraftPickSelection,
    DraftPicksRecorded,
    MatchCompleted,
    MatchDiscarded,
    MatchDiscovered,
    MatchReviewRecorded,
    MatchTimelineRecorded,
    ReviewParticipant,
    SwapRequestDetected,
    SwapRequestResolved,
    TimelineEvent,
    TimelineFrame,
    TimelineParticipantFrame,
)
from pick_tracker.services.ingestion import (
    EventIngestor,
    backfill_stored_draft_pick_positions,
    matches_missing_review_game_ids,
    matches_missing_timeline_game_ids,
    matches_needing_recovery_game_ids,
    purge_abandoned_lcu_matches,
    purge_remake_matches,
    sanitize_legacy_swaps,
)
from pick_tracker.services.stats import StatsService
from tests.conftest import add_swap, make_match


class TestEventIngestor:
    def test_match_discovered_creates_row(self, session):
        EventIngestor(session).handle(
            MatchDiscovered(type="match.discovered", riot_match_id="EUW1-1", queue_id=420)
        )
        session.flush()
        match = session.query(Match).one()
        assert match.riot_match_id == "EUW1-1"
        assert match.queue_id == 420
        assert match.player_win is None

    def test_duplicate_match_discovered_is_ignored(self, session):
        ingestor = EventIngestor(session)
        for _ in range(3):
            ingestor.handle(MatchDiscovered(type="match.discovered", riot_match_id="EUW1-dup"))
        session.flush()
        assert session.query(Match).count() == 1

    def test_match_completed_updates_result(self, session):
        ingestor = EventIngestor(session)
        ingestor.handle(MatchDiscovered(type="match.discovered", riot_match_id="EUW1-c"))
        ingestor.handle(
            MatchCompleted(
                type="match.completed",
                riot_match_id="EUW1-c",
                player_win=True,
                duration_seconds=1500,
            )
        )
        session.flush()
        match = session.query(Match).one()
        assert match.player_win is True
        assert match.duration_seconds == 1500
        assert session.query(Match).count() == 1

    def test_draft_picks_are_upserted_and_matched_to_final_positions(self, session):
        picks = [
            DraftPickSelection(
                action_key="id:101",
                team_side="ally",
                phase_order=2,
                slot_in_phase=1,
                cell_id=4,
                champion_id=43,
                position_at_pick="utility",
            ),
            DraftPickSelection(
                action_key="id:102",
                team_side="enemy",
                phase_order=3,
                slot_in_phase=2,
                cell_id=9,
                champion_id=10,
                position_at_pick="top",
            ),
        ]
        draft_event = DraftPicksRecorded(
            type="draft.picks_recorded", riot_match_id="LCU-draft", picks=picks
        )
        ingestor = EventIngestor(session)
        ingestor.handle(draft_event)
        ingestor.handle(draft_event)  # repeated delivery does not duplicate actions
        ingestor.handle(
            MatchReviewRecorded(
                type="match.reviewed",
                riot_match_id="LCU-draft",
                player_win=True,
                participants=[
                    ReviewParticipant(
                        team_id=200, team_position="SUPPORT", champion_id=43, is_user=True, win=True
                    ),
                    ReviewParticipant(team_id=200, team_position="TOP", champion_id=11, win=True),
                    ReviewParticipant(team_id=100, team_position="TOP", champion_id=10, win=False),
                ],
            )
        )
        session.flush()

        saved = session.query(MatchDraftPick).order_by(MatchDraftPick.phase_order).all()
        assert len(saved) == 2
        assert saved[0].team_side == "ally"
        assert saved[0].position_at_pick == "SUPPORT"
        assert saved[0].final_position == "SUPPORT"
        assert saved[1].team_side == "enemy"
        assert saved[1].final_position == "TOP"

    def test_swap_detected_then_resolved(self, session):
        ingestor = EventIngestor(session)
        ingestor.handle(
            SwapRequestDetected(
                type="swap.requested",
                riot_match_id="EUW1-s",
                requester_position="TOP",
                user_original_pick_order=3,
                requester_original_pick_order=5,
                champion_id=64,
            )
        )
        session.flush()
        swap = session.query(SwapRequest).one()
        assert swap.accepted is None  # outcome still unknown

        ingestor.handle(
            SwapRequestResolved(
                type="swap.resolved",
                riot_match_id="EUW1-s",
                accepted=True,
                user_final_pick_order=5,
                requester_final_pick_order=3,
            )
        )
        session.flush()
        assert session.query(SwapRequest).count() == 1
        swap = session.query(SwapRequest).one()
        assert swap.accepted is True
        assert swap.user_final_pick_order == 5
        assert swap.requester_original_pick_order == 5

    def test_resolution_without_prior_request_creates_row(self, session):
        EventIngestor(session).handle(
            SwapRequestResolved(type="swap.resolved", riot_match_id="EUW1-r", accepted=False)
        )
        session.flush()
        swap = session.query(SwapRequest).one()
        assert swap.accepted is False
        assert swap.match.riot_match_id == "EUW1-r"

    def test_only_latest_pending_request_is_resolved(self, session):
        match = make_match(session, "EUW1-two")
        add_swap(session, match, accepted=None, requester_position="TOP")
        add_swap(session, match, accepted=None, requester_position="MID")
        EventIngestor(session).handle(
            SwapRequestResolved(type="swap.resolved", riot_match_id="EUW1-two", accepted=True)
        )
        session.flush()
        swaps = session.query(SwapRequest).order_by(SwapRequest.id).all()
        assert swaps[0].accepted is None
        assert swaps[1].accepted is True

    def test_match_discarded_removes_match_and_swap_requests(self, session):
        ingestor = EventIngestor(session)
        ingestor.handle(
            SwapRequestDetected(
                type="swap.requested",
                riot_match_id="LCU-remake",
                requester_position="TOP",
                champion_id=64,
            )
        )
        ingestor.handle(
            DraftPicksRecorded(
                type="draft.picks_recorded",
                riot_match_id="LCU-remake",
                picks=[
                    DraftPickSelection(
                        action_key="id:1",
                        team_side="ally",
                        phase_order=1,
                        slot_in_phase=1,
                        cell_id=0,
                        champion_id=64,
                    )
                ],
            )
        )
        ingestor.handle(
            SwapRequestResolved(type="swap.resolved", riot_match_id="LCU-remake", accepted=True)
        )
        assert session.query(SwapRequest).count() == 1
        assert session.query(MatchDraftPick).count() == 1

        ingestor.handle(MatchDiscarded(type="match.discarded", riot_match_id="LCU-remake"))
        session.flush()

        assert session.query(Match).count() == 0
        assert session.query(SwapRequest).count() == 0
        assert session.query(MatchDraftPick).count() == 0

    def test_match_discarded_is_a_noop_for_untracked_match(self, session):
        EventIngestor(session).handle(
            MatchDiscarded(type="match.discarded", riot_match_id="LCU-never-seen")
        )
        session.flush()
        assert session.query(Match).count() == 0

    def test_swap_resolution_fills_champions_that_were_unknown(self, session):
        ingestor = EventIngestor(session)
        ingestor.handle(
            SwapRequestDetected(
                type="swap.requested",
                riot_match_id="EUW1-champs",
                requester_position="SUPPORT",
                request_direction="outgoing",
                user_position="SUPPORT",
                user_original_pick_order=2,
            )
        )
        ingestor.handle(
            SwapRequestResolved(
                type="swap.resolved",
                riot_match_id="EUW1-champs",
                accepted=True,
                user_final_pick_order=3,
                requester_final_pick_order=3,
                user_champion_id=43,
                counterpart_champion_id=131,
            )
        )
        session.flush()
        swap = session.query(SwapRequest).one()
        assert swap.champion_id == 43
        assert swap.opponent_champion_id == 131

    def test_review_backfills_missing_swap_champions(self, session):
        ingestor = EventIngestor(session)
        ingestor.handle(
            SwapRequestDetected(
                type="swap.requested",
                riot_match_id="LCU-backfill",
                requester_position="MID",
                request_direction="incoming",
                user_position="SUPPORT",
            )
        )
        ingestor.handle(
            MatchReviewRecorded(
                type="match.reviewed",
                riot_match_id="LCU-backfill",
                player_win=True,
                participants=[
                    ReviewParticipant(
                        team_id=200, team_position="SUPPORT", champion_id=43, is_user=True, win=True
                    ),
                    ReviewParticipant(team_id=200, team_position="MID", champion_id=131, win=True),
                    ReviewParticipant(team_id=100, team_position="MID", champion_id=103, win=False),
                ],
            )
        )
        session.flush()
        swap = session.query(SwapRequest).one()
        assert swap.champion_id == 43
        assert swap.opponent_champion_id == 131  # teammate, not the enemy MID

    def test_review_overwrites_stale_incoming_counterpart_champion(self, session):
        ingestor = EventIngestor(session)
        ingestor.handle(
            SwapRequestDetected(
                type="swap.requested",
                riot_match_id="LCU-22",
                requester_position="TOP",
                request_direction="incoming",
                user_position="SUPPORT",
                user_original_pick_order=9,
                requester_original_pick_order=1,
                champion_id=43,
                counterpart_champion_id=43,  # stale: requester cell now held user
            )
        )
        ingestor.handle(
            MatchReviewRecorded(
                type="match.reviewed",
                riot_match_id="LCU-22",
                player_win=False,
                participants=[
                    ReviewParticipant(
                        team_id=200,
                        team_position="SUPPORT",
                        champion_id=43,
                        is_user=True,
                        win=False,
                    ),
                    ReviewParticipant(team_id=200, team_position="TOP", champion_id=10, win=False),
                    ReviewParticipant(team_id=100, team_position="TOP", champion_id=103, win=True),
                ],
            )
        )
        session.flush()
        swap = session.query(SwapRequest).one()
        assert swap.champion_id == 43
        assert swap.opponent_champion_id == 10

    def test_sanitize_repairs_stale_swap_champions_from_review_snapshot(self, session):
        match = make_match(session, "LCU-22", player_win=False)
        swap = add_swap(
            session,
            match,
            accepted=True,
            requester_position="TOP",
            user_final_pick_order=1,
            requester_final_pick_order=9,
            champion_id=43,
            opponent_champion_id=43,
        )
        swap.review = SwapRequestReview(request_direction="incoming", user_position="SUPPORT")
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                user_champion_id=43,
                user_position="SUPPORT",
                user_team_id=200,
                participants=[
                    {
                        "team_id": 200,
                        "team_position": "SUPPORT",
                        "champion_id": 43,
                        "is_user": True,
                    },
                    {"team_id": 200, "team_position": "TOP", "champion_id": 10, "is_user": False},
                    {"team_id": 100, "team_position": "TOP", "champion_id": 103, "is_user": False},
                ],
                teams=[],
            )
        )
        session.flush()

        changed = sanitize_legacy_swaps(session)
        session.flush()

        assert changed == 1
        assert swap.champion_id == 43
        assert swap.opponent_champion_id == 10

    def test_sanitize_legacy_swaps_normalizes_placeholder_zeros(self, session):
        match = make_match(session, "EUW1-legacy")
        swap = add_swap(
            session,
            match,
            accepted=True,
            requester_position="utility",
            user_original_pick_order=0,
            requester_original_pick_order=0,
            user_final_pick_order=0,
            requester_final_pick_order=0,
            champion_id=0,
            opponent_champion_id=0,
        )
        swap.review = SwapRequestReview(request_direction="outgoing", user_position="utility")
        session.flush()

        changed = sanitize_legacy_swaps(session)
        session.flush()

        assert changed == 8
        assert swap.requester_position == "SUPPORT"
        assert swap.review.user_position == "SUPPORT"
        assert swap.user_original_pick_order is None
        assert swap.requester_original_pick_order is None
        assert swap.user_final_pick_order is None
        assert swap.requester_final_pick_order is None
        assert swap.champion_id is None
        assert swap.opponent_champion_id is None

    def test_purge_abandoned_lcu_matches_removes_only_unfinished(self, session):
        abandoned = make_match(session, "LCU-dodged", player_win=None)
        add_swap(session, abandoned, accepted=None, requester_position="SUPPORT")
        make_match(session, "EUW1-pending", player_win=None)
        finished = make_match(session, "LCU-finished", player_win=True)
        add_swap(session, finished, accepted=True, requester_position="TOP")
        reviewed = make_match(session, "LCU-reviewed", player_win=None)
        session.add(MatchReviewSnapshot(match_id=reviewed.id, participants=[], teams=[]))
        session.flush()

        removed = purge_abandoned_lcu_matches(session)
        session.flush()

        assert removed == 1
        remaining = {match.riot_match_id for match in session.query(Match).all()}
        assert remaining == {"EUW1-pending", "LCU-finished", "LCU-reviewed"}
        assert session.query(SwapRequest).count() == 1
        assert session.query(SwapRequest).one().match_id == finished.id

    def test_purge_abandoned_lcu_matches_preserves_active_game(self, session):
        active = make_match(session, "LCU-333", player_win=None)
        add_swap(session, active, accepted=True, requester_position="SUPPORT")
        dodged = make_match(session, "LCU-222", player_win=None)
        add_swap(session, dodged, accepted=False, requester_position="TOP")
        session.flush()

        removed = purge_abandoned_lcu_matches(session, preserve_riot_match_id="LCU-333")
        session.flush()

        assert removed == 1
        assert [match.riot_match_id for match in session.query(Match).all()] == ["LCU-333"]
        assert session.query(SwapRequest).count() == 1
        assert session.query(SwapRequest).one().match_id == active.id

    def test_purge_remake_matches_removes_only_short_games(self, session):
        remake = make_match(session, "LCU-remake", duration_seconds=66, player_win=True)
        add_swap(session, remake, accepted=True, requester_position="TOP")
        make_match(session, "LCU-real", duration_seconds=1500, player_win=True)
        session.flush()

        removed = purge_remake_matches(session)

        assert removed == 1
        assert [m.riot_match_id for m in session.query(Match).all()] == ["LCU-real"]
        assert session.query(SwapRequest).count() == 0

    def test_matches_missing_review_game_ids_selects_finished_lcu_without_review(self, session):
        reviewed = make_match(session, "LCU-100", player_win=True)
        session.add(MatchReviewSnapshot(match_id=reviewed.id, participants=[], teams=[]))
        make_match(session, "LCU-200", minutes_offset=-10, player_win=False)
        make_match(session, "LCU-300", minutes_offset=5, player_win=None, duration_seconds=1800)
        make_match(session, "LCU-400", player_win=None)  # unfinished, no result yet
        make_match(session, "EUW1-500", player_win=True)
        session.flush()

        assert matches_missing_review_game_ids(session) == ["300", "200"]
        assert matches_missing_review_game_ids(session, limit=1) == ["300"]

    def test_matches_needing_recovery_includes_partial_review_snapshots(self, session):
        complete = make_match(session, "LCU-100", player_win=True)
        session.add(
            MatchReviewSnapshot(
                match_id=complete.id,
                participants=[{"team_id": 100}, {"team_id": 200}],
                teams=[],
            )
        )
        partial = make_match(session, "LCU-150", minutes_offset=4, player_win=True)
        session.add(
            MatchReviewSnapshot(
                match_id=partial.id,
                participants=[{"team_id": 100}],
                teams=[],
            )
        )
        make_match(session, "LCU-200", minutes_offset=-10, player_win=False)
        make_match(session, "LCU-400", player_win=None)  # unfinished, no result yet
        make_match(session, "EUW1-500", player_win=True)
        session.flush()

        assert matches_needing_recovery_game_ids(session) == ["150", "200"]
        assert matches_needing_recovery_game_ids(session, limit=1) == ["150"]

    def test_backfill_stored_draft_pick_positions_from_review_snapshot(self, session):
        match = make_match(session, "LCU-777", player_win=True)
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                participants=[
                    {
                        "team_id": 200,
                        "team_position": "SUPPORT",
                        "champion_id": 43,
                        "is_user": True,
                    },
                    {"team_id": 200, "team_position": "MID", "champion_id": 12},
                    {"team_id": 100, "team_position": "SUPPORT", "champion_id": 40},
                    {"team_id": 100, "team_position": "MID", "champion_id": 103},
                ],
                teams=[],
            )
        )
        session.add_all(
            [
                MatchDraftPick(
                    match_id=match.id,
                    action_key="id:1",
                    team_side="ally",
                    phase_order=1,
                    slot_in_phase=1,
                    cell_id=0,
                    champion_id=43,
                    position_at_pick="SUPPORT",
                    final_position=None,
                ),
                MatchDraftPick(
                    match_id=match.id,
                    action_key="id:2",
                    team_side="enemy",
                    phase_order=1,
                    slot_in_phase=2,
                    cell_id=5,
                    champion_id=40,
                    position_at_pick="TOP",
                    final_position=None,
                ),
            ]
        )
        session.flush()

        assert backfill_stored_draft_pick_positions(session) == 2
        saved = session.query(MatchDraftPick).order_by(MatchDraftPick.phase_order).all()
        assert [pick.final_position for pick in saved] == ["SUPPORT", "SUPPORT"]
        assert backfill_stored_draft_pick_positions(session) == 0

    def test_late_draft_picks_use_existing_review_positions(self, session):
        match = make_match(session, "LCU-888", player_win=True)
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                participants=[
                    {
                        "team_id": 200,
                        "team_position": "SUPPORT",
                        "champion_id": 43,
                        "is_user": True,
                    },
                    {"team_id": 200, "team_position": "MID", "champion_id": 12},
                    {"team_id": 100, "team_position": "SUPPORT", "champion_id": 40},
                    {"team_id": 100, "team_position": "MID", "champion_id": 103},
                ],
                teams=[],
            )
        )
        session.flush()

        EventIngestor(session).handle(
            DraftPicksRecorded(
                type="draft.picks_recorded",
                riot_match_id="LCU-888",
                picks=[
                    DraftPickSelection(
                        action_key="id:1",
                        team_side="ally",
                        phase_order=1,
                        slot_in_phase=1,
                        cell_id=0,
                        champion_id=43,
                        position_at_pick="utility",
                    )
                ],
            )
        )
        session.flush()

        assert session.query(MatchDraftPick).one().final_position == "SUPPORT"

    def test_unknown_fields_stay_null(self, session):
        EventIngestor(session).handle(
            SwapRequestDetected(type="swap.requested", riot_match_id="EUW1-min")
        )
        session.flush()
        swap = session.query(SwapRequest).one()
        assert swap.requester_position is None
        assert swap.champion_id is None
        assert swap.accepted is None


class TestTimelineIngestion:
    def _timeline_event(self, game_id: str = "LCU-timeline") -> MatchTimelineRecorded:
        return MatchTimelineRecorded(
            type="match.timeline_recorded",
            riot_match_id=game_id,
            frames=[
                TimelineFrame(
                    timestamp_ms=60_000,
                    participants=[
                        TimelineParticipantFrame(
                            participant_id=1,
                            total_gold=2500,
                            current_gold=250,
                            xp=1800,
                            level=4,
                            minions_killed=20,
                            jungle_minions_killed=2,
                        ),
                        TimelineParticipantFrame(
                            participant_id=2,
                            total_gold=2400,
                            xp=1700,
                            level=4,
                            minions_killed=18,
                            jungle_minions_killed=0,
                        ),
                    ],
                    events=[
                        TimelineEvent(
                            timestamp_ms=45_000,
                            type="CHAMPION_KILL",
                            killer_id=1,
                            victim_id=2,
                            assisting_ids=[],
                        ),
                        TimelineEvent(
                            timestamp_ms=56_000,
                            type="WARD_PLACED",
                            participant_id=1,
                        ),
                    ],
                ),
                TimelineFrame(
                    timestamp_ms=120_000,
                    participants=[
                        TimelineParticipantFrame(participant_id=1, total_gold=5000, xp=3600),
                        TimelineParticipantFrame(participant_id=2, total_gold=None, level=5),
                    ],
                    events=[],
                ),
            ],
        )

    def test_timeline_is_stored_after_test_review_and_update_replaces_frames(self, session):
        match = make_match(session, "LCU-timeline", player_win=True)
        session.add(MatchReviewSnapshot(match_id=match.id, participants=[], teams=[]))
        ingestor = EventIngestor(session)
        event = self._timeline_event()

        ingestor.handle(event)
        session.flush()
        snapshot = session.get(MatchTimelineSnapshot, match.id)
        assert snapshot is not None
        assert len(snapshot.frames) == 2
        assert snapshot.frames[0]["timestamp_ms"] == 60_000
        assert snapshot.frames[0]["participants"][1]["participant_id"] == 2
        assert snapshot.frames[0]["events"][0]["type"] == "CHAMPION_KILL"
        first_captured_at = snapshot.captured_at

        ingestor.handle(
            MatchTimelineRecorded(
                type="match.timeline_recorded",
                riot_match_id="LCU-timeline",
                frames=[
                    TimelineFrame(
                        timestamp_ms=30_000,
                        participants=[TimelineParticipantFrame(participant_id=1, xp=900)],
                    )
                ],
            )
        )
        session.flush()
        assert session.query(MatchTimelineSnapshot).count() == 1
        assert len(snapshot.frames) == 1
        assert snapshot.frames[0]["timestamp_ms"] == 30_000
        assert snapshot.captured_at >= first_captured_at

    def test_timeline_for_unknown_match_creates_match_and_survives_reload(self, session):
        EventIngestor(session).handle(self._timeline_event("LCU-orphan"))
        session.flush()
        session.expire_all()

        match = session.query(Match).filter_by(riot_match_id="LCU-orphan").one()
        assert match.timeline is not None
        assert len(match.timeline.frames) == 2
        assert match.review is None

    def test_deleting_match_cascades_to_timeline(self, session):
        match = make_match(session, "LCU-delete-timeline", player_win=True)
        EventIngestor(session).handle(self._timeline_event("LCU-delete-timeline"))
        session.flush()
        assert session.get(MatchTimelineSnapshot, match.id) is not None

        session.delete(match)
        session.flush()

        assert session.query(MatchTimelineSnapshot).count() == 0

    def test_missing_timeline_query_selects_only_reviewed_lcu_matches(self, session):
        reviewed_with_timeline = make_match(session, "LCU-100", minutes_offset=20, player_win=True)
        session.add(
            MatchReviewSnapshot(match_id=reviewed_with_timeline.id, participants=[], teams=[])
        )
        session.add(MatchTimelineSnapshot(match_id=reviewed_with_timeline.id, frames=[]))
        reviewed_missing = make_match(session, "LCU-200", minutes_offset=10, player_win=False)
        session.add(MatchReviewSnapshot(match_id=reviewed_missing.id, participants=[], teams=[]))
        reviewed_missing_old = make_match(session, "LCU-300", minutes_offset=0, player_win=True)
        session.add(
            MatchReviewSnapshot(match_id=reviewed_missing_old.id, participants=[], teams=[])
        )
        # Unreviewed and non-LCU rows are not timeline backfill candidates.
        make_match(session, "LCU-400", minutes_offset=30, player_win=True)
        unreviewed = make_match(session, "EUW1-500", player_win=True)
        session.add(MatchReviewSnapshot(match_id=unreviewed.id, participants=[], teams=[]))
        session.flush()

        assert matches_missing_timeline_game_ids(session) == ["200", "300"]
        assert matches_missing_timeline_game_ids(session, limit=1) == ["200"]


class TestMockCollectorPipeline:
    """collector -> ingestion -> statistics, without any League client."""

    def test_collector_name_factory(self):
        assert isinstance(create_collector("mock"), MockCollector)
        assert create_collector("none").status().name == "none"
        assert create_collector("lcu").status().name == "lcu"
        with pytest.raises(ValueError, match="unknown collector"):
            create_collector("whatever")

    def test_mock_collector_requires_start(self):
        collector = MockCollector()
        with pytest.raises(RuntimeError, match="not running"):
            collector.emit(MatchDiscovered(type="match.discovered", riot_match_id="EUW1-x"))

    def test_scripted_events_flow_into_database(self, engine):
        events = [
            MatchDiscovered(type="match.discovered", riot_match_id="EUW1-m1", queue_id=420),
            SwapRequestDetected(
                type="swap.requested",
                riot_match_id="EUW1-m1",
                requester_position="TOP",
                champion_id=64,
            ),
            SwapRequestResolved(type="swap.resolved", riot_match_id="EUW1-m1", accepted=True),
            MatchCompleted(type="match.completed", riot_match_id="EUW1-m1", player_win=True),
        ]
        collector = MockCollector(events)
        with session_scope(engine) as session:
            collector.start(lambda event: EventIngestor(session).handle(event))

        assert collector.status().running is True
        assert collector.status().last_event_at is not None

        with session_scope(engine) as session:
            overview = StatsService(session).overview()
            assert overview.total_matches == 1
            assert overview.accepted_swaps == 1
            assert overview.win_rate_after_accept == 1.0
        collector.stop()
        assert collector.status().running is False
