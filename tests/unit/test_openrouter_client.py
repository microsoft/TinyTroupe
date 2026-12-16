"""Exercise the actual SDK request path without credentials or inference charges."""

import json
import os
from pathlib import Path
import subprocess
import sys

import httpx
from pydantic import BaseModel
import pytest

from tinytroupe.clients.openrouter_client import OpenRouterClient


class Ballot(BaseModel):
    score: int


@pytest.mark.core
@pytest.mark.parametrize("output", [None, {"type": "json_object"}, Ballot])
def test_routed_completion(monkeypatch, output):
    backend = OpenRouterClient(cache_api_calls=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://unused.invalid")
    requests = []

    def receive(http, request, **kwargs):
        requests.append(request)
        return httpx.Response(200, request=request, json={
            "id": "test", "object": "chat.completion", "created": 1, "model": "vendor/model",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": '{"score":4}'}}],
        })

    monkeypatch.setattr(httpx.Client, "send", receive)
    answer = backend.send_message(
        [{"role": "user", "content": "Give a score"}], model="vendor/model", temperature=0.4,
        max_completion_tokens=175, waiting_time=0, max_attempts=1, response_format=output,
        enable_pydantic_model_return=output is Ballot,
    )
    assert (answer.score if output is Ballot else json.loads(answer["content"])["score"]) == 4
    request, = requests
    assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer router-test-key"
    body = json.loads(request.content)
    assert (body["model"], body["max_tokens"], body["temperature"]) == ("vendor/model", 175, 0.4)
    assert "max_completion_tokens" not in body
    if output is not None:
        assert body["provider"]["require_parameters"] is True
        assert body["response_format"]["type"] == ("json_schema" if output is Ballot else "json_object")


@pytest.mark.core
def test_no_openai_credential_fallback(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "direct-only")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        OpenRouterClient(cache_api_calls=False).send_message([{"role": "user", "content": "Hello"}])


@pytest.mark.core
def test_embedding_routes_on_fresh_config(tmp_path):
    """Both semantic memory and client().get_embedding must work before a chat call."""
    (tmp_path / "config.ini").write_text(
        "[Models]\nTEXT=chat\nEMBEDDING=vectors\n"
        "[Model:chat]\nAPI_TYPE=copilot\nMODEL=text-only\n"
        "[Model:vectors]\nAPI_TYPE=openrouter\nMODEL=vendor/embed\nWAITING_TIME=0\n",
        encoding="utf-8",
    )
    script = """
import json, httpx
from tinytroupe.clients import client
from llama_index.core import Settings
requests = []
def receive(http, request, **kwargs):
    requests.append(request)
    return httpx.Response(200, request=request, json={
        'object':'list', 'model':'vendor/embed', 'usage':{'prompt_tokens':1, 'total_tokens':1},
        'data':[{'object':'embedding', 'index':0, 'embedding':[0.25, 0.75]}]})
httpx.Client.send = receive
assert client().get_embedding('test') == [0.25, 0.75]
assert Settings.embed_model.get_query_embedding('test') == [0.25, 0.75]
assert len(requests) == 2
for request in requests:
    assert str(request.url) == 'https://openrouter.ai/api/v1/embeddings'
    assert request.headers['authorization'] == 'Bearer test-only'
    assert json.loads(request.content)['model'] == 'vendor/embed'
"""
    env = {**os.environ, "OPENROUTER_API_KEY": "test-only", "OPENAI_BASE_URL": "https://unused.invalid",
           "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
    env.pop("OPENAI_API_KEY", None)
    subprocess.run([sys.executable, "-c", script], cwd=tmp_path, env=env, check=True,
                   capture_output=True, text=True, timeout=60)
