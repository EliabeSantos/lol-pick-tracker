"""Read-only LCU collection for pick-order swaps and local match reviews."""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic

from pick_tracker.collectors.base import Collector, CollectorStatus, EventCallback
from pick_tracker.domain.events import (
    CoreEvent,
    DraftPickSelection,
    DraftPicksRecorded,
    MatchCompleted,
    MatchDiscarded,
    MatchReviewRecorded,
    MatchTimelineRecorded,
    ReviewParticipant,
    ReviewTeam,
    SwapRequestDetected,
    SwapRequestResolved,
    TimelineEvent,
    TimelineFrame,
    TimelineParticipantFrame,
)
from pick_tracker.domain.positions import normalize_position
from pick_tracker.domain.rules import is_remake_duration
from pick_tracker.integrations.lcu import IntegrationUnavailable, LcuClient, create_lcu_client

__all__ = ["LcuCollector"]

logger = logging.getLogger(__name__)


def _patch_version(value: object) -> str | None:
    """Normalize a full League build string to its major.minor patch."""
    if not isinstance(value, str):
        return None
    match = re.match(r"^\s*(\d{1,3})\.(\d{1,2})(?:\.|$)", value)
    if match is None:
        return None
    return f"{int(match.group(1))}.{int(match.group(2))}"


POLL_INTERVAL_SECONDS = 0.8
ACTIVE_SWAP_STATES = {"SENT", "RECEIVED"}
ACCEPTED_SWAP_STATES = {"ACCEPTED"}
REJECTED_SWAP_STATES = {"DECLINED", "CANCELLED"}
SWAP_RESOLUTION_GRACE_SECONDS = 1.6
RECOVERY_RETRY_SECONDS = 5.0
RECOVERY_DETAIL_RETRY_SECONDS = 15.0
MAX_RECOVERY_ATTEMPTS = 180  # 15 minutes of retries at the throttle above
MAX_QUEUED_GAMES = 20


@dataclass(slots=True)
class _ObservedSwap:
    state: str
    local_cell_id: int | None
    other_cell_id: int | None
    local_player_key: str | None
    other_player_key: str | None
    initial_pick_orders: tuple[tuple[int, ...] | None, tuple[int, ...] | None]
    request_direction: str | None
    user_position: str | None
    requester_position: str | None
    user_champion_id: int | None
    counterpart_champion_id: int | None
    resolution_started_at: float | None = None


