"""Statistics derived from seeded database records."""

from __future__ import annotations

from pick_tracker.services.stats import StatsService, rate
from tests.conftest import add_swap, make_match


def test_rate_helper():
    assert rate(1, 2) == 0.5
    assert rate(0, 0) == 0.0
    assert rate(5, 0) == 0.0
    assert rate(1, 3) == 0.3333


class TestEmptyDatabase:
    def test_overview_is_all_zeroes(self, session):
        stats = StatsService(session).overview()
        assert stats.total_matches == 0
        assert stats.total_swap_requests == 0
        assert stats.accepted_swaps == 0
        assert stats.rejected_swaps == 0
        assert stats.win_rate_after_accept == 0.0
        assert stats.win_rate_without_swap == 0.0

    def test_swap_stats_is_all_zeroes(self, session):
        stats = StatsService(session).swap_stats()
        assert stats.total_requests == 0
        assert stats.win_rate_when_accepted == 0.0
        assert stats.win_rate_when_rejected == 0.0
        assert stats.win_rate_without_requests == 0.0

    def test_position_stats_is_empty(self, session):
        assert StatsService(session).position_stats().items == []


class TestSeededStatistics:
    """m1: accepted swap, win | m2: rejected swap, loss | m3: no swap, win."""

    def _seed(self, session):
        m1 = make_match(session, "EUW1-1", minutes_offset=0, player_win=True)
        add_swap(session, m1, accepted=True, requester_position="TOP", champion_id=1)
        m2 = make_match(session, "EUW1-2", minutes_offset=10, player_win=False)
        add_swap(session, m2, accepted=False, requester_position="TOP", champion_id=2)
        m3 = make_match(session, "EUW1-3", minutes_offset=20, player_win=True)
        return m1, m2, m3

    def test_overview_counts(self, session):
        self._seed(session)
        stats = StatsService(session).overview()
        assert stats.total_matches == 3
        assert stats.total_swap_requests == 2
        assert stats.accepted_swaps == 1
        assert stats.rejected_swaps == 1
        assert stats.unknown_swap_outcomes == 0
        assert stats.matches_with_accepted_swap == 1
        assert stats.matches_without_accepted_swap == 2

    def test_win_rates(self, session):
        self._seed(session)
        stats = StatsService(session).overview()
        # The only match with an accepted swap was won.
        assert stats.win_rate_after_accept == 1.0
        # Without accepted swaps: 1 win out of 2 known results.
        assert stats.win_rate_without_swap == 0.5

    def test_swap_stats_groups_are_disjoint(self, session):
        self._seed(session)
        stats = StatsService(session).swap_stats()
        assert stats.accepted == 1
        assert stats.rejected == 1
        assert stats.matches_with_accepted == 1
        assert stats.matches_with_rejected_only == 1
        assert stats.matches_without_requests == 1
        assert (
            stats.matches_with_accepted
            + stats.matches_with_rejected_only
            + stats.matches_without_requests
            == 3
        )
        assert stats.win_rate_when_accepted == 1.0
        assert stats.win_rate_when_rejected == 0.0
        assert stats.win_rate_without_requests == 1.0

    def test_position_stats(self, session):
        self._seed(session)
        items = StatsService(session).position_stats().items
        assert len(items) == 1
        top = items[0]
        assert top.position == "TOP"
        assert top.requests == 2
        assert top.accepted == 1
        assert top.rejected == 1
        assert top.acceptance_rate == 0.5
        assert top.win_rate_when_accepted == 1.0

    def test_pending_requests_are_counted_as_unknown(self, session):
        m1 = make_match(session, "EUW1-pending", player_win=None)
        add_swap(session, m1, accepted=None, requester_position="MID")
        stats = StatsService(session).overview()
        assert stats.total_swap_requests == 1
        assert stats.unknown_swap_outcomes == 1
        assert stats.accepted_swaps == 0
        assert stats.rejected_swaps == 0

    def test_matches_with_unknown_result_do_not_skew_win_rates(self, session):
        m1 = make_match(session, "EUW1-a", player_win=True)
        add_swap(session, m1, accepted=True)
        make_match(session, "EUW1-b", player_win=None)  # result unknown
        stats = StatsService(session).overview()
        # denominator counts only matches whose result is known
        assert stats.win_rate_after_accept == 1.0
        assert stats.matches_without_accepted_swap == 1
        assert stats.win_rate_without_swap == 0.0

    def test_multiple_positions_are_separated(self, session):
        m1 = make_match(session, "EUW1-top", player_win=True)
        add_swap(session, m1, accepted=True, requester_position="TOP")
        m2 = make_match(session, "EUW1-mid", player_win=False)
        add_swap(session, m2, accepted=False, requester_position="MID")
        m3 = make_match(session, "EUW1-jungle", player_win=True)
        add_swap(session, m3, accepted=True, requester_position="JUNGLE")

        items = StatsService(session).position_stats().items
        assert {i.position for i in items} == {"TOP", "MID", "JUNGLE"}
        by_position = {i.position: i for i in items}
        assert by_position["MID"].acceptance_rate == 0.0
        assert by_position["TOP"].acceptance_rate == 1.0

    def test_null_position_group(self, session):
        m1 = make_match(session, "EUW1-nopos", player_win=True)
        add_swap(session, m1, accepted=True, requester_position=None)
        items = StatsService(session).position_stats().items
        assert len(items) == 1
        assert items[0].position is None
        assert items[0].accepted == 1
