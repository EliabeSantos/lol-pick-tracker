"""Read-only polling collector for champion-select pick-order swaps."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime

from pick_tracker.collectors.base import Collector, CollectorStatus, EventCallback
from pick_tracker.domain.events import SwapRequestDetected, SwapRequestResolved
from pick_tracker.integrations.lcu import IntegrationUnavailable, LcuClient, create_lcu_client

__all__ = ["LcuCollector"]

logger = logging.getLogger(__name__)
POLL_INTERVAL_SECONDS = 0.8


class LcuCollector(Collector):
    """Poll current LCU swap contracts; never accepts or declines requests."""

    def __init__(self, client: LcuClient | None = None) -> None:
        self._client = client or create_lcu_client()
        self._callback: EventCallback | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._session_id: str | None = None
        self._observed: dict[str, str] = {}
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

        contracts = self._client.pick_order_swaps()
        for contract in contracts:
            contract_id = contract.get("id")
            state = str(contract.get("state", "")).upper()
            if contract_id is None:
                continue
            key = str(contract_id)
            previous = self._observed.get(key)
            if state == "RECEIVED" and previous is None:
                self._observed[key] = state
                self._emit(
                    SwapRequestDetected(
                        type="swap.requested",
                        riot_match_id=f"LCU-{session_id}",
                    )
                )
            elif previous == "RECEIVED" and state in {"ACCEPTED", "DECLINED"}:
                self._observed[key] = state
                self._emit(
                    SwapRequestResolved(
                        type="swap.resolved",
                        riot_match_id=f"LCU-{session_id}",
                        accepted=state == "ACCEPTED",
                    )
                )

    def _emit(self, event: SwapRequestDetected | SwapRequestResolved) -> None:
        callback = self._callback
        if callback is None:
            return
        callback(event)
        with self._lock:
            self._last_event_at = datetime.now(UTC)
