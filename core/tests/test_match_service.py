"""Match history filtering, pagination and summary mapping."""

from __future__ import annotations

from pick_tracker.database.models import (
    LanePerformance,
    MatchDraftPick,
    MatchReviewSnapshot,
    MatchTimelineSnapshot,
    SwapRequestReview,
)
from pick_tracker.domain.events import (
    TimelineEvent,
    TimelineFrame,
    TimelineParticipantFrame,
)
from pick_tracker.ipc.payloads import MatchesListPayload
from pick_tracker.services.matches import MatchService
from tests.conftest import add_player, add_swap, make_match

USER_PUUID = "user-puuid-1"


def _seed(session):
    """Three matches: accepted+win, rejected+loss, no-requests+win."""
    m1 = make_match(session, "EUW1-1", minutes_offset=0, player_win=True)
    add_swap(session, m1, accepted=True, requester_position="TOP", opponent_champion_id=103)
    add_player(session, m1, riot_puuid=USER_PUUID, team_position="TOP", champion_id=64, win=True)

    m2 = make_match(session, "EUW1-2", minutes_offset=10, player_win=False)
    add_swap(session, m2, accepted=False, requester_position="TOP")

    m3 = make_match(session, "EUW1-3", minutes_offset=20, player_win=True)
    return m1, m2, m3


def _service(session, user_puuid: str | None = None) -> MatchService:
    return MatchService(session, user_puuid=user_puuid)


def _review_participant(
    team_id: int,
    position: str,
    champion_id: int,
    *,
    is_user: bool = False,
    win: bool = True,
) -> dict[str, object]:
    return {
        "team_id": team_id,
        "team_position": position,
        "champion_id": champion_id,
        "is_user": is_user,
        "kills": 0,
        "deaths": 0,
        "assists": 0,
        "cs": 0,
        "gold_earned": 0,
        "damage_to_champions": 0,
        "vision_score": 0,
        "wards_placed": 0,
        "items": [],
        "win": win,
    }


class TestEmptyState:
    def test_empty_page(self, session):
        page = _service(session).list_matches(MatchesListPayload())
        assert page.items == []
        assert page.total == 0
        assert page.pages == 0
        assert page.page == 1
        assert page.notice is None


class TestListing:
    def test_default_listing_is_newest_first(self, session):
        _seed(session)
        page = _service(session).list_matches(MatchesListPayload())
        assert page.total == 3
        assert [m.riot_match_id for m in page.items] == ["EUW1-3", "EUW1-2", "EUW1-1"]

    def test_pagination(self, session):
        _seed(session)
        first = _service(session).list_matches(MatchesListPayload(page=1, page_size=2))
        second = _service(session).list_matches(MatchesListPayload(page=2, page_size=2))
        assert first.total == 3
        assert first.pages == 2
        assert len(first.items) == 2
        assert len(second.items) == 1
        assert second.page == 2

    def test_page_beyond_range_is_empty_but_valid(self, session):
        _seed(session)
        page = _service(session).list_matches(MatchesListPayload(page=99, page_size=10))
        assert page.items == []
        assert page.total == 3

    def test_swap_status_filters(self, session):
        _seed(session)
        service = _service(session)
        accepted = service.list_matches(MatchesListPayload(swap_status="accepted"))
        rejected = service.list_matches(MatchesListPayload(swap_status="rejected"))
        none = service.list_matches(MatchesListPayload(swap_status="none"))
        pending = service.list_matches(MatchesListPayload(swap_status="pending"))
        assert [m.riot_match_id for m in accepted.items] == ["EUW1-1"]
        assert [m.riot_match_id for m in rejected.items] == ["EUW1-2"]
        assert [m.riot_match_id for m in none.items] == ["EUW1-3"]
        assert pending.items == []

    def test_result_filters(self, session):
        _seed(session)
        service = _service(session)
        wins = service.list_matches(MatchesListPayload(result="win"))
        losses = service.list_matches(MatchesListPayload(result="loss"))
        assert wins.total == 2
        assert losses.total == 1
        assert [m.riot_match_id for m in losses.items] == ["EUW1-2"]

    def test_combined_filters(self, session):
        _seed(session)
        page = _service(session).list_matches(
            MatchesListPayload(result="win", swap_status="accepted")
        )
        assert [m.riot_match_id for m in page.items] == ["EUW1-1"]


