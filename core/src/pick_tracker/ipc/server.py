"""The stdin/stdout JSON message loop.

Design notes:

* one line = one message (NDJSON), which keeps framing trivial and debuggable;
* stdout is reserved for protocol messages, stderr for diagnostics;
* responses may be written out of order - callers correlate by ``id``;
* malformed input produces an error response (when an id is recoverable) and
  never terminates the loop;
* EOF on stdin ends the loop cleanly (the desktop shell owns our lifetime).
"""

from __future__ import annotations

import json
import logging
import sys
from typing import IO, Any

from pick_tracker.ipc.dispatcher import Dispatcher
from pick_tracker.ipc.protocol import (
    EventMessage,
    InvalidMessage,
    Message,
    RequestMessage,
    ResponseMessage,
    error_response,
    parse_message,
)

__all__ = ["IpcServer"]

logger = logging.getLogger(__name__)


class IpcServer:
    """Serve IPC requests read from ``stdin`` and write responses to ``stdout``."""

    def __init__(
        self,
        dispatcher: Dispatcher,
        *,
        stdin: IO[bytes] | None = None,
        stdout: IO[bytes] | None = None,
    ) -> None:
        self._dispatcher = dispatcher
        self._stdin: IO[bytes] = stdin if stdin is not None else sys.stdin.buffer
        self._stdout: IO[bytes] = stdout if stdout is not None else sys.stdout.buffer

    # -- public API ---------------------------------------------------------
    def serve_forever(self) -> int:
        """Process messages until EOF.  Returns the process exit code."""
        logger.info(
            "ipc server started",
            extra={"methods": list(self._dispatcher.methods)},
        )
        for raw in self._stdin:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            response = self._handle_line(line)
            if response is not None:
                self._write(response)
        logger.info("ipc server stopped (eof)")
        return 0

    def handle_line(self, line: str) -> ResponseMessage | None:
        """Public entry point used by tests: handle a single raw line."""
        return self._handle_line(line)

    # -- internals ----------------------------------------------------------
    def _handle_line(self, line: str) -> ResponseMessage | None:
        try:
            message: Message = parse_message(line)
        except InvalidMessage as exc:
            request_id = self._recover_id(line)
            logger.warning("invalid message dropped", extra={"error": str(exc)})
            if request_id is None:
                return None
            return error_response(request_id, code="invalid_message", message=str(exc))

        if isinstance(message, RequestMessage):
            return self._dispatcher.dispatch(message)

        if isinstance(message, ResponseMessage):
            logger.warning("unexpected response from shell", extra={"id": message.id})
            return None

        # EventMessage: the shell may push events to us in the future.
        if isinstance(message, EventMessage):
            logger.info("event received from shell", extra={"event": message.event})
            return None
        return None

    @staticmethod
    def _recover_id(line: str) -> str | None:
        """Best-effort extraction of a correlation id from malformed input."""
        try:
            data: Any = json.loads(line)
        except json.JSONDecodeError:
            return None
        if isinstance(data, dict):
            candidate = data.get("id")
            if isinstance(candidate, str) and candidate:
                return candidate[:128]
        return None

    def _write(self, response: ResponseMessage) -> None:
        payload = response.model_dump_json(by_alias=True) + "\n"
        self._stdout.write(payload.encode("utf-8"))
        self._stdout.flush()
