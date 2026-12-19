"""Engine/session helpers and database initialisation.

Initialisation strategy (v0)
----------------------------
``init_database`` is idempotent: it runs ``CREATE TABLE IF NOT EXISTS`` for the
schema defined by :class:`~pick_tracker.database.models.Base`.  This is enough
while the schema has a single owner and no released data exists.

Migration strategy
------------------
The first change that modifies an existing table must introduce Alembic (or an
equivalent versioned migration tool) *before* any public release, with a
baseline revision generated from this v0 schema.  ``docs/DATA_MODEL.md``
documents the exact steps.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from pick_tracker.database.models import Base

__all__ = ["build_engine", "init_database", "session_scope"]

logger = logging.getLogger(__name__)

_SQLITE_PREFIXES = ("sqlite://", "sqlite+pysqlite://")


def _ensure_sqlite_parent_dir(db_url: str) -> None:
    """Create the parent directory for file-based SQLite URLs."""
    for prefix in _SQLITE_PREFIXES:
        if db_url.startswith(prefix):
            path_part = db_url.split(":///", 1)[-1]
            if path_part and path_part != ":memory:":
                parent = Path(path_part).parent
                parent.mkdir(parents=True, exist_ok=True)
            return


def build_engine(db_url: str, *, echo: bool = False) -> Engine:
    """Create an engine for ``db_url`` with sane SQLite defaults."""
    _ensure_sqlite_parent_dir(db_url)
    kwargs: dict[str, object] = {"future": True, "echo": echo}
    if db_url.startswith(_SQLITE_PREFIXES):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(db_url, **kwargs)
    if db_url.startswith(_SQLITE_PREFIXES):
        _configure_sqlite(engine)
    return engine


def _configure_sqlite(engine: Engine) -> None:
    """Enable foreign keys and WAL where the dialect supports it."""

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        # WAL is unavailable for in-memory databases; ignore failures silently.
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def init_database(engine: Engine) -> None:
    """Create all tables if they do not exist (idempotent)."""
    Base.metadata.create_all(engine)
    logger.info("database initialised", extra={"tables": sorted(Base.metadata.tables)})


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    """Provide a transactional session: commits on success, rolls back on error."""
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
