"""Wires core services to IPC methods."""

from __future__ import annotations

from pydantic import BaseModel

from pick_tracker.ipc.dispatcher import Dispatcher
from pick_tracker.ipc.payloads import (
    EmptyPayload,
    MatchesListPayload,
    MatchReviewPayload,
    SettingsUpdatePayload,
)
from pick_tracker.services.core import Core

__all__ = ["build_dispatcher"]


def build_dispatcher(core: Core) -> Dispatcher:
    """Register every supported IPC method against ``core``."""
    dispatcher = Dispatcher()

    def register(
        method: str,
        payload_model: type[BaseModel],
        handler,  # type: ignore[no-untyped-def]
    ) -> None:
        dispatcher.register(method, payload_model, handler)

    register("system.ping", EmptyPayload, lambda _params: core.ping())
    register("stats.overview", EmptyPayload, lambda _params: core.overview())
    register("stats.swaps", EmptyPayload, lambda _params: core.swap_stats())
    register("stats.positions", EmptyPayload, lambda _params: core.position_stats())
    register("stats.draft", EmptyPayload, lambda _params: core.draft_stats())
    register("matches.list", MatchesListPayload, core.list_matches)
    register(
        "matches.review",
        MatchReviewPayload,
        lambda params: core.review_match(params.match_id),
    )
    register("settings.get", EmptyPayload, lambda _params: core.get_settings())
    register("settings.update", SettingsUpdatePayload, core.update_settings)
    return dispatcher
