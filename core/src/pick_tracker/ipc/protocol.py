"""IPC wire protocol: newline-delimited JSON with explicit message types.

Message shapes
--------------
request  -> ``{"type": "request",  "id": "...", "method": "...", "payload": {...}}``
response -> ``{"type": "response", "id": "...", "ok": true,  "result": ...}``
           ``{"type": "response", "id": "...", "ok": false, "error": {...}}``
event    -> ``{"type": "event",    "event": "...", "payload": {...}}``  (core -> shell)

stdout carries **only** protocol messages; diagnostics go to stderr.
Responses may arrive out of order, so every request carries a correlation id.
This makes the channel ready for asynchronous events without a protocol change.
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

__all__ = [
    "ErrorBody",
    "EventMessage",
    "InvalidMessage",
    "Message",
    "RequestMessage",
    "ResponseMessage",
    "error_response",
    "message_adapter",
    "ok_response",
    "parse_message",
]


class InvalidMessage(ValueError):
    """Raised when a wire message cannot be parsed or validated."""


class RequestMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["request"]
    id: str = Field(min_length=1, max_length=128)
    method: str = Field(min_length=1, max_length=128, pattern=r"^[a-z][a-z0-9_.]*$")
    payload: dict[str, Any] = Field(default_factory=dict)


class ErrorBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    details: Any = None


class ResponseMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["response"]
    id: str
    ok: bool
    result: Any = None
    error: ErrorBody | None = None


class EventMessage(BaseModel):
    """Asynchronous notification pushed by the core (reserved for future use)."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["event"]
    event: str = Field(min_length=1, max_length=128)
    payload: dict[str, Any] = Field(default_factory=dict)


Message = Annotated[RequestMessage | ResponseMessage | EventMessage, Field(discriminator="type")]

message_adapter: TypeAdapter[Message] = TypeAdapter(Message)


def parse_message(raw: str) -> Message:
    """Parse and validate a single wire message.

    Raises:
        InvalidMessage: if the payload is not valid JSON or not a valid protocol message.
    """
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InvalidMessage(f"invalid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise InvalidMessage("expected a JSON object")
    try:
        return message_adapter.validate_python(data)
    except ValidationError as exc:
        raise InvalidMessage(str(exc)) from exc


def error_response(
    request_id: str, code: str, message: str, details: Any = None
) -> ResponseMessage:
    """Build an error response for ``request_id``."""
    return ResponseMessage(
        type="response",
        id=request_id,
        ok=False,
        error=ErrorBody(code=code, message=message, details=details),
    )


def ok_response(request_id: str, result: Any) -> ResponseMessage:
    """Build a successful response for ``request_id``."""
    return ResponseMessage(type="response", id=request_id, ok=True, result=result)
