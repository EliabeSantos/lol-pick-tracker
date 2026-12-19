"""Timestamp column type that always round-trips timezone-aware UTC values.

SQLite has no native timestamp type; SQLAlchemy serialises ``datetime`` objects
to ISO strings.  This decorator guarantees the contract required by the data
model:

* values written to the database are converted to UTC and stored without a
  suffix (so rows are comparable regardless of the writer's local zone);
* values read back are always timezone-aware UTC datetimes.

Naive datetimes are interpreted as UTC (documented in ``docs/DATA_MODEL.md``)
so that legacy or third-party inserts never silently produce local-time rows.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator

__all__ = ["UTCDateTime"]


class UTCDateTime(TypeDecorator[datetime]):
    """A ``DateTime`` column that stores UTC and returns aware UTC datetimes."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, _dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)  # naive values are assumed to be UTC
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, _dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "UTCDateTime()"

    # TypeDecorator requires these for mypy/pyright; harmless at runtime.
    def copy(self, **kw: Any) -> UTCDateTime:  # type: ignore[override]
        return super().copy(**kw)  # type: ignore[return-value]
