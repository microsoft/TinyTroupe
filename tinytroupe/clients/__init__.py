"""Resolve operations to immutable model profiles, then acquire their transports."""

import hashlib
import inspect
import json
import os
from contextlib import nullcontext
from threading import RLock, local
from types import MappingProxyType

from tinytroupe import config_manager
from tinytroupe.model_profiles import (MODEL_FAILURES, ModelProfile, ModelRequestError, effective_endpoint,
                               finish_model_use, record_model_use)
from .azure_client import AzureClient
from .copilot_client import CopilotClient
from .ollama_client import OllamaClient
from .openai_client import LLMCacheBase, OpenAIClient
from .openrouter_client import OpenRouterClient
from .request_policy import model_call_slot, model_limits


class InvalidRequestError(ModelRequestError):
    """A model request that should not be retried."""


class NonTerminalError(Exception):
    """A model request that can be retried."""


_builtins = {"openai": OpenAIClient, "azure": AzureClient, "openrouter": OpenRouterClient,
             "ollama": OllamaClient, "copilot": CopilotClient}
_registered = {}
_transports = {}
_handles = {}
_lock = RLock()
_last_call = local()
_forced_cache = None
_stats_fields = ("input_tokens", "output_tokens", "total_tokens", "model_calls", "cached_calls")


def register_client(api_type, client):
    """Register an existing transport, or a no-argument class for one instance per profile.

    A registered instance owns its own state and must be safe to share. Register a
    class instead for stateful clients that depend on a profile during construction.
    """
    api_type = api_type.lower()
    with _lock:
        _registered[api_type] = client
        for key in [key for key in _transports if key[0] == api_type]:
            del _transports[key]
        for key in [key for key, handle in _handles.items() if handle.profile.api_type == api_type]:
            del _handles[key]


def _acquire(profile, profile_key):
    api = profile.api_type
    key = (api, profile_key)
    if key not in _transports:
        with config_manager.use_profile(profile):
            provider = _registered.get(api, _builtins.get(api))
            if provider is None:
                raise ValueError(f"Unsupported API type {api!r} in model profile {profile.name!r}.")
            if api not in _registered:
                transport = provider(cache_api_calls=False)
            else:
                transport = provider() if isinstance(provider, type) else provider

            if isinstance(transport, LLMCacheBase):
                if any(t is transport for t in _transports.values()):
                    raise ValueError(f"Register a {type(transport).__name__} class, not a shared cached "
                                     "instance, to use multiple profiles.")
                transport._cache_namespace = f"profile:{profile_key}"
                transport.set_api_cache(*(_forced_cache or (
                    config_manager.get("cache_api_calls"), config_manager.get("cache_file_name")
                )))
            elif _forced_cache and hasattr(transport, "set_api_cache"):
                transport.set_api_cache(*_forced_cache)
        _transports[key] = transport
    return _transports[key]