class LcuCollector(Collector):
    """Poll current LCU swap contracts; never accepts or declines requests."""

    def __init__(
        self,
        client: LcuClient | None = None,
        *,
        recovery_game_ids: Sequence[str] = (),
        timeline_game_ids: Sequence[str] = (),
    ) -> None:
        self._client = client or create_lcu_client()
        self._callback: EventCallback | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._session_id: str | None = None
        self._observed: dict[str, _ObservedSwap] = {}
        # Draft picks and swap events are buffered until the game actually
        # starts. A dodge/abandoned draft must not leave partial rows behind.
        self._draft_picks: dict[str, DraftPickSelection] = {}
        self._pending_events: list[CoreEvent] = []
        self._current_game_id: str | None = None
        self._current_game_started = False
        # Games whose result/review is still being recovered from local
        # sources, plus the per-game bookkeeping that drives those attempts.
        self._recovery_queue: list[str] = []
        self._recovery_reviewed: set[str] = set()
        self._recovery_completed: set[str] = set()
        self._recovery_attempts: dict[str, int] = {}
        self._recovery_detail_checked_at: dict[str, float] = {}
        self._last_recovery_check_at = 0.0
        # Timeline frames arrive independently from the scoreboard. Keep a
        # separate queue so a missing timeline never loses a recovered review,
        # and older reviewed matches are still backfilled on startup.
        self._timeline_queue: list[str] = []
        self._timeline_recorded: set[str] = set()
        self._timeline_attempts: dict[str, int] = {}
        self._last_timeline_check_at = 0.0
        self._identity_fetched = False
        self._current_summoner_id: int | None = None
        self._current_puuid: str | None = None
        self._current_account_id: int | None = None
        self._current_summoner_name: str | None = None
        self._current_queue_id: int | None = None
        self._current_game_mode: str | None = None
        self._last_event_at: datetime | None = None
        self._detail = "not running"
        for raw_game_id in recovery_game_ids:
            game_id = _normalize_game_id(raw_game_id)
            if game_id:
                self._enqueue_recovery(game_id)
        for raw_game_id in timeline_game_ids:
            game_id = _normalize_game_id(raw_game_id)
            if game_id:
                self._enqueue_timeline(game_id)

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
            # If a draft jumped straight to post-game, the game did happen.
            self._mark_game_started()
        elif phase is None:
            # Transient gameflow gap: keep draft state so a brief 404 does
            # not throw away swaps that belong to the starting game.
            with self._lock:
                self._detail = "fase do League indisponível; aguardando o cliente"
        else:
            self._abandon_champion_select()
            with self._lock:
                self._session_id = None
                self._observed.clear()
                self._detail = f"aguardando seleção de campeões (fase: {phase})"
        # Once the game is over (any phase other than champ select / live
        # game), recover the result without depending on the post-game
        # screen: the client may jump straight back to the menu. Only games
        # that actually started enter recovery; dodged drafts never do.
        if (
            phase not in {"ChampSelect", "InProgress", "Reconnect"}
            and self._current_game_id
            and self._current_game_started
        ):
            self._enqueue_recovery(self._current_game_id)
        # Older games still pending (e.g. the client opened a new draft
        # before history synced) keep retrying from local history.
        self._process_recovery_queue()
        self._process_timeline_queue()

    def _queue_event(self, event: CoreEvent) -> None:
        self._pending_events.append(event)

    def _flush_pending_events(self) -> None:
        pending = self._pending_events
        self._pending_events = []
        for event in pending:
            self._emit(event)

    def _queue_draft_picks_for_game(self) -> None:
        if not self._draft_picks or self._current_game_id is None:
            return
        picks = sorted(
            self._draft_picks.values(),
            key=lambda pick: (pick.phase_order, pick.slot_in_phase, pick.team_side),
        )
        self._queue_event(
            DraftPicksRecorded(
                type="draft.picks_recorded",
                riot_match_id=f"LCU-{self._current_game_id}",
                picks=picks,
            )
        )
        self._draft_picks.clear()

    def _mark_game_started(self, game_id: str | None = None) -> None:
        if game_id is not None:
            if self._current_game_id and self._current_game_id != game_id:
                if self._current_game_started:
                    self._enqueue_recovery(self._current_game_id)
                else:
                    self._pending_events.clear()
                    self._draft_picks.clear()
            self._current_game_id = game_id
        if self._current_game_id is None:
            return
        self._current_game_started = True
        self._queue_draft_picks_for_game()
        self._flush_pending_events()

    def _abandon_champion_select(self) -> None:
        if self._session_id is None or self._current_game_started:
            return
        abandoned_id = self._session_id
        had_swap_activity = bool(self._pending_events)
        self._pending_events.clear()
        self._draft_picks.clear()
        if self._current_game_id == abandoned_id:
            self._current_game_id = None
        if abandoned_id in self._recovery_queue:
            self._recovery_queue.remove(abandoned_id)
        self._recovery_attempts.pop(abandoned_id, None)
        logger.info(
            "champion select abandoned before game start",
            extra={"game_id": abandoned_id},
        )
        if had_swap_activity:
            self._emit(MatchDiscarded(type="match.discarded", riot_match_id=f"LCU-{abandoned_id}"))

    def _poll_champion_select(self) -> None:

        session = self._client.champ_select_session()
        game_id = session.get("gameId")
        if not game_id:
            with self._lock:
                self._detail = "waiting for champion select"
            return

        session_id = str(game_id)
        if session_id != self._session_id:
            # The client may skip every post-game phase and open a new draft.
            # Queue the previous match so its result keeps being recovered
            # from the local sources while the new draft runs.
            resumed = self._current_game_id == session_id and not self._current_game_started
            if self._current_game_id and self._current_game_id != session_id:
                if self._current_game_started:
                    self._enqueue_recovery(self._current_game_id)
                elif self._pending_events:
                    self._emit(
                        MatchDiscarded(
                            type="match.discarded",
                            riot_match_id=f"LCU-{self._current_game_id}",
                        )
                    )
            if not resumed:
                self._pending_events.clear()
                self._draft_picks.clear()
                self._observed.clear()
                self._current_game_started = False
                self._recovery_attempts.pop(session_id, None)
            self._session_id = session_id
            self._current_game_id = session_id
            self._current_queue_id = _integer(session.get("queueId"))
            self._current_game_mode = _string(session.get("gameMode"))
            user_player = _player_for_cell(
                _session_team(session), _integer(session.get("localPlayerCellId"))
            )
            if user_player is not None:
                # 0 is a placeholder on migrated accounts, not an identity.
                self._current_summoner_id = _positive_integer(user_player.get("summonerId")) or (
                    self._current_summoner_id
                )
                self._current_puuid = _string(user_player.get("puuid")) or self._current_puuid
                self._current_account_id = (
                    _positive_integer(user_player.get("accountId")) or self._current_account_id
                )
        with self._lock:
            self._detail = "monitoring champion select"

        for pick in _completed_draft_picks(session):
            # Keep the latest completed state for each LCU action. This also
            # handles champion swaps that update an already-completed action.
            self._draft_picks[pick.action_key] = pick

        local_cell_id = _integer(session.get("localPlayerCellId"))
        pick_orders = _pick_orders_by_cell(session)
        my_team = _session_team(session)
        user_player = _player_for_cell(my_team, local_cell_id)
        user_position = _position(user_player)
        user_champion_id = _champion_id_for_cell(session, my_team, local_cell_id)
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
            other_player = _player_for_cell(my_team, other_cell_id)
            counterpart_champion_id = _champion_id_for_cell(session, my_team, other_cell_id)

            if observed is None:
                if state not in ACTIVE_SWAP_STATES:
                    continue
                pair = _pick_order_pair(local_cell_id, other_cell_id, pick_orders)
                request_direction = "outgoing" if state == "SENT" else "incoming"
                requester_cell_id = local_cell_id if state == "SENT" else other_cell_id
                requester = _player_for_cell(my_team, requester_cell_id)
                requester_position = _position(requester)
                self._observed[key] = _ObservedSwap(
                    state=state,
                    local_cell_id=local_cell_id,
                    other_cell_id=other_cell_id,
                    local_player_key=_player_key(user_player),
                    other_player_key=_player_key(other_player),
                    initial_pick_orders=pair,
                    request_direction=request_direction,
                    user_position=user_position,
                    requester_position=requester_position,
                    user_champion_id=user_champion_id,
                    counterpart_champion_id=counterpart_champion_id,
                )
                self._queue_event(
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
                logger.info(
                    "swap request observed",
                    extra={
                        "session_id": session_id,
                        "contract_id": key,
                        "state": state,
                        "direction": request_direction,
                        "local_cell_id": local_cell_id,
                        "other_cell_id": other_cell_id,
                        "user_position": user_position,
                        "requester_position": requester_position,
                    },
                )
                continue

            if state != observed.state:
                logger.info(
                    "swap contract state changed",
                    extra={
                        "session_id": session_id,
                        "contract_id": key,
                        "from": observed.state,
                        "to": state,
                        "local_cell_id": local_cell_id,
                        "other_cell_id": other_cell_id,
                        "local_cell_moved": local_cell_id != observed.local_cell_id,
                    },
                )

            if state in ACTIVE_SWAP_STATES:
                _refresh_swap_champions(observed, session, my_team)
                observed.state = state
                observed.resolution_started_at = None
            elif state in ACCEPTED_SWAP_STATES:
                self._emit_resolution(observed, True, session_id, pick_orders, session, my_team)
                self._observed.pop(key, None)
            elif state in REJECTED_SWAP_STATES:
                self._emit_resolution(observed, False, session_id, pick_orders, session, my_team)
                self._observed.pop(key, None)
            else:
                # AVAILABLE/INVALID/BUSY and other transitional states can
                # follow an accepted pick-order swap whose contract is about
                # to disappear. Check whether the players actually exchanged
                # pick orders (including LCU swapping their cell IDs) before
                # treating the request as declined.
                _refresh_swap_champions(observed, session, my_team)
                if _pick_order_changed(observed, session, pick_orders, my_team):
                    self._emit_resolution(observed, True, session_id, pick_orders, session, my_team)
                    self._observed.pop(key, None)
                elif observed.resolution_started_at is None:
                    observed.state = state
                    observed.resolution_started_at = now
                elif now - observed.resolution_started_at >= SWAP_RESOLUTION_GRACE_SECONDS:
                    self._emit_resolution(
                        observed, False, session_id, pick_orders, session, my_team
                    )
                    self._observed.pop(key, None)

        # Some LCU builds remove a completed contract instead of returning it
        # in AVAILABLE/INVALID state. Allow session data one extra poll to
        # reflect the new pick order before treating disappearance as decline.
        for key, observed in list(self._observed.items()):
            if key in current_ids:
                continue
            _refresh_swap_champions(observed, session, my_team)
            if _pick_order_changed(observed, session, pick_orders, my_team):
                self._emit_resolution(observed, True, session_id, pick_orders, session, my_team)
                self._observed.pop(key, None)
            elif observed.resolution_started_at is None:
                observed.resolution_started_at = now
                if observed.state in ACTIVE_SWAP_STATES:
                    observed.state = "AVAILABLE"
            elif now - observed.resolution_started_at >= SWAP_RESOLUTION_GRACE_SECONDS:
                self._emit_resolution(observed, False, session_id, pick_orders, session, my_team)
                self._observed.pop(key, None)

    def _poll_live_game(self) -> None:
        flow = self._client.gameflow_session()
        game_data = flow.get("gameData")
        game_data = game_data if isinstance(game_data, dict) else {}
        raw_game_id = game_data.get("gameId") or self._current_game_id
        if not raw_game_id:
            return
        game_id = str(raw_game_id)
        # Entering a live game confirms the draft was consummated; only now
        # are the swap events collected during champion select persisted.
        self._mark_game_started(game_id)

        queue = game_data.get("queue")
        queue = queue if isinstance(queue, dict) else {}
        self._current_queue_id = _integer(queue.get("id")) or self._current_queue_id
        game_map = flow.get("map")
        game_map = game_map if isinstance(game_map, dict) else {}
        self._current_game_mode = _string(game_map.get("gameMode")) or self._current_game_mode
        # Deliberately no event here: the match is persisted only once it
        # finishes (review/completion) or when champion-select swaps were
        # observed, never as an in-progress row in Match History.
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

    def _finish_recovery(self, game_id: str) -> None:
        while game_id in self._recovery_queue:
            self._recovery_queue.remove(game_id)
        self._recovery_attempts.pop(game_id, None)
        self._recovery_detail_checked_at.pop(game_id, None)

    def _enqueue_timeline(self, game_id: str) -> None:
        if not game_id or game_id in self._timeline_recorded or game_id in self._timeline_queue:
            return
        if len(self._timeline_queue) >= MAX_QUEUED_GAMES:
            dropped = self._timeline_queue.pop(0)
            self._timeline_attempts.pop(dropped, None)
            logger.warning("timeline queue overflow, dropping game", extra={"game_id": dropped})
        self._timeline_queue.append(game_id)
        self._timeline_attempts.setdefault(game_id, 0)

    def _process_timeline_queue(self) -> None:
        if not self._timeline_queue:
            return
        now = monotonic()
        if now - self._last_timeline_check_at < RECOVERY_RETRY_SECONDS:
            return
        self._last_timeline_check_at = now
        for game_id in list(self._timeline_queue):
            recorded = self._timeline_recorded
            if game_id in recorded:
                self._timeline_queue.remove(game_id)
                self._timeline_attempts.pop(game_id, None)
                continue
            try:
                payload = self._client.game_timeline(game_id)
            except IntegrationUnavailable as exc:
                logger.debug(
                    "match timeline unavailable",
                    extra={"game_id": game_id, "error": str(exc)},
                )
                payload = {}
            event = _build_timeline_from_payload(payload, game_id=game_id)
            if event is not None:
                self._timeline_recorded.add(game_id)
                self._timeline_queue.remove(game_id)
                self._timeline_attempts.pop(game_id, None)
                self._emit(event)
                continue
            attempts = self._timeline_attempts.get(game_id, 0) + 1
            self._timeline_attempts[game_id] = attempts
            if attempts >= MAX_RECOVERY_ATTEMPTS:
                self._timeline_queue.remove(game_id)
                self._timeline_attempts.pop(game_id, None)
                logger.warning(
                    "local timeline never exposed this game",
                    extra={"game_id": game_id, "attempts": attempts},
                )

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
                self._finish_recovery(game_id)
                continue
            if self._try_match_history(game_id, history):
                self._finish_recovery(game_id)
                continue
            # Source 3: the single-game endpoint carries the complete payload
            # even when the list entry is still partial or has scrolled out of
            # the recent page (e.g. recovering older stored matches).
            if self._try_match_details(game_id):
                self._finish_recovery(game_id)
                continue
            # Both complete sources were unavailable on this pass: still save
            # the result as soon as the history list exposes it, while keeping
            # the game queued until a complete review can be built.
            self._recover_list_result(game_id, history)
            attempts = self._recovery_attempts.get(game_id, 0) + 1
            self._recovery_attempts[game_id] = attempts
            if attempts >= MAX_RECOVERY_ATTEMPTS:
                self._finish_recovery(game_id)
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

    def _discard_remake(self, game_id: str) -> None:
        """Drop a remake/aborted game everywhere (history, swaps and stats)."""
        if game_id in self._recovery_reviewed and game_id in self._recovery_completed:
            return
        self._recovery_reviewed.add(game_id)
        self._recovery_completed.add(game_id)
        self._recovery_detail_checked_at.pop(game_id, None)
        logger.info("remake game discarded", extra={"game_id": game_id})
        self._emit(MatchDiscarded(type="match.discarded", riot_match_id=f"LCU-{game_id}"))
        with self._lock:
            self._detail = "remake descartado do histórico"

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
        if _eog_is_remake(stats):
            self._discard_remake(game_id)
            return
        game_data = flow.get("gameData")
        game_data = game_data if isinstance(game_data, dict) else {}
        queue = game_data.get("queue")
        queue = queue if isinstance(queue, dict) else {}
        game_map = flow.get("map")
        game_map = game_map if isinstance(game_map, dict) else {}
        identity = self._player_identity()
        event = _build_match_review(
            stats,
            riot_match_id=f"LCU-{game_id}",
            queue_id=_integer(stats.get("queueId"))
            or _integer(queue.get("id"))
            or self._current_queue_id,
            game_mode=_string(stats.get("gameMode"))
            or _string(game_map.get("gameMode"))
            or self._current_game_mode,
            identity=identity,
        )
        if event is None:
            return
        self._recovery_reviewed.add(game_id)
        if event.player_win is not None:
            self._recovery_completed.add(game_id)
        self._emit(event)
        self._enqueue_timeline(game_id)
        with self._lock:
            self._detail = "revisão da partida salva"

    def _player_identity(self) -> _PlayerIdentity:
        return _PlayerIdentity(
            summoner_id=self._current_summoner_id,
            puuid=self._current_puuid,
            account_id=self._current_account_id,
            name=self._current_summoner_name,
        )

    def _try_match_history(self, game_id: str, history: dict[str, object]) -> bool:
        """Read one finished game from the local match-history list."""
        if not history:
            return False
        game = _find_history_game(history, game_id)
        if game is None:
            return False
        return self._process_history_game(game_id, game, recover_result=False)

    def _recover_list_result(self, game_id: str, history: dict[str, object]) -> None:
        """Fall back to the result alone when only a partial list entry exists."""
        game = _find_history_game(history, game_id) if history else None
        if game is not None:
            self._recover_result_from_history(
                game_id, _history_game_payload(game), self._player_identity()
            )

    def _try_match_details(self, game_id: str) -> bool:
        """Read one game from the single-game endpoint when the list is partial."""
        now = monotonic()
        checked_at = self._recovery_detail_checked_at.get(game_id)
        if checked_at is not None and now - checked_at < RECOVERY_DETAIL_RETRY_SECONDS:
            return False
        self._recovery_detail_checked_at[game_id] = now
        try:
            details = self._client.match_details(game_id)
        except IntegrationUnavailable as exc:
            logger.debug(
                "match details unavailable",
                extra={"game_id": game_id, "error": str(exc)},
            )
            return False
        if not isinstance(details, dict) or not details:
            return False
        if not _history_entry_matches_id(details, game_id):
            return False
        return self._process_history_game(game_id, details, recover_result=True)

    def _process_history_game(
        self, game_id: str, game: dict[str, object], *, recover_result: bool
    ) -> bool:
        payload = _history_game_payload(game)
        if _history_is_remake(game) or _history_is_remake(payload):
            self._discard_remake(game_id)
            return True
        identity = self._player_identity()
        if not _history_scoreboard_is_complete(payload):
            # The recent-match list may contain only the local participant;
            # keep the game queued so the details endpoint can provide the
            # full scoreboard (and every player's final position).
            if recover_result:
                self._recover_result_from_history(game_id, payload, identity)
            return False
        event = _build_review_from_history(
            payload,
            riot_match_id=f"LCU-{game_id}",
            identity=identity,
            queue_id=self._current_queue_id,
            game_mode=self._current_game_mode,
        )
        if event is not None:
            self._recovery_reviewed.add(game_id)
            self._recovery_completed.add(game_id)
            self._emit(event)
            self._enqueue_timeline(game_id)
            with self._lock:
                self._detail = "revisão recuperada do histórico local do League"
            return True

        # The entry may be momentarily partial (the client syncs the result
        # before the full scoreboard) or use identities we cannot map: recover
        # the result alone now, but keep the game queued so a later complete
        # payload can still fill in the review.
        self._recover_result_from_history(game_id, payload, identity)
        return False

    def _recover_result_from_history(
        self,
        game_id: str,
        game: dict[str, object],
        identity: _PlayerIdentity,
    ) -> None:
        if game_id in self._recovery_completed:
            return
        player_win = _local_win_from_history(game, identity)
        if player_win is None:
            return
        self._recovery_completed.add(game_id)
        duration = _duration_seconds(game.get("gameDuration"))
        if duration is None:
            duration = _duration_seconds(game.get("gameLength"))
        started_at = _epoch_to_datetime(game.get("gameCreation"))
        ended_at = (
            started_at + timedelta(seconds=duration)
            if started_at is not None and duration is not None
            else None
        )
        self._emit(
            MatchCompleted(
                type="match.completed",
                riot_match_id=f"LCU-{game_id}",
                player_win=player_win,
                started_at=started_at,
                ended_at=ended_at,
                duration_seconds=duration,
            )
        )
        self._enqueue_timeline(game_id)
        with self._lock:
            self._detail = "resultado recuperado do histórico local do League"

    def _ensure_identity(self) -> None:
        """Resolve the local player's identity for match-history matching.

        The PUUID is the reliable key; summoner ID and account ID are legacy
        fallbacks (0 is a placeholder on migrated accounts), and the display
        name is a last resort. The current-summoner lookup runs even when a
        PUUID was already captured during champion select so all identifiers
        are available to recognise older match-history payloads.
        """
        if self._identity_fetched:
            return
        identity = self._client.current_summoner()
        if not identity:
            return
        self._identity_fetched = True
        self._current_summoner_id = (
            _positive_integer(identity.get("summonerId")) or self._current_summoner_id
        )
        self._current_puuid = _string(identity.get("puuid")) or self._current_puuid
        self._current_account_id = (
            _positive_integer(identity.get("accountId")) or self._current_account_id
        )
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
        session_id: str | None,
        pick_orders: dict[int, tuple[int, ...]] | None,
        session: dict[str, object] | None,
        team: list[dict[str, object]] | None,
    ) -> None:
        if session is not None and team is not None:
            _refresh_swap_champions(observed, session, team)
            user_cell_id, counterpart_cell_id = _current_swap_cells(observed, session, team)
        else:
            user_cell_id = counterpart_cell_id = None
        if pick_orders is not None:
            requester_cell_id = (
                user_cell_id if observed.request_direction == "outgoing" else counterpart_cell_id
            )
            user_final = _first_order(pick_orders, user_cell_id)
            requester_final = _first_order(pick_orders, requester_cell_id)
        else:
            user_final = requester_final = None
        self._queue_event(
            SwapRequestResolved(
                type="swap.resolved",
                riot_match_id=f"LCU-{session_id}" if session_id else "",
                accepted=accepted,
                user_final_pick_order=user_final,
                requester_final_pick_order=requester_final,
                user_champion_id=observed.user_champion_id,
                counterpart_champion_id=observed.counterpart_champion_id,
            )
        )
        logger.info(
            "swap request resolved",
            extra={
                "session_id": session_id,
                "accepted": accepted,
                "direction": observed.request_direction,
                "local_cell_before": observed.local_cell_id,
                "other_cell_before": observed.other_cell_id,
                "local_cell_after": user_cell_id,
                "other_cell_after": counterpart_cell_id,
                "user_final_pick_order": user_final,
                "requester_final_pick_order": requester_final,
                "user_champion_id": observed.user_champion_id,
                "counterpart_champion_id": observed.counterpart_champion_id,
            },
        )

    def _emit(self, event: CoreEvent) -> None:
        callback = self._callback
        if callback is None:
            return
        callback(event)
        with self._lock:
            self._last_event_at = datetime.now(UTC)


