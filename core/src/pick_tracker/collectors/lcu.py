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
    MatchCompleted,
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
RECOVERY_RETRY_SECONDS = 5.0
MAX_RECOVERY_ATTEMPTS = 180  # 15 minutes of retries at the throttle above
MAX_QUEUED_GAMES = 5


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
        # Games whose result/review is still being recovered from local
        # sources, plus the per-game bookkeeping that drives those attempts.
        self._recovery_queue: list[str] = []
        self._recovery_reviewed: set[str] = set()
        self._recovery_completed: set[str] = set()
        self._recovery_attempts: dict[str, int] = {}
        self._last_recovery_check_at = 0.0
        self._current_summoner_id: int | None = None
        self._current_puuid: str | None = None
        self._current_summoner_name: str | None = None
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
            pass  # recovery below reads both local result sources
        else:
            with self._lock:
                self._session_id = None
                self._observed.clear()
                if phase is None:
                    self._detail = "fase do League indisponível; aguardando o cliente"
                else:
                    self._detail = f"aguardando seleção de campeões (fase: {phase})"
        # Once the game is over (any phase other than champ select / live
        # game), recover the result without depending on the post-game
        # screen: the client may jump straight back to the menu.
        if phase not in {"ChampSelect", "InProgress", "Reconnect"} and self._current_game_id:
            self._enqueue_recovery(self._current_game_id)
        # Older games still pending (e.g. the client opened a new draft
        # before history synced) keep retrying from local history.
        self._process_recovery_queue()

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
            # The client may skip every post-game phase and open a new draft.
            # Queue the previous match so its result keeps being recovered
            # from the local sources while the new draft runs.
            if self._current_game_id and self._current_game_id != session_id:
                self._enqueue_recovery(self._current_game_id)
            self._session_id = session_id
            self._observed.clear()
            self._current_game_id = session_id
            self._recovery_attempts.pop(session_id, None)
            self._current_queue_id = _integer(session.get("queueId"))
            self._current_game_mode = _string(session.get("gameMode"))
            user_player = _player_for_cell(
                _session_team(session), _integer(session.get("localPlayerCellId"))
            )
            if user_player is not None:
                # 0 is a placeholder on migrated accounts, not an identity.
                self._current_summoner_id = _integer(user_player.get("summonerId")) or None
                self._current_puuid = _string(user_player.get("puuid")) or self._current_puuid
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
        if self._current_game_id and self._current_game_id != game_id:
            # The tracked ID changed (rare, but never drop the old one).
            self._enqueue_recovery(self._current_game_id)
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

    # -- result recovery ----------------------------------------------------
    #
    # Two independent local sources feed this: the end-of-game stats block
    # (only present when the client actually shows the post-game screen) and
    # the current-summoner match history (always available once the client
    # syncs the finished game, even when it jumps straight back to the menu).
    # Finished games live in a small queue so a new draft or a late history
    # sync never loses them.
    def _enqueue_recovery(self, game_id: str) -> None:
        if game_id in self._recovery_reviewed and game_id in self._recovery_completed:
            return
        if game_id in self._recovery_queue:
            return
        if len(self._recovery_queue) >= MAX_QUEUED_GAMES:
            dropped = self._recovery_queue.pop(0)
            self._recovery_attempts.pop(dropped, None)
            logger.warning("recovery queue overflow, dropping game", extra={"game_id": dropped})
        self._recovery_queue.append(game_id)
        self._recovery_attempts.setdefault(game_id, 0)

    def _process_recovery_queue(self) -> None:
        if not self._recovery_queue:
            return
        now = monotonic()
        if now - self._last_recovery_check_at < RECOVERY_RETRY_SECONDS:
            return
        self._last_recovery_check_at = now
        self._ensure_identity()

        # Source 1: the end-of-game stats block, present only while (or if)
        # the client actually rendered the post-game screen. One fetch per
        # pass serves every queued game.
        needs_review = [g for g in self._recovery_queue if g not in self._recovery_reviewed]
        if needs_review:
            stats = self._client.end_of_game_stats()
            flow = self._client.gameflow_session()
            for game_id in needs_review:
                self._try_end_of_game_stats(game_id, stats, flow)

        # Source 2: local match history — still available when the client
        # skipped every post-game phase and jumped straight back to the menu.
        history: dict[str, object] = {}
        if any(
            g not in self._recovery_completed or g not in self._recovery_reviewed
            for g in self._recovery_queue
        ):
            history = self._client.match_history()

        for game_id in list(self._recovery_queue):
            if game_id in self._recovery_reviewed and game_id in self._recovery_completed:
                self._recovery_queue.remove(game_id)
                self._recovery_attempts.pop(game_id, None)
                continue
            if self._try_match_history(game_id, history):
                self._recovery_queue.remove(game_id)
                self._recovery_attempts.pop(game_id, None)
                continue
            attempts = self._recovery_attempts.get(game_id, 0) + 1
            self._recovery_attempts[game_id] = attempts
            if attempts >= MAX_RECOVERY_ATTEMPTS:
                self._recovery_queue.remove(game_id)
                self._recovery_attempts.pop(game_id, None)
                # Mark as finished so the game is never re-queued forever.
                self._recovery_reviewed.add(game_id)
                self._recovery_completed.add(game_id)
                logger.warning(
                    "local result sources never exposed this game",
                    extra={"game_id": game_id, "attempts": attempts},
                )
                with self._lock:
                    self._detail = "resultado da partida indisponível nas fontes locais"
            else:
                with self._lock:
                    self._detail = "aguardando resultado no histórico local do League"

    def _try_end_of_game_stats(
        self,
        game_id: str,
        stats: dict[str, object],
        flow: dict[str, object],
    ) -> None:
        if not stats:
            return
        # Never attach the LCU's cached previous-game block to another game.
        payload_game_id = _integer(stats.get("gameId"))
        if payload_game_id is not None and str(payload_game_id) != game_id:
            return
        game_data = flow.get("gameData")
        game_data = game_data if isinstance(game_data, dict) else {}
        queue = game_data.get("queue")
        queue = queue if isinstance(queue, dict) else {}
        game_map = flow.get("map")
        game_map = game_map if isinstance(game_map, dict) else {}
        event = _build_match_review(
            stats,
            riot_match_id=f"LCU-{game_id}",
            queue_id=_integer(stats.get("queueId"))
            or _integer(queue.get("id"))
            or self._current_queue_id,
            game_mode=_string(stats.get("gameMode"))
            or _string(game_map.get("gameMode"))
            or self._current_game_mode,
        )
        if event is None:
            return
        self._recovery_reviewed.add(game_id)
        if event.player_win is not None:
            self._recovery_completed.add(game_id)
        if game_id == self._current_game_id:
            self._discovered_game_id = game_id
        self._emit(event)
        with self._lock:
            self._detail = "revisão da partida salva"

    def _try_match_history(self, game_id: str, history: dict[str, object]) -> bool:
        """Read one finished game from local match history.

        Returns True when no further attempt can help (the game was found and
        fully processed, or it was found but the payload cannot be mapped);
        False when the game is not synced yet and should be retried.
        """
        if not history:
            return False
        game = _find_history_game(history, game_id)
        if game is None:
            return False
        identity = _PlayerIdentity(
            summoner_id=self._current_summoner_id,
            puuid=self._current_puuid,
            name=self._current_summoner_name,
        )
        event = _build_review_from_history(
            game,
            riot_match_id=f"LCU-{game_id}",
            identity=identity,
            queue_id=self._current_queue_id,
            game_mode=self._current_game_mode,
        )
        if event is not None:
            self._recovery_reviewed.add(game_id)
            self._recovery_completed.add(game_id)
            if game_id == self._current_game_id:
                self._discovered_game_id = game_id
            self._emit(event)
            with self._lock:
                self._detail = "revisão recuperada do histórico local do League"
            return True

        # Scoreboard unavailable: at least recover the result itself.
        player_win = _local_win_from_history(game, identity)
        if player_win is not None and game_id not in self._recovery_completed:
            self._recovery_completed.add(game_id)
            self._emit(
                MatchCompleted(
                    type="match.completed",
                    riot_match_id=f"LCU-{game_id}",
                    player_win=player_win,
                )
            )
            with self._lock:
                self._detail = "resultado recuperado do histórico local do League"
        if identity.resolved:
            # The game is present but cannot be mapped to a review; retrying
            # will not change the payload.
            logger.warning(
                "match history game found but no review could be built",
                extra={"game_id": game_id},
            )
            self._recovery_reviewed.add(game_id)
            self._recovery_completed.add(game_id)
            return True
        return False

    def _ensure_identity(self) -> None:
        """Resolve the local player's identity for match-history matching.

        The PUUID is the reliable key; summoner ID is a legacy fallback and 0
        is a placeholder on migrated accounts, so the lookup runs whenever the
        PUUID is still unknown instead of only when everything is missing.
        """
        if self._current_puuid:
            return
        identity = self._client.current_summoner()
        self._current_summoner_id = _integer(identity.get("summonerId")) or (
            self._current_summoner_id
        )
        self._current_puuid = _string(identity.get("puuid"))
        self._current_summoner_name = (
            _string(identity.get("displayName"))
            or _string(identity.get("gameName"))
            or _string(identity.get("summonerName"))
            or self._current_summoner_name
        )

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


