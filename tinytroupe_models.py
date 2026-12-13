"""TinyTroupe's INI model assignments, independent of engine and provider SDKs."""

from __future__ import annotations

from collections.abc import Mapping
from configparser import ConfigParser
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock
from types import MappingProxyType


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
        if config.has_section("Models.Requests"):
            requests = _options(config["Models.Requests"], requests, ignore={"max_concurrent_model_calls"})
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

    def resolve(self, operation="text", component=None, overrides=None):
        op = operation.lower()
        if op not in OPERATIONS:
            raise ValueError(f"Unknown model operation {operation!r}.")
        routes = self.assignments["Models"].copy()
        if component is not None:
            cls = component if isinstance(component, type) else type(component)
            names = ([component] if isinstance(component, str)
                     else [c.__name__ for c in reversed(cls.__mro__)])
            for name in names:
                routes.update(self.assignments.get(f"{name}.Models", {}))
            instance = getattr(component, "model_profiles", None)
            if instance:
                routes.update(self._routes(instance, "instance"))
        if overrides:
            routes.update(self._routes(overrides, "overrides"))
        name = routes.get(op, routes["text"] if op == "vision" else None)
        if not name:
            raise ValueError(f"No {op.upper()} model profile configured. Assign one in [Models] "
                             "or in the component's .Models section.")
        return self.definitions[name]


# A Studio live run owns its process, but its participants may run in worker threads.
_usage_lock = Lock()
_usage = None


@contextmanager
def capture_model_use():
    """Snapshot public dispatch identities, never prompts, connection settings or keys."""
    global _usage
    rows = {}
    with _usage_lock:
        if _usage is not None:
            raise RuntimeError("A model-use capture is already active in this process.")
        _usage = rows

    def snapshot():
        with _usage_lock:
            return [row.copy() for row in rows.values()]

    try:
        yield snapshot
    finally:
        with _usage_lock:
            _usage = None


def record_model_use(profile, operation, component=None, model=None):
    """Record a dispatch identity for a running study; otherwise do nothing."""
    with _usage_lock:
        if _usage is None:
            return
        owner = (component if isinstance(component, str) else
                 (component if isinstance(component, type) else type(component)).__name__
                 if component is not None else "TinyTroupe")
        key = (owner, operation.lower(), profile.name, profile.api_type, model or profile.model)
        _usage.setdefault(key, dict(zip(("component", "operation", "profile", "api_type", "model"), key)))
