import logging
import json
import time

import requests
from pydantic import BaseModel

from tinytroupe import config_manager, utils
from tinytroupe.clients.openai_client import LLMCacheBase
from .request_policy import model_call_slot

logger = logging.getLogger("tinytroupe")


class OllamaClient(LLMCacheBase):
    """
    A client for interacting with the Ollama API using direct HTTP requests.
    """

    @config_manager.config_defaults(
        cache_api_calls="cache_api_calls", cache_file_name="cache_file_name"
    )
    def __init__(self, cache_api_calls=None, cache_file_name=None) -> None:
        super().__init__()
        logger.debug("Initializing OllamaClient")
        self.base_url = (config_manager.get("base_url") or "http://localhost:11434/v1").rstrip("/")
        self.reset_cost_stats()
        logger.debug(f"base_url set to {self.base_url}")

        # Set up caching via the base class method
        self.set_api_cache(cache_api_calls, cache_file_name)

    def reset_cost_stats(self):
        with self._cache_lock:
            self._stats = dict(input_tokens=0, output_tokens=0, total_tokens=0, model_calls=0, cached_calls=0)

    def get_cost_stats(self):
        with self._cache_lock:
            return self._stats.copy()

    def _record(self, response, cached):
        usage = response.get("usage") or {}
        with self._cache_lock:
            self._stats["cached_calls" if cached else "model_calls"] += 1
            for key, field in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"),
                               ("total_tokens", "total_tokens")):
                self._stats[key] += usage.get(field, 0)

    @config_manager.config_defaults(
        model="model",
        temperature="temperature",
        max_completion_tokens="max_completion_tokens",
        top_p="top_p",
        frequency_penalty="frequency_penalty",
        presence_penalty="presence_penalty",
        num_ctx="num_ctx",
        timeout="timeout",
        max_attempts="max_attempts",
        waiting_time="waiting_time",
        exponential_backoff_factor="exponential_backoff_factor",
        response_format=None,
        echo=None,
    )
    def send_message(
        self,
        current_messages,
        dedent_messages=True,
        model=None,
        temperature=None,
        max_completion_tokens=None,
        top_p=None,
        frequency_penalty=None,
        presence_penalty=None,
        stop=None,
        num_ctx=None,
        timeout=None,
        max_attempts=None,
        waiting_time=None,
        exponential_backoff_factor=None,
        n=1,
        response_format=None,
        enable_pydantic_model_return=False,
        echo=False,
    ):
        """
        Sends a message to the Ollama API and returns the response.
        """

        from tinytroupe.clients import (  # avoid circular import
            InvalidRequestError,
        )

        wire_format = response_format
        if isinstance(response_format, type) and issubclass(response_format, BaseModel):
            wire_format = {
                "type": "json_schema",
                "json_schema": {"name": response_format.__name__, "schema": response_format.model_json_schema()},
            }
        elif response_format is not None and not isinstance(response_format, dict):
            raise TypeError("response_format must be a chat completions format dictionary or a Pydantic model class")

        chat_api_params = {
            "model": model,
            "messages": current_messages,
            "max_tokens": max_completion_tokens,
            "temperature": temperature,
            "top_p": top_p,
            "frequency_penalty": frequency_penalty,
            "presence_penalty": presence_penalty,
            "stop": stop,
            "response_format": wire_format,
            "options": {
                "num_ctx": num_ctx,
            },
            "stream": False,
            "n": n,
        }

        # remove any parameter that is None, so we use the API defaults
        chat_api_params = {k: v for k, v in chat_api_params.items() if v is not None}
        # ... within options too
        chat_api_params["options"] = {
            k: v for k, v in chat_api_params["options"].items() if v is not None
        }

        i = 0
        while i < max_attempts:
            try:
                i += 1

                start_time = time.monotonic()
                logger.debug(f"Sending request to Ollama API. Attempt {i}")

                # Check cache first
                cache_key = str((model, chat_api_params))
                self._thread_local.last_cache_key = cache_key
                with self._cache_lock:
                    response = self._cached_payload(cache_key)
                cached = response is not None
                if not cached:
                    logger.info(
                        f"Waiting {waiting_time} seconds before next API request..."
                    )
                    time.sleep(waiting_time)

                    # Make the API call
                    with model_call_slot():
                        response = self._make_request(
                            "chat/completions", method="POST", json=chat_api_params, timeout=timeout
                        )

                    # Cache the response if caching is enabled
                    if self.cache_api_calls:
                        with self._cache_lock:
                            self.api_cache[cache_key] = response
                            self._save_cache()

                end_time = time.monotonic()
                logger.debug(
                    f"Got response in {end_time - start_time:.2f} seconds after {i} attempts"
                )

                message = self._extract_response(response)
                self._record(response, cached)
                usage = response.get("usage") or {}
                logger.info(
                    "Ollama %s model=%s finish_reason=%s prompt_tokens=%s completion_tokens=%s",
                    "cache hit" if cached else "completion", model, message.get("finish_reason", "unreported"),
                    usage.get("prompt_tokens", "unreported"), usage.get("completion_tokens", "unreported"),
                )
                if enable_pydantic_model_return and isinstance(response_format, type):
                    return response_format.model_validate_json(message["content"])
                return utils.sanitize_dict(message)

            except requests.exceptions.RequestException as e:
                logger.error(f"[{i}] Request error: {e}")
                if "Invalid request" in str(e):
                    raise InvalidRequestError(str(e))

            except Exception as e:
                logger.error(f"[{i}] Error: {e}")

            waiting_time *= exponential_backoff_factor

        logger.error(f"Failed to get response after {max_attempts} attempts")
        return None

    def _make_request(self, endpoint, method="POST", **kwargs):
        """
        Makes a request to the Ollama API.
        """
        url = f"{self.base_url}/{endpoint}"
        logger.debug(f"Making {method} request to {url}")
        logger.debug(f"Request parameters: {kwargs}")

        response = requests.request(method, url, **kwargs)
        response.raise_for_status()

        return response.json()

    @config_manager.config_defaults(model="model", timeout="timeout")
    def get_embedding(self, text, model=None, timeout=None):
        """Use Ollama's OpenAI-compatible embeddings endpoint."""
        response, cached = self._cached_operation(
            json.dumps(["embedding", model, text]),
            lambda: self._make_request("embeddings", json={"model": model, "input": [text]}, timeout=timeout),
            dict, dict,
        )
        self._record(response, cached)
        return response["data"][0]["embedding"]

    def _extract_response(self, response):
        """
        Extracts the relevant information from the API response.
        """
        logger.debug(f"Extracting from response: {response}")
        try:
            choice = response["choices"][0]
            message = {"role": choice["message"]["role"], "content": choice["message"]["content"]}
            if choice.get("finish_reason") is not None:
                message["finish_reason"] = choice["finish_reason"]
            return message
        except (KeyError, IndexError) as e:
            logger.error(f"Error extracting response: {e}")
            logger.error(f"Response structure: {response}")
            raise ValueError("Invalid response format from Ollama")

    def get_models(self):
        """
        Gets the list of available models from Ollama.
        """
        try:
            response = self._make_request("models", method="GET")
            return response.get("models", [])
        except Exception as e:
            logger.error(f"Error getting models: {e}")
            return []

    def _count_tokens(self, messages: list, model: str):
        """
        Count the number of tokens in a list of messages using Ollama's API.

        Args:
            messages (list): A list of dictionaries representing the conversation history.
            model (str): The name of the model to use for encoding the string.

        Returns:
            int or None: The number of tokens in the messages, or None if an error occurs.
        """
        try:
            # Combine all message content into a single string
            combined_text = ""
            for message in messages:
                # Add role/name if present
                if "name" in message:
                    combined_text += f"{message['name']}: "
                if "role" in message:
                    combined_text += f"{message['role']}: "
                # Add message content
                if "content" in message:
                    combined_text += f"{message['content']}\n"

            # Prepare the request payload
            payload = {
                "model": model,
                "input": combined_text,
                "options": {
                    "temperature": 0  # Set to 0 since we only care about token count
                },
            }

            # Make the request to Ollama's API
            temp_url = self.base_url.replace(
                "/v1", ""
            )  # Not sure what happened in their API, complete hack
            response = requests.post(f"{temp_url}/api/embed", json=payload)
            response.raise_for_status()

            # Extract token count from response
            data = response.json()
            token_count = data.get("prompt_eval_count", 0)

            return token_count

        except requests.exceptions.RequestException as e:
            logger.error(f"Error making request to Ollama API: {e}")
            return None
        except Exception as e:
            logger.error(f"Error counting tokens: {e}")
            return None
