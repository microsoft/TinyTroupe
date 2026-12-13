"""Ollama's OpenAI-compatible request and response contract; no model required."""

import json
import logging

import pytest
import requests
from pydantic import BaseModel

from tinytroupe.clients.ollama_client import OllamaClient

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