def _normalize_game_id(value: object) -> str:
    raw = str(value).strip()
    if raw.startswith("LCU-"):
        raw = raw[4:]
    return raw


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


def _positive_integer(value: object) -> int | None:
    """Treat 0/negative placeholders as unknown instead of valid values."""
    number = _integer(value)
    if number is None or number <= 0:
        return None
    return number


def _string(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _session_team(session: dict[str, object]) -> list[dict[str, object]]:
    team = session.get("myTeam")
    return [item for item in team if isinstance(item, dict)] if isinstance(team, list) else []


def _completed_draft_picks(session: dict[str, object]) -> list[DraftPickSelection]:
    """Extract locked picks from both teams while preserving LCU action groups.

    The LCU can place multiple pick actions in one outer ``actions`` group.
    When ``hasSimultaneousPicks`` is false, each action in that list is still
    sequential. When true (or absent), picks in one group share a phase and
    are treated as simultaneous; their slot is only a stable display order.
    """
    team_by_cell: dict[int, tuple[str, dict[str, object]]] = {}
    for field, team_side in (("myTeam", "ally"), ("theirTeam", "enemy")):
        raw_team = session.get(field)
        if not isinstance(raw_team, list):
            continue
        for player in raw_team:
            if not isinstance(player, dict):
                continue
            cell_id = _integer(player.get("cellId"))
            if cell_id is not None:
                team_by_cell[cell_id] = (team_side, player)

    actions = session.get("actions")
    if not isinstance(actions, list):
        return []
    picks: list[DraftPickSelection] = []
    sequential_picks = session.get("hasSimultaneousPicks") is False
    phase_order = 0
    for group in actions:
        if not isinstance(group, list):
            continue
        pick_actions = [
            action for action in group if isinstance(action, dict) and action.get("type") == "pick"
        ]
        if not pick_actions:
            continue
        for slot_in_group, action in enumerate(pick_actions, start=1):
            if sequential_picks:
                phase_order += 1
                slot_in_phase = 1
            else:
                if slot_in_group == 1:
                    phase_order += 1
                slot_in_phase = slot_in_group
            if action.get("completed") is not True:
                continue
            champion_id = _positive_integer(action.get("championId"))
            cell_id = _integer(action.get("actorCellId"))
            team_entry = team_by_cell.get(cell_id) if cell_id is not None else None
            if champion_id is None or cell_id is None or team_entry is None:
                continue
            team_side, player = team_entry
            raw_action_id = action.get("id")
            if isinstance(raw_action_id, int) and not isinstance(raw_action_id, bool):
                action_key = f"id:{raw_action_id}"
            elif isinstance(raw_action_id, str) and 0 < len(raw_action_id.strip()) <= 61:
                action_key = f"id:{raw_action_id.strip()}"
            else:
                action_key = f"slot:{phase_order}:{slot_in_phase}:{cell_id}"
            picks.append(
                DraftPickSelection(
                    action_key=action_key,
                    team_side=team_side,
                    phase_order=phase_order,
                    slot_in_phase=slot_in_phase,
                    cell_id=cell_id,
                    champion_id=champion_id,
                    position_at_pick=_position(player),
                )
            )
    return picks


def _player_for_cell(
    team: list[dict[str, object]], cell_id: int | None
) -> dict[str, object] | None:
    return next((player for player in team if _integer(player.get("cellId")) == cell_id), None)


def _player_key(player: dict[str, object] | None) -> str | None:
    """Stable player identifier across LCU cell-ID swaps.

    Accepting a pick-order swap reassigns the players' ``cellId`` values (and
    ``localPlayerCellId``); the PUUID/obfuscated identifiers stay with the
    player, so they let us follow who now owns which pick slot.
    """
    if player is None:
        return None
    for field, prefix in (("puuid", "puuid:"), ("obfuscatedPuuid", "opuuid:")):
        value = _string(player.get(field))
        if value:
            return prefix + value
    for field, prefix in (("summonerId", "sid:"), ("obfuscatedSummonerId", "osid:")):
        value = _positive_integer(player.get(field))
        if value is not None:
            return prefix + str(value)
    return None


def _cell_for_player_key(team: list[dict[str, object]], key: str | None) -> int | None:
    if key is None:
        return None
    for player in team:
        if _player_key(player) != key:
            continue
        cell_id = _integer(player.get("cellId"))
        if cell_id is not None:
            return cell_id
    return None


def _current_swap_cells(
    observed: _ObservedSwap,
    session: dict[str, object],
    team: list[dict[str, object]],
) -> tuple[int | None, int | None]:
    """Return the current cells of the local player and the other player.

    A pick-order swap accepted by LCU exchanges the two players' ``cellId``
    slots. Tracking the other player by identity (and falling back to the
    swapped-slot inference when identities are hidden) keeps champion and
    final-pick-order attribution correct after the exchange.
    """
    local_cell = _integer(session.get("localPlayerCellId"))
    if local_cell is None:
        local_cell = _cell_for_player_key(team, observed.local_player_key)
    if local_cell is None:
        local_cell = observed.local_cell_id
    other_cell = _cell_for_player_key(team, observed.other_player_key)
    if other_cell is None:
        other_cell = (
            observed.local_cell_id
            if local_cell == observed.other_cell_id
            else observed.other_cell_id
        )
    return local_cell, other_cell


def _refresh_swap_champions(
    observed: _ObservedSwap,
    session: dict[str, object],
    team: list[dict[str, object]],
) -> None:
    user_cell, counterpart_cell = _current_swap_cells(observed, session, team)
    _refresh_observed_champions(
        observed,
        user_champion_id=_champion_id_for_cell(session, team, user_cell),
        counterpart_champion_id=_champion_id_for_cell(session, team, counterpart_cell),
    )


def _position(player: dict[str, object] | None) -> str | None:
    if player is None:
        return None
    raw = _string(player.get("assignedPosition")) or _string(player.get("selectedPosition"))
    return _normalize_position(raw)


def _pick_orders_by_cell(session: dict[str, object]) -> dict[int, tuple[int, ...]]:
    """Map each player's cell to their 1-based pick order.

    Current LCU builds send ``pickTurn = 0`` on every action, so the reliable
    order is the position of the cell's pick action in the chronological
    ``actions`` list. Positive unique ``pickTurn`` values are honoured when a
    client does populate them.
    """
    actions = session.get("actions")
    if not isinstance(actions, list):
        return {}
    picks: list[tuple[int, int | None]] = []
    for group in actions:
        if not isinstance(group, list):
            continue
        for action in group:
            if not isinstance(action, dict) or action.get("type") != "pick":
                continue
            cell_id = _integer(action.get("actorCellId"))
            if cell_id is None:
                continue
            picks.append((cell_id, _positive_integer(action.get("pickTurn"))))
    if not picks:
        return {}
    turns = [turn for _, turn in picks]
    has_turns = all(turn is not None for turn in turns) and len(set(turns)) == len(turns)
    result: dict[int, list[int]] = {}
    for position, (cell_id, turn) in enumerate(picks, start=1):
        order = turn if has_turns and turn is not None else position
        result.setdefault(cell_id, []).append(order)
    return {cell: tuple(sorted(orders)) for cell, orders in result.items()}


def _champion_id_for_cell(
    session: dict[str, object],
    team: list[dict[str, object]],
    cell_id: int | None,
) -> int | None:
    """Resolve a player's champion from the pick action or pick intent.

    ``myTeam[].championId`` stays 0 until lock-in in current clients, while
    the pick action already carries the hovered champion (and pick intent is
    exposed earlier). Zero/negative ids mean "unknown", never a real champion.
    """
    if cell_id is None:
        return None
    completed: list[int] = []
    hovered: list[int] = []
    actions = session.get("actions")
    if isinstance(actions, list):
        for group in actions:
            if not isinstance(group, list):
                continue
            for action in group:
                if not isinstance(action, dict) or action.get("type") != "pick":
                    continue
                if _integer(action.get("actorCellId")) != cell_id:
                    continue
                champion_id = _positive_integer(action.get("championId"))
                if champion_id is None:
                    continue
                if action.get("completed") is True:
                    completed.append(champion_id)
                else:
                    hovered.append(champion_id)
    if completed:
        return completed[-1]
    if hovered:
        return hovered[-1]
    player = _player_for_cell(team, cell_id)
    if player is not None:
        for key in ("championId", "championPickIntent"):
            champion_id = _positive_integer(player.get(key))
            if champion_id is not None:
                return champion_id
    return None


def _refresh_observed_champions(
    observed: _ObservedSwap,
    *,
    user_champion_id: int | None,
    counterpart_champion_id: int | None,
) -> None:
    if user_champion_id is not None:
        observed.user_champion_id = user_champion_id
    if counterpart_champion_id is not None:
        observed.counterpart_champion_id = counterpart_champion_id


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
    account_id: int | None = None
    name: str | None = None

    @property
    def resolved(self) -> bool:
        return bool(self.summoner_id or self.puuid or self.account_id or self.name)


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


def _flag_is_true(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return False


_EARLY_SURRENDER_KEYS = (
    "gameEndedInEarlySurrender",
    "GAME_ENDED_IN_EARLY_SURRENDER",
    "teamEarlySurrendered",
    "TEAM_EARLY_SURRENDERED",
    "earlySurrender",
    "earlySurrendered",
)


def _has_early_surrender(mapping: object) -> bool:
    return isinstance(mapping, dict) and any(
        _flag_is_true(mapping.get(key)) for key in _EARLY_SURRENDER_KEYS
    )


def _result_marks_remake(value: object) -> bool:
    raw = _string(value)
    if raw is None:
        return False
    normalized = raw.upper().replace("-", "_").replace(" ", "_")
    return any(
        token in normalized
        for token in ("REMAKE", "EARLY_SURRENDER", "EARLYSURRENDER", "ABORT", "CANCEL")
    )


def _game_end_result_marks_remake(payload: dict[str, object]) -> bool:
    return any(
        _result_marks_remake(payload.get(key))
        for key in ("endOfGameResult", "gameEndOfGameResult", "gameResult")
    )


def _duration_seconds(value: object) -> int | None:
    duration = _integer(value)
    if duration is None:
        return None
    if duration > 100_000:  # some payloads use milliseconds
        duration //= 1000
    return duration


def _history_is_remake(game: dict[str, object]) -> bool:
    """Remakes/aborted starts are not relevant research data."""
    if _game_end_result_marks_remake(game) or _has_early_surrender(game):
        return True
    participants = game.get("participants")
    if isinstance(participants, list):
        for row in participants:
            if not isinstance(row, dict):
                continue
            if _has_early_surrender(row) or _has_early_surrender(row.get("stats")):
                return True
    duration = _duration_seconds(game.get("gameDuration"))
    if duration is None:
        duration = _duration_seconds(game.get("gameLength"))
    return is_remake_duration(duration)


def _eog_is_remake(payload: dict[str, object]) -> bool:
    """Remakes/aborted starts as reported by the end-of-game stats block."""
    if _game_end_result_marks_remake(payload) or _has_early_surrender(payload):
        return True
    if is_remake_duration(_duration_seconds(payload.get("gameLength"))):
        return True
    teams = payload.get("teams")
    if isinstance(teams, list):
        for team in teams:
            if not isinstance(team, dict):
                continue
            if _has_early_surrender(team):
                return True
            players = team.get("players")
            if not isinstance(players, list):
                continue
            for player in players:
                if not isinstance(player, dict):
                    continue
                if _has_early_surrender(player) or _has_early_surrender(player.get("stats")):
                    return True
    return False


def _normalize_position(value: object) -> str | None:
    return normalize_position(value)


def _is_local_player(player: dict[str, object], identity: _PlayerIdentity) -> bool:
    if player.get("isMe") is True:
        return True
    if identity.puuid and _string(player.get("puuid")) == identity.puuid:
        return True
    if identity.summoner_id and _integer(player.get("summonerId")) == identity.summoner_id:
        return True
    if identity.account_id:
        account_ids = (
            _integer(player.get("accountId")),
            _integer(player.get("currentAccountId")),
        )
        if identity.account_id in account_ids:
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


def _history_entry_matches_id(game: dict[str, object], game_id: str) -> bool:
    payload_id = game.get("gameId")
    if payload_id is None:
        return True
    if str(payload_id) == game_id:
        return True
    target = _integer(game_id)
    return target is not None and _integer(payload_id) == target


def _find_history_game(history: dict[str, object], game_id: str) -> dict[str, object] | None:
    games = history.get("games")
    games = games.get("games") if isinstance(games, dict) else None
    if not isinstance(games, list):
        return None
    for game in games:
        if isinstance(game, dict) and _history_entry_matches_id(game, game_id):
            return game
    return None


def _history_game_payload(game: dict[str, object]) -> dict[str, object]:
    """Return the fullest scoreboard carried by a match-history entry.

    Some LCU list responses only include the local participant in
    ``participants`` while the full scoreboard lives in a nested
    ``gameDetail`` (or is fetched from the single-game endpoint). Merge so
    callers always work from all available participant rows.
    """
    detail = game.get("gameDetail")
    if not isinstance(detail, dict) or not detail:
        return game
    merged = dict(detail)
    for key, value in game.items():
        if key == "gameDetail":
            continue
        if key not in merged or merged[key] in (None, "", [], {}):
            merged[key] = value
    for key in ("participants", "participantIdentities"):
        outer = game.get(key)
        inner = detail.get(key)
        if isinstance(outer, list) and (not isinstance(inner, list) or len(outer) > len(inner)):
            merged[key] = outer
    return merged


def _history_scoreboard_is_complete(game: dict[str, object]) -> bool:
    """Whether an entry carries a full match scoreboard, not just the local row."""
    participants = game.get("participants")
    if not isinstance(participants, list):
        return False
    rows = [row for row in participants if isinstance(row, dict)]
    if len(rows) < 2:
        return False
    team_ids = {_integer(row.get("teamId")) for row in rows}
    team_ids.discard(None)
    return len(team_ids) >= 2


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
    stats = row.get("stats")
    stats = stats if isinstance(stats, dict) else {}
    role = (
        _string(timeline.get("role"))
        or _string(stats.get("role"))
        or _string(row.get("role"))
        or ""
    ).upper()
    for source in (
        row.get("teamPosition"),
        row.get("individualPosition"),
        row.get("lane"),
        timeline.get("lane"),
        stats.get("lane"),
    ):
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
            participant_id=_positive_integer(row.get("participantId")),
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

    duration = _duration_seconds(game.get("gameDuration"))
    if duration is None:
        duration = _duration_seconds(game.get("gameLength"))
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
        patch_version=_patch_version(game.get("gameVersion"))
        or _patch_version(game.get("gameVersionString")),
        started_at=started_at,
        ended_at=ended_at,
        duration_seconds=duration,
        player_win=next((p.win for p in participants if p.is_user), None),
        participants=participants,
        teams=teams,
    )


def _build_timeline_from_payload(
    payload: dict[str, object], *, game_id: str
) -> MatchTimelineRecorded | None:
    """Map the LCU timeline frames onto the normalized core event.

    Only fields exposed by the local timeline are carried over. Missing or
    malformed numeric values stay ``None`` instead of being replaced with
    zero, and unsupported event types are dropped rather than guessed.
    """
    raw_frames = payload.get("frames")
    if not isinstance(raw_frames, list):
        return None
    frames: list[TimelineFrame] = []
    for raw_frame in raw_frames:
        if not isinstance(raw_frame, dict):
            continue
        timestamp = _integer(raw_frame.get("timestamp"))
        if timestamp is None or timestamp < 0:
            continue
        participants: list[TimelineParticipantFrame] = []
        seen_participants: set[int] = set()
        raw_participants = raw_frame.get("participantFrames")
        if isinstance(raw_participants, dict):
            entries = list(raw_participants.items())
        elif isinstance(raw_participants, list):
            entries = [(None, entry) for entry in raw_participants]
        else:
            entries = []
        for raw_key, raw_participant in entries:
            if not isinstance(raw_participant, dict):
                continue
            participant_id = _positive_integer(raw_participant.get("participantId"))
            if participant_id is None:
                participant_id = _positive_integer(raw_key)
            if participant_id is None or participant_id in seen_participants:
                continue
            fields: dict[str, int | None] = {"participant_id": participant_id}
            for raw_name, attribute in (
                ("totalGold", "total_gold"),
                ("currentGold", "current_gold"),
                ("xp", "xp"),
                ("level", "level"),
                ("minionsKilled", "minions_killed"),
                ("jungleMinionsKilled", "jungle_minions_killed"),
            ):
                value = _integer(raw_participant.get(raw_name))
                if value is not None and value >= 0:
                    fields[attribute] = value
            participants.append(TimelineParticipantFrame(**fields))  # type: ignore[arg-type]
            seen_participants.add(participant_id)

        events: list[TimelineEvent] = []
        raw_events = raw_frame.get("events")
        if isinstance(raw_events, list):
            for raw_event in raw_events:
                event = _normalize_timeline_event(raw_event)
                if event is not None:
                    events.append(event)
        frames.append(
            TimelineFrame(
                timestamp_ms=timestamp,
                participants=participants,
                events=events,
            )
        )
    if not frames:
        return None
    frames.sort(key=lambda frame: frame.timestamp_ms)
    return MatchTimelineRecorded(
        type="match.timeline_recorded",
        riot_match_id=f"LCU-{game_id}",
        frames=frames,
    )


def _normalize_timeline_event(raw_event: object) -> TimelineEvent | None:
    if not isinstance(raw_event, dict):
        return None
    event_type = _string(raw_event.get("type"))
    if event_type not in {
        "CHAMPION_KILL",
        "WARD_PLACED",
        "TURRET_PLATE_DESTROYED",
        "BUILDING_KILL",
    }:
        return None
    timestamp = _integer(raw_event.get("timestamp"))
    if timestamp is None or timestamp < 0:
        return None
    if event_type == "CHAMPION_KILL":
        victim_id = _positive_integer(raw_event.get("victimId"))
        if victim_id is None:
            return None
        assisting_ids: list[int] = []
        raw_assists = raw_event.get("assistingParticipantIds")
        if isinstance(raw_assists, list):
            for raw_assist in raw_assists:
                participant_id = _positive_integer(raw_assist)
                if participant_id is not None and participant_id not in assisting_ids:
                    assisting_ids.append(participant_id)
        return TimelineEvent(
            timestamp_ms=timestamp,
            type="CHAMPION_KILL",
            killer_id=_positive_integer(raw_event.get("killerId")),
            victim_id=victim_id,
            assisting_ids=assisting_ids,
        )
    if event_type == "WARD_PLACED":
        participant_id = _positive_integer(
            raw_event.get("participantId") or raw_event.get("creatorId")
        )
        if participant_id is None:
            return None
        return TimelineEvent(
            timestamp_ms=timestamp,
            type="WARD_PLACED",
            participant_id=participant_id,
        )

    lane_type = _string(raw_event.get("laneType"))
    team_id = _integer(raw_event.get("teamId"))
    if lane_type is None or team_id not in {100, 200}:
        return None
    if event_type == "TURRET_PLATE_DESTROYED":
        return TimelineEvent(
            timestamp_ms=timestamp,
            type="TURRET_PLATE_DESTROYED",
            team_id=team_id,
            lane_type=lane_type,
        )
    return TimelineEvent(
        timestamp_ms=timestamp,
        type="BUILDING_KILL",
        killer_id=_positive_integer(raw_event.get("killerId")),
        team_id=team_id,
        lane_type=lane_type,
        building_type=_string(raw_event.get("buildingType")),
        tower_type=_string(raw_event.get("towerType")),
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


def _is_eog_local_player(
    player: dict[str, object], *, identity: _PlayerIdentity, root_summoner_id: int | None
) -> bool:
    """Identify the local player in an end-of-game stats row.

    ``summonerId`` is unreliable on migrated accounts (0/placeholder), so the
    payload's ``isLocalPlayer`` flag, PUUID and names take precedence.
    """
    if player.get("isLocalPlayer") is True:
        return True
    if identity.puuid and _string(player.get("puuid")) == identity.puuid:
        return True
    summoner_id = _integer(player.get("summonerId")) or None
    if summoner_id is not None and summoner_id in {identity.summoner_id, root_summoner_id}:
        return True
    if identity.account_id:
        account_ids = (
            _integer(player.get("accountId")),
            _integer(player.get("currentAccountId")),
        )
        if identity.account_id in account_ids:
            return True
    if identity.name:
        names = (
            _string(player.get("summonerName")),
            _string(player.get("gameName")),
            _string(player.get("displayName")),
            _string(player.get("riotIdGameName")),
        )
        if identity.name in names:
            return True
    return False


def _build_match_review(
    payload: dict[str, object],
    *,
    riot_match_id: str,
    queue_id: int | None,
    game_mode: str | None,
    identity: _PlayerIdentity | None = None,
) -> MatchReviewRecorded | None:
    raw_teams = payload.get("teams")
    if not isinstance(raw_teams, list) or not raw_teams:
        return None

    identity = identity or _PlayerIdentity()
    root_summoner_id = _integer(payload.get("summonerId")) or None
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
        local_flags = [
            _is_eog_local_player(player, identity=identity, root_summoner_id=root_summoner_id)
            for player in players
        ]
        is_user_team = bool(team_data.get("isPlayerTeam")) or any(local_flags)
        won = team_data.get("isWinningTeam")
        win = won if isinstance(won, bool) else None
        if is_user_team:
            user_win = win

        team_kills = team_towers = team_inhibitors = team_dragons = team_barons = team_heralds = 0
        for player, is_local in zip(players, local_flags, strict=True):
            stats = player.get("stats")
            champion_id = _integer(player.get("championId"))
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
                    participant_id=_positive_integer(player.get("participantId")),
                    team_id=team_id,
                    team_position=_normalize_position(player.get("detectedTeamPosition"))
                    or _normalize_position(player.get("selectedPosition")),
                    champion_id=champion_id,
                    is_user=is_local,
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

    if not any(participant.is_user for participant in participants):
        # Last resort for payloads without identity data: the root champion id
        # on the team flagged as the player's team.
        user_team_ids = {team.team_id for team in teams if team.is_user_team}
        if root_champion is not None:
            for index, participant in enumerate(participants):
                if (
                    participant.team_id in user_team_ids
                    and participant.champion_id == root_champion
                ):
                    participants[index] = participant.model_copy(update={"is_user": True})
                    break

    if not participants:
        return None
    ended_at = datetime.now(UTC)
    duration = _duration_seconds(payload.get("gameLength"))
    return MatchReviewRecorded(
        type="match.reviewed",
        riot_match_id=riot_match_id,
        queue_id=queue_id,
        game_mode=game_mode,
        patch_version=_patch_version(payload.get("gameVersion"))
        or _patch_version(payload.get("gameVersionString")),
        started_at=ended_at - timedelta(seconds=duration) if duration else None,
        ended_at=ended_at,
        duration_seconds=duration,
        player_win=user_win,
        participants=participants,
        teams=teams,
    )


def _pick_order_pair(
    local_cell_id: int | None,
    other_cell_id: int | None,
    pick_orders: dict[int, tuple[int, ...]],
) -> tuple[tuple[int, ...] | None, tuple[int, ...] | None]:
    return (
        pick_orders.get(local_cell_id) if local_cell_id is not None else None,
        pick_orders.get(other_cell_id) if other_cell_id is not None else None,
    )


def _pick_order_changed(
    observed: _ObservedSwap,
    session: dict[str, object],
    pick_orders: dict[int, tuple[int, ...]],
    team: list[dict[str, object]],
) -> bool:
    if observed.local_cell_id is None or observed.other_cell_id is None:
        return False
    before_local, before_other = observed.initial_pick_orders
    if before_local is None or before_other is None:
        return False
    user_cell, counterpart_cell = _current_swap_cells(observed, session, team)
    after_local = pick_orders.get(user_cell) if user_cell is not None else None
    after_other = pick_orders.get(counterpart_cell) if counterpart_cell is not None else None
    return (
        after_local is not None
        and after_other is not None
        and after_local == before_other
        and after_other == before_local
    )
