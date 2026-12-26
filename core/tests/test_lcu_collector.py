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
        self.details: dict[str, dict[str, object]] = {}
        self.timelines: dict[str, dict[str, object]] = {}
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

    def match_details(self, game_id: str) -> dict[str, object]:
        return self.details.get(str(game_id), {})

    def game_timeline(self, game_id: str) -> dict[str, object]:
        return self.timelines.get(str(game_id), {})

    def pick_order_swaps(self) -> list[dict[str, object]]:
        return self.swaps


@pytest.fixture(autouse=True)
def instant_recovery(monkeypatch) -> None:
    """Remove the retry throttle so each poll may run a recovery pass."""
    monkeypatch.setattr(lcu_module, "RECOVERY_RETRY_SECONDS", 0.0)
    monkeypatch.setattr(lcu_module, "RECOVERY_DETAIL_RETRY_SECONDS", 0.0)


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


_PICK_ORDER_CELLS = (0, 5, 6, 1, 2, 7, 8, 3, 4, 9)


def pick_order_session(game_id: int = 111) -> dict[str, object]:
    """Champion-select session shaped like current LCU payloads.

    ``pickTurn`` is 0 on every action (as real clients send), so the pick
    order must come from the position of each pick action in the list.
    """
    return {
        "gameId": game_id,
        "queueId": 420,
        "gameMode": "CLASSIC",
        "localPlayerCellId": 5,
        "myTeam": [
            {
                "cellId": 5,
                "summonerId": 555,
                "assignedPosition": "utility",
                "championId": 0,
                "championPickIntent": 0,
            },
            {
                "cellId": 6,
                "summonerId": 0,
                "assignedPosition": "middle",
                "championId": 0,
                "championPickIntent": 0,
            },
        ],
        "actions": [
            [
                {
                    "id": 10 + index,
                    "actorCellId": cell_id,
                    "type": "pick",
                    "pickTurn": 0,
                    "championId": 0,
                    "completed": False,
                }
            ]
            for index, cell_id in enumerate(_PICK_ORDER_CELLS)
        ],
    }


def set_pick(session: dict[str, object], cell_id: int, champion_id: int) -> None:
    actions = session["actions"]
    assert isinstance(actions, list)
    for group in actions:
        for action in group:
            if action["type"] == "pick" and action["actorCellId"] == cell_id:
                action["championId"] = champion_id


def swap_pick_actions(session: dict[str, object], cell_a: int, cell_b: int) -> None:
    actions = session["actions"]
    assert isinstance(actions, list)
    action_a: dict[str, object] | None = None
    action_b: dict[str, object] | None = None
    for group in actions:
        for action in group:
            if action["type"] != "pick":
                continue
            if action["actorCellId"] == cell_a:
                action_a = action
            elif action["actorCellId"] == cell_b:
                action_b = action
    assert action_a is not None and action_b is not None
    action_a["actorCellId"], action_b["actorCellId"] = cell_b, cell_a
    action_a["championId"], action_b["championId"] = (
        action_b["championId"],
        action_a["championId"],
    )


def planning_cell_swap_session(game_id: int = 111) -> dict[str, object]:
    """Real LCU shape for an incoming pick-order request in PLANNING.

    Local player starts in SUPPORT (cell 4, last pick) and the requester in
    TOP (cell 0, first pick). Identifiers mirror a hidden opponent (obfuscated
    fields) plus the unhidden local player.
    """
    return {
        "gameId": game_id,
        "queueId": 420,
        "gameMode": "CLASSIC",
        "localPlayerCellId": 4,
        "myTeam": [
            {
                "cellId": 4,
                "summonerId": 555,
                "puuid": "user-puuid",
                "assignedPosition": "utility",
                "championId": 0,
                "championPickIntent": 0,
            },
            {
                "cellId": 0,
                "summonerId": 0,
                "obfuscatedSummonerId": 777,
                "obfuscatedPuuid": "counterpart-opuuid",
                "assignedPosition": "top",
                "championId": 0,
                "championPickIntent": 0,
            },
        ],
        "actions": [
            [
                {
                    "id": 10 + index,
                    "actorCellId": cell_id,
                    "type": "pick",
                    "pickTurn": 0,
                    "championId": 0,
                    "completed": False,
                }
            ]
            for index, cell_id in enumerate(_PICK_ORDER_CELLS)
        ],
    }


