"""LCU collector result recovery, especially when the client skips the
post-game screen and jumps straight back to the menu.

The collector is driven through ``_poll()`` directly (no background thread)
with a scripted fake client, so every test is deterministic.
"""

from __future__ import annotations

from datetime import timedelta

import pytest

import pick_tracker.collectors.lcu as lcu_module
from pick_tracker.collectors.lcu import LcuCollector


class FakeLcuClient:
    """Scriptable stand-in for the read-only LCU client."""

    def __init__(self) -> None:
        self.phase: str | None = "Lobby"
        self.champ: dict[str, object] = {}
        self.flow: dict[str, object] = {}
        self.eog: dict[str, object] = {}
        self.history: dict[str, object] = {}
        self.summoner: dict[str, object] = {}
        self.swaps: list[dict[str, object]] = []

    def is_available(self) -> bool:
        return True

    def champ_select_session(self) -> dict[str, object]:
        return self.champ

    def gameflow_phase(self) -> str | None:
        return self.phase

    def gameflow_session(self) -> dict[str, object]:
        return self.flow

    def end_of_game_stats(self) -> dict[str, object]:
        return self.eog

    def current_summoner(self) -> dict[str, object]:
        return self.summoner

    def match_history(self) -> dict[str, object]:
        return self.history

    def pick_order_swaps(self) -> list[dict[str, object]]:
        return self.swaps


@pytest.fixture(autouse=True)
def instant_recovery(monkeypatch) -> None:
    """Remove the retry throttle so each poll may run a recovery pass."""
    monkeypatch.setattr(lcu_module, "RECOVERY_RETRY_SECONDS", 0.0)


@pytest.fixture
def client() -> FakeLcuClient:
    return FakeLcuClient()


@pytest.fixture
def harness(client: FakeLcuClient):
    collector = LcuCollector(client)
    events: list = []
    collector._callback = events.append  # deterministic: no background thread
    return collector, events


def enter_champ_select(client: FakeLcuClient, game_id: int, *, summoner_id: int = 555) -> None:
    client.phase = "ChampSelect"
    client.champ = {
        "gameId": game_id,
        "queueId": 420,
        "gameMode": "CLASSIC",
        "localPlayerCellId": 0,
        "myTeam": [
            {
                "cellId": 0,
                "summonerId": summoner_id,
                "assignedPosition": "middle",
                "championId": 23,
            }
        ],
    }


def enter_live_game(client: FakeLcuClient, game_id: int) -> None:
    client.phase = "InProgress"
    client.flow = {
        "gameData": {"gameId": game_id, "queue": {"id": 420}},
        "map": {"gameMode": "CLASSIC"},
    }


def history_game(game_id: int = 111) -> dict[str, object]:
    """A match-history entry with four players (two teams), local player first."""

    def stats(win: bool, **extra: int) -> dict[str, object]:
        base: dict[str, object] = {
            "win": win,
            "kills": 0,
            "deaths": 0,
            "assists": 0,
            "minionsKilled": 100,
            "neutralMinionsKilled": 10,
            "goldEarned": 9000,
            "totalDamageDealtToChampions": 10000,
            "visionScore": 20,
            "wardsPlaced": 5,
            "turretKills": 0,
            "inhibitorKills": 0,
            "dragonKills": 0,
            "baronKills": 0,
            "riftHeraldKills": 0,
        }
        base.update(extra)
        return base

    return {
        "gameId": game_id,
        "queueId": 420,
        "gameMode": "CLASSIC",
        "gameCreation": 1_760_000_000_000,  # milliseconds since epoch
        "gameDuration": 1500,
        "participants": [
            {
                "participantId": 1,
                "teamId": 100,
                "championId": 23,
                "stats": stats(
                    True,
                    kills=5,
                    deaths=2,
                    assists=10,
                    minionsKilled=220,
                    neutralMinionsKilled=15,
                    goldEarned=13000,
                    totalDamageDealtToChampions=25000,
                    visionScore=42,
                    wardsPlaced=9,
                    turretKills=2,
                    inhibitorKills=1,
                    dragonKills=1,
                    baronKills=1,
                    riftHeraldKills=1,
                    item0=1001,
                    item1=3040,
                    item6=3340,
                ),
                "timeline": {"lane": "MIDDLE", "role": "SOLO"},
            },
            {
                "participantId": 2,
                "teamId": 100,
                "championId": 64,
                "stats": stats(True, kills=1, deaths=4, assists=12),
                "timeline": {"lane": "JUNGLE", "role": "NONE"},
            },
            {
                "participantId": 3,
                "teamId": 200,
                "championId": 103,
                "stats": stats(False, kills=3, deaths=6, assists=4),
                "timeline": {"lane": "BOTTOM", "role": "DUO_CARRY"},
            },
            {
                "participantId": 4,
                "teamId": 200,
                "championId": 40,
                "stats": stats(False, kills=0, deaths=7, assists=9),
                "timeline": {"lane": "BOTTOM", "role": "DUO_SUPPORT"},
            },
        ],
        "participantIdentities": [
            {
                "participantId": 1,
                "player": {"summonerId": 555, "puuid": "puuid-1", "summonerName": "Player"},
            },
            {"participantId": 2, "player": {"summonerId": 556}},
            {"participantId": 3, "player": {"summonerId": 557}},
            {"participantId": 4, "player": {"summonerId": 558}},
        ],
    }


