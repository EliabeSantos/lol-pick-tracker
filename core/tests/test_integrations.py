"""Integration boundaries: lockfile parsing and honest unavailable clients."""

from __future__ import annotations

from pathlib import Path

import pytest

from pick_tracker.integrations import (
    IntegrationError,
    IntegrationUnavailable,
    RiotApiConfig,
    create_lcu_client,
    create_riot_client,
    default_lockfile_path,
    lcu,
    parse_lockfile,
    probe_lockfile,
)


class TestLockfile:
    def test_parse_valid_lockfile(self):
        info = parse_lockfile("LeagueClient:12345:54321:s3cr3t:http\n")
        assert info.pid == 12345
        assert info.port == 54321
        assert info.password == "s3cr3t"
        assert info.protocol == "http"
        assert info.base_url == "http://127.0.0.1:54321"

    @pytest.mark.parametrize(
        "content",
        [
            "",
            "garbage",
            "LeagueClient:abc:123:pw:http",  # non-integer pid
            "OtherClient:1:2:pw:http",  # wrong prefix
            "LeagueClient:1:2:pw",  # too few fields
        ],
    )
    def test_parse_invalid_lockfile(self, content: str):
        with pytest.raises(IntegrationError):
            parse_lockfile(content)

    def test_probe_missing_lockfile(self, tmp_path: Path):
        probe = probe_lockfile(tmp_path / "nope.lockfile")
        assert probe.lockfile_found is False
        assert probe.running is False

    def test_probe_running_client(self, tmp_path: Path):
        path = tmp_path / "lockfile"
        path.write_text("LeagueClient:99:61791:pw:http", encoding="utf-8")
        probe = probe_lockfile(path)
        assert probe.lockfile_found is True
        assert probe.running is True

    def test_probe_corrupt_lockfile(self, tmp_path: Path):
        path = tmp_path / "lockfile"
        path.write_text("nonsense", encoding="utf-8")
        probe = probe_lockfile(path)
        assert probe.lockfile_found is True
        assert probe.running is False

    def test_default_path_env_override(self, monkeypatch, tmp_path: Path):
        monkeypatch.setenv("LCU_LOCKFILE", str(tmp_path / "custom.lockfile"))
        assert default_lockfile_path() == tmp_path / "custom.lockfile"

    def test_default_path_prefers_existing_windows_install(self, monkeypatch, tmp_path: Path):
        monkeypatch.setattr("sys.platform", "win32")
        monkeypatch.delenv("LCU_LOCKFILE", raising=False)
        program_files = tmp_path / "Program Files"
        install = program_files / "Riot Games" / "League of Legends"
        install.mkdir(parents=True)
        (install / "lockfile").write_text("LeagueClient:1:2:pw:https", encoding="utf-8")
        monkeypatch.setenv("PROGRAMFILES", str(program_files))
        monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path / "x86"))
        monkeypatch.delenv("SystemDrive", raising=False)

        assert default_lockfile_path() == install / "lockfile"
        assert probe_lockfile().running is True

    def test_default_path_windows_falls_back_to_expected_location(self, monkeypatch):
        monkeypatch.setattr("sys.platform", "win32")
        for variable in ("LCU_LOCKFILE", "PROGRAMFILES", "PROGRAMFILES(X86)", "SystemDrive"):
            monkeypatch.delenv(variable, raising=False)

        path = default_lockfile_path()
        assert path is not None
        assert path.name == "lockfile"
        assert path.parts[-3:-1] == ("Riot Games", "League of Legends")

    def test_default_path_scans_wsl_mounted_drives(self, monkeypatch, tmp_path: Path):
        # Force the non-Windows branch so this test behaves the same on CI.
        monkeypatch.setattr("sys.platform", "linux")
        install = tmp_path / "c" / "Riot Games" / "League of Legends"
        install.mkdir(parents=True)
        (install / "lockfile").write_text("LeagueClient:7:8:pw:https", encoding="utf-8")
        (tmp_path / "d").mkdir()
        monkeypatch.delenv("LCU_LOCKFILE", raising=False)
        monkeypatch.setattr(lcu, "WSL_MOUNT_ROOT", tmp_path)

        assert default_lockfile_path() == install / "lockfile"
        assert probe_lockfile().running is True

    def test_default_path_reports_install_when_client_is_closed(self, monkeypatch, tmp_path: Path):
        monkeypatch.setattr("sys.platform", "linux")
        install = tmp_path / "c" / "Riot Games" / "League of Legends"
        install.mkdir(parents=True)  # installed, but no lockfile -> not running
        monkeypatch.delenv("LCU_LOCKFILE", raising=False)
        monkeypatch.setattr(lcu, "WSL_MOUNT_ROOT", tmp_path)

        assert default_lockfile_path() == install / "lockfile"
        probe = probe_lockfile()
        assert probe.lockfile_found is False
        assert probe.running is False

    def test_default_path_none_without_any_windows_install(self, monkeypatch, tmp_path: Path):
        monkeypatch.setattr("sys.platform", "linux")
        monkeypatch.delenv("LCU_LOCKFILE", raising=False)
        monkeypatch.setattr(lcu, "WSL_MOUNT_ROOT", tmp_path)  # empty mount root

        assert default_lockfile_path() is None
        probe = probe_lockfile()
        assert probe.lockfile_path == "(not configured)"
        assert probe.running is False


