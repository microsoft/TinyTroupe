"""Offline route preview, dispatch, indexing, and bounded study execution."""

from concurrent.futures import ThreadPoolExecutor
from configparser import ConfigParser
import json
from pathlib import Path
import subprocess
import sys
from threading import Barrier, Lock

import httpx
import pytest
import requests
from llama_index.core import Document, Settings

from tinytroupe import ConfigManager, clients, config_manager, utils
from tinytroupe.agent.grounding import BaseSemanticGroundingConnector
from tinytroupe.clients.request_policy import ModelLimitExceeded, model_limits
from tinytroupe.studio import kit, workspace
from tinytroupe.studio.cli import dispatch, parser


pytestmark = pytest.mark.core
ROOT = Path(__file__).resolve().parents[2]
LOCAL = """
[Models]
TEXT=local
[Model:local]
API_TYPE=ollama
MODEL=local-fixture
BASE_URL=http://127.0.0.1:11434/v1
MAX_COMPLETION_TOKENS=4
[Models.Requests]
WAITING_TIME=0
MAX_ATTEMPTS=2
"""


@pytest.fixture
def configure(monkeypatch):
    for name in ("_handles", "_transports", "_registered"):
        monkeypatch.setattr(clients, name, {})
    monkeypatch.setattr(clients, "_forced_cache", None)
    def install(extra="", *, strict=False):
        config = ConfigParser()
        config.read(ROOT / "tinytroupe/config.ini")
        config.read_string(LOCAL)
        config.read_string(extra)
        if strict:
            config["Models.Requests"]["LOCAL_ONLY"] = "True"
        monkeypatch.setattr(utils, "read_config_file", lambda: config)
        manager = ConfigManager()
        monkeypatch.setattr(config_manager, "_config", manager._config)
        monkeypatch.setattr(config_manager, "profiles", manager.profiles)
    return install


def test_studio_configured_limits_are_opt_in_and_explicit_caps_always_apply(tmp_path, monkeypatch):
    """Exercise the shared admission path without sending a provider request."""
    from tinytroupe.clients.request_policy import ModelLimitExceeded
    from tinytroupe.studio.runner import execute

    kit.initialize(tmp_path, "custom", None, False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "simulation.py").write_text(
        "from tinytroupe.clients.request_policy import reserve_attempt\n"
        "def study(run, publish): reserve_attempt(4)\n")
    config = tmp_path / "config.ini"
    config.write_text("[Studio]\nMAX_MODEL_CALLS=0\n")
    assert not dispatch(parser().parse_args(["preflight"]))["studio"]["enforce_limits"]
    assert execute(tmp_path)["status"] == "completed"
    with pytest.raises(ModelLimitExceeded):
        execute(tmp_path, max_calls=0)
    config.write_text("[Studio]\nENFORCE_LIMITS=True\nMAX_MODEL_CALLS=0\n")
    with pytest.raises(ModelLimitExceeded):
        execute(tmp_path, max_calls=10)
    config.write_text("[Studio]\nENFORCE_LIMITS=True\nMAX_OUTPUT_TOKENS=3\n")
    with pytest.raises(ModelLimitExceeded):
        execute(tmp_path)
    config.write_text("[Studio]\nENFORCE_LIMITS=True\n")
    with pytest.raises(ValueError, match="MAX_MODEL_CALLS"):
        execute(tmp_path)


def test_preflight_uses_enclosing_study_unless_config_is_explicit(tmp_path, monkeypatch):
    """Preview the same limits as run, even when invoked from the input directory."""
    kit.initialize(tmp_path, "custom", None, False)
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    monkeypatch.chdir(inputs)
    for folder, cap in ((tmp_path, 7), (inputs, 0)):
        (folder / "config.ini").write_text(f"[Studio]\nENFORCE_LIMITS=True\nMAX_MODEL_CALLS={cap}\n")
    assert dispatch(parser().parse_args(["preflight"]))["effective_limits"]["max_calls"] == 7
    explicit = dispatch(parser().parse_args(["preflight", "--config", "config.ini"]))
    assert explicit["effective_limits"]["max_calls"] == 0


def test_preflight_rejects_ambiguous_policy_and_reports_effective_caps(tmp_path, monkeypatch):
    """A preview cannot approve an opaque route with a hard call allowance."""
    from tinytroupe.studio.runner import execute

    kit.initialize(tmp_path, "custom", None, False)
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "config.ini"
    for section in ("studio", "STUDIO", " Studio ", "Stuido"):
        config.write_text(f"[{section}]\nENFORCE_LIMITS=True\nMAX_MODEL_CALLS=0\n")
        with pytest.raises(ValueError, match="exactly"):
            dispatch(parser().parse_args(["preflight"]))
        with pytest.raises(ValueError, match="exactly"):
            execute(tmp_path)
    text = "[Models]\nVISION=\nEMBEDDING=\n[Model:main]\nAPI_TYPE=copilot\nMODEL=example\n"
    config.write_text(text)
    assert dispatch(parser().parse_args(["preflight"]))["ok"]
    config.write_text(text + "[Studio]\nENFORCE_LIMITS=True\nMAX_MODEL_CALLS=8\n")
    for options, cap in (([], 8), (["--max-model-calls", "12"], 8), (["--max-model-calls", "0"], 0)):
        result = dispatch(parser().parse_args(["preflight", *options]))
        assert not result["ok"] and result["effective_limits"]["max_calls"] == cap
        assert all(r["status"] == "blocked" and "cannot be bounded" in r["reason"]
                   for r in result["routes"] if r["operation"] == "text")
    config.write_text("[Models]\nIMAGE_GENERATION=main\n")
    result = dispatch(parser().parse_args(["preflight", "--max-output-tokens", "100"]))
    assert not result["ok"]
    assert {r["operation"] for r in result["routes"] if r["status"] == "blocked"} == {"image_generation"}


