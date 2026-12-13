"""LLM translation of presentation text, not simulated speech."""

import json
import threading
from collections import OrderedDict
from dataclasses import replace
from typing import Literal

import httpx
import openai
from pydantic import BaseModel, Field
from requests.exceptions import RequestException

from tinytroupe import config_manager
from tinytroupe.clients import InvalidRequestError, NonTerminalError, client
from tinytroupe.utils.llm import compose_initial_LLM_messages_with_templates
from .pipeline import PresentationOutput, PresentationProcessingError


class TranslationResponse(BaseModel):
    """Distinguish a translation from unchanged or untranslatable text."""

    status: Literal["translated", "unchanged", "untranslatable"]
    source_language: str = Field(
        description="Source language names in English, e.g. French or French and English. "
                    "Use Unidentified language if identification is uncertain."
    )
    text: str


class PresentationTranslator:
    """Translate TALK/THINK for readers; English and translation-only by default.

    Successful responses are memoized in a bounded instance-local cache. Calls
    sharing this instance are serialized to coalesce duplicate requests, without
    holding TinyPerson's display lock. Configure settings between calls.
    """

    _CACHE_LIMIT = 256

    def __init__(self, target_language: str = "English", show_original: bool = False):
        self.target_language = target_language
        self.show_original = show_original
        self._validate_options()
        self._cache = OrderedDict()
        self._lock = threading.Lock()

    def _validate_options(self):
        if not isinstance(self.target_language, str) or not self.target_language.strip():
            raise ValueError("target_language must be a nonblank language name.")
        if type(self.show_original) is not bool:
            raise ValueError("show_original must be a boolean.")

    def process(self, output: PresentationOutput) -> PresentationOutput:
        """Translate eligible text with the configured TinyTroupe model."""
        self._validate_options()
        if output.action_type not in {"TALK", "THINK"} or not output.text.strip():
            return output
        try:
            messages = compose_initial_LLM_messages_with_templates(
                "translator.system.mustache", "translator.user.mustache",
                base_module_folder="presentation",
                rendering_configs={"request": json.dumps({
                    "target_language": self.target_language, "text": output.text,
                }, ensure_ascii=False)},
            )
        except OSError as error:
            raise PresentationProcessingError(type(self).__name__, output, str(error)) from error
        parameters = {key: config_manager.get(key) for key in (
            "model", "temperature", "max_completion_tokens", "top_p",
            "frequency_penalty", "presence_penalty",
        )}
        transport = client()
        key = json.dumps([
            id(transport), messages, parameters,
            {name: config_manager.get(name) for name in (
                "api_type", "base_url", "azure_api_version", "azure_chat_deployment",
                "reasoning_effort", "num_ctx",
            )},
            TranslationResponse.model_json_schema(),
        ], sort_keys=True)
        try:
            with self._lock:
                result = self._cache.get(key)
                if result is None:
                    result = transport.send_message(
                        messages, **parameters, response_format=TranslationResponse,
                        enable_pydantic_model_return=True,
                    )
                    if not isinstance(result, TranslationResponse):
                        raise ValueError("Translation did not return the required structured response.")
                    if result.status == "untranslatable" or not result.text.strip():
                        raise ValueError("The model could not translate this text.")
                    if not result.source_language.strip():
                        raise ValueError("Translation did not identify its source language.")
                    if result.status == "unchanged" and result.text != output.text:
                        raise ValueError("An unchanged response altered the original text.")
                    self._cache[key] = result
                    while len(self._cache) > self._CACHE_LIMIT:
                        self._cache.popitem(last=False)
                self._cache.move_to_end(key)
        except (openai.OpenAIError, httpx.HTTPError, RequestException,
                InvalidRequestError, NonTerminalError, OSError, ValueError) as error:
            raise PresentationProcessingError(type(self).__name__, output, str(error)) from error
        if result.status == "unchanged":
            return output
        return replace(
            output, text=result.text, translation_language=self.target_language,
            source_language=result.source_language.strip(),
            show_original=self.show_original,
        )
