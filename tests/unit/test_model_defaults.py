"""Regression coverage for model defaults and reasoning request parameters."""

import ast
import configparser
import json
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from httpx import Request
from openai import APITimeoutError, AzureOpenAI
from pydantic import BaseModel

from tinytroupe import ConfigManager, config_manager
from tinytroupe.agent import TinyPerson
from tinytroupe.clients import client
from tinytroupe.clients.azure_client import AzureClient
from tinytroupe.clients.openai_client import OpenAIClient
from tinytroupe.experimentation import Proposition


@pytest.mark.core
@pytest.mark.parametrize(
    "relative_path",
    [Path("tinytroupe") / "config.ini", Path("config.ini"), Path("examples") / "config.ini"],
)
def test_shipped_model_defaults(relative_path):
    """Active configs select Luna with enough time for large reasoning requests."""
    config = configparser.ConfigParser()
    config.read(Path(__file__).resolve().parents[2] / relative_path)
    assert config["Models"]["TEXT"] == "main"
    assert config["Model:main"]["MODEL"] == "gpt-6-luna"
    assert config["Model:main"]["REASONING_EFFORT"] == "medium"
    assert config.getfloat("Models.Requests", "TIMEOUT") == 1200.0
    assert config.getboolean("ActionGenerator", "ENABLE_GROUNDING_CHECKS")
    assert config.getboolean("ActionGenerator", "ENABLE_ACTION_SAMPLING")
    assert config.getboolean("ActionGenerator", "ENABLE_DISTRIBUTION_CHECKS")
    assert not config.getboolean("ActionGenerator", "ENABLE_QUALITY_CHECKS")
    assert config.get("ActionGenerator", "SAMPLING_SEED") == ""


@pytest.mark.core
def test_model_config_fallbacks(monkeypatch):
    """Missing model settings use the same defaults as the shipped configs."""
    config = configparser.ConfigParser()
    config.read(Path(__file__).resolve().parents[2] / "tinytroupe" / "config.ini")
    config.remove_option("Models.Requests", "TIMEOUT")
    config.remove_option("ActionGenerator", "ENABLE_GROUNDING_CHECKS")
    config.remove_option("ActionGenerator", "ENABLE_ACTION_SAMPLING")
    config.remove_option("ActionGenerator", "ENABLE_DISTRIBUTION_CHECKS")
    config.remove_option("ActionGenerator", "SAMPLING_SEED")
    config.remove_option("ActionGenerator", "ENABLE_QUALITY_CHECKS")
    monkeypatch.setattr("tinytroupe.utils.read_config_file", lambda: config)
    manager = ConfigManager()
    assert {
        key for key in manager._config if key == "model" or key.endswith("_model")
    } == {"model", "vision_model", "embedding_model"}
    assert manager.get("model") == "gpt-6-luna"
    assert manager.get_with_fallback("vision_model", "model") == "gpt-6-luna"
    assert manager.get("reasoning_effort") == "medium"
    assert manager.get("timeout") == 1200.0
    assert manager.get("action_generator_enable_grounding_checks") is True
    assert manager.get("action_generator_enable_action_sampling") is True
    assert manager.get("action_generator_enable_distribution_checks") is True
    assert manager.get("action_generator_sampling_seed") is None
    assert manager.get("action_generator_enable_quality_checks") is False


@pytest.mark.core
def test_profiles_select_operation_component_and_instance_without_mutating_defaults(monkeypatch):
    cfg = configparser.ConfigParser()
    cfg.read(Path(__file__).resolve().parents[2] / "tinytroupe" / "config.ini")
    cfg.read_string("""
[Model:research]
API_TYPE = openrouter
MODEL = vendor/participant
TIMEOUT = 60
[Models]
TEXT = research
[ResultsExtractor.Models]
TEXT = main
""")
    monkeypatch.setattr("tinytroupe.utils.read_config_file", lambda: cfg)
    manager = ConfigManager()
    class ResultsExtractor:
        pass
    extractor = ResultsExtractor()
    assert manager.resolve_model("text").api_type == "openrouter"
    assert manager.resolve_model("embedding").api_type == "openai"
    assert manager.resolve_model("vision", extractor).name == "main"
    extractor.model_profiles = {"text": "research"}
    profile = manager.resolve_model("vision", extractor)
    assert profile.name == "research" and profile.settings["timeout"] == 60
    with manager.use_profile(manager.resolve_model("embedding")):
        assert manager.get("api_type") == "openai" and manager.get("timeout") == 1200
    assert manager.get("timeout") == 60
    with pytest.raises(ValueError, match="No IMAGE_GENERATION"):
        manager.resolve_model("image_generation", extractor)
    with pytest.raises(ValueError, match="Unknown model profile"):
        manager.resolve_model("text", extractor, {"text": "typo"})


