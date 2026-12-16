import json
import logging
import os
import tempfile
import threading
import time

import httpx
import openai
import tiktoken
from openai import APITimeoutError, OpenAI
from openai.types import ImagesResponse
from pydantic import BaseModel

from tinytroupe import config_manager, utils
from tinytroupe.model_profiles import ModelRequestError
from .request_policy import ModelLimitExceeded, completion_reservation, model_call_slot, request_with_retry, reserve_attempt

logger = logging.getLogger("tinytroupe")

###########################################################################
# Base caching class
###########################################################################


class LLMCacheBase:
    """
    Base class providing a JSON-based caching mechanism for LLM API calls.
    Subclasses inherit cache save/load functionality and the set_api_cache method.
    """

    # Synchronize read/merge/replace across transports sharing a cache file in this process.
    _file_lock = threading.RLock()
    _cache_namespace = None

    def __init__(self):
        self._cache_lock = threading.RLock()
        self._thread_local = threading.local()

    def _cached_payload(self, key):
        """Return the stored provider response, or None when caching is off or the key is absent."""
        return self.api_cache.get(key) if self.cache_api_calls else None

    def _save_cache(self):
        """
        Atomically saves UTF-8 JSON, preserving the previous file on failure.
        """
        if self.cache_file_name is None:
            raise ValueError("API cache is not configured; call set_api_cache first.")

        with self._file_lock:
            if self._cache_namespace is None:
                contents = self.api_cache
            else:
                contents = self._read_cache_file()
                contents[self._cache_namespace] = self.api_cache
            self._replace_cache_file(os.path.abspath(self.cache_file_name), contents)

    @staticmethod
    def _replace_cache_file(cache_path, contents):
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=os.path.dirname(cache_path),
                prefix=f".{os.path.basename(cache_path)}.", suffix=".tmp", delete=False,
            ) as f:
                temporary_path = f.name
                json.dump(contents, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary_path, cache_path)
        finally:
            if temporary_path is not None:
                try:
                    os.unlink(temporary_path)
                except FileNotFoundError:
                    pass

    def _load_cache(self):
        contents = self._read_cache_file()
        if self._cache_namespace is None:
            return contents
        entries = contents.get(self._cache_namespace, {})
        if not isinstance(entries, dict):
            raise ValueError(f"Cannot load API cache {self.cache_file_name!r}: invalid profile entries")
        return entries

    def _read_cache_file(self):
        """
        Loads a JSON object; missing files start empty, damaged files raise.
        """
        if os.path.exists(self.cache_file_name):
            try:
                with open(self.cache_file_name, "r", encoding="utf-8") as f:
                    cache = json.load(f)
                if not isinstance(cache, dict):
                    raise ValueError("expected a JSON object")
                return cache
            except ValueError as e:
                raise ValueError(
                    f"Cannot load API cache {self.cache_file_name!r}: {e}. "
                    "Preserve the damaged file and restore a valid cache or choose a new path."
                ) from e
        return {}

    @config_manager.config_defaults(cache_file_name="cache_file_name")
    def set_api_cache(self, cache_api_calls, cache_file_name=None):
        """
        Enables or disables the caching of API calls.

        Args:
        cache_file_name (str): The name of the file to use for caching API calls.

        A failed load disables caching and clears the file target and in-memory
        cache, preventing subsequent saves from overwriting the damaged file.
        Reconfigure only between requests. This does not add inter-process synchronization.
        """
        with self._cache_lock:
            self.cache_api_calls = False
            self.api_cache = {}
            self.cache_file_name = cache_file_name
            if cache_api_calls:
                try:
                    abs_path = os.path.abspath(self.cache_file_name)
                    exists = os.path.exists(abs_path)
                    logger.info(
                        f"API cache file location: {abs_path} (exists: {exists})"
                    )
                    self.api_cache = self._load_cache()
                except BaseException:
                    self.cache_file_name = None
                    raise
                logger.info(
                    f"API cache loaded with {len(self.api_cache)} entries."
                )
                self.cache_api_calls = True

    def _cached_operation(self, key, call, encode, decode, *, output_tokens=None):
        """Cache a non-chat operation without serializing unrelated model invocations."""
        self._thread_local.last_cache_key = key
        with self._cache_lock:
            payload = self._cached_payload(key)
            if payload is not None:
                return decode(payload), True
        result = request_with_retry(call, output_tokens=output_tokens)
        with self._cache_lock:
            if self.cache_api_calls:
                self.api_cache[key] = encode(result)
                self._save_cache()
        return result, False

    def invalidate_last_cache_entry(self):
        """Remove only the most recent entry of this transport on the calling thread."""
        key = getattr(self._thread_local, "last_cache_key", None)
        with self._cache_lock:
            if self.cache_api_calls and key in self.api_cache:
                del self.api_cache[key]
                self._save_cache()
        self._thread_local.last_cache_key = None