def eog_block(game_id: int = 111) -> dict[str, object]:
    """An end-of-game stats block as the post-game screen provides it."""

    def player(
        summoner_id: int, champion_id: int, position: str, **extra: int
    ) -> dict[str, object]:
        stats: dict[str, object] = {
            "CHAMPIONS_KILLED": 5,
            "NUM_DEATHS": 2,
            "ASSISTS": 10,
            "MINIONS_KILLED": 200,
            "NEUTRAL_MINIONS_KILLED": 10,
            "GOLD_EARNED": 12000,
            "TOTAL_DAMAGE_DEALT_TO_CHAMPIONS": 20000,
            "VISION_SCORE": 40,
            "WARD_PLACED": 8,
            "ITEM0": 1001,
            "ITEM6": 3340,
        }
        stats.update(extra)
        return {
            "summonerId": summoner_id,
            "championId": champion_id,
            "detectedTeamPosition": position,
            "stats": stats,
        }

    return {
        "gameId": game_id,
        "queueId": 420,
        "gameMode": "CLASSIC",
        "gameLength": 1500,
        "summonerId": 555,
        "teams": [
            {
                "teamId": 100,
                "isPlayerTeam": True,
                "isWinningTeam": True,
                "players": [player(555, 23, "MIDDLE")],
            },
            {
                "teamId": 200,
                "isPlayerTeam": False,
                "isWinningTeam": False,
                "players": [player(999, 103, "BOTTOM")],
            },
        ],
    }


def reviews(events: list) -> list:
    return [e for e in events if e.type == "match.reviewed"]