@pytest.mark.core
@pytest.mark.parametrize(("invalid", "message"), [
    ("[OpenAI]\nMODEL=old", "migrate-model-config"),
    ("[Model:main]\nMAX_CONCURRENT_MODEL_CALLS=8", "MAX_CONCURRENT"),
    ("[Models]\nEMBEDDING=missing", "Unknown model profile"),
    ("[ResultsExtractor.Models]\nCHAT=main", "Unknown model operation"),
])
def test_malformed_routing_is_never_silently_ignored(monkeypatch, invalid, message):
    cfg = configparser.ConfigParser()
    cfg.read(Path(__file__).resolve().parents[2] / "tinytroupe" / "config.ini")
    cfg.read_string(invalid)
    monkeypatch.setattr("tinytroupe.utils.read_config_file", lambda: cfg)
    with pytest.raises(ValueError, match=message):
        ConfigManager()


@pytest.mark.core
def test_maintained_notebook_reasoning_profiles():
    """Inspect setup statements and cache isolation without executing notebook cells."""
    examples = Path(__file__).resolve().parents[2] / "examples"
    low_effort = {
        "Product Brainstorming.ipynb", "Simple Chat.ipynb",
        "Interview with Customer.ipynb", "Create Ad for Apartment.ipynb",
    }
    found_low = set()
    for path in examples.glob("*.ipynb"):
        notebook = json.loads(path.read_text(encoding="utf-8"))
        introduction = "".join(notebook["cells"][0].get("source", []))
        if "**Luna configuration:**" not in introduction:
            continue
        effort = "low" if path.name in low_effort else "medium"
        if effort == "low":
            found_low.add(path.name)
        assert f"`{effort}` reasoning effort" in introduction, path.name
        setup = next(cell for cell in notebook["cells"] if cell["cell_type"] == "code")
        statements = ast.parse("".join(setup["source"])).body
        settings = [
            node.value for node in statements
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
            and ast.unparse(node.value.func) == "tinytroupe.config_manager.update"
            and node.value.args and isinstance(node.value.args[0], ast.Constant)
            and node.value.args[0].value == "reasoning_effort"
        ]
        assert len(settings) == 1, path.name
        assert ast.literal_eval(settings[0].args[1]) == effort, path.name
        for cell in notebook["cells"]:
            if cell["cell_type"] != "code":
                continue
            source = "".join(cell["source"])
            if ".cache.json" in source:
                assert f"outputs/luna/{effort}/" in source, path.name
                assert f'Path("outputs/luna/{effort}").mkdir(parents=True, exist_ok=True)' in source
    assert found_low == low_effort


@pytest.mark.core
@pytest.mark.parametrize("method, value", [("check", True), ("score", 9)])
@pytest.mark.parametrize("double_check", [False, True])
@pytest.mark.parametrize("copied", [False, True])
def test_proposition_uses_current_model_through_client_defaults(
    monkeypatch, method, value, double_check, copied
):
    """Checks, scores, copies and revisions all inherit the current main model."""
    monkeypatch.setattr(TinyPerson, "all_agents", {})
    person = TinyPerson("Model routing participant")
    person.listen("Please evaluate this supplied context.")
    proposition = Proposition(
        "The participant received a request.",
        target=person,
        include_personas=True,
        first_n=1,
        last_n=3,
        double_check=double_check,
        precondition_function=lambda **context: True,
    )
    if copied:
        original = proposition
        proposition = original.copy()
        assert proposition is not original
        assert proposition.targets == original.targets
        assert proposition.precondition_function is original.precondition_function
        assert proposition.llm_chat is None

    transport = OpenAIClient(cache_api_calls=False)
    monkeypatch.setattr(transport, "_setup_from_config", lambda: None)
    monkeypatch.setattr("tinytroupe.clients.client", lambda **_: transport)
    monkeypatch.setitem(config_manager._config, "max_attempts", 1)
    monkeypatch.setitem(config_manager._config, "waiting_time", 0)
    response = Mock()
    response.choices = [Mock()]
    response.choices[0].message.to_dict.return_value = {
        "content": json.dumps({
            "value": value,
            "reasoning": "Supplied evidence.",
            "justification": "Transport contract fixture.",
            "confidence": 1.0,
        })
    }
    response.usage.prompt_tokens = 1
    response.usage.completion_tokens = 1
    response.usage.total_tokens = 2
    calls = []

    def capture(model, parameters):
        assert parameters["model"] == model
        calls.append(model)
        return response

    monkeypatch.setattr(transport, "_raw_model_call", capture)
    for model in ("gpt-6-luna", "gpt-4.1-mini"):
        monkeypatch.setitem(config_manager._config, "model", model)
        assert getattr(proposition, method)() == value
        assert "model" not in proposition.llm_chat.model_params
        assert proposition.include_personas
        assert (proposition.first_n, proposition.last_n) == (1, 3)
    repeats = 2 if double_check else 1
    assert calls == ["gpt-6-luna"] * repeats + ["gpt-4.1-mini"] * repeats


