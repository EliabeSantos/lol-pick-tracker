"""Database initialisation, constraints, relationships and timestamp handling."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from pick_tracker.database import build_engine, init_database, session_scope
from pick_tracker.database.models import Match, SwapRequest
from tests.conftest import add_player, add_swap, make_match


def test_init_creates_all_tables(engine):
    tables = set(inspect(engine).get_table_names())
    assert {
        "matches",
        "swap_requests",
        "players",
        "lane_performances",
        "match_review_snapshots",
        "match_timeline_snapshots",
    } <= tables


def test_init_is_idempotent(engine):
    init_database(engine)
    init_database(engine)
    tables = inspect(engine).get_table_names()
    assert len(tables) == len(set(tables))


def test_indexes_and_unique_constraint_exist(engine):
    inspector = inspect(engine)
    match_indexes = {idx["name"] for idx in inspector.get_indexes("matches")}
    assert "ix_matches_started_at" in match_indexes
    unique = {idx["name"] for idx in inspector.get_unique_constraints("matches")}
    assert "uq_matches_riot_match_id" in unique


def test_duplicate_riot_match_id_is_rejected(engine):
    with pytest.raises(IntegrityError), session_scope(engine) as session:
        make_match(session, "EUW1-123")
        make_match(session, "EUW1-123")


def test_duplicate_is_rejected_even_across_sessions(engine):
    with session_scope(engine) as session:
        make_match(session, "EUW1-999")
    with pytest.raises(IntegrityError), session_scope(engine) as session:
        make_match(session, "EUW1-999")


def test_init_after_duplicate_failure_still_works(engine):
    with pytest.raises(IntegrityError), session_scope(engine) as session:
        make_match(session, "dup")
        make_match(session, "dup")
    # The failed transaction must not leave the schema unusable.
    with session_scope(engine) as session:
        assert session.query(Match).count() == 0


def test_timestamps_are_timezone_aware_utc(session):
    match = make_match(session, "EUW1-tz")
    stored = session.get(Match, match.id)
    assert stored.created_at is not None
    assert stored.created_at.tzinfo is not None
    assert stored.created_at.utcoffset() == UTC.utcoffset(None)
    assert stored.started_at is not None
    assert stored.started_at.utcoffset() == UTC.utcoffset(None)


def test_naive_datetime_is_interpreted_as_utc(session):
    naive = datetime(2026, 1, 1, 12, 0, 0)
    match = make_match(session, "EUW1-naive", started_at=naive)
    session.flush()
    session.expire_all()  # force a re-read from the database
    stored = session.get(Match, match.id)
    assert stored.started_at is not None
    assert stored.started_at.tzinfo is not None
    assert stored.started_at.hour == 12


def test_relationships_are_populated(session):
    match = make_match(session, "EUW1-rel")
    add_swap(session, match, accepted=True, requester_position="TOP")
    add_player(session, match, riot_puuid="puuid-1", team_position="TOP", win=True)
    session.flush()
    session.expire_all()

    loaded = session.get(Match, match.id)
    assert loaded is not None
    assert len(loaded.swap_requests) == 1
    assert loaded.swap_requests[0].match is loaded
    assert len(loaded.players) == 1
    assert loaded.players[0].match is loaded
    assert loaded.players[0].riot_puuid == "puuid-1"


def test_deleting_match_cascades_to_children(session):
    match = make_match(session, "EUW1-cascade")
    add_swap(session, match, accepted=False)
    add_player(session, match, riot_puuid="puuid-2")
    session.flush()
    match_id = match.id

    session.delete(match)
    session.flush()

    assert session.get(Match, match_id) is None
    assert session.query(SwapRequest).filter_by(match_id=match_id).count() == 0
    from pick_tracker.database.models import Player

    assert session.query(Player).filter_by(match_id=match_id).count() == 0


def test_missing_data_is_stored_as_null(session):
    match = make_match(session, "EUW1-nulls", player_win=None)
    swap = SwapRequest(match_id=match.id)  # only the FK is known
    session.add(swap)
    session.flush()

    loaded_swap = session.get(SwapRequest, swap.id)
    assert loaded_swap is not None
    assert loaded_swap.accepted is None
    assert loaded_swap.requester_position is None
    assert loaded_swap.champion_id is None
    assert loaded_swap.opponent_champion_id is None
    assert loaded_swap.lane_result is None
    assert loaded_swap.match.player_win is None


def test_engine_factory_creates_parent_directory(tmp_path):
    target = tmp_path / "nested" / "dir" / "x.db"
    eng = build_engine(f"sqlite+pysqlite:///{target}")
    try:
        init_database(eng)
        assert target.parent.is_dir()
        assert target.exists()
    finally:
        eng.dispose()
