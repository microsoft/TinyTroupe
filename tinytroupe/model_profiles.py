"""TinyTroupe's INI model assignments, independent of engine and provider SDKs."""

from __future__ import annotations

from collections.abc import Mapping
from configparser import ConfigParser
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from ipaddress import ip_address
import os
from pathlib import Path
from threading import Lock
from types import MappingProxyType
from urllib.parse import urlsplit


OPERATIONS = frozenset({"text", "embedding", "vision", "image_generation"})
REQUEST_DEFAULTS = {
    "timeout": 1200.0, "max_attempts": 5, "waiting_time": 1.0,
    "exponential_backoff_factor": 5.0, "cache_api_calls": False,
    "cache_file_name": "openai_api_cache.json",
}
_OPTIONS = {
    "base_url": None, "azure_api_version": "2024-12-01-preview", "azure_chat_deployment": None,
    "azure_embedding_model_api_version": "2023-05-15",
    "vision_detail": "auto", "max_completion_tokens": 128000, "num_ctx": 65536,
    "reasoning_effort": None, "temperature": None, "top_p": None,
    "freq_penalty": None, "presence_penalty": None,
}
_FLOATS = {"temperature", "top_p", "freq_penalty", "presence_penalty",
           "timeout", "waiting_time", "exponential_backoff_factor"}
_INTS = {"max_completion_tokens", "max_attempts", "num_ctx"}


def read_model_config(project_file):
    """Read packaged defaults and the working INI without importing TinyTroupe or an SDK."""
    config, project = ConfigParser(), ConfigParser()
    defaults = Path(__file__).with_name("config.ini")
    if not defaults.exists():
        raise ValueError(f"Failed to find default config on: {defaults}")
    with defaults.open(encoding="utf-8") as stream:
        config.read_file(stream)
    if project_file is not None:
        with Path(project_file).open(encoding="utf-8") as stream:
            project.read_file(stream)
            stream.seek(0)
            config.read_file(stream)
    return config, project


def effective_endpoint(profile):
    """Effective provider connection, for private comparison only; never log it."""
    if profile.api_type == "copilot":
        return None
    configured = profile.settings.get("base_url")
    if configured:
        return configured
    return {"ollama": "http://localhost:11434/v1", "openrouter": "https://openrouter.ai/api/v1",
            "openai": os.getenv("OPENAI_BASE_URL") or "https://api.openai.com/v1",
            "azure": os.getenv("AZURE_OPENAI_ENDPOINT")}.get(profile.api_type)


def loopback_url(url):
    """Return a literal loopback URL or None. Do not rely on DNS even for localhost."""
    try:
        parsed = urlsplit(url or "")
        host = parsed.hostname
        if (not host or parsed.scheme not in {"http", "https"} or parsed.username is not None
                or parsed.query or parsed.fragment or "%" in host or "\\" in url or parsed.port == 0):
            return None
        ip = ip_address("127.0.0.1" if host == "localhost" else host)
        if ip.is_loopback:
            literal = f"[{ip}]" if ip.version == 6 else str(ip)
            authority = f"{literal}:{parsed.port}" if parsed.port is not None else literal
            return parsed._replace(netloc=authority).geturl()
    except ValueError:
        pass
    return None


class ModelRequestError(ValueError):
    """A provider or policy failure that higher-level content repair must not retry."""


def require_local_route(provider, endpoint, model, operation, profile):
    """Only the built-in loopback Ollama transport is supported for local inference."""
    if (provider != "ollama" or not loopback_url(endpoint)
            or model.strip().lower().endswith(("-cloud", ":cloud"))):
        raise ModelRequestError(f"Local-only policy refuses {operation.upper()} profile {profile!r}: "
                                "select a local Ollama model at a loopback endpoint or disable the route.")


def _options(section, defaults, *, ignore=()):
    result = defaults.copy()
    for key, value in section.items():
        if key in ignore:
            continue
        if key not in defaults:
            raise ValueError(f"Unknown setting {key.upper()} in [{section.name}].")
        if key in _FLOATS:
            value = section.getfloat(key)
        elif key in _INTS:
            value = section.getint(key)
        elif key == "cache_api_calls":
            value = section.getboolean(key)
        if key in {"timeout", "max_attempts", "num_ctx", "max_completion_tokens"} and value <= 0:
            raise ValueError(f"{key.upper()} in [{section.name}] must be positive.")
        if key in {"waiting_time", "exponential_backoff_factor"} and value < 0:
            raise ValueError(f"{key.upper()} in [{section.name}] must be nonnegative.")
        result[key] = value
    return result


@dataclass(frozen=True)
class ModelProfile:
    """A resolved provider, model ID and request settings for one operation."""

    name: str
    settings: Mapping

    @property
    def api_type(self):
        return self.settings["api_type"]

    @property
    def model(self):
        return self.settings["model"]