@dataclass(frozen=True, slots=True)
class _PlayerIdentity:
    """Local-player identifiers used to find our row in match history."""

    summoner_id: int | None = None
    puuid: str | None = None
    name: str | None = None

    @property
    def resolved(self) -> bool:
        return bool(self.summoner_id or self.puuid or self.name)


def _parse_win(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"win", "won", "victory", "true"}:
            return True
        if normalized in {"fail", "loss", "lost", "defeat", "false"}:
            return False
    # "Remake" and unknown spellings are not a result.
    return None


def _normalize_position(value: object) -> str | None:
    """Map every LCU position spelling onto the app's vocabulary."""
    raw = _string(value)
    if raw is None:
        return None
    return {
        "TOP": "TOP",
        "JG": "JUNGLE",
        "JUG": "JUNGLE",
        "JUGGLE": "JUNGLE",
        "JUNGLE": "JUNGLE",
        "MID": "MID",
        "MIDDLE": "MID",
        "BOT": "BOTTOM",
        "BOTTOM": "BOTTOM",
        "ADC": "BOTTOM",
        "SUP": "SUPPORT",
        "SUPPORT": "SUPPORT",
        "UTILITY": "SUPPORT",
    }.get(raw.upper(), raw.upper())


def _is_local_player(player: dict[str, object], identity: _PlayerIdentity) -> bool:
    if player.get("isMe") is True:
        return True
    if identity.puuid and _string(player.get("puuid")) == identity.puuid:
        return True
    if identity.summoner_id and _integer(player.get("summonerId")) == identity.summoner_id:
        return True
    if identity.name:
        history_name = (
            _string(player.get("summonerName"))
            or _string(player.get("displayName"))
            or _string(player.get("gameName"))
        )
        if history_name == identity.name:
            return True
    return False


