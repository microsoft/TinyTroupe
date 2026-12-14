"""Ollama's OpenAI-compatible request and response contract; no model required."""

import json
import logging
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
import requests
from pydantic import BaseModel

from tinytroupe.clients import InvalidRequestError
from tinytroupe.clients.ollama_client import OllamaClient, OllamaProtocolError, OllamaTruncationError

pytestmark = pytest.mark.core


class Profile(BaseModel):
    name: str


def test_response_format_reaches_endpoint_and_separates_cache_entries(tmp_path, monkeypatch, caplog):
    payloads = []
    message = {"role": "assistant", "content": '{"name":"Jo"}'}

    def request(method, url, **kwargs):
        assert method == "POST" and url.endswith("/v1/chat/completions")
        payloads.append(kwargs["json"])
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({"choices": [{"message": message, "finish_reason": "stop"}]}).encode()
        return response

    monkeypatch.setattr(requests, "request", request)
    client = OllamaClient(cache_api_calls=True, cache_file_name=str(tmp_path / "cache.json"))
    client.base_url = "http://localhost:11434/v1"
    schema = {"type": "json_schema", "json_schema": {"name": "Profile", "schema": Profile.model_json_schema()}}
    caplog.set_level(logging.INFO, logger="tinytroupe")
    for fmt in (None, {"type": "json_object"}, Profile, schema):
        result = client.send_message([{"role": "user", "content": "Return a profile."}],
                                     response_format=fmt, waiting_time=0, max_attempts=1)
        assert result == {**message, "finish_reason": "stop"}
    assert len(payloads) == 3  # Equivalent class and explicit schema share the same entry.
    assert "response_format" not in payloads[0]
    assert payloads[1]["response_format"] == {"type": "json_object"}
    assert payloads[2]["response_format"] == schema
    assert "Ollama cache hit" in caplog.text


@pytest.mark.parametrize("reason", ["length", None])
def test_partial_reply_preserves_reported_finish_reason(reason, monkeypatch, caplog):
    client = OllamaClient(cache_api_calls=False)
    message = {"role": "assistant", "content": '{"private":'}
    choice = {"message": message, **({"finish_reason": reason} if reason else {})}
    monkeypatch.setattr(client, "_make_request", lambda *a, **kw: {
        "choices": [choice], "usage": {"prompt_tokens": 3, "completion_tokens": 7},
    })
    caplog.set_level(logging.INFO, logger="tinytroupe")
    result = client.send_message([], response_format={"type": "json_object"}, waiting_time=0, max_attempts=1)
    assert result == {**message, **({"finish_reason": reason} if reason else {})}
    assert f"finish_reason={reason or 'unreported'} prompt_tokens=3 completion_tokens=7" in caplog.text
    assert "private" not in caplog.text


def test_malformed_success_then_valid_wire_then_durable_cache(tmp_path, monkeypatch):
    """Use a real HTTP boundary with fixed bytes, without running a model."""
    cache_file = tmp_path / "responses.json"
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    calls = []
    cache_exists = []
    valid = {"choices": [{"message": {"role": "assistant", "content": "I disagree."}}]}

    class Fixture(BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            cache_exists.append(cache_file.exists())
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"choices": []} if len(calls) == 1 else valid).encode())

        def log_message(self, *args):
            pass

    def ask():
        transport = OllamaClient(cache_api_calls=True, cache_file_name=str(cache_file))
        transport.base_url = f"http://127.0.0.1:{port}/v1"
        return transport.send_message([], max_attempts=2, waiting_time=0)

    with HTTPServer(("127.0.0.1", 0), Fixture) as server:
        port = server.server_port
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            assert ask()["content"] == "I disagree."
        finally:
            server.shutdown()
            worker.join()
    assert ask()["content"] == "I disagree."  # server is closed; read persisted result
    assert list(json.loads(cache_file.read_text()).values()) == [valid]
    assert len(calls) == 2 and calls[0] == calls[1] and calls[0][0] == "/v1/chat/completions"
    assert cache_exists == [False, False]


@pytest.mark.parametrize("stale", [None, {"choices": [{"message": {"role": "assistant", "content": "{}"}}]}])
def test_stale_typed_entry_is_removed_before_only_wire_attempt(tmp_path, monkeypatch, stale):
    cache = tmp_path / "responses.json"
    transport = OllamaClient(cache_api_calls=True, cache_file_name=str(cache))
    payload = {"choices": [{"message": {"role": "assistant", "content": '{"name":"Jo"}'}}]}
    kwargs = dict(waiting_time=0, max_attempts=1, response_format=Profile, enable_pydantic_model_return=True)
    monkeypatch.setattr(transport, "_make_request", lambda *a, **k: payload)
    assert transport.send_message([], **kwargs) == Profile(name="Jo")
    key, = json.loads(cache.read_text())
    cache.write_text(json.dumps({key: stale, "another call": {"preserved": True}}))
    transport.set_api_cache(True, str(cache))
    def receive(*args, **kw):
        assert json.loads(cache.read_text()) == {"another call": {"preserved": True}}
        return payload
    monkeypatch.setattr(transport, "_make_request", receive)
    assert transport.send_message([], **kwargs) == Profile(name="Jo")
    assert json.loads(cache.read_text())[key] == payload


@pytest.mark.parametrize(("http_status", "body", "error", "count"), [
    (200, {"private": "do not log"}, OllamaProtocolError, 2),
    (200, {"choices": [{"message": {"role": "assistant", "content": "{}"}, "finish_reason": "stop"}]},
     OllamaProtocolError, 2),
    (200, {"choices": [{"message": {"role": "assistant", "content": "{"}, "finish_reason": "length"}]},
     OllamaTruncationError, 1),
    (401, {"private": "do not log"}, InvalidRequestError, 1),
])
def test_errors_are_explicit_bounded_and_not_cached(tmp_path, monkeypatch, http_status, body, error, count):
    calls = []
    def receive(method, url, **kwargs):
        calls.append(url)
        response = requests.Response()
        response.status_code = http_status
        response._content = json.dumps(body).encode()
        return response
    monkeypatch.setattr(requests, "request", receive)
    transport = OllamaClient(cache_api_calls=True, cache_file_name=str(tmp_path / "responses.json"))
    transport.base_url = "https://private.invalid/v1"
    with pytest.raises(error) as failure:
        transport.send_message([], response_format=Profile, enable_pydantic_model_return=True,
                               max_attempts=2, waiting_time=0)
    assert "private" not in str(failure.value)
    assert len(calls) == count and transport.api_cache == {}


def test_user_cancellation_is_not_replayed(monkeypatch):
    def cancel(*args, **kwargs):
        raise KeyboardInterrupt
    transport = OllamaClient(cache_api_calls=False)
    monkeypatch.setattr(transport, "_make_request", cancel)
    with pytest.raises(KeyboardInterrupt):
        transport.send_message([], max_attempts=2, waiting_time=0)


def test_a_structured_refusal_is_an_outcome_not_a_protocol_retry(monkeypatch):
    transport = OllamaClient(cache_api_calls=False)
    message = {"role": "assistant", "content": None, "refusal": "I won't answer."}
    calls = []
    def refuse(*args, **kwargs):
        calls.append(True)
        return {"choices": [{"message": message}]}
    monkeypatch.setattr(transport, "_make_request", refuse)
    assert transport.send_message([], response_format=Profile, max_attempts=2, waiting_time=0) == message
    assert len(calls) == 1
