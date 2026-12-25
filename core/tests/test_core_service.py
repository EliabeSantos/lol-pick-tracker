"""Core facade behaviour: settings, ping, ingest and query methods."""

from __future__ import annotations

import json

from pick_tracker.config import CoreConfig
from pick_tracker.domain.events import MatchCompleted, MatchDiscovered, SwapRequestDetected
from pick_tracker.integrations.lcu import LcuConnectionProbe
from pick_tracker.ipc.payloads import MatchesListPayload, SettingsUpdatePayload
from pick_tracker.services import core as core_module
from pick_tracker.services.core import Core
from pick_tracker.services.settings_store import DEFAULT_SETTINGS, SettingsStore


class TestPing:
    def test_ping_reports_healthy_core(self, core):
        result = core.ping()
        assert result.status == "ok"
        assert result.db_initialized is True
        assert result.version
        assert result.collector == "none"
        assert result.collector_running is False

    def test_ping_after_switching_collector(self, core):
        core.update_settings(SettingsUpdatePayload(collector="mock"))
        result = core.ping()
        assert result.collector == "mock"
        assert result.collector_running is True


class TestSettings:
    def test_default_settings(self, core):
        settings = core.get_settings()
        assert settings.user_puuid is None
        assert settings.collector == "none"
        assert settings.data_dir
        assert settings.db_path.endswith(".db")
        assert settings.lcu.running is False

    def test_settings_report_a_detected_league_client(self, core, monkeypatch):
        """A running client (as seen by the probe) must surface in settings."""
        monkeypatch.setattr(
            core_module,
            "probe_lockfile",
            lambda: LcuConnectionProbe(
                lockfile_path="/mnt/c/Riot Games/League of Legends/lockfile",
                lockfile_found=True,
                running=True,
            ),
        )
        lcu = core.get_settings().lcu
        assert lcu.running is True
        assert lcu.lockfile_found is True
        assert lcu.lockfile_path.endswith("lockfile")

    def test_update_user_puuid_persists(self, core):
        core.update_settings(SettingsUpdatePayload(user_puuid="abc123"))
        assert core.get_settings().user_puuid == "abc123"
        # A fresh Core over the same data dir must see the same value.
        core.close()
        fresh = Core(core.config)
        try:
            assert fresh.get_settings().user_puuid == "abc123"
        finally:
            fresh.close()

    def test_clear_user_puuid(self, core):
        core.update_settings(SettingsUpdatePayload(user_puuid="abc123"))
        core.update_settings(SettingsUpdatePayload(user_puuid=None))
        assert core.get_settings().user_puuid is None

    def test_update_collector_rebuilds_it(self, core):
        settings = core.update_settings(SettingsUpdatePayload(collector="lcu"))
        assert settings.collector == "lcu"
        assert settings.collector_running is True

    def test_settings_file_is_json_on_disk(self, core):
        core.update_settings(SettingsUpdatePayload(user_puuid="xyz"))
        data = json.loads(core.config.settings_path.read_text(encoding="utf-8"))
        assert data["user_puuid"] == "xyz"


class TestQueriesThroughCore:
    def test_empty_results_over_core(self, core):
        page = core.list_matches(MatchesListPayload())
        assert page.total == 0
        assert page.items == []
        overview = core.overview()
        assert overview.total_matches == 0

    def test_ingest_then_query(self, core):
        core.ingest(
            [
                MatchDiscovered(type="match.discovered", riot_match_id="EUW1-core"),
                SwapRequestDetected(
                    type="swap.requested", riot_match_id="EUW1-core", requester_position="MID"
                ),
                MatchCompleted(type="match.completed", riot_match_id="EUW1-core", player_win=True),
            ]
        )
        overview = core.overview()
        assert overview.total_matches == 1
        assert overview.total_swap_requests == 1
        assert overview.unknown_swap_outcomes == 1
        page = core.list_matches(MatchesListPayload())
        assert page.items[0].riot_match_id == "EUW1-core"
        assert page.items[0].swap_status == "pending"

    def test_ingest_is_idempotent_for_match_discovery(self, core):
        event = MatchDiscovered(type="match.discovered", riot_match_id="EUW1-same")
        core.ingest([event, event, event])
        assert core.overview().total_matches == 1

    def test_stats_endpoints_return_models(self, core):
        assert core.swap_stats().total_requests == 0
        assert core.position_stats().items == []
        assert core.draft_stats().position_win_rates == []


class TestSettingsStore:
    def test_defaults_when_file_missing(self, tmp_path):
        store = SettingsStore(tmp_path / "settings.json")
        assert store.load() == DEFAULT_SETTINGS

    def test_round_trip(self, tmp_path):
        store = SettingsStore(tmp_path / "settings.json")
        store.save({"user_puuid": "p", "collector": "mock", "future_key": 1})
        loaded = store.load()
        assert loaded["user_puuid"] == "p"
        assert loaded["collector"] == "mock"
        assert loaded["future_key"] == 1  # forward compatibility

    def test_corrupt_file_returns_defaults(self, tmp_path):
        path = tmp_path / "settings.json"
        path.write_text("{ not json", encoding="utf-8")
        assert SettingsStore(path).load() == DEFAULT_SETTINGS

    def test_invalid_collector_falls_back(self, tmp_path):
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"collector": "hacker"}), encoding="utf-8")
        assert SettingsStore(path).load()["collector"] == "none"

    def test_non_string_puuid_is_dropped(self, tmp_path):
        path = tmp_path / "settings.json"
        path.write_text(json.dumps({"user_puuid": 12345}), encoding="utf-8")
        assert SettingsStore(path).load()["user_puuid"] is None

    def test_atomic_save_leaves_no_temp_file(self, tmp_path):
        store = SettingsStore(tmp_path / "settings.json")
        store.save({"collector": "none"})
        assert store.path.exists()
        assert not (tmp_path / "settings.json.tmp").exists()


class TestCoreConstruction:
    def test_unknown_collector_in_settings_falls_back_safely(self, tmp_path):
        """A corrupt/unknown collector name must not brick startup."""
        config = CoreConfig(data_dir=tmp_path / "d")
        config.data_dir.mkdir(parents=True, exist_ok=True)
        config.settings_path.write_text(json.dumps({"collector": "bogus"}), encoding="utf-8")
        core = Core(config)
        try:
            assert core.ping().collector == "none"
            assert core.get_settings().collector == "none"
        finally:
            core.close()

    def test_database_file_is_created(self, core):
        assert core.config.database_path.exists()

    def test_close_is_idempotent(self, core):
        core.close()
        core.close()