def swap_player_cells(session: dict[str, object], cell_a: int, cell_b: int) -> None:
    """Model LCU accepting a pick-order swap by exchanging the players' cells."""
    team = session["myTeam"]
    assert isinstance(team, list)
    for player in team:
        if player["cellId"] == cell_a:
            player["cellId"] = cell_b
        elif player["cellId"] == cell_b:
            player["cellId"] = cell_a
    local = session["localPlayerCellId"]
    if local == cell_a:
        session["localPlayerCellId"] = cell_b
    elif local == cell_b:
        session["localPlayerCellId"] = cell_a
    actions = session["actions"]
    assert isinstance(actions, list)
    action_a: dict[str, object] | None = None
    action_b: dict[str, object] | None = None
    for group in actions:
        for action in group:
            if action["type"] != "pick":
                continue
            if action["actorCellId"] == cell_a:
                action_a = action
            elif action["actorCellId"] == cell_b:
                action_b = action
    assert action_a is not None and action_b is not None
    action_a["championId"], action_b["championId"] = (
        action_b["championId"],
        action_a["championId"],
    )


def draft_pick_session(
    game_id: int = 111, *, has_simultaneous_picks: bool = True
) -> dict[str, object]:
    positions = ("top", "jungle", "middle", "bottom", "utility")
    ally_champions = (10, 11, 99, 29, 43)
    enemy_champions = (103, 64, 157, 22, 111)

    def team(cells: range) -> list[dict[str, object]]:
        return [
            {
                "cellId": cell_id,
                "assignedPosition": position,
                "championId": 0,
                "championPickIntent": 0,
            }
            for cell_id, position in zip(cells, positions, strict=True)
        ]

    def pick_action(action_id: int, cell_id: int, champion_id: int, *, completed: bool = True):
        return {
            "id": action_id,
            "actorCellId": cell_id,
            "type": "pick",
            "pickTurn": 0,
            "championId": champion_id,
            "completed": completed,
        }

    return {
        "gameId": game_id,
        "localPlayerCellId": 0,
        "hasSimultaneousPicks": has_simultaneous_picks,
        "myTeam": team(range(5)),
        "theirTeam": team(range(5, 10)),
        "actions": [
            [{"id": 1, "actorCellId": 0, "type": "ban", "completed": True}],
            [pick_action(100, 0, ally_champions[0]), pick_action(105, 5, enemy_champions[0])],
            [pick_action(101, 1, ally_champions[1]), pick_action(106, 6, enemy_champions[1])],
            [pick_action(102, 2, ally_champions[2]), pick_action(107, 7, enemy_champions[2])],
            [pick_action(103, 3, ally_champions[3]), pick_action(108, 8, enemy_champions[3])],
            [
                pick_action(104, 4, ally_champions[4], completed=False),
                pick_action(109, 9, enemy_champions[4]),
            ],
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


class TestChampionSelectSwaps:
    def _start(self, client: FakeLcuClient, session: dict[str, object], swaps: list) -> None:
        client.phase = "ChampSelect"
        client.champ = session
        client.swaps = swaps

    def test_outgoing_swap_uses_action_order_and_hovered_champions(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        session = pick_order_session()
        set_pick(session, 5, 43)
        set_pick(session, 6, 131)
        self._start(client, session, [{"id": 27, "cellId": 6, "state": "SENT"}])
        collector._poll()
        assert events == []  # buffered until the draft turns into a game

        enter_live_game(client, 111)
        collector._poll()
        detected = [e for e in events if e.type == "swap.requested"]
        assert len(detected) == 1
        event = detected[0]
        assert event.request_direction == "outgoing"
        assert event.user_position == "SUPPORT"
        assert event.requester_position == "SUPPORT"
        assert event.user_original_pick_order == 2
        assert event.champion_id == 43
        assert event.counterpart_champion_id == 131

    def test_incoming_swap_reports_requester_position(self, client: FakeLcuClient, harness):
        collector, events = harness
        session = pick_order_session()
        set_pick(session, 5, 43)
        set_pick(session, 6, 131)
        self._start(client, session, [{"id": 27, "cellId": 6, "state": "RECEIVED"}])
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        event = next(e for e in events if e.type == "swap.requested")
        assert event.request_direction == "incoming"
        assert event.user_position == "SUPPORT"
        assert event.requester_position == "MID"
        assert event.user_original_pick_order == 2
        assert event.requester_original_pick_order == 3
        assert (event.champion_id, event.counterpart_champion_id) == (43, 131)

    def test_unknown_champions_are_none_not_zero(self, client: FakeLcuClient, harness):
        collector, events = harness
        session = pick_order_session()
        self._start(client, session, [{"id": 27, "cellId": 6, "state": "SENT"}])
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        event = next(e for e in events if e.type == "swap.requested")
        assert event.champion_id is None
        assert event.counterpart_champion_id is None

    def test_resolution_refreshes_hovered_champions_and_final_order(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        session = pick_order_session()
        self._start(client, session, [{"id": 27, "cellId": 6, "state": "SENT"}])
        collector._poll()

        # Champions became known while the contract was still pending.
        set_pick(session, 5, 43)
        set_pick(session, 6, 131)
        swap_pick_actions(session, 5, 6)
        client.swaps = [{"id": 27, "cellId": 6, "state": "ACCEPTED"}]
        collector._poll()
        assert events == []
        enter_live_game(client, 111)
        collector._poll()

        assert [e.type for e in events] == ["swap.requested", "swap.resolved"]
        event = next(e for e in events if e.type == "swap.resolved")
        assert event.accepted is True
        assert event.user_final_pick_order == 3
        assert event.requester_final_pick_order == 3
        assert event.user_champion_id == 43
        assert event.counterpart_champion_id == 131

    def test_available_with_swapped_action_order_counts_as_accepted(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        session = pick_order_session()
        self._start(client, session, [{"id": 27, "cellId": 6, "state": "SENT"}])
        collector._poll()

        # LCU sometimes returns the contract to AVAILABLE after reordering
        # the pick actions to reflect the accepted swap.
        swap_pick_actions(session, 5, 6)
        client.swaps = [{"id": 27, "cellId": 6, "state": "AVAILABLE"}]
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        event = next(e for e in events if e.type == "swap.resolved")
        assert event.accepted is True
        assert event.user_final_pick_order == 3

    def test_cell_exchange_accept_is_recorded_with_final_orders_and_champions(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        session = planning_cell_swap_session()
        set_pick(session, 4, 43)  # local SUPPORT hovered Karma
        set_pick(session, 0, 10)  # requester TOP hovered Kayle
        self._start(client, session, [{"id": 0, "cellId": 0, "state": "RECEIVED"}])
        collector._poll()

        # LCU accepts the pick-order swap by exchanging the players' cells:
        # the local player moves to cell 0 (first pick) and the requester to
        # cell 4 (last pick). The original contract disappears while new
        # AVAILABLE contracts are listed for the remaining cells.
        swap_player_cells(session, 0, 4)
        client.swaps = [{"id": 24, "cellId": 4, "state": "AVAILABLE"}]
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        assert [e.type for e in events] == ["swap.requested", "swap.resolved"]
        detected = next(e for e in events if e.type == "swap.requested")
        assert detected.request_direction == "incoming"
        assert detected.user_position == "SUPPORT"
        assert detected.requester_position == "TOP"
        assert detected.user_original_pick_order == 9
        assert detected.requester_original_pick_order == 1

        resolved = next(e for e in events if e.type == "swap.resolved")
        assert resolved.accepted is True
        assert resolved.user_final_pick_order == 1
        assert resolved.requester_final_pick_order == 9
        assert resolved.user_champion_id == 43
        assert resolved.counterpart_champion_id == 10

    def test_invalid_state_with_realized_cell_exchange_counts_as_accepted(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        session = planning_cell_swap_session()
        set_pick(session, 4, 43)
        set_pick(session, 0, 10)
        self._start(client, session, [{"id": 0, "cellId": 0, "state": "RECEIVED"}])
        collector._poll()

        swap_player_cells(session, 0, 4)
        client.swaps = [{"id": 0, "cellId": 0, "state": "INVALID"}]
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        resolved = next(e for e in events if e.type == "swap.resolved")
        assert resolved.accepted is True
        assert resolved.user_final_pick_order == 1
        assert resolved.requester_final_pick_order == 9
        assert (resolved.user_champion_id, resolved.counterpart_champion_id) == (43, 10)

    def test_cancelled_contract_is_recorded_as_declined(self, client: FakeLcuClient, harness):
        collector, events = harness
        session = planning_cell_swap_session()
        set_pick(session, 4, 43)
        set_pick(session, 0, 10)
        self._start(client, session, [{"id": 0, "cellId": 0, "state": "RECEIVED"}])
        collector._poll()

        client.swaps = [{"id": 0, "cellId": 0, "state": "CANCELLED"}]
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        resolved = next(e for e in events if e.type == "swap.resolved")
        assert resolved.accepted is False
        assert resolved.user_final_pick_order == 9
        assert resolved.requester_final_pick_order == 1

    def test_disappeared_contract_without_swap_is_declined_after_grace(
        self, client: FakeLcuClient, harness, monkeypatch
    ):
        collector, events = harness
        clock = [100.0]
        monkeypatch.setattr(lcu_module, "monotonic", lambda: clock[0])
        session = planning_cell_swap_session()
        self._start(client, session, [{"id": 0, "cellId": 0, "state": "RECEIVED"}])
        collector._poll()

        client.swaps = []
        collector._poll()  # first missing poll starts the grace window
        clock[0] += lcu_module.SWAP_RESOLUTION_GRACE_SECONDS + 0.1
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        resolved = next(e for e in events if e.type == "swap.resolved")
        assert resolved.accepted is False
        assert resolved.user_final_pick_order == 9
        assert resolved.requester_final_pick_order == 1


class TestDraftPickCollection:
    def test_completed_picks_from_both_teams_keep_phase_groups(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        session = draft_pick_session()
        client.phase = "ChampSelect"
        client.champ = session
        client.swaps = []

        collector._poll()
        assert events == []  # draft picks are provisional until the game starts
        assert len(collector._draft_picks) == 9  # hovered/incomplete pick is ignored

        actions = session["actions"]
        assert isinstance(actions, list)
        final_group = actions[-1]
        assert isinstance(final_group, list)
        final_group[0]["completed"] = True
        collector._poll()
        assert len(collector._draft_picks) == 10

        enter_live_game(client, 111)
        collector._poll()

        assert [event.type for event in events] == ["draft.picks_recorded"]
        event = events[0]
        assert event.riot_match_id == "LCU-111"
        assert len(event.picks) == 10
        first_phase = [pick for pick in event.picks if pick.phase_order == 1]
        assert [(pick.team_side, pick.champion_id) for pick in first_phase] == [
            ("ally", 10),
            ("enemy", 103),
        ]
        assert {pick.slot_in_phase for pick in first_phase} == {1, 2}
        assert first_phase[0].position_at_pick == "TOP"
        assert first_phase[1].position_at_pick == "TOP"
        assert event.picks[-1].team_side == "enemy"
        assert event.picks[-1].champion_id == 111

        collector._poll()
        assert len(events) == 1

    def test_sequential_picks_inside_one_lcu_group_get_distinct_orders(self):
        session = draft_pick_session(has_simultaneous_picks=False)
        actions = session["actions"]
        assert isinstance(actions, list)
        final_group = actions[-1]
        assert isinstance(final_group, list)
        final_group[0]["completed"] = True

        picks = lcu_module._completed_draft_picks(session)

        assert len(picks) == 10
        assert [pick.phase_order for pick in picks] == list(range(1, 11))
        assert all(pick.slot_in_phase == 1 for pick in picks)
        # The LCU puts these two sequential actions in one outer group; the
        # explicit flag says they are distinct picks, not a simultaneous pair.
        assert [(pick.cell_id, pick.phase_order) for pick in picks[2:4]] == [(1, 3), (6, 4)]

    def test_unstarted_draft_discards_buffered_picks(self, client: FakeLcuClient, harness):
        collector, events = harness
        client.phase = "ChampSelect"
        client.champ = draft_pick_session()
        client.swaps = []
        collector._poll()
        assert len(collector._draft_picks) == 9

        client.phase = "Lobby"
        collector._poll()

        assert events == []
        assert collector._draft_picks == {}


class TestAbandonedChampionSelect:
    def test_swap_data_is_dropped_when_draft_is_dodged(self, client: FakeLcuClient, harness):
        collector, events = harness
        session = pick_order_session(111)
        set_pick(session, 5, 43)
        set_pick(session, 6, 131)
        client.phase = "ChampSelect"
        client.champ = session
        client.swaps = [{"id": 27, "cellId": 6, "state": "SENT"}]
        collector._poll()
        assert events == []  # nothing persisted during champion select

        # Someone dodges: back to lobby, no InProgress transition.
        client.phase = "Lobby"
        client.swaps = []
        collector._poll()
        assert [e.type for e in events] == ["match.discarded"]
        assert events[0].riot_match_id == "LCU-111"
        assert collector._pending_events == []
        assert collector._recovery_queue == []

        collector._poll()
        assert [e.type for e in events] == ["match.discarded"]
        assert collector._recovery_queue == []

    def test_silent_dodge_without_swaps_emits_nothing(self, client: FakeLcuClient, harness):
        collector, events = harness
        client.phase = "ChampSelect"
        client.champ = pick_order_session(111)
        collector._poll()

        client.phase = "Lobby"
        collector._poll()
        assert events == []
        assert collector._recovery_queue == []

    def test_new_draft_after_dodge_keeps_only_new_game_swaps(self, client: FakeLcuClient, harness):
        collector, events = harness
        client.phase = "ChampSelect"
        client.champ = pick_order_session(111)
        client.swaps = [{"id": 27, "cellId": 6, "state": "SENT"}]
        collector._poll()

        client.phase = "Lobby"
        client.swaps = []
        collector._poll()
        assert [e.type for e in events] == ["match.discarded"]

        session = pick_order_session(222)
        set_pick(session, 5, 43)
        set_pick(session, 6, 131)
        client.phase = "ChampSelect"
        client.champ = session
        client.swaps = [{"id": 28, "cellId": 6, "state": "RECEIVED"}]
        collector._poll()
        enter_live_game(client, 222)
        collector._poll()

        swaps = [e for e in events if e.type.startswith("swap.")]
        assert len(swaps) == 1
        assert swaps[0].riot_match_id == "LCU-222"
        assert swaps[0].request_direction == "incoming"
        assert collector._recovery_queue == []

    def test_transient_missing_phase_preserves_buffered_swaps(self, client: FakeLcuClient, harness):
        collector, events = harness
        client.phase = "ChampSelect"
        client.champ = pick_order_session(111)
        client.swaps = [{"id": 27, "cellId": 6, "state": "SENT"}]
        collector._poll()

        client.phase = None
        collector._poll()
        assert events == []

        enter_live_game(client, 111)
        collector._poll()
        assert [e.type for e in events] == ["swap.requested"]

    def test_jump_straight_to_postgame_flushes_swaps_before_review(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        client.phase = "ChampSelect"
        client.champ = pick_order_session(111)
        client.swaps = [{"id": 27, "cellId": 6, "state": "SENT"}]
        collector._poll()

        client.phase = "EndOfGame"
        client.swaps = []
        client.eog = eog_block(111)
        collector._poll()

        assert [e.type for e in events] == ["swap.requested", "match.reviewed"]
        assert events[0].riot_match_id == "LCU-111"
        assert events[1].player_win is True


class TestRecoveryFromMatchHistory:
    def test_full_review_recovered_when_client_skips_postgame(self, client: FakeLcuClient, harness):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()
        # A match in progress is not persisted/listed yet.
        assert events == []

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
        assert [e.type for e in events] == ["match.reviewed"]

        # Nothing more is emitted once the game is fully recovered.
        collector._poll()
        assert len(events) == 1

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

    def test_identity_enriched_from_summoner_when_champ_select_had_puuid(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        session = pick_order_session(111)
        session["myTeam"][0]["puuid"] = "puuid-1"  # local player already has a PUUID
        client.phase = "ChampSelect"
        client.champ = session
        client.swaps = []
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        # The current-summoner lookup still runs so the legacy summoner ID is
        # also available for history payloads that omit PUUIDs.
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        game = history_game(111)
        for identity in game["participantIdentities"]:
            identity["player"] = {"summonerId": 555} if identity["participantId"] == 1 else {}
        client.history = {"games": {"games": [game]}}
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert found[0].player_win is True

    def test_partial_history_entry_keeps_retrying_until_scoreboard_syncs(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        partial = history_game(111)
        partial["participants"] = []
        partial["participantIdentities"] = []
        partial["gameEndOfGameResult"] = "Win"
        client.history = {"games": {"games": [partial]}}
        collector._poll()

        # The result is saved immediately, but the missing scoreboard must
        # not mark the game as permanently unrecoverable.
        assert [e.type for e in events] == ["match.completed"]
        assert "111" in collector._recovery_queue
        assert "111" not in collector._recovery_reviewed

        client.history = {"games": {"games": [history_game(111)]}}
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert found[0].riot_match_id == "LCU-111"
        assert len(found[0].participants) == 4
        assert collector._recovery_queue == []
        assert [e.type for e in events].count("match.completed") == 1

    def test_partial_history_entry_is_completed_from_match_details(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        partial = history_game(111)
        partial["participants"] = []
        partial["participantIdentities"] = []
        partial["gameEndOfGameResult"] = "Win"
        client.history = {"games": {"games": [partial]}}
        client.details["111"] = history_game(111)
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert len(found[0].participants) == 4
        assert collector._recovery_queue == []

    def test_history_game_outside_recent_page_is_recovered_from_match_details(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        client.history = {"games": {"games": []}}
        client.details["111"] = history_game(111)
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert found[0].player_win is True
        assert collector._recovery_queue == []

    def test_history_list_with_only_local_player_is_completed_from_details(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        # Real LCU list entries can expose just the local participant; the
        # complete scoreboard and every final position come from the details
        # endpoint. A partial entry must not be accepted as a full review.
        list_entry = history_game(111)
        list_entry["participants"] = [list_entry["participants"][0]]
        list_entry["participantIdentities"] = [list_entry["participantIdentities"][0]]
        client.history = {"games": {"games": [list_entry]}}
        client.details["111"] = history_game(111)
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert len(found[0].participants) == 4
        assert {p.team_id for p in found[0].participants} == {100, 200}
        assert {p.team_position for p in found[0].participants if not p.is_user} == {
            "JUNGLE",
            "BOTTOM",
            "SUPPORT",
        }
        assert [e.type for e in events] == ["match.reviewed"]
        assert collector._recovery_queue == []

    def test_history_list_with_nested_game_detail_is_accepted_directly(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        list_entry = history_game(111)
        list_entry["participants"] = [list_entry["participants"][0]]
        list_entry["participantIdentities"] = [list_entry["participantIdentities"][0]]
        list_entry["gameDetail"] = history_game(111)
        client.history = {"games": {"games": [list_entry]}}
        client.details = {}
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert len(found[0].participants) == 4
        assert [e.type for e in events] == ["match.reviewed"]
        assert collector._recovery_queue == []

    def test_partial_list_entry_still_recovers_result_when_details_fail(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        list_entry = history_game(111)
        list_entry["participants"] = [list_entry["participants"][0]]
        list_entry["participantIdentities"] = [list_entry["participantIdentities"][0]]
        list_entry["gameEndOfGameResult"] = "Win"
        client.history = {"games": {"games": [list_entry]}}
        collector._poll()

        assert [e.type for e in events] == ["match.completed"]
        assert "111" in collector._recovery_queue
        assert "111" not in collector._recovery_reviewed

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

    def test_previous_game_survives_a_new_draft_in_startup_recovery(self, client: FakeLcuClient):
        collector = LcuCollector(client, recovery_game_ids=["LCU-111"])
        events: list = []
        collector._callback = events.append
        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        client.history = {"games": {"games": [history_game(111)]}}
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert found[0].riot_match_id == "LCU-111"
        assert collector._recovery_queue == []

    def test_startup_recovery_can_use_match_details(self, client: FakeLcuClient):
        collector = LcuCollector(client, recovery_game_ids=["111"])
        events: list = []
        collector._callback = events.append
        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        client.details["111"] = history_game(111)
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        assert found[0].riot_match_id == "LCU-111"
        assert collector._recovery_queue == []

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


def timeline_payload(game_id: int = 111) -> dict[str, object]:
    """LCU game-timeline frames with numeric participant IDs and events."""
    return {
        "gameId": game_id,
        "frames": [
            {
                "timestamp": 60_000,
                "participantFrames": {
                    "1": {
                        "participantId": 1,
                        "totalGold": 2500,
                        "currentGold": 200,
                        "xp": 1800,
                        "level": 4,
                        "minionsKilled": 20,
                        "jungleMinionsKilled": 2,
                    },
                    "2": {
                        "participantId": 2,
                        "totalGold": 2400,
                        "xp": 1700,
                        "level": 4,
                        "minionsKilled": 18,
                        "jungleMinionsKilled": 0,
                    },
                    "3": {
                        "participantId": 3,
                        "totalGold": 2300,
                        # xp/level/CS genuinely missing in this frame
                    },
                },
                "events": [
                    {
                        "type": "CHAMPION_KILL",
                        "timestamp": 45_000,
                        "killerId": 1,
                        "victimId": 2,
                        "assistingParticipantIds": [3, 3],
                    },
                    {
                        "type": "WARD_PLACED",
                        "timestamp": 55_000,
                        "participantId": 1,
                    },
                    {
                        "type": "ITEM_PURCHASED",
                        "timestamp": 10_000,
                        "participantId": 1,
                        "itemId": 1001,
                    },
                    {
                        "type": "CHAMPION_KILL",
                        "timestamp": -5,
                        "killerId": 1,
                        "victimId": 2,
                    },
                ],
            },
            {
                "timestamp": 120_000,
                "participantFrames": {
                    "1": {
                        "participantId": 1,
                        "totalGold": 5000,
                        "currentGold": 350,
                        "xp": 3600,
                        "level": 6,
                        "minionsKilled": 42,
                        "jungleMinionsKilled": 4,
                    },
                    "2": {
                        "participantId": 2,
                        "totalGold": 4900,
                        "xp": 3500,
                        "level": 6,
                        "minionsKilled": 39,
                        "jungleMinionsKilled": 0,
                    },
                },
                "events": [],
            },
        ],
    }


class TestTimelineCapture:
    def test_postgame_review_captures_normalized_timeline_once(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "EndOfGame"
        client.eog = eog_block(111)
        client.timelines["111"] = timeline_payload(111)
        collector._poll()

        assert [e.type for e in events] == ["match.reviewed", "match.timeline_recorded"]
        timeline = events[1]
        assert timeline.riot_match_id == "LCU-111"
        assert timeline.source == "lcu"
        assert [frame.timestamp_ms for frame in timeline.frames] == [60_000, 120_000]

        first = timeline.frames[0]
        participants = {p.participant_id: p for p in first.participants}
        assert set(participants) == {1, 2, 3}
        assert participants[1].total_gold == 2500
        assert participants[1].current_gold == 200
        assert (participants[1].xp, participants[1].level) == (1800, 4)
        assert (participants[1].minions_killed, participants[1].jungle_minions_killed) == (20, 2)
        # Missing fields stay None rather than being replaced with zero.
        assert participants[3].xp is None
        assert participants[3].level is None
        assert participants[3].minions_killed is None
        assert participants[3].jungle_minions_killed is None

        assert [event.type for event in first.events] == ["CHAMPION_KILL", "WARD_PLACED"]
        kill, ward = first.events
        assert ward.participant_id == 1
        assert kill.killer_id == 1 and kill.victim_id == 2
        assert kill.assisting_ids == [3]

        assert collector._timeline_queue == []
        collector._poll()
        assert [e.type for e in events].count("match.timeline_recorded") == 1

    def test_history_review_carries_authoritative_participant_ids(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        client.history = {"games": {"games": [history_game(111)]}}
        client.timelines["111"] = timeline_payload(111)
        collector._poll()

        review = reviews(events)[0]
        assert {p.participant_id for p in review.participants} == {1, 2, 3, 4}
        assert any(e.type == "match.timeline_recorded" for e in events)

    def test_eog_review_leaves_participant_id_unknown(self, client: FakeLcuClient, harness):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "EndOfGame"
        client.eog = eog_block(111)
        client.timelines["111"] = timeline_payload(111)
        collector._poll()

        review = reviews(events)[0]
        assert all(p.participant_id is None for p in review.participants)

    def test_missing_timeline_stays_queued_until_it_becomes_available(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "EndOfGame"
        client.eog = eog_block(111)
        collector._poll()
        assert [e.type for e in events] == ["match.reviewed"]
        assert collector._timeline_queue == ["111"]

        client.timelines["111"] = timeline_payload(111)
        collector._poll()
        assert [e.type for e in events] == ["match.reviewed", "match.timeline_recorded"]
        assert collector._timeline_queue == []

    def test_malformed_timeline_is_not_emitted_and_attempts_are_capped(
        self, client: FakeLcuClient, harness, monkeypatch
    ):
        monkeypatch.setattr(lcu_module, "MAX_RECOVERY_ATTEMPTS", 2)
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "EndOfGame"
        client.eog = eog_block(111)
        client.timelines["111"] = {"frames": []}
        collector._poll()
        assert [e.type for e in events] == ["match.reviewed"]
        assert collector._timeline_queue == ["111"]

        collector._poll()
        assert collector._timeline_queue == []
        assert [e.type for e in events] == ["match.reviewed"]

    def test_startup_timeline_backfill_requests_queued_games(self, client: FakeLcuClient):
        collector = LcuCollector(client, timeline_game_ids=["LCU-111", "222"])
        events: list = []
        collector._callback = events.append
        client.phase = "Lobby"
        client.timelines["111"] = timeline_payload(111)
        collector._poll()

        assert [e.riot_match_id for e in events if e.type == "match.timeline_recorded"] == [
            "LCU-111"
        ]
        assert collector._timeline_queue == ["222"]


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
        assert len(events) == 1

    def test_local_player_resolved_on_migrated_accounts(self, client: FakeLcuClient, harness):
        collector, events = harness
        enter_champ_select(client, 111, summoner_id=0)  # placeholder on migrated accounts
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "EndOfGame"
        block = eog_block(111)
        block["summonerId"] = 0
        for team in block["teams"]:
            for player in team["players"]:
                player["summonerId"] = 0
        # The client flags the local row explicitly in real payloads.
        block["teams"][0]["players"][0]["isLocalPlayer"] = True
        client.eog = block
        collector._poll()

        found = reviews(events)
        assert len(found) == 1
        user = next(p for p in found[0].participants if p.is_user)
        assert user.champion_id == 23
        assert user.team_position == "MID"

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


class TestHistoryPositions:
    @pytest.mark.parametrize(
        ("row", "expected"),
        [
            ({"timeline": {"lane": "MIDDLE", "role": "SOLO"}}, "MID"),
            ({"timeline": {"lane": "BOTTOM", "role": "DUO_SUPPORT"}}, "SUPPORT"),
            ({"timeline": {"lane": "NONE", "role": "DUO_SUPPORT"}}, "SUPPORT"),
            ({"timeline": {"lane": "NONE", "role": "DUO_CARRY"}}, "BOTTOM"),
            ({"stats": {"role": "DUO_SUPPORT"}}, "SUPPORT"),
            ({"stats": {"lane": "MIDDLE", "role": "SOLO"}}, "MID"),
            ({"lane": "UTILITY"}, "SUPPORT"),
            ({"teamPosition": "JUNGLE"}, "JUNGLE"),
            ({"timeline": {"lane": "NONE", "role": "NONE"}}, None),
        ],
    )
    def test_extracts_supported_position_fields(self, row, expected):
        assert lcu_module._history_position(row) == expected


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


class TestRemakeDiscard:
    def test_history_remake_flag_discards_win(self, client: FakeLcuClient, harness):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        game = history_game(111)
        for participant in game["participants"]:
            participant["stats"]["gameEndedInEarlySurrender"] = True
        game["participants"][0]["stats"]["win"] = True  # Riot still reports a win
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        client.history = {"games": {"games": [game]}}
        collector._poll()

        assert reviews(events) == []
        assert [e for e in events if e.type == "match.completed"] == []
        discarded = [e for e in events if e.type == "match.discarded"]
        assert [e.riot_match_id for e in discarded] == ["LCU-111"]
        assert collector._recovery_queue == []

    def test_short_history_game_is_discarded_even_without_flag(
        self, client: FakeLcuClient, harness
    ):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "Lobby"
        game = history_game(111)
        game["gameDuration"] = 66
        client.summoner = {"summonerId": 555, "puuid": "puuid-1"}
        client.history = {"games": {"games": [game]}}
        collector._poll()

        assert reviews(events) == []
        assert [e.type for e in events] == ["match.discarded"]

    def test_eog_remake_is_discarded(self, client: FakeLcuClient, harness):
        collector, events = harness
        enter_champ_select(client, 111)
        collector._poll()
        enter_live_game(client, 111)
        collector._poll()

        client.phase = "EndOfGame"
        block = eog_block(111)
        block["gameEndedInEarlySurrender"] = True
        block["teams"][0]["players"][0]["stats"]["GAME_ENDED_IN_EARLY_SURRENDER"] = 1
        client.eog = block
        collector._poll()

        assert reviews(events) == []
        assert [e.type for e in events] == ["match.discarded"]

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