def test_preflight_has_no_sdk_or_network_and_identifies_sources(tmp_path):
    ini = tmp_path / "study.ini"
    ini.write_text(LOCAL + """
[ActionGenerator.Models]
TEXT=remote
[Model:remote]
API_TYPE=ollama
MODEL=review
BASE_URL=https://private.internal/v1?secret=hidden
[Model:azure-vector]
API_TYPE=azure
MODEL=private-embedding-deployment
[Search.Models]
EMBEDDING=azure-vector
""")
    # No site-packages, credentials, DNS, subprocesses, or socket connections needed.
    script = """import sys
def allow(event, args):
    if event.startswith(('socket.', 'subprocess.')): raise AssertionError(event)
sys.addaudithook(allow)
from tinytroupe.studio.cli import main
status = main()
assert not {'tinytroupe.utils', 'openai', 'requests'} & sys.modules.keys()
sys.exit(status)
"""
    def preview():
        return subprocess.run([sys.executable, "-S", "-c", script, "preflight", "--config", str(ini), "--local-only"],
                              cwd=ROOT, capture_output=True, text=True, timeout=15)
    result = preview()
    assert result.returncode == 1, result.stderr
    assert not any(private in result.stdout for private in ["private.internal", "hidden", "private-embedding-deployment"])
    routes = {(r["component"], r["operation"]): r for r in json.loads(result.stdout)["routes"]}
    assert routes["ActionGenerator", "text"]["status"] == "blocked"
    assert routes["ResultsExtractor", "text"]["profile"] == "local"
    assert routes["default", "vision"]["source"] == "[Models] TEXT"
    assert routes["default", "image_generation"]["status"] == "disabled"
    inherited = routes["default", "embedding"]
    assert (inherited["provider"], inherited["status"], inherited["origin"]) == ("openai", "blocked", "packaged")
    ini.write_text(LOCAL.replace("TEXT=local", "TEXT=local\nEMBEDDING="))
    result = preview()
    assert result.returncode == 0 and json.loads(result.stdout)["ok"]


@pytest.mark.parametrize("embedding", ["", "EMBEDDING=\n"])
def test_index_and_direct_embedding_never_fall_back_to_cloud(configure, monkeypatch, embedding):
    configure("[Models]\n" + embedding, strict=True)
    def unexpected(*args, **kwargs):
        pytest.fail("unapproved network request")
    monkeypatch.setattr(httpx.Client, "send", unexpected)
    monkeypatch.setattr(requests.Session, "send", unexpected)
    expected = "No EMBEDDING" if embedding else "Local-only policy refuses EMBEDDING"
    with pytest.raises(ValueError, match=expected):
        clients.client().get_embedding("private text")
    connector = BaseSemanticGroundingConnector()
    with pytest.raises(ValueError, match=expected):
        connector.add_document(Document(text="private document"))
    assert connector.index is None and not connector.documents


def test_local_index_and_query_use_only_guarded_loopback(configure, monkeypatch):
    configure("[Models]\nEMBEDDING=local", strict=True)
    monkeypatch.setattr(Settings, "_tokenizer", str.split)
    seen = []
    def embedding(session, method, url, **kwargs):
        assert not session.trust_env and kwargs["allow_redirects"] is False
        seen.append((url, kwargs["json"]["model"]))
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"data":[{"embedding":[0.5, 0.25]}]}'
        return response
    monkeypatch.setattr(requests.Session, "request", embedding)
    connector = BaseSemanticGroundingConnector()
    connector.add_document(Document(text="A local document."))
    assert "A local document." in connector.retrieve_relevant("document")[0]
    assert seen == [("http://127.0.0.1:11434/v1/embeddings", "local-fixture")] * 2


def test_held_handle_and_runtime_overrides_cannot_escape_local_only(configure, monkeypatch):
    configure()
    cloud = clients.client(overrides={"text": "main"})
    local = clients.client()
    def unexpected(*args, **kwargs):
        pytest.fail("unapproved network request")
    monkeypatch.setattr(httpx.Client, "send", unexpected)
    monkeypatch.setattr(requests.Session, "send", unexpected)
    with model_limits(local_only=True):
        with pytest.raises(ValueError, match="Local-only"):
            cloud.send_message([])
        with pytest.raises(ValueError, match="Local-only"):
            clients.client("ResultsExtractor", overrides={"text": "main"}).send_message([])
        with pytest.raises(ValueError, match="Local-only"):
            local.send_message([], model="remote:cloud")
        local.transport.base_url = "https://private.invalid/v1"
        with pytest.raises(ValueError, match="Local-only"):
            local.send_message([])
        clients.register_client("ollama", object())
        with pytest.raises(ValueError, match="registered"):
            clients.client()
    assert not config_manager.local_only