###########################################################################
# Client class
###########################################################################


class OpenAIClient(LLMCacheBase):
    """
    A utility class for interacting with the OpenAI API.
    """

    @config_manager.config_defaults(
        cache_api_calls="cache_api_calls",
        cache_file_name="cache_file_name",
    )
    def __init__(
        self,
        cache_api_calls=None,
        cache_file_name=None,
    ) -> None:
        logger.debug("Initializing OpenAIClient")
        super().__init__()
        self._setup_lock = threading.Lock()

        # Initialize cost tracking variables
        self._cost_stats_lock = threading.RLock()
        self._reset_cost_stats()

        self.set_api_cache(cache_api_calls, cache_file_name)

    def _reset_cost_stats(self):
        """
        Resets the cost statistics to zero.
        """
        with self._cost_stats_lock:
            self._input_tokens = 0
            self._output_tokens = 0
            self._total_tokens = 0
            self._model_calls = 0
            self._cached_calls = 0

    def _sdk_connection(self):
        """Return the credentials and endpoint for this OpenAI-compatible backend."""
        return {"api_key": os.getenv("OPENAI_API_KEY"), "base_url": config_manager.get("base_url")}

    @config_manager.config_defaults(timeout="timeout")
    def _setup_from_config(self, timeout=None):
        """
        Sets up the OpenAI API configurations for this client.
        """

        if config_manager.local_only:
            raise ModelRequestError("Local-only policy refuses OpenAI-compatible cloud transports; use loopback Ollama.")

        # On Sept./Oct. 2025 I noticed that the OpenAI library was randomly hanging during requests,
        # and even the timeout was not being enforced. So after nearly going mad, I found out the
        # strategy below to cancel problematic requests.

        # Create httpx client with proper timeouts to prevent hanging
        # This ensures timeouts work at ALL levels: connection, read, write, pool
        with self._setup_lock:
            if not hasattr(self, "client"):
                self.client = self._new_sdk(timeout)

    def _new_sdk(self, timeout):
        connection = self._sdk_connection()
        return self._sdk_class(
            **connection,
            max_retries=0,  # the transport owns retry/backoff
            timeout=timeout,
            http_client=httpx.Client(
                timeout=httpx.Timeout(timeout=timeout, connect=10.0, write=10.0, pool=5.0)
            )
        )

    _sdk_class = OpenAI

    @config_manager.config_defaults(
        model="model",
        temperature="temperature",
        top_p="top_p",
        max_completion_tokens="max_completion_tokens",
        frequency_penalty="frequency_penalty",
        presence_penalty="presence_penalty",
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
        Sends a message to the OpenAI API and returns the response.

        Args:
        current_messages (list): A list of dictionaries representing the conversation history.
        dedent_messages (bool): Whether to dedent the messages before sending them to the API.
        model (str): The ID of the model to use for generating the response.
        temperature (float): Controls the "creativity" of the response. Higher values result in more diverse responses.
        max_completion_tokens (int): The maximum number of tokens (words or punctuation marks) to generate in the response.
        top_p (float): Controls the "quality" of the response. Higher values result in more coherent responses.
        frequency_penalty (float): Controls the "repetition" of the response. Higher values result in less repetition.
        presence_penalty (float): Controls the "diversity" of the response. Higher values result in more diverse responses.
        stop (str): A string that, if encountered in the generated response, will cause the generation to stop.
        max_attempts (int): The maximum number of attempts to make before giving up on generating a response.
        timeout (int): The maximum number of seconds to wait for a response from the API.
        waiting_time (int): The number of seconds to wait between requests.
        exponential_backoff_factor (int): The factor by which to increase the waiting time between requests.
        n (int): The number of completions to generate.
        response_format: The format of the response, if any.
        echo (bool): Whether to echo the input message in the response.
        enable_pydantic_model_return (bool): Whether to enable Pydantic model return instead of dict when possible.

        Returns:
        A dictionary representing the generated response.
        """

        from tinytroupe.clients import (  # avoid circular import
            InvalidRequestError,
            NonTerminalError,
        )

        # setup the OpenAI configurations for this client.
        self._setup_from_config()

        # dedent the messages (field 'content' only) if needed (using textwrap)
        # Skip messages whose content is a list (multimodal content arrays).
        if dedent_messages:
            for message in current_messages:
                if "content" in message and isinstance(message["content"], str):
                    message["content"] = utils.dedent(message["content"])

        # We need to adapt the parameters to the API type, so we create a dictionary with them first
        chat_api_params = {
            "model": self._chat_deployment(model),
            "messages": current_messages,
            "temperature": temperature,
            "max_completion_tokens": max_completion_tokens,
            "top_p": top_p,
            "frequency_penalty": frequency_penalty,
            "presence_penalty": presence_penalty,
            "stop": stop,
            "timeout": timeout,
            "stream": False,
            "n": n,
        }

        if response_format is not None:
            chat_api_params["response_format"] = response_format

        if self._uses_reasoning_effort(model):
            chat_api_params["reasoning_effort"] = config_manager.get("reasoning_effort")

        # remove any parameter that is None, so we use the API defaults
        chat_api_params = self._chat_parameters({k: v for k, v in chat_api_params.items() if v is not None})

        i = 0
        while i < max_attempts:
            try:
                i += 1

                if logger.isEnabledFor(logging.DEBUG):
                    logger.debug(
                        f"Sending messages to OpenAI API. Token count={self._count_tokens(current_messages, model)}."
                    )

                start_time = time.monotonic()
                logger.debug(
                    f"Calling model with client class {self.__class__.__name__}."
                )

                ###############################################################
                # call the model, either from the cache or from the API
                ###############################################################
                cache_api_params = chat_api_params.copy()
                if isinstance(response_format, type) and issubclass(response_format, BaseModel):
                    # Both the format identity and its prompt-bearing schema affect the request.
                    cache_api_params["response_format"] = (
                        response_format,
                        response_format.model_json_schema(),
                    )
                cache_key = str((model, cache_api_params))
                self._thread_local.last_cache_key = cache_key  # per-thread tracking

                pre_cached_response = self._get_cached_response(cache_key)

                should_wait_before_call = (
                    waiting_time > 0 and pre_cached_response is None
                )

                if should_wait_before_call:
                    reserve_attempt(completion_reservation(max_completion_tokens, n), check_only=True)
                    logger.info(
                        f"Waiting {waiting_time} seconds before next API request (to avoid throttling)..."
                    )
                    time.sleep(waiting_time)

                with model_call_slot(reserve_on_entry=False) as reserve:
                    cached_response = (
                        pre_cached_response if pre_cached_response is not None else self._get_cached_response(cache_key)
                    )
                    if cached_response is not None:
                        response = cached_response
                    else:
                        reserve(completion_reservation(max_completion_tokens, n))
                        response = self._raw_model_call(model, chat_api_params)
                        if self.cache_api_calls:
                            with self._cache_lock:
                                existing = self.api_cache.get(cache_key)
                                if existing is None:
                                    cacheable_response = self._to_cacheable_format(response)
                                    if cacheable_response is not None:
                                        self.api_cache[cache_key] = cacheable_response
                                        self._save_cache()
                                else:
                                    response = self._from_cached_format(existing) or response

                    raw_message = self._raw_model_response_extractor(response)
                    self._update_cost_stats(response, cached_response is not None)

                logger.debug(f"Got response from API: {response}")
                end_time = time.monotonic()
                logger.debug(
                    f"Got response in {end_time - start_time:.2f} seconds after {i} attempts."
                )

                if enable_pydantic_model_return:
                    return utils.to_pydantic_or_sanitized_dict(
                        raw_message,
                        model=response_format,
                    )
                else:
                    return utils.sanitize_dict(raw_message)

            except ModelLimitExceeded:
                raise
            except InvalidRequestError as e:
                logger.error(f"[{i}] Invalid request error, won't retry: {e}")

                # there's no point in retrying if the request is invalid
                # so we return None right away
                return None

            except openai.BadRequestError as e:
                logger.error(f"[{i}] Invalid request error, won't retry: {e}")

                # there's no point in retrying if the request is invalid
                # so we return None right away
                return None

            except openai.RateLimitError:
                logger.warning(
                    f"[{i}] Rate limit error, waiting a bit and trying again."
                )

            except NonTerminalError as e:
                logger.error(f"[{i}] Non-terminal error: {e}")

            except APITimeoutError as e:
                logger.error(f"[{i}] API Timeout error: {e}")
                continue  # transport timeouts retry with the existing delay

            except Exception as e:
                logger.error(f"[{i}] {type(e).__name__} Error: {e}")

            # The next attempt (if any) waits once, outside the process-wide slot.
            waiting_time *= exponential_backoff_factor

        logger.error(f"Failed to get response after {max_attempts} attempts.")
        return None

    def _chat_deployment(self, model: str) -> str:
        """Return the wire request's model name, which Azure may override."""
        return model

    def _chat_parameters(self, params):
        """Adapt the wire parameters before cache lookup and retries."""
        return params

    def _raw_model_call(self, model, chat_api_params):
        """
        Calls the OpenAI API with the given parameters. Subclasses should
        override this method to implement their own API calls.
        Adapt a local copy so retries retain the original cache parameters.
        """
        chat_api_params = chat_api_params.copy()
        # adjust parameters depending on the model
        if self._uses_reasoning_effort(model):
            # These endpoints accept effort rather than sampling controls.
            for parameter in (
                "stream", "temperature", "top_p", "frequency_penalty", "presence_penalty"
            ):
                chat_api_params.pop(parameter, None)

            chat_api_params.setdefault(
                "reasoning_effort", config_manager.get("reasoning_effort")
            )

        # gpt-5 only supports temperature=1.0 (default), so remove temperature param if not default
        if "gpt-5" in model and "temperature" in chat_api_params:
            if chat_api_params["temperature"] != 1.0:
                logger.warning(
                    f"gpt-5 only supports temperature=1.0, removing custom temperature={chat_api_params['temperature']}"
                )
                del chat_api_params["temperature"]

        # To make the log cleaner, we remove the messages from the logged parameters
        logged_params = {k: v for k, v in chat_api_params.items() if k != "messages"}

        if "response_format" in chat_api_params:
            # to enforce the response format via pydantic, we need to use a different method

            if "stream" in chat_api_params:
                del chat_api_params["stream"]

            logger.debug(
                f"Calling LLM model (using .parse too) with these parameters: {logged_params}. Not showing 'messages' parameter."
            )
            # complete message
            logger.debug(
                f"   --> Complete messages sent to LLM: {chat_api_params['messages']}"
            )

            result_message = self.client.beta.chat.completions.parse(**chat_api_params)

            return result_message

        else:
            logger.debug(
                f"Calling LLM model with these parameters: {logged_params}. Not showing 'messages' parameter."
            )
            return self.client.chat.completions.create(**chat_api_params)

    def _uses_reasoning_effort(self, model):
        """Identify endpoint parameter support, independently of model selection."""
        return "o1" in model or "o3" in model or model.startswith("gpt-6")

    def _raw_model_response_extractor(self, response):
        """
        Extracts the response from the API response. Subclasses should
        override this method to implement their own response extraction.
        """
        return response.choices[0].message.to_dict()

    def _to_cacheable_format(self, response):
        """
        Converts an API response to a dictionary format suitable for JSON caching.
        This is necessary because some response types (like ParsedChatCompletion
        with generic types) are not directly JSON serializable.
        """
        try:
            # Try model_dump() first (Pydantic v2)
            if hasattr(response, "model_dump"):
                return response.model_dump()
            # Fall back to dict() for older Pydantic models
            elif hasattr(response, "dict"):
                return response.dict()
            # If it's already a dict, return as-is
            elif isinstance(response, dict):
                return response
            else:
                # Last resort: try to convert to dict
                return dict(response)
        except Exception as e:
            logger.warning(f"Could not convert response to cacheable format: {e}")
            # Return None to indicate caching should be skipped
            return None

    def _from_cached_format(self, cached_dict):
        """
        Reconstructs a ChatCompletion object from a cached dictionary.
        We use the base ChatCompletion class (not ParsedChatCompletion) to avoid
        issues with generic type parameters that are not directly JSON serializable.
        """
        from openai.types.chat import ChatCompletion
        try:
            return ChatCompletion.model_validate(cached_dict)
        except Exception as e:
            logger.warning(f"Could not reconstruct response from cache: {e}")
            return None

    def _get_cached_response(self, cache_key):
        with self._cache_lock:
            cached_dict = self._cached_payload(cache_key)
            if cached_dict is None:
                return None
            logger.info("API cache hit — returning cached LLM response.")
            # Reconstruct the ChatCompletion object from the cached dict
            return self._from_cached_format(cached_dict)

    def _count_tokens(self, messages: list, model: str):
        """
        Count the number of OpenAI tokens in a list of messages using tiktoken.

        Adapted from https://github.com/openai/openai-cookbook/blob/main/examples/How_to_count_tokens_with_tiktoken.ipynb

        Args:
        messages (list): A list of dictionaries representing the conversation history.
        model (str): The name of the model to use for encoding the string.
        """
        try:
            try:
                encoding = tiktoken.encoding_for_model(model)
            except KeyError:
                fallback = "o200k_base" if "gpt-6" in model else "cl100k_base"
                logger.debug("Estimating token count for %s with %s.", model, fallback)
                encoding = tiktoken.get_encoding(fallback)

            if (
                model
                in {
                    "gpt-3.5-turbo-0613",
                    "gpt-3.5-turbo-16k-0613",
                    "gpt-4-0314",
                    "gpt-4-32k-0314",
                    "gpt-4-0613",
                    "gpt-4-32k-0613",
                }
                or self._uses_reasoning_effort(model)
            ):  # Message framing is an estimate; provider usage is authoritative.
                tokens_per_message = 3
                tokens_per_name = 1
            elif model == "gpt-3.5-turbo-0301":
                tokens_per_message = (
                    4  # every message follows <|start|>{role/name}\n{content}<|end|>\n
                )
                tokens_per_name = -1  # if there's a name, the role is omitted
            elif "gpt-3.5-turbo" in model:
                logger.debug(
                    "Token count: gpt-3.5-turbo may update over time. Returning num tokens assuming gpt-3.5-turbo-0613."
                )
                return self._count_tokens(messages, model="gpt-3.5-turbo-0613")
            elif ("gpt-4" in model) or ("ppo" in model):
                logger.debug(
                    "Token count: gpt-4 may update over time. Returning num tokens assuming gpt-4-0613."
                )
                return self._count_tokens(messages, model="gpt-4-0613")
            elif "gpt-5" in model or model.startswith("gpt-6"):
                logger.debug(
                    "Token count: estimating GPT-5/6 chat overhead using GPT-4's format."
                )
                return self._count_tokens(messages, model="gpt-4-0613")
            else:
                raise NotImplementedError(
                    f"""_count_tokens() is not implemented for model {model}. See https://github.com/openai/openai-python/blob/main/chatml.md for information on how messages are converted to tokens."""
                )

            num_tokens = 0
            for message in messages:
                num_tokens += tokens_per_message
                for key, value in message.items():
                    if isinstance(value, list):
                        # Multimodal content array: count only text parts
                        for part in value:
                            if isinstance(part, dict) and part.get("type") == "text":
                                num_tokens += len(encoding.encode(part.get("text", "")))
                            # Image parts contribute tokens too, but their exact count
                            # depends on resolution and detail; we skip them here to avoid
                            # over-counting.  OpenAI server-side billing is authoritative.
                    elif isinstance(value, str):
                        num_tokens += len(encoding.encode(value))
                    if key == "name":
                        num_tokens += tokens_per_name
            num_tokens += 3  # every reply is primed with <|start|>assistant<|message|>
            return num_tokens

        except Exception as e:
            logger.error(f"Error counting tokens: {e}")
            return None

    @config_manager.config_defaults(model="model")
    def get_embedding(self, text, model=None):
        """
        Gets the embedding of the given text using the specified model.

        Args:
        text (str): The text to embed.
        model (str): The name of the model to use for embedding the text.

        Returns:
        The embedding of the text.
        """
        from openai.types import CreateEmbeddingResponse
        self._setup_from_config()
        response, cached = self._cached_operation(
            json.dumps(["embedding", model, text]), lambda: self._raw_embedding_model_call(text, model),
            lambda value: value.model_dump(), CreateEmbeddingResponse.model_validate, output_tokens=0,
        )
        self._update_cost_stats(response, cached)
        return self._raw_embedding_model_response_extractor(response)

    def _raw_embedding_model_call(self, text, model):
        """
        Calls the OpenAI API to get the embedding of the given text. Subclasses should
        override this method to implement their own API calls.
        """
        return self.client.embeddings.create(input=[text], model=model)

    supports_image_generation = True

    @config_manager.config_defaults(model="model", timeout="timeout")
    def generate_image(self, prompt, model=None, timeout=None, **options):
        """Return the SDK's ImagesResponse from the Images API, never from chat completions."""
        if not self.supports_image_generation:
            raise NotImplementedError(f"{type(self).__name__} does not support image generation.")
        self._setup_from_config()
        response, cached = self._cached_operation(
            json.dumps(["image_generation", model, prompt, options], sort_keys=True),
            lambda: self.client.images.generate(model=model, prompt=prompt, timeout=timeout, **options),
            lambda value: value.model_dump(), ImagesResponse.model_validate,
        )
        self._update_cost_stats(response, cached)
        return response

    def _raw_embedding_model_response_extractor(self, response):
        """
        Extracts the embedding from the API response. Subclasses should
        override this method to implement their own response extraction.
        """
        return response.data[0].embedding

    def _update_cost_stats(self, response, was_cached):
        """
        Updates the cost statistics based on the API response.

        Args:
            response: The response object from the API.
            was_cached (bool): Whether this response came from cache.
        """
        with self._cost_stats_lock:
            if was_cached:
                self._cached_calls += 1
            else:
                self._model_calls += 1

            # Extract token usage from response if available
            if hasattr(response, "usage") and response.usage is not None:
                usage = response.usage
                if hasattr(usage, "prompt_tokens") and usage.prompt_tokens is not None:
                    self._input_tokens += usage.prompt_tokens
                if hasattr(usage, "completion_tokens") and usage.completion_tokens is not None:
                    self._output_tokens += usage.completion_tokens
                if hasattr(usage, "total_tokens") and usage.total_tokens is not None:
                    self._total_tokens += usage.total_tokens

                # Log the latest values in debug mode
                logger.debug(
                    f"Cost stats updated - Input tokens: {usage.prompt_tokens if hasattr(usage, 'prompt_tokens') else 0}, "
                    f"Output tokens: {usage.completion_tokens if hasattr(usage, 'completion_tokens') else 0}, "
                    f"Total tokens: {usage.total_tokens if hasattr(usage, 'total_tokens') else 0}, "
                    f"Cached: {was_cached}"
                )

    def get_cost_stats(self):
        """
        Returns the current cost statistics.

        Returns:
            dict: A dictionary containing cost statistics with keys:
                - input_tokens: Number of input/prompt tokens used
                - output_tokens: Number of output/completion tokens used
                - total_tokens: Total number of tokens used
                - model_calls: Number of actual API calls made
                - cached_calls: Number of calls served from cache
        """
        with self._cost_stats_lock:
            return {
                "input_tokens": self._input_tokens,
                "output_tokens": self._output_tokens,
                "total_tokens": self._total_tokens,
                "model_calls": self._model_calls,
                "cached_calls": self._cached_calls,
            }

    def pretty_print_cost_stats(self):
        """
        Pretty prints the cost statistics to the console.
        """
        stats = self.get_cost_stats()
        print("\n" + "=" * 60)
        print("LLM API COST STATISTICS")
        print("=" * 60)
        print(f"Input tokens:         {stats['input_tokens']:,}")
        print(f"Output tokens:        {stats['output_tokens']:,}")
        print(f"Total tokens:         {stats['total_tokens']:,}")
        print(f"Model API calls:      {stats['model_calls']:,}")
        print(f"Cached calls:         {stats['cached_calls']:,}")
        print(f"Total calls:          {stats['model_calls'] + stats['cached_calls']:,}")
        if stats["model_calls"] > 0:
            print(
                f"Avg tokens per call:  {stats['total_tokens'] / stats['model_calls']:.1f}"
            )
        print("=" * 60 + "\n")

    def reset_cost_stats(self):
        """
        Resets the cost statistics. This is the public method that users should call.
        """
        self._reset_cost_stats()
        logger.info("Cost statistics have been reset.")