@pytest.mark.core
@pytest.mark.parametrize("structured", [False, True])
@pytest.mark.parametrize("prepared_effort", [None, "low", "medium", "high", "xhigh"])
def test_luna_request_parameters(monkeypatch, structured, prepared_effort):
    """Both completion routes retain effort, token limits and explicit timeouts."""
    api_client = OpenAIClient(cache_api_calls=False)
    api_client.client = Mock()
    monkeypatch.setitem(config_manager._config, "reasoning_effort", "medium")
    params = {
        "model": "gpt-6-luna",
        "messages": [{"role": "user", "content": "Say hello."}],
        "max_completion_tokens": 1024,
        "temperature": 0.5,
        "stream": False,
        "timeout": 123.0,
    }
    if structured:
        params["response_format"] = BaseModel
    if prepared_effort is not None:
        params["reasoning_effort"] = prepared_effort
    original = params.copy()
    api_client._raw_model_call("gpt-6-luna", params)
    assert params == original
    endpoint = (
        api_client.client.beta.chat.completions.parse
        if structured else api_client.client.chat.completions.create
    )
    sent = endpoint.call_args.kwargs
    assert sent["reasoning_effort"] == (prepared_effort or "medium")
    assert sent["max_completion_tokens"] == 1024
    assert sent["timeout"] == 123.0
    assert "temperature" not in sent
    assert "stream" not in sent


@pytest.mark.core
@pytest.mark.parametrize("model", ["gpt-6-luna", "gpt-5-mini", "gpt-4.1-mini"])
@pytest.mark.parametrize("structured", [False, True])
def test_request_parameters_survive_timeout(model, structured):
    """Transport adaptation must not change the next attempt's cache identity."""
    api_client = OpenAIClient(cache_api_calls=False)
    api_client.client = Mock()
    endpoint = (
        api_client.client.beta.chat.completions.parse
        if structured else api_client.client.chat.completions.create
    )
    endpoint.side_effect = APITimeoutError(
        request=Request("POST", "https://example.invalid/chat/completions")
    )
    params = {
        "model": model,
        "messages": [{"role": "user", "content": "Hello"}],
        "temperature": 0.5,
        "stream": False,
    }
    if structured:
        params["response_format"] = BaseModel
    original = params.copy()
    with pytest.raises(APITimeoutError):
        api_client._raw_model_call(model, params)
    assert params == original


@pytest.mark.core
@pytest.mark.parametrize("model", ["gpt-4.1-mini", "gpt-5-mini"])
def test_earlier_models_keep_sampling_parameters(model):
    """Existing non-o-series routes do not acquire Luna-specific parameters."""
    api_client = OpenAIClient(cache_api_calls=False)
    api_client.client = Mock()
    params = {
        "model": model,
        "messages": [{"role": "user", "content": "Hello"}],
        "temperature": 1.0,
        "max_completion_tokens": 1024,
        "stream": False,
    }
    api_client._raw_model_call(model, params)
    sent = api_client.client.chat.completions.create.call_args.kwargs
    assert sent["temperature"] == 1.0
    assert sent["max_completion_tokens"] == 1024
    assert "reasoning_effort" not in sent