class TestUnavailableClients:
    def test_riot_client_reports_unconfigured(self):
        client = create_riot_client(RiotApiConfig(api_key=None))
        assert client.is_configured() is False

    def test_riot_client_raises_instead_of_faking_data(self):
        client = create_riot_client(RiotApiConfig(api_key="test-key"))
        assert client.is_configured() is True
        with pytest.raises(IntegrationUnavailable, match="not implemented"):
            client.get_match_ids("some-puuid")
        with pytest.raises(IntegrationUnavailable, match="not implemented"):
            client.get_match("EUW1-1")

    def test_lcu_factory_builds_the_read_only_local_client(self):
        assert isinstance(create_lcu_client(), lcu.LocalLcuClient)

    def test_lcu_client_reports_unavailable_without_a_lockfile(self, tmp_path: Path):
        client = lcu.LocalLcuClient(tmp_path / "missing-lockfile")
        assert client.is_available() is False
        with pytest.raises(IntegrationUnavailable, match="League client is not running"):
            client.champ_select_session()

    def test_riot_config_from_env(self, monkeypatch):
        monkeypatch.setenv("RIOT_API_KEY", "k")
        monkeypatch.setenv("RIOT_REGION", "br1")
        config = RiotApiConfig.from_env()
        assert config.api_key == "k"
        assert config.region == "br1"
        assert config.configured is True


class _ActiveGameClient:
    def __init__(self, phase, *, session=None, champ=None):
        self.phase = phase
        self.session = session or {}
        self.champ = champ or {}

    def gameflow_phase(self):
        return self.phase

    def gameflow_session(self):
        return self.session

    def champ_select_session(self):
        return self.champ


class TestActiveGameId:
    def test_reads_game_id_from_live_gameflow(self):
        client = _ActiveGameClient("InProgress", session={"gameData": {"gameId": 3317612496}})
        assert lcu.current_active_game_id(client) == "3317612496"

    def test_reads_game_id_from_champion_select(self):
        client = _ActiveGameClient("ChampSelect", champ={"gameId": 3317607596})
        assert lcu.current_active_game_id(client) == "3317607596"

    def test_returns_none_in_lobby_or_on_client_error(self):
        assert lcu.current_active_game_id(_ActiveGameClient("Lobby")) is None

        class FailingClient(_ActiveGameClient):
            def gameflow_phase(self):
                raise IntegrationUnavailable("offline")

        assert lcu.current_active_game_id(FailingClient("InProgress")) is None
