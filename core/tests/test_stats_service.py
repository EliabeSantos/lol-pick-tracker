"""Statistics derived from seeded database records."""

from __future__ import annotations

from pick_tracker.database.models import MatchDraftPick, MatchReviewSnapshot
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


class TestDraftStatistics:
    def _add_review(
        self,
        session,
        match,
        *,
        position: str | None,
        champion_id: int | None,
        store_position: bool = True,
        store_champion: bool = True,
    ):
        snapshot = MatchReviewSnapshot(
            match_id=match.id,
            user_position=position if store_position else None,
            user_champion_id=champion_id if store_champion else None,
            participants=[
                {
                    "team_id": 200,
                    "team_position": position,
                    "champion_id": champion_id,
                    "is_user": True,
                }
            ],
            teams=[],
        )
        session.add(snapshot)
        session.flush()
        return snapshot

    def _add_pick(
        self,
        session,
        match,
        *,
        team_side: str,
        phase: int,
        champion_id: int,
        position: str | None,
        slot: int = 1,
    ):
        pick = MatchDraftPick(
            match_id=match.id,
            action_key=f"{team_side}:{phase}:{slot}:{champion_id}",
            team_side=team_side,
            phase_order=phase,
            slot_in_phase=slot,
            cell_id=phase,
            champion_id=champion_id,
            position_at_pick=position,
            final_position=position,
        )
        session.add(pick)
        session.flush()
        return pick

    def test_empty_database_returns_empty_draft_stats(self, session):
        stats = StatsService(session).draft_stats()
        assert stats.position_win_rates == []
        assert stats.pick_order_stats == []
        assert stats.timing_by_position == []
        assert stats.champion_win_rates == []
        for breakdown in (
            stats.timing_overall.before,
            stats.timing_overall.same_phase,
            stats.timing_overall.after,
        ):
            assert breakdown.games == 0
            assert breakdown.wins == 0
            assert breakdown.win_rate == 0.0

    def test_position_and_champion_win_rates_exclude_unknown_results(self, session):
        support_win = make_match(session, "EUW1-s1", minutes_offset=0, player_win=True)
        self._add_review(session, support_win, position="SUPPORT", champion_id=43)
        support_loss = make_match(session, "EUW1-s2", minutes_offset=10, player_win=False)
        self._add_review(session, support_loss, position="SUPPORT", champion_id=43)
        mid_win = make_match(session, "EUW1-m1", minutes_offset=20, player_win=True)
        self._add_review(session, mid_win, position="MID", champion_id=103)
        unknown = make_match(session, "EUW1-u1", minutes_offset=30, player_win=None)
        self._add_review(session, unknown, position="TOP", champion_id=64)
        fallback_win = make_match(session, "EUW1-b1", minutes_offset=40, player_win=True)
        self._add_review(
            session,
            fallback_win,
            position="BOTTOM",
            champion_id=29,
            store_position=False,
            store_champion=False,
        )
        session.flush()

        stats = StatsService(session).draft_stats()
        positions = {item.position: item for item in stats.position_win_rates}
        assert [item.position for item in stats.position_win_rates] == ["MID", "BOTTOM", "SUPPORT"]
        assert positions["SUPPORT"].games == 2
        assert positions["SUPPORT"].wins == 1
        assert positions["SUPPORT"].win_rate == 0.5
        assert positions["MID"].win_rate == 1.0
        assert positions["BOTTOM"].win_rate == 1.0
        assert "TOP" not in positions

        champions = {item.champion_id: item for item in stats.champion_win_rates}
        assert [item.champion_id for item in stats.champion_win_rates] == [43, 29, 103]
        assert champions[43].games == 2
        assert champions[43].win_rate == 0.5
        assert champions[29].win_rate == 1.0
        assert champions[103].win_rate == 1.0

    def test_pick_order_and_counterpart_timing(self, session):
        # m1: support picked after enemy support; second pick of own team.
        m1 = make_match(session, "EUW1-1", player_win=True)
        self._add_review(session, m1, position="SUPPORT", champion_id=43)
        self._add_pick(session, m1, team_side="ally", phase=1, champion_id=10, position="TOP")
        self._add_pick(session, m1, team_side="ally", phase=2, champion_id=43, position="SUPPORT")
        self._add_pick(session, m1, team_side="enemy", phase=1, champion_id=111, position="SUPPORT")

        # m2: support picked before enemy support; first pick of own team.
        m2 = make_match(session, "EUW1-2", player_win=False)
        self._add_review(session, m2, position="SUPPORT", champion_id=43)
        self._add_pick(session, m2, team_side="ally", phase=1, champion_id=43, position="SUPPORT")
        self._add_pick(session, m2, team_side="enemy", phase=3, champion_id=111, position="SUPPORT")

        # m3: ADC picked before enemy ADC.
        m3 = make_match(session, "EUW1-3", player_win=True)
        self._add_review(session, m3, position="BOTTOM", champion_id=29)
        self._add_pick(session, m3, team_side="ally", phase=1, champion_id=29, position="BOTTOM")
        self._add_pick(session, m3, team_side="enemy", phase=4, champion_id=22, position="BOTTOM")

        # m4: ADC picked after enemy ADC; second pick of own team.
        m4 = make_match(session, "EUW1-4", player_win=False)
        self._add_review(session, m4, position="BOTTOM", champion_id=29)
        self._add_pick(session, m4, team_side="ally", phase=1, champion_id=10, position="TOP")
        self._add_pick(session, m4, team_side="ally", phase=2, champion_id=29, position="BOTTOM")
        self._add_pick(session, m4, team_side="enemy", phase=1, champion_id=22, position="BOTTOM")

        # m5: simultaneous support picks share a phase and are not ordered.
        m5 = make_match(session, "EUW1-5", player_win=True)
        self._add_review(session, m5, position="SUPPORT", champion_id=43)
        self._add_pick(session, m5, team_side="ally", phase=1, champion_id=43, position="SUPPORT")
        self._add_pick(session, m5, team_side="enemy", phase=1, champion_id=111, position="SUPPORT")

        # m6: unknown result is excluded from every draft metric.
        m6 = make_match(session, "EUW1-6", player_win=None)
        self._add_review(session, m6, position="SUPPORT", champion_id=43)
        self._add_pick(session, m6, team_side="ally", phase=1, champion_id=43, position="SUPPORT")
        self._add_pick(session, m6, team_side="enemy", phase=4, champion_id=111, position="SUPPORT")

        # m7: no enemy pick in the same final position -> pick order only.
        m7 = make_match(session, "EUW1-7", player_win=True)
        self._add_review(session, m7, position="MID", champion_id=103)
        self._add_pick(session, m7, team_side="ally", phase=1, champion_id=103, position="MID")

        # m8: simultaneous ally picks cannot be assigned a team pick order.
        m8 = make_match(session, "EUW1-8", player_win=True)
        self._add_review(session, m8, position="SUPPORT", champion_id=43)
        self._add_pick(session, m8, team_side="ally", phase=1, champion_id=43, position="SUPPORT")
        self._add_pick(
            session, m8, team_side="ally", phase=1, champion_id=11, position="JUNGLE", slot=2
        )
        self._add_pick(session, m8, team_side="enemy", phase=3, champion_id=111, position="SUPPORT")

        # m9: draft picks without any post-game review cannot identify the user.
        m9 = make_match(session, "EUW1-9", player_win=True)
        self._add_pick(session, m9, team_side="ally", phase=1, champion_id=55, position="SUPPORT")
        self._add_pick(session, m9, team_side="enemy", phase=2, champion_id=111, position="SUPPORT")
        session.flush()

        stats = StatsService(session).draft_stats()

        orders = {item.pick_order: item for item in stats.pick_order_stats}
        assert [item.pick_order for item in stats.pick_order_stats] == [1, 2]
        assert orders[1].games == 4
        assert orders[1].wins == 3
        assert orders[1].win_rate == 0.75
        assert orders[2].games == 2
        assert orders[2].wins == 1
        assert orders[2].win_rate == 0.5

        by_position = {item.position: item for item in stats.timing_by_position}
        assert [item.position for item in stats.timing_by_position] == ["BOTTOM", "SUPPORT"]
        assert by_position["SUPPORT"].before.games == 2
        assert by_position["SUPPORT"].before.wins == 1
        assert by_position["SUPPORT"].before.win_rate == 0.5
        assert by_position["SUPPORT"].same_phase.games == 1
        assert by_position["SUPPORT"].same_phase.win_rate == 1.0
        assert by_position["SUPPORT"].after.games == 1
        assert by_position["SUPPORT"].after.win_rate == 1.0
        assert by_position["BOTTOM"].before.games == 1
        assert by_position["BOTTOM"].before.win_rate == 1.0
        assert by_position["BOTTOM"].same_phase.games == 0
        assert by_position["BOTTOM"].after.games == 1
        assert by_position["BOTTOM"].after.win_rate == 0.0

        overall = stats.timing_overall
        assert overall.before.games == 3
        assert overall.before.wins == 2
        assert overall.before.win_rate == 0.6667
        assert overall.same_phase.games == 1
        assert overall.same_phase.win_rate == 1.0
        assert overall.after.games == 2
        assert overall.after.wins == 1
        assert overall.after.win_rate == 0.5
