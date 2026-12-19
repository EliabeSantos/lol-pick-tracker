"""Event ingestion: collectors -> typed events -> database records."""

from __future__ import annotations

import pytest

from pick_tracker.collectors import MockCollector, create_collector
from pick_tracker.database import session_scope
from pick_tracker.database.models import Match, SwapRequest
from pick_tracker.domain.events import (
    MatchCompleted,
    MatchDiscovered,
    SwapRequestDetected,
    SwapRequestResolved,
)
from pick_tracker.services.ingestion import EventIngestor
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

    def test_unknown_fields_stay_null(self, session):
        EventIngestor(session).handle(
            SwapRequestDetected(type="swap.requested", riot_match_id="EUW1-min")
        )
        session.flush()
        swap = session.query(SwapRequest).one()
        assert swap.requester_position is None
        assert swap.champion_id is None
        assert swap.accepted is None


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
