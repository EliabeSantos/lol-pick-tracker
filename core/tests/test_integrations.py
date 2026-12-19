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

    def test_lcu_client_reports_unavailable(self):
        client = create_lcu_client()
        assert client.is_available() is False
        with pytest.raises(IntegrationUnavailable, match="not implemented"):
            client.champ_select_session()

    def test_riot_config_from_env(self, monkeypatch):
        monkeypatch.setenv("RIOT_API_KEY", "k")
        monkeypatch.setenv("RIOT_REGION", "br1")
        config = RiotApiConfig.from_env()
        assert config.api_key == "k"
        assert config.region == "br1"
        assert config.configured is True
