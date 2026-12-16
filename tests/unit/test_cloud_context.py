"""Exercise long cloud requests through the SDK without sending study data or incurring charges."""

import json
import logging

import httpx
import openai
import pytest

from tinytroupe.clients.azure_client import AzureClient
from tinytroupe.clients.openai_client import OpenAIClient


@pytest.mark.core
@pytest.mark.parametrize("client_type", [OpenAIClient, AzureClient])
def test_long_prompt_reaches_cloud_endpoint_intact(client_type, monkeypatch, caplog):
    prompt = "Start" + " word" * 70_000 + " End"
    requests = []

    def receive(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={
            "id": "long-context", "model": "gpt-6-luna", "object": "chat.completion", "created": 1,
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": "OK"}}],
        })

    caplog.set_level(logging.INFO, logger="tinytroupe")
    with httpx.Client(transport=httpx.MockTransport(receive)) as http:
        client = client_type(cache_api_calls=False)
        client.client = (openai.AzureOpenAI(azure_endpoint="https://example.invalid",
                                            api_version="2024-12-01-preview", api_key="test", http_client=http)
                         if client_type is AzureClient else openai.OpenAI(api_key="test", http_client=http))
        monkeypatch.setattr(client, "_setup_from_config", lambda: None)
        result = client.send_message([{"role": "user", "content": prompt}], temperature=.5,
                                     waiting_time=0, max_attempts=1)
    assert result["content"] == "OK"
    payload, = requests
    assert payload["model"] == "gpt-6-luna" and payload["messages"][0]["content"] == prompt
    assert payload["max_completion_tokens"] == 128000
    assert "num_ctx" not in payload and "temperature" not in payload
