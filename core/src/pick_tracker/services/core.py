"""Application facade wiring configuration, database, services and collector."""

from __future__ import annotations

import logging

from sqlalchemy import Engine, inspect

from pick_tracker.collectors import Collector, CollectorStatus, create_collector
from pick_tracker.config import CoreConfig
from pick_tracker.database import build_engine, init_database, session_scope
from pick_tracker.domain.events import CoreEvent
from pick_tracker.integrations.lcu import (
    LcuConnectionProbe,
    current_active_game_id,
    probe_lockfile,
)
from pick_tracker.ipc.payloads import MatchesListPayload, SettingsUpdatePayload
from pick_tracker.services.dto import (
    AppSettings,
    DraftStats,
    LcuStatus,
    MatchPage,
    MatchReview,
    OverviewStats,
    PingResult,
    PositionStats,
    SwapStats,
)
from pick_tracker.services.ingestion import (
    EventIngestor,
    backfill_stored_draft_pick_positions,
    matches_missing_timeline_game_ids,
    matches_needing_recovery_game_ids,
    purge_abandoned_lcu_matches,
    purge_remake_matches,
    sanitize_legacy_swaps,
)
from pick_tracker.services.matches import MatchService
from pick_tracker.services.settings_store import SettingsStore
from pick_tracker.services.stats import StatsService

__all__ = ["Core"]

logger = logging.getLogger(__name__)


class Core:
    """The core process' single entry point for all operations.

    One :class:`Core` owns one database engine and one (possibly disabled)
    collector.  Every public method is safe to call from the IPC handler
    thread; database access is scoped to a short-lived session per call.
    """

    def __init__(self, config: CoreConfig | None = None, *, engine: Engine | None = None) -> None:
        self.config = config or CoreConfig()
        self.config.data_dir.mkdir(parents=True, exist_ok=True)
        self.engine = engine or build_engine(self.config.resolved_db_url)
        init_database(self.engine)
        active_game_id = current_active_game_id()
        preserve_riot_match_id = f"LCU-{active_game_id}" if active_game_id else None
        with session_scope(self.engine) as session:
            purged_remakes = purge_remake_matches(session)
            purged_abandoned = purge_abandoned_lcu_matches(
                session, preserve_riot_match_id=preserve_riot_match_id
            )
            sanitized_swaps = sanitize_legacy_swaps(session)
            backfilled_picks = backfill_stored_draft_pick_positions(session)
        if purged_remakes:
            logger.info("removed legacy remake matches", extra={"count": purged_remakes})
        if purged_abandoned:
            logger.info(
                "removed abandoned champion-select matches", extra={"count": purged_abandoned}
            )
        if sanitized_swaps:
            logger.info("sanitized legacy swap records", extra={"count": sanitized_swaps})
        if backfilled_picks:
            logger.info("backfilled stored draft-pick positions", extra={"count": backfilled_picks})

        self._settings_store = SettingsStore(self.config.settings_path)
        self._settings = self._settings_store.load()
        self.collector: Collector = create_collector(
            self._settings.get("collector", "none"),
            recovery_game_ids=self._pending_review_game_ids(),
            timeline_game_ids=self._pending_timeline_game_ids(),
        )
        self.collector.start(self._on_collector_event)
        logger.info(
            "core ready",
            extra={
                "data_dir": str(self.config.data_dir),
                "db": self.config.db_url or str(self.config.database_path),
                "collector": self._settings.get("collector"),
            },
        )

    # -- lifecycle ----------------------------------------------------------
    def close(self) -> None:
        try:
            self.collector.stop()
        finally:
            self.engine.dispose()

    # -- system -------------------------------------------------------------
    def ping(self) -> PingResult:
        from pick_tracker import __version__

        db_initialized = inspect(self.engine).has_table("matches")
        status = self.collector.status()
        return PingResult(
            status="ok",
            version=self.config.app_version or __version__,
            db_initialized=db_initialized,
            collector=status.name,
            collector_running=status.running,
        )

    # -- statistics ---------------------------------------------------------
    def overview(self) -> OverviewStats:
        with session_scope(self.engine) as session:
            return StatsService(session).overview()

    def swap_stats(self) -> SwapStats:
        with session_scope(self.engine) as session:
            return StatsService(session).swap_stats()

    def position_stats(self) -> PositionStats:
        with session_scope(self.engine) as session:
            return StatsService(session).position_stats()

    def draft_stats(self) -> DraftStats:
        with session_scope(self.engine) as session:
            return StatsService(session).draft_stats()

    # -- match history ------------------------------------------------------
    def list_matches(self, params: MatchesListPayload) -> MatchPage:
        with session_scope(self.engine) as session:
            service = MatchService(session, user_puuid=self._user_puuid)
            return service.list_matches(params)

    def review_match(self, match_id: int) -> MatchReview:
        with session_scope(self.engine) as session:
            service = MatchService(session, user_puuid=self._user_puuid)
            return service.review(match_id)

    # -- settings -----------------------------------------------------------
    def get_settings(self) -> AppSettings:
        probe = probe_lockfile()
        status = self.collector.status()
        return self._build_settings(probe, status)

    def update_settings(self, params: SettingsUpdatePayload) -> AppSettings:
        if "user_puuid" in params.model_fields_set:
            self._settings["user_puuid"] = params.user_puuid or None
        collector_changed = False
        if (
            "collector" in params.model_fields_set
            and params.collector is not None
            and params.collector != self._settings.get("collector")
        ):
            self._settings["collector"] = params.collector
            collector_changed = True
        self._settings_store.save(self._settings)
        if collector_changed:
            self.collector.stop()
            self.collector = create_collector(
                self._settings["collector"],
                recovery_game_ids=self._pending_review_game_ids(),
                timeline_game_ids=self._pending_timeline_game_ids(),
            )
            self.collector.start(self._on_collector_event)
            logger.info("collector changed", extra={"collector": self._settings["collector"]})
        return self.get_settings()

    # -- ingestion ----------------------------------------------------------
    def ingest(self, events: list[CoreEvent]) -> int:
        """Persist events (used by collectors and tests)."""
        with session_scope(self.engine) as session:
            return EventIngestor(session).handle_all(events)

    def _on_collector_event(self, event: CoreEvent) -> None:
        try:
            self.ingest([event])
        except Exception:
            logger.exception(
                "collector event could not be persisted", extra={"event_type": event.type}
            )

    # -- internals ----------------------------------------------------------
    def _pending_review_game_ids(self) -> list[str]:
        """Finished LCU matches still missing a complete post-game review."""
        with session_scope(self.engine) as session:
            return matches_needing_recovery_game_ids(session)

    def _pending_timeline_game_ids(self) -> list[str]:
        """Reviewed LCU matches whose timeline has not been captured yet."""
        with session_scope(self.engine) as session:
            return matches_missing_timeline_game_ids(session)

    @property
    def _user_puuid(self) -> str | None:
        value = self._settings.get("user_puuid")
        return value if isinstance(value, str) and value else None

    def _build_settings(self, probe: LcuConnectionProbe, status: CollectorStatus) -> AppSettings:
        db_path = self.config.db_url or str(self.config.database_path)
        return AppSettings(
            app_version=self.config.app_version,
            data_dir=str(self.config.data_dir),
            db_path=db_path,
            user_puuid=self._user_puuid,
            collector=status.name,
            collector_running=status.running,
            collector_detail=status.detail,
            lcu=LcuStatus(
                lockfile_path=probe.lockfile_path,
                lockfile_found=probe.lockfile_found,
                running=probe.running,
            ),
        )