def _find_history_game(history: dict[str, object], game_id: str) -> dict[str, object] | None:
    games = history.get("games")
    games = games.get("games") if isinstance(games, dict) else None
    if not isinstance(games, list):
        return None
    target = _integer(game_id)
    for game in games:
        if not isinstance(game, dict):
            continue
        payload_id = game.get("gameId")
        if str(payload_id) == game_id:
            return game
        if target is not None and _integer(payload_id) == target:
            return game
    return None


def _local_history_participant(
    game: dict[str, object], identity: _PlayerIdentity
) -> tuple[dict[str, object], dict[str, object]] | None:
    """Return the ``(participant, player)`` rows belonging to the local account."""
    identities = game.get("participantIdentities")
    participants = game.get("participants")
    if not isinstance(identities, list) or not isinstance(participants, list):
        return None
    for row in identities:
        if not isinstance(row, dict):
            continue
        player = row.get("player")
        if not isinstance(player, dict) or not _is_local_player(player, identity):
            continue
        participant_id = _integer(row.get("participantId"))
        participant = next(
            (
                p
                for p in participants
                if isinstance(p, dict) and _integer(p.get("participantId")) == participant_id
            ),
            None,
        )
        if participant is not None:
            return participant, player
    return None


def _game_level_win(game: dict[str, object]) -> bool | None:
    win = _parse_win(game.get("gameEndOfGameResult"))
    if win is None:
        win = _parse_win(game.get("gameResult"))
    if win is None:
        win = _parse_win(game.get("win"))
    return win


