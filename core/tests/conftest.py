"""Shared fixtures for the core test suite."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from pick_tracker.config import CoreConfig
from pick_tracker.database import build_engine, init_database, session_scope
from pick_tracker.database.models import Match, Player, SwapRequest
from pick_tracker.services.core import Core

BASE_TIME = datetime(2026, 5, 1, 18, 0, tzinfo=UTC)


@pytest.fixture
def engine(tmp_path: Path):
    """A file-backed SQLite engine with the schema applied."""
    eng = build_engine(f"sqlite+pysqlite:///{tmp_path / 'test.db'}")
    init_database(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def session(engine):
    """A committed-on-exit session bound to a temporary database."""
    with session_scope(engine) as db_session:
        yield db_session


@pytest.fixture
def core(tmp_path: Path) -> Core:
    """A fully wired Core instance using an isolated data directory."""
    instance = Core(CoreConfig(data_dir=tmp_path / "data"))
    yield instance
    instance.close()


def make_match(
    session: Session,
    riot_match_id: str,
    *,
    minutes_offset: int = 0,
    player_win: bool | None = True,
    **kwargs,
) -> Match:
    fields: dict[str, object] = {
        "started_at": BASE_TIME + timedelta(minutes=minutes_offset),
        "player_win": player_win,
    }
    fields.update(kwargs)
    match = Match(riot_match_id=riot_match_id, **fields)  # type: ignore[arg-type]
    session.add(match)
    session.flush()
    return match


def add_swap(session: Session, match: Match, **kwargs) -> SwapRequest:
    swap = SwapRequest(match_id=match.id, **kwargs)
    session.add(swap)
    session.flush()
    return swap


def add_player(session: Session, match: Match, **kwargs) -> Player:
    player = Player(match_id=match.id, **kwargs)
    session.add(player)
    session.flush()
    return player
