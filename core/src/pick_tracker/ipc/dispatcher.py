"""Method dispatcher: maps IPC methods to validated handlers."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError

from pick_tracker.ipc.protocol import (
    RequestMessage,
    ResponseMessage,
    error_response,
    ok_response,
)

__all__ = ["Dispatcher", "Handler"]

logger = logging.getLogger(__name__)

Handler = Callable[[BaseModel], Any]


class Dispatcher:
    """Registry of ``method -> (payload model, handler)`` entries.

    Payload validation happens *before* the handler runs, so services only ever
    see well-typed input.  Handler failures are converted into structured error
    responses instead of crashing the process.
    """

    def __init__(self) -> None:
        self._methods: dict[str, tuple[type[BaseModel], Handler]] = {}

    def register(self, method: str, payload_model: type[BaseModel], handler: Handler) -> None:
        if method in self._methods:
            raise ValueError(f"method already registered: {method}")
        self._methods[method] = (payload_model, handler)

    @property
    def methods(self) -> tuple[str, ...]:
        return tuple(sorted(self._methods))

    def dispatch(self, request: RequestMessage) -> ResponseMessage:
        entry = self._methods.get(request.method)
        if entry is None:
            return error_response(
                request.id,
                code="method_not_found",
                message=f"unknown method: {request.method}",
                details={"available": list(self.methods)},
            )
        payload_model, handler = entry
        try:
            params = payload_model.model_validate(request.payload)
        except ValidationError as exc:
            return error_response(
                request.id,
                code="invalid_params",
                message="payload validation failed",
                details=exc.errors(include_url=False),
            )
        try:
            result = handler(params)
        except Exception:
            logger.exception("handler failed", extra={"method": request.method})
            return error_response(
                request.id,
                code="internal_error",
                message="handler raised an exception (see stderr logs)",
            )
        if isinstance(result, BaseModel):
            result = result.model_dump(mode="json")
        return ok_response(request.id, result)