def _local_win_from_history(game: dict[str, object], identity: _PlayerIdentity) -> bool | None:
    matched = _local_history_participant(game, identity)
    if matched is not None:
        stats = matched[0].get("stats")
        if isinstance(stats, dict):
            win = _parse_win(stats.get("win"))
            if win is not None:
                return win
    # The history endpoint is per-summoner: a game-level result is ours even
    # when the participant rows cannot be matched (yet).
    return _game_level_win(game)


def _history_position(row: dict[str, object]) -> str | None:
    timeline = row.get("timeline")
    timeline = timeline if isinstance(timeline, dict) else {}
    role = (_string(timeline.get("role")) or "").upper()
    for source in (row.get("teamPosition"), row.get("individualPosition"), timeline.get("lane")):
        position = _normalize_position(source)
        if position in {None, "NONE", "INVALID"}:
            continue
        if position == "BOTTOM" and role in {"DUO_SUPPORT", "SUPPORT"}:
            return "SUPPORT"
        return position
    if role in {"DUO_SUPPORT", "SUPPORT"}:
        return "SUPPORT"
    if role in {"DUO_CARRY", "CARRY"}:
        return "BOTTOM"
    return None


def _history_items(row: dict[str, object], stats: dict[str, object]) -> list[int]:
    raw_items = row.get("items")
    if not isinstance(raw_items, list):
        raw_items = [
            stats.get(f"item{i}") if stats.get(f"item{i}") is not None else stats.get(f"ITEM{i}")
            for i in range(7)
        ]
    return [item for raw in raw_items if (item := _integer(raw)) not in (None, 0)]