class ModelProfiles:
    """Validate definitions once; resolve per-operation choices without mutating defaults."""

    def __init__(self, config: ConfigParser):
        if config.has_section("OpenAI"):
            raise ValueError("Legacy [OpenAI] configuration is no longer supported. "
                             "Use the migrate-model-config skill to migrate your config.ini.")
        if not config.has_section("Models"):
            raise ValueError("Missing [Models] section in the TinyTroupe configuration.")
        requests = REQUEST_DEFAULTS.copy()
        self.local_only = config.getboolean("Models.Requests", "LOCAL_ONLY", fallback=False)
        if config.has_section("Models.Requests"):
            requests = _options(config["Models.Requests"], requests, ignore={"max_concurrent_model_calls", "local_only"})
        self.definitions = {}
        for section in config.sections():
            if not section.startswith("Model:"):
                continue
            name = section.removeprefix("Model:")
            values = _options(config[section], {**_OPTIONS, **requests, "api_type": "", "model": ""})
            if not name.strip() or not values["api_type"] or not values["model"]:
                raise ValueError(f"[{section}] requires a profile name, API_TYPE and MODEL.")
            values["frequency_penalty"] = values.pop("freq_penalty")
            self.definitions[name] = ModelProfile(name, MappingProxyType(values))

        self.assignments = {s: self._routes(config[s], s) for s in config.sections()
                            if s == "Models" or s.endswith(".Models")}
        if not self.assignments["Models"].get("text"):
            raise ValueError("Assign a TEXT profile under [Models].")

    def _routes(self, routes, source):
        normalized = {}
        for op, name in routes.items():
            op = op.lower()
            if op not in OPERATIONS:
                raise ValueError(f"Unknown model operation {op.upper()} in {source}.")
            if name and name not in self.definitions:
                raise ValueError(f"Unknown model profile {name!r} for {source} {op.upper()}.")
            normalized[op] = name
        return normalized

    def _binding(self, operation, component, overrides):
        op = operation.lower()
        if op not in OPERATIONS:
            raise ValueError(f"Unknown model operation {operation!r}.")
        routes = {}

        def overlay(source, assignments):
            routes.update({key: (name, source, key) for key, name in assignments.items()})

        overlay("Models", self.assignments["Models"])
        if component is not None:
            cls = component if isinstance(component, type) else type(component)
            names = ([component] if isinstance(component, str)
                     else [c.__name__ for c in reversed(cls.__mro__)])
            for name in names:
                overlay(f"{name}.Models", self.assignments.get(f"{name}.Models", {}))
            instance = getattr(component, "model_profiles", None)
            if instance:
                overlay("instance", self._routes(instance, "instance"))
        if overrides:
            overlay("overrides", self._routes(overrides, "overrides"))
        return routes.get(op, routes["text"] if op == "vision" else (None, None, op))

    def resolve(self, operation="text", component=None, overrides=None):
        name, _, _ = self._binding(operation, component, overrides)
        if not name:
            raise ValueError(f"No {operation.upper()} model profile configured. Assign one in [Models] "
                             "or in the component's .Models section.")
        return self.definitions[name]

    def preview(self, project, *, local_only=False, show_destinations=False):
        """Describe configured routes and their source, not credentials or private endpoint names."""
        local_only = self.local_only or local_only
        components = {"TinyPerson", "ActionGenerator", "ResultsExtractor"}
        components.update(s.removesuffix(".Models") for s in self.assignments if s != "Models")
        routes = []
        for component in [None, *sorted(components)]:
            for operation in sorted(OPERATIONS):
                name, section, key = self._binding(operation, component, None)
                row = dict(component=component or "default", operation=operation,
                           source=f"[{section}] {key.upper()}" if section else None,
                           origin=("project" if project.has_option(section, key) else "packaged") if section else None,
                           profile=name or None, status="disabled")
                if name:
                    profile = self.definitions[name]
                    endpoint = effective_endpoint(profile)
                    destination = ("loopback" if loopback_url(endpoint) else "network endpoint"
                                   if endpoint else "provider-managed or unspecified")
                    private_model = profile.api_type == "azure" and operation == "embedding"
                    model = None if private_model and not show_destinations else profile.model
                    row.update(provider=profile.api_type, model=model, destination=destination, status="configured",
                               max_attempts=profile.settings["max_attempts"], timeout=profile.settings["timeout"])
                    if ((operation == "image_generation" and profile.api_type in {"azure", "ollama", "copilot", "openrouter"})
                            or (profile.api_type == "copilot" and operation != "text")):
                        row["status"] = "unsupported"
                    if show_destinations and profile.api_type == "azure":
                        row["deployment"] = profile.model if private_model else profile.settings["azure_chat_deployment"] or profile.model
                    if show_destinations and endpoint:
                        try:
                            parsed = urlsplit(endpoint)
                            row.update(host=parsed.hostname, port=parsed.port)
                        except ValueError:
                            row["status"] = "invalid"
                    if local_only:
                        try:
                            require_local_route(profile.api_type, endpoint, profile.model, operation, name)
                        except ValueError:
                            row["status"] = "blocked"
                routes.append(row)
        return {"local_only": local_only, "ok": all(r["status"] in {"configured", "disabled"} for r in routes),
                "routes": routes}


