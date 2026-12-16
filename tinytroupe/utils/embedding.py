"""LlamaIndex embeddings through the same configured transport as direct calls."""

import asyncio
import hashlib
import json
import os

from llama_index.core.base.embeddings.base import BaseEmbedding


class ProfileEmbedding(BaseEmbedding):
    """Resolve lazily: importing TinyTroupe never needs embedding credentials."""

    component: str | None = None
    profile_name: str | None = None
    identity: str | None = None

    @classmethod
    def for_component(cls, component):
        from tinytroupe import config_manager

        profile = config_manager.resolve_model("embedding", component)
        return cls(component=type(component).__name__, profile_name=profile.name,
                   model_name=profile.model, identity=cls.fingerprint(profile))

    @staticmethod
    def fingerprint(profile):
        """Identity of the vector space, not retry settings or the local profile alias."""
        url = profile.settings.get("base_url")
        if not url and profile.api_type == "azure":
            url = os.getenv("AZURE_OPENAI_ENDPOINT")
        if not url and profile.api_type == "openai":
            url = os.getenv("OPENAI_BASE_URL")
        identity = (profile.api_type, profile.model, url)
        return hashlib.sha256(json.dumps(identity).encode()).hexdigest()

    def _get_text_embedding(self, text):
        from tinytroupe import config_manager
        from tinytroupe.clients import client

        overrides = {"embedding": self.profile_name} if self.profile_name else None
        profile = config_manager.resolve_model("embedding", self.component, overrides)
        if self.identity and self.fingerprint(profile) != self.identity:
            raise ValueError("The embedding model changed. Rebuild the document index before using it.")
        return client(component=self.component, operation="embedding", overrides=overrides).get_embedding(text)

    def _get_query_embedding(self, query):
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query):
        return await asyncio.to_thread(self._get_text_embedding, query)