def test_zero_allowance_replays_cached_completion_but_rejects_an_unbounded_transport(configure, monkeypatch, tmp_path):
    configure()
    handle = clients.client()
    handle.set_api_cache(True, str(tmp_path / "cache.json"))
    calls = []
    def receive(*args, **kwargs):
        calls.append(True)
        return {"choices": [{"message": {"role": "assistant", "content": "known"}}]}
    monkeypatch.setattr(handle.transport, "_make_request", receive)
    with model_limits(max_calls=1, max_output_tokens=4):
        assert handle.send_message([])["content"] == handle.send_message([])["content"] == "known"
    assert calls == [True]
    with pytest.raises(ModelLimitExceeded, match="registered"):
        with model_limits(max_calls=1):
            # A registered class may implement its own hidden retries.
            class Custom:
                def send_message(self, messages):
                    pytest.fail("unbounded transport was invoked")
            clients.register_client("ollama", Custom)
            clients.client().send_message([])


def test_loopback_redirect_is_terminal_without_following(configure, monkeypatch):
    configure(strict=True)
    calls = []
    def redirect(session, method, url, **kwargs):
        calls.append(url)
        assert kwargs["allow_redirects"] is False and not session.trust_env
        response = requests.Response()
        response.status_code = 307
        response.headers["Location"] = "https://private.invalid/other"
        return response
    monkeypatch.setattr(requests.Session, "request", redirect)
    with pytest.raises(clients.InvalidRequestError, match="HTTP 307"):
        clients.client().send_message([])
    assert len(calls) == 1


@pytest.mark.parametrize("limits", [{"max_calls": 3}, {"max_output_tokens": 12}])
def test_shared_allowance_includes_parallel_generation_extraction_and_retries(configure, monkeypatch, limits):
    configure()
    barrier = Barrier(2, timeout=5)
    lock, sent = Lock(), []
    def receive(self, endpoint, json, timeout):
        role = json["messages"][0]["content"]
        with lock:
            first = role not in sent
            sent.append(role)
        if first:
            barrier.wait()
        if role == "TinyPerson" and first:
            return {"choices": []}
        return {"choices": [{"message": {"role": "assistant", "content": role}}]}
    monkeypatch.setattr(clients.OllamaClient, "_make_request", receive)
    def ask(role):
        return clients.client(role).send_message([{"role": "user", "content": role}])["content"]
    with pytest.raises(ModelLimitExceeded, match="allowance"), model_limits(**limits):
        with ThreadPoolExecutor(2) as pool:
            assert list(pool.map(ask, ["TinyPerson", "ResultsExtractor"])) == ["TinyPerson", "ResultsExtractor"]
        ask("ActionGenerator")
    assert sorted(sent) == ["ResultsExtractor", "TinyPerson", "TinyPerson"]


def test_openai_reserves_each_requested_completion_on_retry(configure, monkeypatch):
    configure()
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    attempts = []
    def receive(http, request, **kwargs):
        body = json.loads(request.content)
        attempts.append((body["n"], body["max_completion_tokens"]))
        return httpx.Response(429, request=request, json={"error": {"message": "busy"}})
    monkeypatch.setattr(httpx.Client, "send", receive)
    handle = clients.client("ResultsExtractor", overrides={"text": "main"})
    # First attempt requests two completions of two tokens. The retry cannot reserve four more.
    with pytest.raises(ModelLimitExceeded, match="output-token"), model_limits(max_output_tokens=7):
        handle.send_message([], max_completion_tokens=2, n=2, max_attempts=2, waiting_time=0)
    assert attempts == [(2, 2)]


def test_budget_stop_preserves_partial_record_even_when_program_swallows_it(configure, tmp_path, monkeypatch):
    configure()
    def unexpected(*args, **kwargs):
        pytest.fail("zero allowance must stop before transport")
    monkeypatch.setattr(clients.OllamaClient, "_make_request", unexpected)
    study = tmp_path / "study"
    kit.initialize(study, "focus-group", None, False)
    (study / "simulation.py").write_text("""
from tinytroupe.clients import client
def study(run, progress):
    run["turns"].append({"id": "t1", "speaker": "Participant", "text": "Existing observation.", "round": 1})
    progress()
    try:
        client("ResultsExtractor").send_message([])
    except ValueError:
        pass
""")
    monkeypatch.chdir(study)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    with pytest.raises(ModelLimitExceeded, match="call allowance"):
        dispatch(parser().parse_args(["run", "--allow-model-calls", "--max-model-calls", "0", "--local-only"]))
    saved = workspace.context(study)["run"]
    assert saved["status"] == "partial" and saved["error"] == "ModelLimitExceeded"
    assert saved["turns"][0]["id"] == "t1" and saved["model_limits"]["max_calls"] == 0 and saved["model_limits"]["local_only"]