# A Studio live run owns its process, but its participants may run in worker threads.
_usage_lock = Lock()
_usage = None


PUBLIC_PARAMETERS = ("temperature", "num_ctx", "reasoning_effort", "max_completion_tokens", "max_tokens",
                     "top_p", "reasoning_model", "presence_penalty", "frequency_penalty", "timeout",
                     "max_attempts", "cache_api_calls")
MODEL_FAILURES = frozenset({"OllamaProtocolError", "OllamaTruncationError", "InvalidRequestError",
                            "ModelRequestError", "ModelLimitExceeded", "AuthenticationError", "RateLimitError",
                            "APITimeoutError", "APIConnectionError"})
DISPATCH_FAILURES = MODEL_FAILURES | {"Transport error", "Timeout", "No response", "Interrupted"}


def configured_parameters(settings):
    """Public profile settings, not wire parameters, credentials or connection options."""
    provider = settings.get("api_type")
    keys = PUBLIC_PARAMETERS
    if provider == "copilot":
        keys = ("reasoning_effort", "reasoning_model", "timeout", "cache_api_calls")
    omitted = ({"reasoning_effort", "max_completion_tokens", "max_tokens"} if provider == "ollama"
               else {"num_ctx"})
    return {k: settings.get(k) for k in keys if k not in omitted and settings.get(k) is not None}


def text_binding(profile, endpoint, model=None):
    """A private consent receipt. Never persist URLs, credentials or Azure deployment names."""
    model = model or profile.model
    azure = profile.api_type == "azure"
    deployment = profile.settings.get("azure_chat_deployment") if azure and model == profile.model else None
    destination = [profile.api_type, endpoint, model, deployment or model,
                   profile.settings.get("azure_api_version") if azure else None]
    return {"profile": profile.name, "backend": profile.api_type, "model": model,
            "parameters": configured_parameters(profile.settings),
            "destination_sha256": hashlib.sha256(json.dumps(destination).encode()).hexdigest()}


class _ModelUseCapture:
    def __init__(self):
        self.rows = {}
        self._actors = {}

    def __call__(self):
        with _usage_lock:
            return deepcopy(list(self.rows.values()))

    def participant_bindings(self):
        """Only completed text dispatches with one unambiguous binding can be continued."""
        with _usage_lock:
            return deepcopy(self._actors)

    def restore_bindings(self, bindings):
        """Carry verified participant routes across checkpoints, not prior dispatch counts."""
        with _usage_lock:
            if self.rows or self._actors:
                raise ValueError("Restore participant bindings before any model use.")
            self._actors = deepcopy(bindings)


@contextmanager
def capture_model_use():
    """Snapshot public dispatch identities, never prompts, connection settings or keys."""
    global _usage
    capture = _ModelUseCapture()
    with _usage_lock:
        if _usage is not None:
            raise RuntimeError("A model-use capture is already active in this process.")
        _usage = capture
    try:
        yield capture
    finally:
        with _usage_lock:
            _usage = None


def record_model_use(profile, operation, component=None, model=None, *, participant=None, endpoint=None,
                     standard_transport=True):
    """Count a logical transport dispatch; retries and cache hits are not new dispatches."""
    with _usage_lock:
        if _usage is None:
            return
        owner = (component if isinstance(component, str) else
                 (component if isinstance(component, type) else type(component)).__name__
                 if component is not None else "TinyTroupe")
        operation = operation.lower()
        model = model or profile.model
        parameters = configured_parameters(profile.settings)
        # Azure embedding IDs and explicit deployment overrides do not identify a public model.
        deployment_only = profile.api_type == "azure" and (operation == "embedding" or model != profile.model)
        public_model = "Deployment withheld" if deployment_only else model
        key = (owner, operation, profile.name, profile.api_type, public_model, tuple(parameters.items()))
        row = _usage.rows.setdefault(key, {
            "component": owner, "operation": operation, "profile": profile.name, "api_type": profile.api_type,
            "model": public_model, "parameters": parameters, "dispatched": 0, "completed": 0, "failures": {},
        })
        row["dispatched"] += 1
        binding = None
        if participant is not None and operation == "text":
            row["participant_text"] = True
            if standard_transport and not deployment_only and (endpoint or profile.api_type == "copilot"):
                binding = text_binding(profile, endpoint, model)
        return _usage, row, participant if operation == "text" else None, binding


def finish_model_use(receipt, failure=None):
    """Count a returned result separately from a failed or still-pending dispatch."""
    if receipt is None:
        return
    capture, row, participant, binding = receipt
    with _usage_lock:
        if failure is not None:
            if failure not in DISPATCH_FAILURES:
                failure = "Transport error"
            row["failures"][failure] = row["failures"].get(failure, 0) + 1
            return
        row["completed"] += 1
        if participant is not None and capture._actors.setdefault(participant, binding) != binding:
            capture._actors[participant] = None  # Multiple destinations or profiles; do not guess.
