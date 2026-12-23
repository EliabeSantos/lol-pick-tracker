"""Read-only LCU collection for pick-order swaps and local match reviews."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic

from pick_tracker.collectors.base import Collector, CollectorStatus, EventCallback
from pick_tracker.domain.events import (
    CoreEvent,
    MatchDiscovered,
    MatchReviewRecorded,
    ReviewParticipant,
    ReviewTeam,
    SwapRequestDetected,
    SwapRequestResolved,
)
from pick_tracker.integrations.lcu import IntegrationUnavailable, LcuClient, create_lcu_client

__all__ = ["LcuCollector"]

logger = logging.getLogger(__name__)
POLL_INTERVAL_SECONDS = 0.8
ACTIVE_SWAP_STATES = {"SENT", "RECEIVED"}
RESOLVED_SWAP_STATES = {"ACCEPTED", "DECLINED", "INVALID"}
SWAP_RESOLUTION_GRACE_SECONDS = 1.6


@dataclass(slots=True)
class _ObservedSwap:
    state: str
    local_cell_id: int | None
    other_cell_id: int | None
    initial_pick_turns: tuple[tuple[int, ...] | None, tuple[int, ...] | None]
    request_direction: str | None
    user_position: str | None
    requester_position: str | None
    user_champion_id: int | None
    counterpart_champion_id: int | None
    resolution_started_at: float | None = None


class LcuCollector(Collector):
    """Poll current LCU swap contracts; never accepts or declines requests."""

    def __init__(self, client: LcuClient | None = None) -> None:
        self._client = client or create_lcu_client()
        self._callback: EventCallback | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._session_id: str | None = None
        self._observed: dict[str, _ObservedSwap] = {}
        self._current_game_id: str | None = None
        self._discovered_game_id: str | None = None
        self._completed_game_id: str | None = None
        self._current_queue_id: int | None = None
        self._current_game_mode: str | None = None
        self._last_event_at: datetime | None = None
        self._detail = "not running"

    def start(self, on_event: EventCallback) -> None:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._callback = on_event
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="lcu-swap-poller", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread and thread is not threading.current_thread():
            thread.join(timeout=3)
        with self._lock:
            self._callback = None
            self._thread = None
            self._detail = "not running"

    def status(self) -> CollectorStatus:
        with self._lock:
            running = self._thread is not None and self._thread.is_alive()
            return CollectorStatus(
                name="lcu",
                running=running,
                detail=self._detail,
                last_event_at=self._last_event_at,
            )

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self._poll()
            except IntegrationUnavailable as exc:
                with self._lock:
                    self._detail = str(exc)
                logger.debug("LCU poll unavailable", extra={"error": str(exc)})
            except Exception:
                logger.exception("LCU poll failed")
                with self._lock:
                    self._detail = "LCU polling error; retrying"
            self._stop.wait(POLL_INTERVAL_SECONDS)

    def _poll(self) -> None:
        phase = self._client.gameflow_phase()
        if phase == "ChampSelect":
            self._poll_champion_select()
        elif phase in {"InProgress", "Reconnect"}:
            self._poll_live_game()
        elif phase in {"PreEndOfGame", "EndOfGame", "WaitingForStats"}:
            self._poll_postgame()
        else:
            with self._lock:
                self._session_id = None
                self._observed.clear()
                self._current_game_id = None
                self._discovered_game_id = None
                self._current_queue_id = None
                self._current_game_mode = None
                if phase is None:
                    self._detail = "fase do League indisponível; aguardando o cliente"
                else:
                    self._detail = f"aguardando seleção de campeões (fase: {phase})"

    def _poll_champion_select(self) -> None:

        session = self._client.champ_select_session()
        game_id = session.get("gameId")
        if not game_id:
            with self._lock:
                self._session_id = None
                self._observed.clear()
                self._detail = "waiting for champion select"
            return

        session_id = str(game_id)
        if session_id != self._session_id:
            self._session_id = session_id
            self._observed.clear()
            self._current_game_id = session_id
            self._current_queue_id = _integer(session.get("queueId"))
            self._current_game_mode = _string(session.get("gameMode"))
        with self._lock:
            self._detail = "monitoring champion select"

        local_cell_id = _integer(session.get("localPlayerCellId"))
        pick_turns = _pick_turns_by_cell(session)
        pick_orders = _pick_orders_by_cell(session)
        my_team = _session_team(session)
        user_player = _player_for_cell(my_team, local_cell_id)
        contracts = self._client.pick_order_swaps()
        current_ids: set[str] = set()
        now = monotonic()

        for contract in contracts:
            contract_id = contract.get("id")
            state = str(contract.get("state", "")).upper()
            if contract_id is None:
                continue
            key = str(contract_id)
            current_ids.add(key)
            other_cell_id = _integer(contract.get("cellId"))
            observed = self._observed.get(key)

            if state in ACTIVE_SWAP_STATES and observed is None:
                pair = _pick_turn_pair(local_cell_id, other_cell_id, pick_turns)
                request_direction = "outgoing" if state == "SENT" else "incoming"
                requester_cell_id = local_cell_id if state == "SENT" else other_cell_id
                requester = _player_for_cell(my_team, requester_cell_id)
                counterpart = _player_for_cell(my_team, other_cell_id)
                user_position = _position(user_player)
                requester_position = _position(requester)
                user_champion_id = _integer(user_player.get("championId")) if user_player else None
                counterpart_champion_id = (
                    _integer(counterpart.get("championId")) if counterpart else None
                )
                self._observed[key] = _ObservedSwap(
                    state=state,
                    local_cell_id=local_cell_id,
                    other_cell_id=other_cell_id,
                    initial_pick_turns=pair,
                    request_direction=request_direction,
                    user_position=user_position,
                    requester_position=requester_position,
                    user_champion_id=user_champion_id,
                    counterpart_champion_id=counterpart_champion_id,
                )
                self._emit(
                    SwapRequestDetected(
                        type="swap.requested",
                        riot_match_id=f"LCU-{session_id}",
                        requester_position=requester_position,
                        request_direction=request_direction,
                        user_position=user_position,
                        user_original_pick_order=_first_order(pick_orders, local_cell_id),
                        requester_original_pick_order=_first_order(pick_orders, requester_cell_id),
                        champion_id=user_champion_id,
                        counterpart_champion_id=counterpart_champion_id,
                    )
                )
            elif observed is None:
                continue
            elif state in RESOLVED_SWAP_STATES:
                accepted = (
                    True
                    if state == "ACCEPTED"
                    else False
                    if state in {"DECLINED", "INVALID"}
                    else _pick_order_changed(observed, pick_turns)
                )
                self._emit_resolution(observed, accepted, session_id, pick_orders)
                self._observed.pop(key, None)
            elif state == "AVAILABLE":
                if _pick_order_changed(observed, pick_turns):
                    self._emit_resolution(observed, True, session_id, pick_orders)
                    self._observed.pop(key, None)
                elif observed.resolution_started_at is None:
                    observed.state = state
                    observed.resolution_started_at = now
                elif now - observed.resolution_started_at >= SWAP_RESOLUTION_GRACE_SECONDS:
                    self._emit_resolution(observed, False, session_id, pick_orders)
                    self._observed.pop(key, None)

        # Some LCU builds remove a completed contract instead of returning it
        # in AVAILABLE/INVALID state. Allow session data one extra poll to
        # reflect the new pick order before treating disappearance as decline.
        for key, observed in list(self._observed.items()):
            if key in current_ids or observed.state not in ACTIVE_SWAP_STATES | {"AVAILABLE"}:
                continue
            if _pick_order_changed(observed, pick_turns):
                self._emit_resolution(observed, True, session_id, pick_orders)
                self._observed.pop(key, None)
            elif observed.resolution_started_at is None:
                observed.resolution_started_at = now
                observed.state = "AVAILABLE"
            elif now - observed.resolution_started_at >= SWAP_RESOLUTION_GRACE_SECONDS:
                self._emit_resolution(observed, False, session_id, pick_orders)
                self._observed.pop(key, None)

    def _poll_live_game(self) -> None:
        flow = self._client.gameflow_session()
        game_data = flow.get("gameData")
        game_data = game_data if isinstance(game_data, dict) else {}
        raw_game_id = game_data.get("gameId") or self._current_game_id
        if not raw_game_id:
            return
        game_id = str(raw_game_id)
        self._current_game_id = game_id

        queue = game_data.get("queue")
        queue = queue if isinstance(queue, dict) else {}
        self._current_queue_id = _integer(queue.get("id")) or self._current_queue_id
        game_map = flow.get("map")
        game_map = game_map if isinstance(game_map, dict) else {}
        self._current_game_mode = _string(game_map.get("gameMode")) or self._current_game_mode
        if game_id != self._discovered_game_id:
            self._discovered_game_id = game_id
            self._emit(
                MatchDiscovered(
                    type="match.discovered",
                    riot_match_id=f"LCU-{game_id}",
                    queue_id=self._current_queue_id,
                    game_mode=self._current_game_mode,
                    started_at=datetime.now(UTC),
                )
            )
        with self._lock:
            self._detail = "coletando partida; revisão será salva após o jogo"

    def _poll_postgame(self) -> None:
        stats = self._client.end_of_game_stats()
        raw_game_id = stats.get("gameId") or self._current_game_id
        if not raw_game_id:
            with self._lock:
                self._detail = "aguardando dados pós-partida do League"
            return
        game_id = str(raw_game_id)
        if game_id == self._completed_game_id:
            with self._lock:
                self._detail = "revisão da partida salva"
            return

        flow = self._client.gameflow_session()
        game_data = flow.get("gameData")
        game_data = game_data if isinstance(game_data, dict) else {}
        queue = game_data.get("queue")
        queue = queue if isinstance(queue, dict) else {}
        queue_id = _integer(queue.get("id")) or self._current_queue_id
        game_map = flow.get("map")
        game_map = game_map if isinstance(game_map, dict) else {}
        game_mode = _string(stats.get("gameMode")) or _string(game_map.get("gameMode"))

        event = _build_match_review(
            stats,
            riot_match_id=f"LCU-{game_id}",
            queue_id=queue_id,
            game_mode=game_mode,
        )
        if event is None:
            with self._lock:
                self._detail = "aguardando dados pós-partida do League"
            return
        self._current_game_id = game_id
        self._completed_game_id = game_id
        self._discovered_game_id = game_id
        self._emit(event)
        with self._lock:
            self._detail = "revisão da partida salva"

    def _emit_resolution(
        self,
        observed: _ObservedSwap,
        accepted: bool,
        session_id: str,
        pick_orders: dict[int, tuple[int, ...]],
    ) -> None:
        requester_cell_id = (
            observed.local_cell_id
            if observed.request_direction == "outgoing"
            else observed.other_cell_id
        )
        self._emit(
            SwapRequestResolved(
                type="swap.resolved",
                riot_match_id=f"LCU-{session_id}",
                accepted=accepted,
                user_final_pick_order=_first_order(pick_orders, observed.local_cell_id),
                requester_final_pick_order=_first_order(pick_orders, requester_cell_id),
            )
        )

    def _emit(self, event: CoreEvent) -> None:
        callback = self._callback
        if callback is None:
            return
        callback(event)
        with self._lock:
            self._last_event_at = datetime.now(UTC)


def _integer(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


def _string(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _session_team(session: dict[str, object]) -> list[dict[str, object]]:
    team = session.get("myTeam")
    return [item for item in team if isinstance(item, dict)] if isinstance(team, list) else []


def _player_for_cell(
    team: list[dict[str, object]], cell_id: int | None
) -> dict[str, object] | None:
    return next((player for player in team if _integer(player.get("cellId")) == cell_id), None)


def _position(player: dict[str, object] | None) -> str | None:
    if player is None:
        return None
    return _string(player.get("assignedPosition")) or _string(player.get("selectedPosition"))


def _pick_orders_by_cell(session: dict[str, object]) -> dict[int, tuple[int, ...]]:
    result: dict[int, list[int]] = {}
    actions = session.get("actions")
    if not isinstance(actions, list):
        return {}
    for group in actions:
        if not isinstance(group, list):
            continue
        for action in group:
            if not isinstance(action, dict) or action.get("type") != "pick":
                continue
            cell_id = _integer(action.get("actorCellId"))
            turn = _integer(action.get("pickTurn"))
            if cell_id is not None and turn is not None:
                result.setdefault(cell_id, []).append(turn)
    return {cell: tuple(sorted(turns)) for cell, turns in result.items()}


def _first_order(orders: dict[int, tuple[int, ...]], cell_id: int | None) -> int | None:
    turns = orders.get(cell_id) if cell_id is not None else None
    return turns[0] if turns else None


def _stat_int(stats: object, *names: str) -> int:
    if not isinstance(stats, dict):
        return 0
    for name in names:
        value = _integer(stats.get(name))
        if value is not None:
            return value
    return 0


def _build_match_review(
    payload: dict[str, object], *, riot_match_id: str, queue_id: int | None, game_mode: str | None
) -> MatchReviewRecorded | None:
    raw_teams = payload.get("teams")
    if not isinstance(raw_teams, list) or not raw_teams:
        return None

    summoner_id = _integer(payload.get("summonerId"))
    root_champion = _integer(payload.get("championId"))
    teams: list[ReviewTeam] = []
    participants: list[ReviewParticipant] = []
    user_win: bool | None = None

    for team_data in raw_teams:
        if not isinstance(team_data, dict):
            continue
        team_id = _integer(team_data.get("teamId"))
        players = team_data.get("players")
        players = [p for p in players if isinstance(p, dict)] if isinstance(players, list) else []
        is_user_team = bool(team_data.get("isPlayerTeam"))
        if summoner_id is not None:
            is_user_team = is_user_team or any(
                _integer(p.get("summonerId")) == summoner_id for p in players
            )
        if not is_user_team and root_champion is not None:
            is_user_team = bool(team_data.get("isPlayerTeam"))
        won = team_data.get("isWinningTeam")
        win = won if isinstance(won, bool) else None
        if is_user_team:
            user_win = win

        team_kills = team_towers = team_inhibitors = team_dragons = team_barons = team_heralds = 0
        for player in players:
            stats = player.get("stats")
            champion_id = _integer(player.get("championId"))
            player_id = _integer(player.get("summonerId"))
            is_user = (summoner_id is not None and player_id == summoner_id) or (
                summoner_id is None and is_user_team and champion_id == root_champion
            )
            kills = _stat_int(stats, "CHAMPIONS_KILLED", "kills")
            deaths = _stat_int(stats, "NUM_DEATHS", "deaths")
            assists = _stat_int(stats, "ASSISTS", "assists")
            team_kills += kills
            raw_items = player.get("items")
            if not isinstance(raw_items, list) and isinstance(stats, dict):
                raw_items = [stats.get(f"ITEM{i}") for i in range(7)]
            items = [item for raw in (raw_items or []) if (item := _integer(raw)) not in (None, 0)]
            participants.append(
                ReviewParticipant(
                    team_id=team_id,
                    team_position=_string(player.get("detectedTeamPosition"))
                    or _string(player.get("selectedPosition")),
                    champion_id=champion_id,
                    is_user=is_user,
                    kills=kills,
                    deaths=deaths,
                    assists=assists,
                    cs=_stat_int(stats, "MINIONS_KILLED", "minionsKilled")
                    + _stat_int(stats, "NEUTRAL_MINIONS_KILLED", "neutralMinionsKilled"),
                    gold_earned=_stat_int(stats, "GOLD_EARNED", "goldEarned"),
                    damage_to_champions=_stat_int(
                        stats, "TOTAL_DAMAGE_DEALT_TO_CHAMPIONS", "totalDamageDealtToChampions"
                    ),
                    vision_score=_stat_int(stats, "VISION_SCORE", "visionScore"),
                    wards_placed=_stat_int(stats, "WARD_PLACED", "wardsPlaced"),
                    items=items,
                    win=win,
                )
            )
            team_towers = max(team_towers, _stat_int(stats, "TURRETS_KILLED", "turretsKilled"))
            team_inhibitors = max(
                team_inhibitors, _stat_int(stats, "BARRACKS_KILLED", "inhibitorsKilled")
            )
            team_dragons = max(team_dragons, _stat_int(stats, "DRAGON_KILLS", "dragonKills"))
            team_barons = max(team_barons, _stat_int(stats, "BARON_KILLS", "baronKills"))
            team_heralds = max(
                team_heralds, _stat_int(stats, "RIFT_HERALD_KILLS", "riftHeraldKills")
            )
        teams.append(
            ReviewTeam(
                team_id=team_id,
                is_user_team=is_user_team,
                win=win,
                kills=team_kills,
                towers=team_towers,
                inhibitors=team_inhibitors,
                dragons=team_dragons,
                barons=team_barons,
                heralds=team_heralds,
            )
        )

    if not participants:
        return None
    ended_at = datetime.now(UTC)
    duration = _integer(payload.get("gameLength"))
    return MatchReviewRecorded(
        type="match.reviewed",
        riot_match_id=riot_match_id,
        queue_id=queue_id,
        game_mode=game_mode,
        started_at=ended_at - timedelta(seconds=duration) if duration else None,
        ended_at=ended_at,
        duration_seconds=duration,
        player_win=user_win,
        participants=participants,
        teams=teams,
    )


def _pick_turns_by_cell(session: dict[str, object]) -> dict[int, tuple[int, ...]]:
    result: dict[int, list[int]] = {}
    actions = session.get("actions")
    if not isinstance(actions, list):
        return result
    for group in actions:
        if not isinstance(group, list):
            continue
        for action in group:
            if not isinstance(action, dict) or action.get("type") not in {"pick", "ban"}:
                continue
            cell_id = _integer(action.get("actorCellId"))
            pick_turn = _integer(action.get("pickTurn"))
            if cell_id is not None and pick_turn is not None:
                result.setdefault(cell_id, []).append(pick_turn)
    return {cell_id: tuple(sorted(turns)) for cell_id, turns in result.items()}


def _pick_turn_pair(
    local_cell_id: int | None,
    other_cell_id: int | None,
    pick_turns: dict[int, tuple[int, ...]],
) -> tuple[tuple[int, ...] | None, tuple[int, ...] | None]:
    return (
        pick_turns.get(local_cell_id) if local_cell_id is not None else None,
        pick_turns.get(other_cell_id) if other_cell_id is not None else None,
    )


def _pick_order_changed(
    observed: _ObservedSwap,
    pick_turns: dict[int, tuple[int, ...]],
) -> bool:
    if observed.local_cell_id is None or observed.other_cell_id is None:
        return False
    before_local, before_other = observed.initial_pick_turns
    after_local = pick_turns.get(observed.local_cell_id)
    after_other = pick_turns.get(observed.other_cell_id)
    return (
        before_local is not None
        and before_other is not None
        and after_local == before_other
        and after_other == before_local
    )
