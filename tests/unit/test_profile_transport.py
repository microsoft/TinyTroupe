"""Dispatch through the real config resolver and SDKs; replace only the network/CLI boundary."""

from concurrent.futures import ThreadPoolExecutor
from configparser import ConfigParser
import json
from pathlib import Path
from threading import Barrier, Lock
import time
from types import SimpleNamespace

import httpx
import pytest
import requests

from tinytroupe import ConfigManager, clients, config_manager, utils
from tinytroupe.model_profiles import capture_model_use


pytestmark = pytest.mark.core
MESSAGES = [{"role": "user", "content": "Describe this."}]


@pytest.fixture
def configure(monkeypatch):
    def install(ini):
        config = ConfigParser()
        config.read(Path(__file__).resolve().parents[2] / "tinytroupe/config.ini")
        config.read_string("[Models.Requests]\nWAITING_TIME=0\nMAX_ATTEMPTS=1\n")
        config.read_string(ini)
        monkeypatch.setattr(utils, "read_config_file", lambda: config)
        manager = ConfigManager()
        monkeypatch.setattr(config_manager, "resolve_model", manager.resolve_model)
        monkeypatch.setitem(config_manager._config, "max_concurrent_model_calls",
                            manager.get("max_concurrent_model_calls"))

    for name in ("_handles", "_transports", "_registered"):
        monkeypatch.setattr(clients, name, {})
    monkeypatch.setattr(clients, "_forced_cache", None)
    monkeypatch.setenv("OPENAI_API_KEY", "offline")
    monkeypatch.setenv("AZURE_OPENAI_KEY", "azure-offline")
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-offline")
    return install


def completion(request, text):
    return httpx.Response(200, request=request, json={
        "id": "test", "model": "test", "object": "chat.completion", "created": 1,
        "choices": [{"index": 0, "finish_reason": "stop",
                     "message": {"role": "assistant", "content": text}}],
    })


def test_chat_attempts_use_profile_timeout_and_backoff(configure, monkeypatch):
    configure("""
[Model:retry]
API_TYPE=openai
MODEL=retry-model
BASE_URL=https://mock.invalid/v1
MAX_ATTEMPTS=2
TIMEOUT=7
WAITING_TIME=0.25
EXPONENTIAL_BACKOFF_FACTOR=3
""")
    delays = []
    attempts = []
    monkeypatch.setattr(time, "sleep", delays.append)
    def receive(http, request, **kwargs):
        attempts.append(request.extensions["timeout"]["read"])
        if len(attempts) == 1:
            return httpx.Response(429, request=request, json={"error": {"message": "busy"}})
        return completion(request, "OK")
    monkeypatch.setattr(httpx.Client, "send", receive)
    assert clients.client(overrides={"text": "retry"}).send_message(MESSAGES)["content"] == "OK"
    assert attempts == [7, 7] and delays == [.25, .75]


def test_cross_provider_vision_embedding_image_and_retry(configure, monkeypatch):
    configure("""
[Models]
TEXT=chat
VISION=eyes
IMAGE_GENERATION=illustrator
[Model:chat]
API_TYPE=copilot
MODEL=text-only
[Model:eyes]
API_TYPE=openrouter
MODEL=vendor/vision
BASE_URL=https://vision.invalid/v1
MAX_COMPLETION_TOKENS=25
TOP_P=0.45
[Model:vectors]
API_TYPE=azure
MODEL=vector-deployment
BASE_URL=https://vectors.invalid
AZURE_EMBEDDING_MODEL_API_VERSION=2024-02-01
MAX_ATTEMPTS=2
TIMEOUT=19
[Model:illustrator]
API_TYPE=openai
MODEL=image-model
BASE_URL=https://images.invalid/v1
TIMEOUT=33
""")
    seen = []

    def receive(http, request, **kwargs):
        seen.append(request)
        if request.url.host == "vision.invalid":
            assert request.url.path == "/v1/chat/completions"
            assert request.headers["Authorization"] == "Bearer router-offline"
            body = json.loads(request.content)
            assert (body["model"], body["max_tokens"], body["top_p"]) == ("vendor/vision", 25, .45)
            assert body["messages"][0]["content"][0]["type"] == "image_url"
            return completion(request, "Seen")
        if request.url.host == "vectors.invalid":
            assert request.url.path == "/openai/deployments/vector-deployment/embeddings"
            assert request.url.params["api-version"] == "2024-02-01"
            assert request.headers["api-key"] == "azure-offline"
            assert request.extensions["timeout"]["read"] == 19
            if sum(r.url.host == "vectors.invalid" for r in seen) == 1:
                return httpx.Response(429, request=request, json={"error": {"message": "busy"}})
            return httpx.Response(200, request=request, json={
                "model": "vector-deployment", "object": "list", "data": [
                    {"object": "embedding", "index": 0, "embedding": [0.5, 0.5]}],
                "usage": {"prompt_tokens": 1, "total_tokens": 1},
            })
        assert str(request.url) == "https://images.invalid/v1/images/generations"
        assert request.extensions["timeout"]["read"] == 33
        assert json.loads(request.content) == {"model": "image-model", "prompt": "a tree", "size": "1024x1024"}
        return httpx.Response(200, request=request, json={"created": 1, "data": [{"b64_json": "AA=="}]})

    monkeypatch.setattr(httpx.Client, "send", receive)
    owner = SimpleNamespace(model_profiles={"embedding": "vectors"})  # unhashable
    chat = clients.client(owner)
    image = [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}]}]
    with capture_model_use() as observed:
        assert chat.send_message(image)["content"] == "Seen"
        assert chat.get_embedding("sample") == [0.5, 0.5]
        assert chat.generate_image("a tree", size="1024x1024").data[0].b64_json == "AA=="
    assert [r.url.host for r in seen] == ["vision.invalid", "vectors.invalid", "vectors.invalid", "images.invalid"]
    assert [(r["component"], r["profile"], r["operation"]) for r in observed()] == [
        ("SimpleNamespace", "eyes", "vision"), ("SimpleNamespace", "vectors", "embedding"),
        ("SimpleNamespace", "illustrator", "image_generation"),
    ]
    with pytest.raises(NotImplementedError):
        clients.client(owner, overrides={"image_generation": "eyes"}).generate_image("no chat fallback")
    with pytest.raises(ValueError, match="send_message"):
        clients.client(operation="image_generation").send_message(MESSAGES)
    assert len(seen) == 4


