"""Copilot transport contracts; no subscription needed for the core suite."""

import json
from subprocess import CompletedProcess

import pytest
from pydantic import BaseModel, ValidationError

from tinytroupe import config_manager
from tinytroupe.clients import client, copilot_client

pytestmark = pytest.mark.core


class Answer(BaseModel):
    number: int


def transcript(text, model="test-model", extra=()):
    events = [*extra,
              {"type": "assistant.message", "data": {"model": model, "providerId": "copilot", "content": text}},
              {"type": "model.call_final_result", "data": {"model": model, "isByok": False}},
              {"type": "result", "exitCode": 0}]
    return "\n".join(map(json.dumps, events))


def test_configured_client_structured_and_cached(tmp_path, monkeypatch):
    monkeypatch.setitem(config_manager._config, "api_type", "copilot")
    backend = client()
    assert isinstance(backend.transport, copilot_client.CopilotClient)
    backend.set_api_cache(True, str(tmp_path / "cache.json"))
    monkeypatch.setattr(copilot_client.shutil, "which", lambda _: "/bin/copilot")
    calls = []

    def invoke(args, **options):
        calls.append(args)
        assert args[args.index("--model") + 1] == "test-model"
        assert "sample question" in options["input"] and "number" in options["input"]
        assert "sample question" not in str(args) and options["cwd"] != str(tmp_path)
        assert args[args.index("--available-tools") + 1] == ""
        return CompletedProcess(args, 0, transcript('{"number": 3}'), "")

    monkeypatch.setattr(copilot_client.subprocess, "run", invoke)
    messages = [{"role": "user", "content": "sample question"}]
    opts = dict(model="test-model", response_format=Answer)
    assert json.loads(backend.send_message(messages, **opts)["content"]) == {"number": 3}
    assert backend.send_message(messages, enable_pydantic_model_return=True, **opts) == Answer(number=3)
    assert len(calls) == 1
    backend.invalidate_last_cache_entry()
    backend.send_message(messages, **opts)
    assert len(calls) == 2


@pytest.mark.parametrize("event", [
    {"type": "model.call_start", "data": {"model": "substitute"}},
    {"type": "model.call_final_result", "data": {"model": "test-model", "isByok": True}},
    {"type": "tool.execution_start", "data": {}},
    {"type": "session.error", "data": {}},
])
def test_rejects_unusable_sessions_even_with_final_answer(event):
    with pytest.raises(RuntimeError):
        copilot_client._parse_events(transcript("hello", extra=[event]), "test-model")


def test_rejects_malformed_response_before_caching(tmp_path, monkeypatch):
    backend = copilot_client.CopilotClient()
    backend.set_api_cache(True, str(tmp_path / "cache.json"))
    monkeypatch.setattr(copilot_client, "_invoke", lambda *args: ('{"number":"no"}', {}))
    with pytest.raises(ValidationError):
        backend.send_message([{"role": "user", "content": "Count"}], response_format=Answer)
    assert not backend.api_cache
    with pytest.raises(ValueError, match="image"):
        backend.send_message([{"role": "user", "content": [{"type": "image_url"}]}])