def _build_review_from_history(
    game: dict[str, object],
    *,
    riot_match_id: str,
    identity: _PlayerIdentity,
    queue_id: int | None,
    game_mode: str | None,
) -> MatchReviewRecorded | None:
    """Build the full post-game review from a local match-history entry.

    This is the source used when the League client never shows the post-game
    screen: the history payload carries every participant's stats, so the
    scoreboard, team objectives and the local result are all recoverable.
    """
    matched = _local_history_participant(game, identity)
    if matched is None:
        return None
    local_participant = matched[0]
    local_participant_id = _integer(local_participant.get("participantId"))
    local_team_id = _integer(local_participant.get("teamId"))
    game_win = _game_level_win(game)

    raw_participants = game.get("participants")
    if not isinstance(raw_participants, list) or not raw_participants:
        return None

    participants: list[ReviewParticipant] = []
    members_by_team: dict[int | None, list[ReviewParticipant]] = {}
    team_agg: dict[int | None, dict[str, int]] = {}
    for row in raw_participants:
        if not isinstance(row, dict):
            continue
        stats = row.get("stats")
        stats = stats if isinstance(stats, dict) else {}
        win = _parse_win(stats.get("win"))
        if win is None:
            win = game_win
        kills = _stat_int(stats, "CHAMPIONS_KILLED", "kills")
        participant = ReviewParticipant(
            team_id=_integer(row.get("teamId")),
            team_position=_history_position(row),
            champion_id=_integer(row.get("championId")),
            is_user=_integer(row.get("participantId")) == local_participant_id,
            kills=kills,
            deaths=_stat_int(stats, "NUM_DEATHS", "deaths"),
            assists=_stat_int(stats, "ASSISTS", "assists"),
            cs=_stat_int(stats, "MINIONS_KILLED", "minionsKilled")
            + _stat_int(stats, "NEUTRAL_MINIONS_KILLED", "neutralMinionsKilled"),
            gold_earned=_stat_int(stats, "GOLD_EARNED", "goldEarned"),
            damage_to_champions=_stat_int(
                stats, "TOTAL_DAMAGE_DEALT_TO_CHAMPIONS", "totalDamageDealtToChampions"
            ),
            vision_score=_stat_int(stats, "VISION_SCORE", "visionScore"),
            wards_placed=_stat_int(stats, "WARD_PLACED", "wardsPlaced"),
            items=_history_items(row, stats),
            win=win,
        )
        participants.append(participant)
        members_by_team.setdefault(participant.team_id, []).append(participant)
        aggregate = team_agg.setdefault(
            participant.team_id,
            {"kills": 0, "towers": 0, "inhibitors": 0, "dragons": 0, "barons": 0, "heralds": 0},
        )
        # Match-history stats are per-player, so team objectives are summed.
        aggregate["kills"] += kills
        aggregate["towers"] += _stat_int(stats, "TURRETS_KILLED", "turretKills")
        aggregate["inhibitors"] += _stat_int(
            stats, "BARRACKS_KILLED", "inhibitorKills", "INHIBITOR_KILLS"
        )
        aggregate["dragons"] += _stat_int(stats, "DRAGON_KILLS", "dragonKills")
        aggregate["barons"] += _stat_int(stats, "BARON_KILLS", "baronKills")
        aggregate["heralds"] += _stat_int(stats, "RIFT_HERALD_KILLS", "riftHeraldKills")

    if not participants:
        return None

    teams = [
        ReviewTeam(
            team_id=team_id,
            is_user_team=team_id is not None and team_id == local_team_id,
            win=next((m.win for m in members if m.win is not None), None),
            **team_agg[team_id],
        )
        for team_id, members in members_by_team.items()
    ]

    duration = _integer(game.get("gameDuration")) or _integer(game.get("gameLength"))
    if duration is not None and duration > 100_000:  # some payloads use ms
        duration //= 1000
    started_at = _epoch_to_datetime(game.get("gameCreation"))
    ended_at = (
        started_at + timedelta(seconds=duration)
        if started_at is not None and duration is not None
        else None
    )
    return MatchReviewRecorded(
        type="match.reviewed",
        riot_match_id=riot_match_id,
        queue_id=_integer(game.get("queueId")) or queue_id,
        game_mode=_string(game.get("gameMode")) or game_mode,
        started_at=started_at,
        ended_at=ended_at,
        duration_seconds=duration,
        player_win=next((p.win for p in participants if p.is_user), None),
        participants=participants,
        teams=teams,
    )


def _epoch_to_datetime(value: object) -> datetime | None:
    """Convert a game-creation epoch (ms or s) to an aware UTC datetime."""
    epoch = _integer(value)
    if epoch is None:
        return None
    if epoch > 100_000_000_000:  # milliseconds
        epoch /= 1000
    if epoch < 1_000_000_000:  # before 2001-09-09: not a plausible game
        return None
    try:
        return datetime.fromtimestamp(epoch, UTC)
    except (OSError, OverflowError, ValueError):
        return None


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
                    team_position=_normalize_position(player.get("detectedTeamPosition"))
                    or _normalize_position(player.get("selectedPosition")),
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