def test_shared_cache_file_keeps_profiles_separate_after_reload(configure, monkeypatch, tmp_path):
    cache = tmp_path / "common.json"
    configure(f"""
[Models.Requests]
CACHE_API_CALLS=True
CACHE_FILE_NAME={cache}
[Model:a]
API_TYPE=openai
MODEL=shared-model
BASE_URL=https://a.invalid/v1
[Model:b]
API_TYPE=openai
MODEL=shared-model
BASE_URL=https://b.invalid/v1
""")
    def handles():
        return [clients.client("Worker", overrides={"text": profile}) for profile in ("a", "b")]

    ready = Barrier(2, timeout=5)
    def receive(http, request, **kwargs):
        ready.wait()
        return completion(request, request.url.host)

    monkeypatch.setattr(httpx.Client, "send", receive)
    def ask(handle):
        return handle.send_message(MESSAGES, model="explicit-model")["content"]

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(ask, handles())) == ["a.invalid", "b.invalid"]
    assert cache.exists()
    monkeypatch.setattr(clients, "_handles", {})
    monkeypatch.setattr(clients, "_transports", {})
    monkeypatch.setattr(httpx.Client, "send", lambda *a, **k: pytest.fail("cache miss"))
    with capture_model_use() as observed:
        assert list(map(ask, handles())) == ["a.invalid", "b.invalid"]
    assert {(r["profile"], r["model"]) for r in observed()} == {("a", "explicit-model"), ("b", "explicit-model")}
    assert clients.client().get_cost_stats()["cached_calls"] == 2


def test_process_cap_across_custom_cli_and_embedding_workers(configure, monkeypatch):
    configure("""
[Models.Requests]
MAX_CONCURRENT_MODEL_CALLS=2
[Model:custom]
API_TYPE=extension
MODEL=custom-model
[Model:cli]
API_TYPE=copilot
MODEL=cli-model
[Model:local]
API_TYPE=ollama
MODEL=vector-model
BASE_URL=http://local.invalid/v1
TIMEOUT=13
""")
    lock = Lock()
    peak = active = 0
    barrier = Barrier(9, timeout=10)

    def occupied(model):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            time.sleep(.04)
            assert config_manager.get("model") == model
        finally:
            with lock:
                active -= 1

    class Custom:
        def send_message(self, messages, model):
            assert model == "custom-model"
            occupied(model)
            return "custom"
    clients.register_client("extension", Custom())
    def invoke(prompt, model, effort, timeout):
        occupied(model)
        return "cli", {}
    monkeypatch.setattr(clients.copilot_client, "_invoke", invoke)
    def embed(method, url, *, json, timeout):
        assert url == "http://local.invalid/v1/embeddings" and timeout == 13
        occupied(json["model"])
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"data":[{"embedding":[0.25]}]}'
        return response
    monkeypatch.setattr(requests, "request", embed)
    handles = [
        clients.client(overrides={"text": "custom"}),
        clients.client(overrides={"text": "cli"}),
        clients.client(operation="embedding", overrides={"embedding": "local"}),
    ]
    def work(i):
        barrier.wait()
        handle = handles[i % 3]
        if i % 3 == 2:
            assert handle.get_embedding("sample") == [.25]
        else:
            assert handle.send_message(MESSAGES)
    with capture_model_use() as observed, ThreadPoolExecutor(9) as pool:
        list(pool.map(work, range(9)))
    assert peak == 2
    assert {r["api_type"] for r in observed()} == {"extension", "copilot", "ollama"}
