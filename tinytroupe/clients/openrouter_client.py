"""OpenRouter chat completions and embeddings via the OpenAI-compatible API."""

import os

from tinytroupe import config_manager
from .openai_client import OpenAIClient


OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def openrouter_api_key() -> str:
    """Never fall back to a direct OpenAI credential for a routed request."""
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise ValueError("Set OPENROUTER_API_KEY to use API_TYPE=openrouter.")
    return key


class OpenRouterClient(OpenAIClient):
    """Preserve OpenRouter model IDs and reuse TinyTroupe's SDK request lifecycle."""

    supports_image_generation = False

    def _sdk_connection(self):
        return {"api_key": openrouter_api_key(), "base_url": config_manager.get("base_url") or OPENROUTER_BASE_URL}

    def _chat_parameters(self, params):
        # max_tokens is the portable output limit across routed providers.
        if "max_completion_tokens" in params:
            params["max_tokens"] = params.pop("max_completion_tokens")
        if params.get("n") == 1:
            del params["n"]
        if "response_format" in params:
            # Don't silently route a schema request to a provider that ignores it.
            params["extra_body"] = {"provider": {"require_parameters": True}}
        return params

    def _uses_reasoning_effort(self, model):
        # Direct OpenAI model-family rules do not apply to other vendors' IDs.
        vendor, _, name = model.partition("/")
        return vendor == "openai" and super()._uses_reasoning_effort(name)

    def _count_tokens(self, messages, model):
        # There is no common tokenizer for this catalog. Use returned usage instead.
        return None

