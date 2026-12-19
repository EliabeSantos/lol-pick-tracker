"""Match history filtering, pagination and summary mapping."""

from __future__ import annotations

from pick_tracker.database.models import LanePerformance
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
        m1 = make_match(session, "EUW1-pending", player_win=None)
        add_swap(session, m1, accepted=None, requester_position="TOP")
        page = _service(session).list_matches(MatchesListPayload())
        assert page.items[0].swap_status == "pending"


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
