"""End-to-end IPC loop tests (stdin -> dispatcher -> stdout)."""

from __future__ import annotations

import io
import json

import pytest
from pydantic import ValidationError

from pick_tracker.ipc import IpcServer, parse_message
from pick_tracker.ipc.dispatcher import Dispatcher
from pick_tracker.ipc.handlers import build_dispatcher
from pick_tracker.ipc.payloads import EmptyPayload
from pick_tracker.ipc.protocol import RequestMessage


def _read_responses(stream: io.BytesIO) -> list[dict]:
    stream.seek(0)
    lines = [line for line in stream.read().decode().splitlines() if line.strip()]
    return [json.loads(line) for line in lines]


@pytest.mark.integration
class TestIpcServerLoop:
    def test_ping_roundtrip(self, core):
        stdin = io.BytesIO(b'{"type":"request","id":"1","method":"system.ping","payload":{}}\n')
        stdout = io.BytesIO()
        server = IpcServer(build_dispatcher(core), stdin=stdin, stdout=stdout)

        exit_code = server.serve_forever()

        assert exit_code == 0
        responses = _read_responses(stdout)
        assert len(responses) == 1
        assert responses[0]["ok"] is True
        assert responses[0]["result"]["status"] == "ok"
        assert responses[0]["result"]["db_initialized"] is True

    def test_multiple_requests_are_answered_in_order(self, core):
        lines = b"".join(
            json.dumps({"type": "request", "id": str(i), "method": method, "payload": {}}).encode()
            + b"\n"
            for i, method in enumerate(
                [
                    "system.ping",
                    "stats.overview",
                    "stats.swaps",
                    "stats.positions",
                    "stats.draft",
                ],
                start=1,
            )
        )
        stdout = io.BytesIO()
        server = IpcServer(build_dispatcher(core), stdin=io.BytesIO(lines), stdout=stdout)
        server.serve_forever()

        responses = _read_responses(stdout)
        assert [r["id"] for r in responses] == ["1", "2", "3", "4", "5"]
        assert all(r["ok"] for r in responses)
        # Empty database => zeros everywhere, never nulls.
        assert responses[1]["result"]["total_matches"] == 0
        assert responses[2]["result"]["accepted"] == 0
        assert responses[3]["result"]["items"] == []
        assert responses[4]["result"]["position_win_rates"] == []

    def test_malformed_line_without_id_is_skipped(self, core):
        stdin = io.BytesIO(b"this is not json\n")
        stdout = io.BytesIO()
        server = IpcServer(build_dispatcher(core), stdin=stdin, stdout=stdout)
        assert server.serve_forever() == 0
        assert _read_responses(stdout) == []

    def test_malformed_line_with_recoverable_id_gets_error(self, core):
        # Valid JSON (so the id can be recovered) but an invalid method name.
        stdin = io.BytesIO(b'{"type":"request","id":"abc","method":"BAD METHOD"}\n')
        stdout = io.BytesIO()
        server = IpcServer(build_dispatcher(core), stdin=stdin, stdout=stdout)
        server.serve_forever()

        responses = _read_responses(stdout)
        assert len(responses) == 1
        assert responses[0]["id"] == "abc"
        assert responses[0]["ok"] is False
        assert responses[0]["error"]["code"] == "invalid_message"

    def test_truncated_json_without_id_gets_no_response(self, core):
        stdin = io.BytesIO(b'{"type":"request","id":"abc","method":\n')
        stdout = io.BytesIO()
        IpcServer(build_dispatcher(core), stdin=stdin, stdout=stdout).serve_forever()
        assert _read_responses(stdout) == []

    def test_blank_lines_are_ignored(self, core):
        stdin = io.BytesIO(
            b'\n   \n{"type":"request","id":"1","method":"system.ping","payload":{}}\n'
        )
        stdout = io.BytesIO()
        IpcServer(build_dispatcher(core), stdin=stdin, stdout=stdout).serve_forever()
        assert len(_read_responses(stdout)) == 1

    def test_invalid_params_do_not_crash_the_loop(self, core):
        stdin = io.BytesIO(
            b'{"type":"request","id":"1","method":"matches.list","payload":{"page":0}}\n'
            b'{"type":"request","id":"2","method":"system.ping","payload":{}}\n'
        )
        stdout = io.BytesIO()
        IpcServer(build_dispatcher(core), stdin=stdin, stdout=stdout).serve_forever()

        responses = _read_responses(stdout)
        assert responses[0]["ok"] is False
        assert responses[0]["error"]["code"] == "invalid_params"
        assert responses[1]["ok"] is True

    def test_stdout_contains_protocol_messages_only(self, core, capsys):
        """Diagnostics must go to stderr; stdout stays parseable."""
        stdin = io.BytesIO(b'{"type":"request","id":"1","method":"system.ping","payload":{}}\n')
        stdout = io.BytesIO()
        IpcServer(build_dispatcher(core), stdin=stdin, stdout=stdout).serve_forever()

        captured = capsys.readouterr()
        assert captured.out == ""
        for line in stdout.getvalue().decode().splitlines():
            message = parse_message(line)
            assert message.type == "response"


class TestHandleLine:
    def test_handle_line_returns_response_without_writing(self, core):
        server = IpcServer(build_dispatcher(core), stdin=io.BytesIO(), stdout=io.BytesIO())
        response = server.handle_line('{"type":"request","id":"z","method":"system.ping"}')
        assert response is not None
        assert response.ok is True

    def test_response_from_shell_is_ignored(self, core):
        server = IpcServer(build_dispatcher(core), stdin=io.BytesIO(), stdout=io.BytesIO())
        assert server.handle_line('{"type":"response","id":"1","ok":true}') is None

    def test_event_from_shell_is_ignored(self, core):
        server = IpcServer(build_dispatcher(core), stdin=io.BytesIO(), stdout=io.BytesIO())
        assert server.handle_line('{"type":"event","event":"x"}') is None


def test_dispatcher_registers_expected_methods(core):
    methods = build_dispatcher(core).methods
    assert methods == (
        "matches.list",
        "matches.review",
        "settings.get",
        "settings.update",
        "stats.draft",
        "stats.overview",
        "stats.positions",
        "stats.swaps",
        "system.ping",
    )


def test_empty_payload_rejects_arguments():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        EmptyPayload.model_validate({"nope": 1})


def test_request_message_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        RequestMessage.model_validate(
            {"type": "request", "id": "1", "method": "a.b", "bogus": True}
        )


def test_dispatcher_can_be_used_without_core():
    """The dispatcher is independent from the Core (dependency injection)."""
    dispatcher = Dispatcher()
    dispatcher.register("x.y", EmptyPayload, lambda _p: {"pong": True})
    response = dispatcher.dispatch(RequestMessage(type="request", id="1", method="x.y", payload={}))
    assert response.result == {"pong": True}
