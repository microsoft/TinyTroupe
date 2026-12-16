import logging
import json

import requests
from pydantic import BaseModel

from tinytroupe import config_manager, utils
from tinytroupe.clients.openai_client import LLMCacheBase
from tinytroupe.model_profiles import ModelRequestError, loopback_url, require_local_route
from .request_policy import bounded_requests, completion_reservation, request_with_retry

logger = logging.getLogger("tinytroupe")


class OllamaProtocolError(ModelRequestError):
    """The provider did not return the requested wire format."""


class OllamaTruncationError(ModelRequestError):
    """A partial completion cannot be returned as a validated model."""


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

        # Set up caching via the base class method
        self.set_api_cache(cache_api_calls, cache_file_name)

    def reset_cost_stats(self):
        with self._cache_lock:
            self._stats = dict(input_tokens=0, output_tokens=0, total_tokens=0, model_calls=0, cached_calls=0)

    def get_cost_stats(self):
        with self._cache_lock:
            return self._stats.copy()

    def _record(self, response, cached):
        usage = response.get("usage") if isinstance(response, dict) else None
        with self._cache_lock:
            self._stats["cached_calls" if cached else "model_calls"] += 1
            for key, field in (("input_tokens", "prompt_tokens"), ("output_tokens", "completion_tokens"),
                               ("total_tokens", "total_tokens")):
                tokens = usage.get(field) if isinstance(usage, dict) else None
                if type(tokens) is int and tokens >= 0:
                    self._stats[key] += tokens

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

        wire_format = response_format
        if isinstance(response_format, type) and issubclass(response_format, BaseModel):
            wire_format = {
                "type": "json_schema",
                "json_schema": {"name": response_format.__name__, "schema": response_format.model_json_schema()},
            }
        elif response_format is not None and not isinstance(response_format, dict):
            raise TypeError("response_format must be a chat completions format dictionary or a Pydantic model class")
        validate_schema = None
        if isinstance(response_format, dict) and response_format.get("type") == "json_schema":
            try:
                from jsonschema.exceptions import SchemaError
                from jsonschema.validators import validator_for
                from referencing import Registry
                from referencing.exceptions import Unresolvable
            except ImportError:
                raise ValueError("Ollama JSON Schema dictionaries require jsonschema >= 4.18 and referencing.") from None

            try:
                schema = response_format["json_schema"]["schema"]
                validator_type = validator_for(schema)
                validator_type.check_schema(schema)
            except (KeyError, TypeError, SchemaError):
                raise ValueError("Invalid Ollama response schema.") from None
            validator = validator_type(schema, registry=Registry())  # never fetch external schema references
            def validate_schema(data):
                try:
                    return validator.is_valid(data)
                except Unresolvable:
                    raise ModelRequestError("Ollama response schemas must resolve all references locally.") from None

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

        def validate(response):
            message = self._extract_response(response)
            structured = wire_format and wire_format.get("type") in {"json_object", "json_schema"}
            typed = isinstance(response_format, type) and enable_pydantic_model_return
            if "refusal" in message:
                if typed:
                    raise ModelRequestError("Ollama returned a refusal, not the requested typed result.")
                return message, True
            if message.get("finish_reason") == "length":
                if typed:
                    raise OllamaTruncationError("Ollama reached the token limit before a typed result.")
                return message, False
            if structured:
                try:
                    data = json.loads(message["content"])
                except json.JSONDecodeError as error:
                    # Older servers can omit the finish reason even on truncated JSON.
                    content = message["content"].strip()
                    incomplete = (content.startswith(("{", "[")) and
                                  (error.pos >= len(message["content"].rstrip()) or error.msg.startswith("Unterminated string")))
                    if "finish_reason" not in message and incomplete and not typed:
                        return message, False
                    raise OllamaProtocolError("malformed structured JSON") from None
                if isinstance(response_format, type):
                    try:
                        parsed = response_format.model_validate_json(message["content"])
                    except ValueError:
                        raise OllamaProtocolError("response does not match the requested model") from None
                    if typed:
                        return parsed, True
                elif ((wire_format["type"] == "json_object" and not isinstance(data, dict))
                      or (validate_schema is not None and not validate_schema(data))):
                    raise OllamaProtocolError("response does not match the requested JSON format")
            return message, True

        return self._validated_request(
            str((model, chat_api_params)), "chat/completions", chat_api_params, validate, timeout,
            attempts=max_attempts, delay=waiting_time, backoff=exponential_backoff_factor,
            output_tokens=completion_reservation(max_completion_tokens, n),
        )

    def _validated_request(self, key, endpoint, payload, validate, timeout, **policy):
        """Validate both cache hits and wire replies. Only wire requests consume attempts."""
        from tinytroupe.clients import InvalidRequestError

        profile = config_manager.active_profile_name
        target = f"Ollama {endpoint} profile {profile!r}"
        if config_manager.local_only:
            require_local_route("ollama", self.base_url, payload["model"], endpoint, profile)
        self._thread_local.last_cache_key = key
        with self._cache_lock:
            response = self._cached_payload(key)
            if response is not None or (self.cache_api_calls and self.api_cache.get(key, ...) is None):
                try:
                    result, cacheable = validate(response)
                except (OllamaProtocolError, OllamaTruncationError):
                    cacheable = False
                if cacheable:
                    self._record(response, True)
                    logger.info("Ollama cache hit operation=%s", endpoint)
                    return result
                del self.api_cache[key]
                self._save_cache()
                logger.warning("Discarded invalid Ollama cache entry for %s.", endpoint)

        def fetch():
            response = self._make_request(endpoint, json=payload, timeout=timeout)
            self._record(response, False)
            result, cacheable = validate(response)
            return response, result, cacheable

        try:
            response, result, cacheable = request_with_retry(fetch, retry_errors=(OllamaProtocolError,), **policy)
        except OllamaProtocolError as error:
            attempts = policy.get("attempts") or config_manager.get("max_attempts")
            raise OllamaProtocolError(f"{target} failed after {attempts} attempt(s): {error}.") from None
        except requests.HTTPError as error:
            status = error.response.status_code
            if status in {408, 409, 429} or status >= 500:
                raise ModelRequestError(f"{target} exhausted retries (HTTP {status}).") from None
            raise InvalidRequestError(f"{target} refused the request (HTTP {status}).") from None
        except requests.Timeout:
            raise TimeoutError(f"{target} timed out; request attempts exhausted.") from None
        except requests.RequestException:
            raise ConnectionError(f"{target} connection failed.") from None
        if cacheable and self.cache_api_calls:
            with self._cache_lock:
                self.api_cache[key] = response
                self._save_cache()
        usage = response.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        if endpoint == "chat/completions":
            reason = response["choices"][0].get("finish_reason")
            def token_count(key):
                return usage[key] if type(usage.get(key)) is int else "unreported"

            logger.info("Ollama completion finish_reason=%s prompt_tokens=%s completion_tokens=%s",
                        reason if reason in ("length", "stop", "content_filter", "tool_calls") else "unreported",
                        token_count("prompt_tokens"), token_count("completion_tokens"))
        return result

    def _make_request(self, endpoint, method="POST", **kwargs):
        """
        Makes a request to the Ollama API.
        """
        url = f"{self.base_url}/{endpoint}"
        if config_manager.local_only:
            require_local_route("ollama", url, kwargs.get("json", {}).get("model", ""), endpoint, "Ollama")
            with requests.Session() as session:
                session.trust_env = False
                response = session.request(method, loopback_url(url), allow_redirects=False, **kwargs)
        else:
            if bounded_requests():
                kwargs["allow_redirects"] = False  # a redirected POST would bypass the attempt reservation
            response = requests.request(method, url, **kwargs)
        if 300 <= response.status_code < 400:
            raise requests.HTTPError(response=response)
        response.raise_for_status()
        try:
            return response.json()
        except ValueError:
            raise OllamaProtocolError("response is not JSON") from None

    @config_manager.config_defaults(model="model", timeout="timeout")
    def get_embedding(self, text, model=None, timeout=None):
        """Use Ollama's OpenAI-compatible embeddings endpoint."""
        def validate(response):
            try:
                vector = response["data"][0]["embedding"]
                if isinstance(vector, list) and vector and all(type(v) in (int, float) for v in vector):
                    return vector, True
            except (TypeError, KeyError, IndexError):
                pass
            raise OllamaProtocolError("invalid embeddings envelope")

        return self._validated_request(json.dumps(["embedding", model, text]), "embeddings",
                                       {"model": model, "input": [text]}, validate, timeout, output_tokens=0)

    def _extract_response(self, response):
        """
        Extracts the relevant information from the API response.
        """
        try:
            choice = response["choices"][0]
            payload = choice["message"]
            message = {"role": payload["role"], "content": payload["content"]}
            if isinstance(payload.get("refusal"), str) and payload["refusal"]:
                message["refusal"] = payload["refusal"]
            if message["role"] != "assistant" or not (
                isinstance(message["content"], str) or (message["content"] is None and "refusal" in message)
            ):
                raise OllamaProtocolError("invalid assistant message")
            if choice.get("finish_reason") is not None:
                message["finish_reason"] = choice["finish_reason"]
            return utils.sanitize_dict(message)
        except (TypeError, KeyError, IndexError):
            raise OllamaProtocolError("missing or malformed chat completion envelope") from None

    def get_models(self):
        """
        Gets the list of available models from Ollama.
        """
        try:
            response = self._make_request("models", method="GET")
            return response.get("models", [])
        except requests.RequestException:
            logger.error("Ollama model discovery failed.")
            return []