class ProfileClient:
    """A component/operation binding. Its frozen profile travels with each call, even across threads."""

    def __init__(self, profile, profile_key, component, operation, overrides, transport, endpoint, participant):
        self.profile = profile
        self.profile_key = profile_key
        self.component = component
        self.operation = operation
        self._overrides = overrides
        self.transport = transport
        self._endpoint = endpoint
        self._participant = participant
        self._standard_transport = profile.api_type not in _registered and type(transport) is _builtins.get(profile.api_type)
        self._last = local()

    def _for_operation(self, operation):
        if operation == self.operation:
            return self
        return client(self.component, operation, self._overrides)

    def _call(self, method, *args, **kwargs):
        config_manager.check_model_route(self.profile, self.operation)
        if config_manager.local_only and type(self.transport) is not OllamaClient:
            raise ModelRequestError(f"Local-only policy refuses a custom transport for {self.operation.upper()}.")
        call = getattr(self.transport, method, None)
        if call is None:
            raise NotImplementedError(f"{self.profile.api_type} does not support {self.operation}.")
        self._last.transport = _last_call.transport = self.transport
        # Built-ins admit each wire attempt; external transports get one slot for their call.
        slot = model_call_slot(opaque=True) if self.profile.api_type in _registered else nullcontext()
        with config_manager.use_profile(self.profile), slot:
            receipt = None
            if method != "get_models":
                model = kwargs.get("model")
                if model is None and (len(args) > 1 or self.profile.api_type in _registered):
                    signature = inspect.signature(call)
                    bound = signature.bind_partial(*args, **kwargs)
                    model = bound.arguments.get("model")
                    if model is None and self.profile.api_type in _registered:
                        if "model" in signature.parameters:
                            bound.arguments["model"] = self.profile.model
                            args, kwargs = bound.args, bound.kwargs
                        elif any(p.kind == p.VAR_KEYWORD for p in signature.parameters.values()):
                            kwargs["model"] = self.profile.model
                receipt = record_model_use(self.profile, self.operation, self.component, model=model,
                                           participant=self._participant, endpoint=self._endpoint,
                                           standard_transport=self._standard_transport)
            try:
                result = call(*args, **kwargs)
            except BaseException as exc:
                category = (type(exc).__name__ if type(exc).__name__ in MODEL_FAILURES else
                            "Interrupted" if isinstance(exc, (KeyboardInterrupt, SystemExit)) else
                            "Timeout" if isinstance(exc, TimeoutError) else "Transport error")
                finish_model_use(receipt, category)
                raise
            finish_model_use(receipt, "No response" if result is None else None)
            return result

    def send_message(self, current_messages, *args, **kwargs):
        """Send chat or vision input, never a generation request to an embedding/image model."""
        if self.operation not in {"text", "vision"}:
            raise ValueError(f"send_message does not support the {self.operation} operation.")
        has_image = any(
            isinstance(message.get("content"), list) and any(
                isinstance(part, dict) and part.get("type") in {"image_url", "input_image"}
                for part in message["content"]
            ) for message in current_messages
        )
        target = self._for_operation("vision") if has_image else self
        if target.operation == "vision" and isinstance(target.transport, CopilotClient):
            raise NotImplementedError("Copilot CLI does not support vision.")
        self._last.transport = target.transport
        return target._call("send_message", current_messages, *args, **kwargs)

    def get_embedding(self, text, model=None):
        """Use the component's embedding provider, regardless of its chat provider."""
        target = self._for_operation("embedding")
        self._last.transport = target.transport
        options = {"model": model} if model is not None else {}
        return target._call("get_embedding", text, **options)

    def generate_image(self, prompt, **options):
        """Generate an image with the component's image provider. Returns the provider response."""
        target = self._for_operation("image_generation")
        self._last.transport = target.transport
        return target._call("generate_image", prompt, **options)

    def invalidate_last_cache_entry(self):
        """Retry helpers may hold a different handle than the most recent call on this thread."""
        # The generic repeat_on_error decorator has no component and uses the bare handle.
        last = _last_call if self.operation == "text" and self.component is None and not self._overrides else self._last
        transport = getattr(last, "transport", self.transport)
        invalidate = getattr(transport, "invalidate_last_cache_entry", None)
        if invalidate:
            invalidate()

    @property
    def cache_api_calls(self):
        return self.transport.cache_api_calls

    @property
    def cache_file_name(self):
        return self.transport.cache_file_name

    def set_api_cache(self, cache_api_calls, cache_file_name=None):
        with config_manager.use_profile(self.profile):
            self.transport.set_api_cache(cache_api_calls, cache_file_name=cache_file_name)

    def get_models(self):
        """List models on transports that support discovery."""
        return self._call("get_models")

    @staticmethod
    def get_cost_stats():
        """Simulation-wide totals, including calls on component-specific transports."""
        totals = dict.fromkeys(_stats_fields, 0)
        with _lock:
            for transport in _distinct_transports():
                stats = transport.get_cost_stats() if hasattr(transport, "get_cost_stats") else {}
                for key in totals:
                    totals[key] += stats.get(key, 0)
        return totals

    @staticmethod
    def reset_cost_stats():
        with _lock:
            for transport in _distinct_transports():
                if hasattr(transport, "reset_cost_stats"):
                    transport.reset_cost_stats()

    pretty_print_cost_stats = OpenAIClient.pretty_print_cost_stats


def _distinct_transports():
    return {id(t): t for t in _transports.values()}.values()


def client(component=None, operation="text", overrides=None):
    """Resolve a component operation without mutating configuration or other clients."""
    operation = operation.lower()
    # Preserve instance routes, not the actor (which may be unhashable or own a whole world).
    instance_routes = getattr(component, "model_profiles", None) or {}
    overrides = {**instance_routes, **(overrides or {})}
    participant = None
    if component is not None and not isinstance(component, (type, str)):
        participant = getattr(component, "model_participant", None)
        component = type(component)
    profile = config_manager.resolve_model(operation=operation, component=component, overrides=overrides)
    endpoint_env = {"openai": "OPENAI_BASE_URL", "azure": "AZURE_OPENAI_ENDPOINT"}.get(profile.api_type)
    endpoint = profile.settings.get("base_url") or (os.environ.get(endpoint_env) if endpoint_env else None)
    # Keep existing cache namespaces; freeze the actual endpoint separately for lazy SDK construction.
    identity = [profile.name, profile.api_type, profile.model, endpoint, dict(profile.settings)]
    profile_key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    key = (profile_key, component, operation, json.dumps(overrides, sort_keys=True), participant)
    with _lock:
        if config_manager.local_only and profile.api_type in _registered:
            raise ModelRequestError(f"Local-only policy refuses a registered transport for {operation.upper()}.")
        if key not in _handles:
            endpoint = endpoint or effective_endpoint(profile)
            if endpoint and not profile.settings.get("base_url") and profile.api_type not in _registered:
                profile = ModelProfile(profile.name, MappingProxyType({**profile.settings, "base_url": endpoint}))
            transport = _acquire(profile, profile_key)
            _handles[key] = ProfileClient(profile, profile_key, component, operation, overrides, transport,
                                          endpoint, participant)
        return _handles[key]


def force_api_cache(cache_api_calls, cache_file_name=None):
    """Explicitly configure caching for existing and future transports (e.g. the test runner)."""
    global _forced_cache
    with _lock:
        _forced_cache = cache_api_calls, cache_file_name or config_manager.get("cache_file_name")
        for transport in _distinct_transports():
            if hasattr(transport, "set_api_cache"):
                transport.set_api_cache(*_forced_cache)