class TestSummaryMapping:
    def test_swap_status_and_opponent_mapping(self, session):
        m1, _m2, _m3 = _seed(session)
        # Give m1 a lane performance to verify the opponent source priority.
        session.add(LanePerformance(match_id=m1.id, user_champion_id=64, opponent_champion_id=103))
        session.flush()
        page = _service(session).list_matches(MatchesListPayload())
        by_id = {m.riot_match_id: m for m in page.items}
        assert by_id["EUW1-1"].swap_status == "accepted"
        assert by_id["EUW1-1"].opponent_champion_id == 103
        assert by_id["EUW1-2"].swap_status == "rejected"
        assert by_id["EUW1-3"].swap_status == "none"
        assert by_id["EUW1-3"].opponent_champion_id is None

    def test_user_fields_are_null_without_puuid(self, session):
        _seed(session)
        page = _service(session, user_puuid=None).list_matches(MatchesListPayload())
        assert all(m.user_position is None for m in page.items)
        assert all(m.user_champion_id is None for m in page.items)

    def test_user_fields_resolve_with_puuid(self, session):
        _seed(session)
        page = _service(session, user_puuid=USER_PUUID).list_matches(MatchesListPayload())
        by_id = {m.riot_match_id: m for m in page.items}
        assert by_id["EUW1-1"].user_position == "TOP"
        assert by_id["EUW1-1"].user_champion_id == 64
        assert by_id["EUW1-2"].user_position is None

    def test_pending_status_for_unknown_outcome(self, session):
        m1 = make_match(session, "EUW1-pending", player_win=None, duration_seconds=1500)
        add_swap(session, m1, accepted=None, requester_position="TOP")
        page = _service(session).list_matches(MatchesListPayload())
        assert page.items[0].swap_status == "pending"


class TestInProgressMatches:
    def test_match_without_result_evidence_is_hidden(self, session):
        in_progress = make_match(session, "LCU-live", player_win=None)
        add_swap(session, in_progress, accepted=None, requester_position="TOP")
        make_match(session, "LCU-done", player_win=True)

        service = _service(session)
        page = service.list_matches(MatchesListPayload())
        assert [m.riot_match_id for m in page.items] == ["LCU-done"]
        assert page.total == 1
        recent = service.recent_matches()
        assert [m.riot_match_id for m in recent] == ["LCU-done"]

    def test_match_appears_once_result_is_recorded(self, session):
        match = make_match(session, "LCU-live", player_win=None)
        service = _service(session)
        assert service.list_matches(MatchesListPayload()).total == 0
        match.player_win = False
        session.flush()
        page = service.list_matches(MatchesListPayload())
        assert [m.riot_match_id for m in page.items] == ["LCU-live"]


class TestReview:
    def test_legacy_swap_placeholders_are_sanitized_and_backfilled(self, session):
        match = make_match(session, "EUW1-old", player_win=True)
        swap = add_swap(
            session,
            match,
            accepted=True,
            requester_position="middle",
            user_original_pick_order=0,
            requester_original_pick_order=0,
            user_final_pick_order=0,
            requester_final_pick_order=0,
            champion_id=0,
            opponent_champion_id=0,
        )
        swap.review = SwapRequestReview(request_direction="incoming", user_position="utility")
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                user_champion_id=43,
                user_position="SUPPORT",
                user_team_id=200,
                participants=[
                    _review_participant(200, "SUPPORT", 43, is_user=True, win=True),
                    _review_participant(200, "MID", 131, win=True),
                    _review_participant(100, "MID", 103, win=False),
                ],
            )
        )
        session.flush()

        review = _service(session).review(match.id)
        swap_view = review.swap_requests[0]
        assert swap_view.user_position == "SUPPORT"
        assert swap_view.requester_position == "MID"
        assert swap_view.user_original_pick_order is None
        assert swap_view.requester_original_pick_order is None
        assert swap_view.user_final_pick_order is None
        assert swap_view.requester_final_pick_order is None
        assert swap_view.user_champion_id == 43
        assert swap_view.counterpart_champion_id == 131

    def test_review_returns_draft_picks_in_phase_order(self, session):
        match = make_match(session, "LCU-draft-review", player_win=True)
        session.add_all(
            [
                MatchDraftPick(
                    match_id=match.id,
                    action_key="id:2",
                    team_side="enemy",
                    phase_order=3,
                    slot_in_phase=2,
                    cell_id=8,
                    champion_id=103,
                    position_at_pick="TOP",
                    final_position="TOP",
                ),
                MatchDraftPick(
                    match_id=match.id,
                    action_key="id:1",
                    team_side="ally",
                    phase_order=2,
                    slot_in_phase=1,
                    cell_id=0,
                    champion_id=10,
                    position_at_pick="TOP",
                    final_position="TOP",
                ),
            ]
        )
        session.flush()

        review = _service(session).review(match.id)

        assert [pick.champion_id for pick in review.draft_picks] == [10, 103]
        assert [pick.phase_order for pick in review.draft_picks] == [2, 3]
        assert [pick.team_side for pick in review.draft_picks] == ["ally", "enemy"]

    def test_review_uses_final_participants_over_stale_positive_swap_champion(self, session):
        match = make_match(session, "LCU-22", player_win=False)
        swap = add_swap(
            session,
            match,
            accepted=True,
            requester_position="TOP",
            user_original_pick_order=9,
            requester_original_pick_order=1,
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
                    _review_participant(200, "SUPPORT", 43, is_user=True, win=False),
                    _review_participant(200, "TOP", 10, win=False),
                    _review_participant(100, "TOP", 103, win=True),
                ],
                teams=[],
            )
        )
        session.flush()

        review = _service(session).review(match.id)

        assert review.swap_requests[0].user_champion_id == 43
        assert review.swap_requests[0].counterpart_champion_id == 10