class TestRecoveryFromMatchHistory:
    def test_full_review_recovered_when_client_skips_postgame(self, client: FakeLcuClient, harness):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()
        assert [e.type for e in events] == ["match.discovered"]

        # The game ends and the client jumps straight back to the menu: no
        # post-game phases, no end-of-game stats block.
        client.phase = "Lobby"
        client.eog = {}
        collector._poll()
        assert reviews(events) == []  # history not synced yet

        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        client.history = {"games": {"games": [history_game(111)]}}
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        review = found[0]
        assert review.riot_match_id == "LCU-111"
        assert review.player_win is True  # the result the UI needs
        assert review.queue_id == 420
        assert review.game_mode == "CLASSIC"
        assert review.duration_seconds == 1500
        assert review.started_at is not None
        assert review.ended_at == review.started_at + timedelta(seconds=1500)

        user = next(p for p in review.participants if p.is_user)
        assert user.team_position == "MID"  # timeline lane MIDDLE -> app vocabulary
        assert (user.kills, user.deaths, user.assists) == (5, 2, 10)
        assert user.cs == 235
        assert user.items == [1001, 3040, 3340]

        assert len(review.teams) == 2
        own_team = next(t for t in review.teams if t.is_user_team)
        other_team = next(t for t in review.teams if not t.is_user_team)
        assert (own_team.win, other_team.win) == (True, False)
        assert own_team.kills == 6
        assert (own_team.towers, own_team.dragons, own_team.barons) == (2, 1, 1)

        # The review carries the result, so no redundant match.completed.
        assert [e.type for e in events] == ["match.discovered", "match.reviewed"]

        # Nothing more is emitted once the game is fully recovered.
        collector._poll()
        assert len(events) == 2

    def test_identity_resolved_by_puuid_when_champ_select_summoner_id_is_zero(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111, summoner_id=0)  # migrated-account placeholder
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        # current-summoner provides the PUUID; history identities only carry
        # the PUUID, so recovery must not depend on the champ-select ID.
        client.summoner = {"puuid": "puuid-1"}
        game = history_game(111)
        for identity in game["participantIdentities"]:
            identity["player"] = {"puuid": "puuid-1"} if identity["participantId"] == 1 else {}
        client.history = {"games": {"games": [game]}}
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert found[0].player_win is True
        user = next(p for p in found[0].participants if p.is_user)
        assert user.champion_id == 23

    def test_previous_game_survives_a_new_draft(self, client: FakeLcuClient, harness):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        # Game ends, history has not synced, and the player queues again.
        client.phase = "Lobby"
        client.eog = {}
        collector._poll()
        enter_champ_select(client, 222)
        collector._poll()
        assert collector._current_game_id == "222"

        # History syncs with only the previous game in it.
        client.history = {"games": {"games": [history_game(111)]}}
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert found[0].riot_match_id == "LCU-111"
        assert found[0].player_win is True

    def test_gives_up_after_attempt_cap_without_requeueing(
        self, client: FakeLcuClient, harness, monkeypatch
    ):
        monkeypatch.setattr(lcu_module, "MAX_RECOVERY_ATTEMPTS", 3)
        collector, _events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        client.history = {"games": {"games": []}}  # never syncs
        for _ in range(3):  # third attempt hits the cap
            collector._poll()

        assert collector._recovery_queue == []
        assert collector.status().detail == "resultado da partida indisponível nas fontes locais"
        collector._poll()  # must not re-queue the abandoned game
        collector._poll()
        assert collector._recovery_queue == []


class TestEndOfGameStatsPath:
    def test_postgame_screen_still_produces_a_review(self, client: FakeLcuClient, harness):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "EndOfGame"
        client.eog = eog_block(111)
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        review = found[0]
        assert review.player_win is True
        assert review.duration_seconds == 1500
        user = next(p for p in review.participants if p.is_user)
        assert user.team_position == "MID"  # detectedTeamPosition MIDDLE normalized
        assert collector.status().detail == "revisão da partida salva"

        # Fully recovered: no history fetch and no duplicate events.
        collector._poll()
        assert len(events) == 2

    def test_stale_block_of_another_game_is_not_attached(self, client: FakeLcuClient, harness):
        collector, events = harness
        enter_champ_select(client, 222)
        collector._poll()
        enter_live_game(client, 222)
        collector._poll()

        client.phase = "Lobby"
        client.eog = eog_block(111)  # cached block of the previous game
        client.history = {"games": {"games": [history_game(222)]}}
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert found[0].riot_match_id == "LCU-222"


class TestWinOnlyFallback:
    def test_result_recovered_even_when_scoreboard_cannot_be_mapped(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        game = history_game(111)
        # Identities point at other accounts: no participant can be mapped.
        for identity in game["participantIdentities"]:
            identity["player"] = {"summonerId": 999}
        game["gameEndOfGameResult"] = "Loss"
        client.history = {"games": {"games": [game]}}
        collector._poll()

        completed = [e for e in events if e.type == "match.completed"]
        assert len(completed) == 1
        assert completed[0].player_win is False
        assert completed[0].riot_match_id == "LCU-111"
        assert reviews(events) == []


class TestResultParsing:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (True, True),
            (False, False),
            ("Win", True),
            ("Loss", False),
            ("Remake", None),
            (None, None),
        ],
    )
    def test_parse_win(self, value, expected):
        assert lcu_module._parse_win(value) is expected

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("MIDDLE", "MID"),
            ("middle", "MID"),
            ("UTILITY", "SUPPORT"),
            ("JUGGLE", "JUNGLE"),
            ("TOP", "TOP"),
            (None, None),
        ],
    )
    def test_normalize_position(self, value, expected):
        assert lcu_module._normalize_position(value) is expected