@pytest.mark.core
def test_luna_token_count():
    """An unfamiliar Luna tokenizer still yields an approximate token count."""
    api_client = OpenAIClient(cache_api_calls=False)
    count = api_client._count_tokens(
        [{"role": "user", "content": "Hello"}], "gpt-6-luna"
    )
    assert isinstance(count, int)
    assert count > 0


@pytest.mark.core
def test_reasoning_effort_separates_cache_entries(monkeypatch, tmp_path):
    """Changing effort must not reuse a response generated at a different effort."""
    api_client = OpenAIClient(
        cache_api_calls=True, cache_file_name=str(tmp_path / "cache.json")
    )
    monkeypatch.setattr(api_client, "_setup_from_config", lambda: None)
    response = Mock()
    response.choices = [Mock()]
    response.choices[0].message.to_dict.return_value = {"content": "Hello"}
    response.usage.prompt_tokens = 1
    response.usage.completion_tokens = 1
    response.usage.total_tokens = 2
    calls = []

    def capture_call(model, params):
        calls.append(params["reasoning_effort"])
        return response

    monkeypatch.setattr(api_client, "_raw_model_call", capture_call)
    monkeypatch.setattr(api_client, "_to_cacheable_format", lambda value: {})
    for effort in ("low", "medium", "high", "xhigh"):
        monkeypatch.setitem(config_manager._config, "reasoning_effort", effort)
        result = api_client.send_message(
            [{"role": "user", "content": "Hello"}],
            model="gpt-6-luna", max_attempts=1, waiting_time=0,
        )
        assert result is not None
    assert calls == ["low", "medium", "high", "xhigh"]
    assert len(api_client.api_cache) == 4


class Greeting(BaseModel):
    """Structured response used by the real API smoke test."""

    greeting: str


@pytest.mark.core
@pytest.mark.parametrize("structured", [False, True])
def test_azure_chat_deployment_routes_and_caches_by_alias(monkeypatch, tmp_path, structured):
    """The Azure SDK targets the deployment; Luna still determines request parameters."""
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append((request.url.path, body))
        return httpx.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 1, "model": body["model"],
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": '{"greeting":"Hello"}'}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    transport = AzureClient(cache_api_calls=True, cache_file_name=str(tmp_path / "cache.json"))
    monkeypatch.setattr(transport, "_setup_from_config", lambda: None)
    monkeypatch.setitem(config_manager._config, "model", "gpt-6-luna")
    monkeypatch.setitem(config_manager._config, "reasoning_effort", "low")
    with AzureOpenAI(azure_endpoint="https://azure.example.invalid", api_key="test",
                     api_version="2024-12-01-preview",
                     http_client=httpx.Client(transport=httpx.MockTransport(respond))) as sdk:
        transport.client = sdk
        for alias, model in [("blue", "gpt-6-luna"), ("green", "gpt-6-luna"),
                             ("green", "gpt-6-luna"), ("green", "gpt-4.1-mini")]:
            monkeypatch.setitem(config_manager._config, "azure_chat_deployment", alias)
            reply = transport.send_message(
                [{"role": "user", "content": "Say hello."}], model=model, temperature=0.5,
                response_format=Greeting if structured else None, waiting_time=0, max_attempts=1,
            )
            assert json.loads(reply["content"]) == {"greeting": "Hello"}

    assert [body["model"] for _, body in requests] == ["blue", "green", "gpt-4.1-mini"]
    for path, body in requests:
        assert path == f"/openai/deployments/{body['model']}/chat/completions"
        if body["model"] != "gpt-4.1-mini":
            assert body["reasoning_effort"] == "low"
            assert "temperature" not in body
        else:
            assert body["temperature"] == 0.5
            assert "reasoning_effort" not in body


@pytest.mark.core
@pytest.mark.parametrize("structured", [False, True])
def test_luna_live_completion(monkeypatch, structured):
    """Exercise actual Luna completions with medium, including structured output."""
    monkeypatch.setitem(config_manager._config, "model", "gpt-6-luna")
    monkeypatch.setitem(config_manager._config, "reasoning_effort", "medium")
    response = client().send_message(
        [{"role": "user", "content": 'Say "Hello".'}],
        response_format=Greeting if structured else None,
        max_completion_tokens=4096,
        max_attempts=1,
    )
    assert response is not None
    if structured:
        assert response["parsed"]["greeting"].lower().startswith("hello")
    else:
        assert "hello" in response["content"].lower()
