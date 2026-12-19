"""IPC wire-protocol validation and dispatcher behaviour."""

from __future__ import annotations

import json

import pytest
from pydantic import BaseModel, ConfigDict

from pick_tracker.ipc import (
    Dispatcher,
    InvalidMessage,
    RequestMessage,
    error_response,
    ok_response,
    parse_message,
)


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: int


class TestParseMessage:
    def test_valid_request(self):
        message = parse_message('{"type":"request","id":"a1","method":"system.ping"}')
        assert isinstance(message, RequestMessage)
        assert message.id == "a1"
        assert message.method == "system.ping"
        assert message.payload == {}

    def test_request_with_payload(self):
        message = parse_message(
            json.dumps(
                {
                    "type": "request",
                    "id": "x",
                    "method": "matches.list",
                    "payload": {"page": 2, "page_size": 10},
                }
            )
        )
        assert isinstance(message, RequestMessage)
        assert message.payload["page"] == 2

    @pytest.mark.parametrize(
        "raw",
        [
            "",  # empty
            "not json",  # malformed JSON
            "[1,2,3]",  # not an object
            '{"type":"nope"}',  # unknown type
            '{"type":"request"}',  # missing id/method
            '{"type":"request","id":"1","method":"BAD METHOD"}',  # invalid method pattern
            '{"type":"request","id":"1","method":"a.b","extra":1}',  # extra field
        ],
    )
    def test_invalid_messages_raise(self, raw: str):
        with pytest.raises(InvalidMessage):
            parse_message(raw)

    def test_event_message_parses(self):
        message = parse_message('{"type":"event","event":"core.started","payload":{}}')
        assert message.type == "event"

    def test_response_message_parses(self):
        message = parse_message('{"type":"response","id":"1","ok":true,"result":null}')
        assert message.type == "response"
        assert message.ok is True


class TestResponses:
    def test_ok_response_shape(self):
        response = ok_response("id-9", {"k": 1})
        data = json.loads(response.model_dump_json())
        assert data == {
            "type": "response",
            "id": "id-9",
            "ok": True,
            "result": {"k": 1},
            "error": None,
        }

    def test_error_response_shape(self):
        response = error_response("id-9", code="boom", message="bad", details=[1])
        data = json.loads(response.model_dump_json())
        assert data["ok"] is False
        assert data["error"] == {"code": "boom", "message": "bad", "details": [1]}


class TestDispatcher:
    def test_registered_methods_are_listed(self):
        dispatcher = Dispatcher()
        dispatcher.register("system.ping", _Params, lambda _p: {"ok": True})
        assert dispatcher.methods == ("system.ping",)

    def test_duplicate_registration_is_rejected(self):
        dispatcher = Dispatcher()
        dispatcher.register("a.b", _Params, lambda _p: None)
        with pytest.raises(ValueError, match="already registered"):
            dispatcher.register("a.b", _Params, lambda _p: None)

    def _dispatcher(self) -> Dispatcher:
        dispatcher = Dispatcher()
        dispatcher.register("demo.echo", _Params, lambda p: {"value": p.value})
        dispatcher.register(
            "demo.fail", _Params, lambda _p: (_ for _ in ()).throw(RuntimeError("x"))
        )
        dispatcher.register("demo.model", _Params, lambda p: _Params(value=p.value * 2))
        return dispatcher

    def test_valid_dispatch(self):
        request = parse_message(
            '{"type":"request","id":"1","method":"demo.echo","payload":{"value":3}}'
        )
        response = self._dispatcher().dispatch(request)
        assert response.ok is True
        assert response.result == {"value": 3}

    def test_unknown_method(self):
        request = parse_message('{"type":"request","id":"2","method":"demo.nope","payload":{}}')
        response = self._dispatcher().dispatch(request)
        assert response.ok is False
        assert response.error is not None
        assert response.error.code == "method_not_found"

    def test_invalid_payload(self):
        request = parse_message(
            '{"type":"request","id":"3","method":"demo.echo","payload":{"value":"x"}}'
        )
        response = self._dispatcher().dispatch(request)
        assert response.ok is False
        assert response.error is not None
        assert response.error.code == "invalid_params"

    def test_unexpected_payload_key_rejected(self):
        request = parse_message(
            '{"type":"request","id":"4","method":"demo.echo","payload":{"value":1,"z":2}}'
        )
        response = self._dispatcher().dispatch(request)
        assert response.error is not None
        assert response.error.code == "invalid_params"

    def test_handler_exception_becomes_error(self):
        request = parse_message(
            '{"type":"request","id":"5","method":"demo.fail","payload":{"value":1}}'
        )
        response = self._dispatcher().dispatch(request)
        assert response.ok is False
        assert response.error is not None
        assert response.error.code == "internal_error"

    def test_pydantic_handler_result_is_serialised(self):
        request = parse_message(
            '{"type":"request","id":"6","method":"demo.model","payload":{"value":4}}'
        )
        response = self._dispatcher().dispatch(request)
        assert response.result == {"value": 8}