class TestPositionFilter:
    def test_without_puuid_returns_notice_and_no_rows(self, session):
        _seed(session)
        page = _service(session, user_puuid=None).list_matches(MatchesListPayload(position="TOP"))
        assert page.items == []
        assert page.total == 0
        assert page.notice is not None
        assert "PUUID" in page.notice

    def test_with_puuid_filters_by_user_position(self, session):
        _seed(session)
        page = _service(session, user_puuid=USER_PUUID).list_matches(
            MatchesListPayload(position="TOP")
        )
        assert [m.riot_match_id for m in page.items] == ["EUW1-1"]
        assert page.notice is None

    def test_position_filter_is_case_insensitive(self, session):
        _seed(session)
        page = _service(session, user_puuid=USER_PUUID).list_matches(
            MatchesListPayload(position="top")
        )
        assert [m.riot_match_id for m in page.items] == ["EUW1-1"]

    def test_position_filter_with_no_match(self, session):
        _seed(session)
        page = _service(session, user_puuid=USER_PUUID).list_matches(
            MatchesListPayload(position="ADC")
        )
        assert page.items == []
        assert page.total == 0
        assert page.notice is None


class TestTimelineAnalysis:
    @staticmethod
    def _participant(
        participant_id: int | None,
        team_id: int,
        position: str,
        champion_id: int,
        *,
        is_user: bool = False,
        gold_earned: int = 0,
        cs: int = 0,
        win: bool = True,
    ) -> dict[str, object]:
        return {
            "participant_id": participant_id,
            "team_id": team_id,
            "team_position": position,
            "champion_id": champion_id,
            "is_user": is_user,
            "kills": 0,
            "deaths": 0,
            "assists": 0,
            "cs": cs,
            "gold_earned": gold_earned,
            "damage_to_champions": 0,
            "vision_score": 0,
            "wards_placed": 0,
            "items": [],
            "win": win,
        }

    @staticmethod
    def _frames() -> list[dict[str, object]]:
        frames = [
            TimelineFrame(
                timestamp_ms=60_000,
                participants=[
                    TimelineParticipantFrame(
                        participant_id=2,
                        total_gold=2300,
                        xp=1750,
                        level=4,
                        minions_killed=19,
                        jungle_minions_killed=1,
                    ),
                    TimelineParticipantFrame(
                        participant_id=4,
                        total_gold=2500,
                        current_gold=200,
                        xp=1800,
                        level=4,
                        minions_killed=20,
                        jungle_minions_killed=2,
                    ),
                    TimelineParticipantFrame(
                        participant_id=7,
                        total_gold=2400,
                        xp=1700,
                        level=4,
                        minions_killed=18,
                        jungle_minions_killed=0,
                    ),
                ],
                events=[
                    TimelineEvent(
                        timestamp_ms=40_000,
                        type="CHAMPION_KILL",
                        killer_id=2,
                        victim_id=7,
                        assisting_ids=[4],
                    ),
                    TimelineEvent(
                        timestamp_ms=45_000,
                        type="CHAMPION_KILL",
                        killer_id=4,
                        victim_id=7,
                    ),
                    TimelineEvent(
                        timestamp_ms=50_000,
                        type="CHAMPION_KILL",
                        killer_id=7,
                        victim_id=4,
                    ),
                    TimelineEvent(
                        timestamp_ms=55_000,
                        type="WARD_PLACED",
                        participant_id=4,
                    ),
                ],
            ),
            TimelineFrame(
                timestamp_ms=120_000,
                participants=[
                    TimelineParticipantFrame(
                        participant_id=2,
                        total_gold=4800,
                        xp=3400,
                        level=6,
                        minions_killed=41,
                        jungle_minions_killed=0,
                    ),
                    TimelineParticipantFrame(
                        participant_id=4,
                        total_gold=5000,
                        xp=3600,
                        level=6,
                        minions_killed=42,
                        jungle_minions_killed=4,
                    ),
                    TimelineParticipantFrame(
                        participant_id=7,
                        total_gold=4900,
                        xp=3500,
                        level=6,
                        minions_killed=39,
                        jungle_minions_killed=0,
                    ),
                ],
                events=[
                    TimelineEvent(
                        timestamp_ms=70_000,
                        type="WARD_PLACED",
                        participant_id=7,
                    ),
                ],
            ),
        ]
        return [frame.model_dump(mode="json") for frame in frames]

    def _accepted_match(self, session, *, direction: str = "incoming"):
        match = make_match(session, f"LCU-timeline-{direction}", player_win=True)
        add_swap(
            session,
            match,
            accepted=True,
            requester_position="TOP" if direction == "incoming" else "SUPPORT",
            opponent_champion_id=10,
        ).review = SwapRequestReview(
            request_direction=direction,
            user_position="SUPPORT",
        )
        participants = [
            self._participant(2, 200, "TOP", 10),
            self._participant(4, 200, "SUPPORT", 43, is_user=True),
            self._participant(7, 100, "TOP", 103, win=False),
            self._participant(8, 100, "SUPPORT", 111, win=False),
        ]
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                user_champion_id=43,
                user_position="SUPPORT",
                user_team_id=200,
                participants=participants,
                teams=[],
            )
        )
        session.add(MatchTimelineSnapshot(match_id=match.id, frames=self._frames()))
        session.flush()
        return match

    def test_incoming_swap_compares_partner_with_enemy_of_their_lane(self, session):
        match = self._accepted_match(session)

        timeline = _service(session).review(match.id).timeline

        assert timeline is not None
        assert timeline.swap_direction == "incoming"
        assert timeline.swap_partner_position == "TOP"
        assert timeline.swap_partner_champion_id == 10
        assert timeline.duration_seconds == 120.0
        assert timeline.notice is None
        assert timeline.unavailable_metrics == [
            "damage_to_champions",
            "vision_score",
            "items",
            "plates_destroyed",
            "outer_towers_destroyed",
        ]

        partner = timeline.swap_partner
        target = timeline.comparison_target
        assert partner is not None and target is not None
        assert (partner.participant_id, partner.champion_id, partner.team_position) == (
            2,
            10,
            "TOP",
        )
        assert (target.participant_id, target.champion_id, target.team_position) == (
            7,
            103,
            "TOP",
        )

        assert [p.time_seconds for p in partner.metrics["gold"]] == [60.0, 120.0]
        assert [p.value for p in partner.metrics["gold"]] == [2300, 4800]
        assert [p.value for p in partner.metrics["xp"]] == [1750, 3400]
        assert [p.value for p in partner.metrics["level"]] == [4, 6]
        assert [p.value for p in partner.metrics["cs"]] == [20, 41]
        assert [p.value for p in partner.metrics["kills"]] == [1, 1]
        assert [p.value for p in partner.metrics["deaths"]] == [0, 0]
        assert [p.value for p in partner.metrics["assists"]] == [0, 0]
        assert [p.value for p in partner.metrics["wards_placed"]] == [0, 0]

        assert [p.value for p in target.metrics["gold"]] == [2400, 4900]
        assert [p.value for p in target.metrics["cs"]] == [18, 39]
        assert [p.value for p in target.metrics["kills"]] == [1, 1]
        assert [p.value for p in target.metrics["deaths"]] == [2, 2]
        assert [p.value for p in target.metrics["assists"]] == [0, 0]
        assert [p.value for p in target.metrics["wards_placed"]] == [0, 1]

    def test_outgoing_swap_resolves_partner_by_counterpart_champion(self, session):
        match = self._accepted_match(session, direction="outgoing")

        timeline = _service(session).review(match.id).timeline

        assert timeline is not None
        assert timeline.swap_direction == "outgoing"
        assert timeline.swap_partner_position == "TOP"
        assert timeline.swap_partner_champion_id == 10
        assert timeline.comparison_target is not None
        assert timeline.comparison_target.participant_id == 7
        assert timeline.comparison_target.champion_id == 103
        assert timeline.notice is None

    def test_legacy_snapshot_maps_participants_by_unique_final_totals(self, session):
        match = make_match(session, "LCU-legacy-timeline", player_win=True)
        add_swap(
            session,
            match,
            accepted=True,
            requester_position="TOP",
            opponent_champion_id=10,
        ).review = SwapRequestReview(request_direction="incoming", user_position="SUPPORT")
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                user_team_id=200,
                participants=[
                    self._participant(None, 200, "TOP", 10, gold_earned=4800, cs=41),
                    self._participant(
                        None,
                        200,
                        "SUPPORT",
                        43,
                        is_user=True,
                        gold_earned=5000,
                        cs=46,
                    ),
                    self._participant(None, 100, "TOP", 103, gold_earned=4900, cs=39),
                    self._participant(None, 100, "SUPPORT", 111, gold_earned=3000, cs=10),
                ],
                teams=[],
            )
        )
        session.add(MatchTimelineSnapshot(match_id=match.id, frames=self._frames()))
        session.flush()

        timeline = _service(session).review(match.id).timeline

        assert timeline is not None
        assert timeline.notice is None
        assert timeline.swap_partner is not None and timeline.swap_partner.participant_id == 2
        assert timeline.comparison_target is not None
        assert timeline.comparison_target.participant_id == 7
        assert timeline.comparison_target.champion_id == 103

    def test_ambiguous_legacy_totals_do_not_guess_participant_mapping(self, session):
        match = make_match(session, "LCU-ambiguous-timeline", player_win=True)
        add_swap(
            session,
            match,
            accepted=True,
            requester_position="TOP",
            opponent_champion_id=10,
        ).review = SwapRequestReview(request_direction="incoming", user_position="SUPPORT")
        # Both final-frame participants have identical gold/CS totals, so the
        # EOG snapshot's missing participantId cannot be resolved honestly.
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                user_team_id=200,
                participants=[
                    self._participant(None, 200, "TOP", 10, gold_earned=4900, cs=39),
                    self._participant(
                        None,
                        200,
                        "SUPPORT",
                        43,
                        is_user=True,
                        gold_earned=4900,
                        cs=39,
                    ),
                    self._participant(None, 100, "TOP", 103, gold_earned=4900, cs=39),
                    self._participant(None, 100, "SUPPORT", 111, gold_earned=4900, cs=39),
                ],
                teams=[],
            )
        )
        frames = self._frames()
        for index in (0, 1):
            frames[1]["participants"][index]["total_gold"] = 4900  # type: ignore[index]
            frames[1]["participants"][index]["minions_killed"] = 39  # type: ignore[index]
            frames[1]["participants"][index]["jungle_minions_killed"] = 0  # type: ignore[index]
        session.add(MatchTimelineSnapshot(match_id=match.id, frames=frames))
        session.flush()

        timeline = _service(session).review(match.id).timeline

        assert timeline is not None
        assert timeline.notice == "participant_mapping_unresolved"
        assert timeline.swap_partner is None
        assert timeline.comparison_target is None

    def test_missing_timeline_fields_stay_null_in_series(self, session):
        match = make_match(session, "LCU-missing-fields", player_win=True)
        add_swap(
            session,
            match,
            accepted=True,
            requester_position="TOP",
            opponent_champion_id=10,
        ).review = SwapRequestReview(request_direction="incoming", user_position="SUPPORT")
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                user_team_id=200,
                participants=[
                    self._participant(2, 200, "TOP", 10),
                    self._participant(4, 200, "SUPPORT", 43, is_user=True),
                    self._participant(7, 100, "TOP", 103, win=False),
                    self._participant(8, 100, "SUPPORT", 111, win=False),
                ],
                teams=[],
            )
        )
        frames = [
            TimelineFrame(
                timestamp_ms=60_000,
                participants=[
                    TimelineParticipantFrame(
                        participant_id=2,
                        total_gold=1000,
                        minions_killed=10,
                        jungle_minions_killed=2,
                    ),
                    TimelineParticipantFrame(participant_id=7, total_gold=900),
                ],
            ),
            TimelineFrame(
                timestamp_ms=120_000,
                participants=[
                    # CS components present but XP/level unavailable.
                    TimelineParticipantFrame(
                        participant_id=2,
                        minions_killed=25,
                        jungle_minions_killed=0,
                    ),
                ],
            ),
        ]
        session.add(
            MatchTimelineSnapshot(
                match_id=match.id,
                frames=[frame.model_dump(mode="json") for frame in frames],
            )
        )
        session.flush()

        timeline = _service(session).review(match.id).timeline

        assert timeline is not None
        assert timeline.swap_partner is not None and timeline.comparison_target is not None
        partner = timeline.swap_partner
        assert [p.value for p in partner.metrics["gold"]] == [1000, None]
        assert [p.value for p in partner.metrics["xp"]] == [None, None]
        assert [p.value for p in partner.metrics["level"]] == [None, None]
        assert [p.value for p in partner.metrics["cs"]] == [12, 25]
        # K/D/A counters stay cumulative even when gold/XP are missing.
        assert [p.value for p in partner.metrics["kills"]] == [0, 0]
        target = timeline.comparison_target
        assert [p.value for p in target.metrics["gold"]] == [900, None]
        assert [p.value for p in target.metrics["cs"]] == [None, None]

    def test_rejected_swap_uses_requested_lane_and_reports_missing_partner(self, session):
        match = make_match(session, "LCU-no-swap-timeline", player_win=True)
        add_swap(session, match, accepted=False, requester_position="TOP")
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                user_team_id=200,
                participants=[
                    self._participant(4, 200, "SUPPORT", 43, is_user=True),
                    self._participant(8, 100, "SUPPORT", 111, win=False),
                ],
                teams=[],
            )
        )
        session.add(MatchTimelineSnapshot(match_id=match.id, frames=self._frames()))
        session.flush()

        timeline = _service(session).review(match.id).timeline

        assert timeline is not None
        assert timeline.notice == "swap_partner_unresolved"
        assert timeline.swap_accepted is False
        assert timeline.comparison_target is None
        assert timeline.swap_partner is None

    def test_unresolved_partner_and_missing_opponent_notices(self, session):
        match = make_match(session, "LCU-missing-partner", player_win=True)
        add_swap(
            session,
            match,
            accepted=True,
            requester_position="TOP",
            opponent_champion_id=10,
        ).review = SwapRequestReview(request_direction="incoming", user_position="SUPPORT")
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                user_team_id=200,
                participants=[
                    self._participant(4, 200, "SUPPORT", 43, is_user=True),
                    self._participant(8, 100, "SUPPORT", 111, win=False),
                ],
                teams=[],
            )
        )
        session.add(MatchTimelineSnapshot(match_id=match.id, frames=self._frames()))
        session.flush()

        timeline = _service(session).review(match.id).timeline
        assert timeline is not None
        assert timeline.notice == "swap_partner_unresolved"
        assert timeline.comparison_target is None

        # Add the partner in TOP, but no enemy TOP exists.
        snapshot = session.query(MatchReviewSnapshot).filter_by(match_id=match.id).one()
        snapshot.participants = [
            self._participant(2, 200, "TOP", 10),
            self._participant(4, 200, "SUPPORT", 43, is_user=True),
            self._participant(8, 100, "SUPPORT", 111, win=False),
        ]
        session.flush()

        timeline = _service(session).review(match.id).timeline
        assert timeline is not None
        assert timeline.notice == "opponent_not_found"
        assert timeline.comparison_target is None
        assert timeline.swap_partner is not None
        assert timeline.swap_partner.participant_id == 2

    def test_match_without_timeline_snapshot_returns_none(self, session):
        match = make_match(session, "LCU-no-timeline", player_win=True)
        session.add(
            MatchReviewSnapshot(
                match_id=match.id,
                participants=[self._participant(4, 200, "SUPPORT", 43, is_user=True)],
                teams=[],
            )
        )
        session.flush()

        assert _service(session).review(match.id).timeline is None
