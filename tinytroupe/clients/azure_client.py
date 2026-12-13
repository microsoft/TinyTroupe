"""Azure OpenAI deployment transport with API key or Entra ID authentication."""

import os

from openai import AzureOpenAI

from tinytroupe import config_manager
from .openai_client import OpenAIClient


class AzureClient(OpenAIClient):
    _sdk_class = AzureOpenAI
    supports_image_generation = False

    def _chat_deployment(self, model: str) -> str:
        """Use the active profile's deployment alias without changing model-specific parameters."""
        if model == config_manager.get("model"):
            return config_manager.get("azure_chat_deployment") or model
        return model

    def _sdk_connection(self):
        connection = {
            "azure_endpoint": config_manager.get("base_url") or os.getenv("AZURE_OPENAI_ENDPOINT"),
            "api_version": config_manager.get("azure_api_version"),
        }
        if api_key := os.getenv("AZURE_OPENAI_KEY"):
            return {**connection, "api_key": api_key}

        from azure.identity import DefaultAzureCredential, get_bearer_token_provider
        return {**connection, "azure_ad_token_provider": get_bearer_token_provider(
            DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default"
        )}

    def _raw_embedding_model_call(self, text, model):
        version = config_manager.get("azure_embedding_model_api_version") or config_manager.get("azure_api_version")
        return self.client.embeddings.create(input=[text], model=model, extra_query={"api-version": version})
