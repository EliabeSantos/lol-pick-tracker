"""Read-only polling collector for champion-select pick-order swaps."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic

from pick_tracker.collectors.base import Collector, CollectorStatus, EventCallback
from pick_tracker.domain.events import SwapRequestDetected, SwapRequestResolved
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
        if phase != "ChampSelect":
            with self._lock:
                self._session_id = None
                self._observed.clear()
                if phase in {"InProgress", "PreEndOfGame", "EndOfGame"}:
                    self._detail = (
                        "partida em andamento; detecção disponível na seleção de campeões"
                    )
                elif phase is None:
                    self._detail = "fase do League indisponível; aguardando o cliente"
                else:
                    self._detail = f"aguardando seleção de campeões (fase: {phase})"
            return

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
        with self._lock:
            self._detail = "monitoring champion select"

        local_cell_id = _integer(session.get("localPlayerCellId"))
        pick_turns = _pick_turns_by_cell(session)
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
                self._observed[key] = _ObservedSwap(
                    state=state,
                    local_cell_id=local_cell_id,
                    other_cell_id=other_cell_id,
                    initial_pick_turns=pair,
                )
                self._emit(
                    SwapRequestDetected(
                        type="swap.requested",
                        riot_match_id=f"LCU-{session_id}",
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
                self._emit(
                    SwapRequestResolved(
                        type="swap.resolved",
                        riot_match_id=f"LCU-{session_id}",
                        accepted=accepted,
                    )
                )
                self._observed.pop(key, None)
            elif state == "AVAILABLE":
                if _pick_order_changed(observed, pick_turns):
                    self._emit(
                        SwapRequestResolved(
                            type="swap.resolved",
                            riot_match_id=f"LCU-{session_id}",
                            accepted=True,
                        )
                    )
                    self._observed.pop(key, None)
                elif observed.resolution_started_at is None:
                    observed.state = state
                    observed.resolution_started_at = now
                elif now - observed.resolution_started_at >= SWAP_RESOLUTION_GRACE_SECONDS:
                    self._emit(
                        SwapRequestResolved(
                            type="swap.resolved",
                            riot_match_id=f"LCU-{session_id}",
                            accepted=False,
                        )
                    )
                    self._observed.pop(key, None)

        # Some LCU builds remove a completed contract instead of returning it
        # in AVAILABLE/INVALID state. Allow session data one extra poll to
        # reflect the new pick order before treating disappearance as decline.
        for key, observed in list(self._observed.items()):
            if key in current_ids or observed.state not in ACTIVE_SWAP_STATES | {"AVAILABLE"}:
                continue
            if _pick_order_changed(observed, pick_turns):
                self._emit(
                    SwapRequestResolved(
                        type="swap.resolved",
                        riot_match_id=f"LCU-{session_id}",
                        accepted=True,
                    )
                )
                self._observed.pop(key, None)
            elif observed.resolution_started_at is None:
                observed.resolution_started_at = now
                observed.state = "AVAILABLE"
            elif now - observed.resolution_started_at >= SWAP_RESOLUTION_GRACE_SECONDS:
                self._emit(
                    SwapRequestResolved(
                        type="swap.resolved",
                        riot_match_id=f"LCU-{session_id}",
                        accepted=False,
                    )
                )
                self._observed.pop(key, None)

    def _emit(self, event: SwapRequestDetected | SwapRequestResolved) -> None:
        callback = self._callback
        if callback is None:
            return
        callback(event)
        with self._lock:
            self._last_event_at = datetime.now(UTC)


def _integer(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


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
