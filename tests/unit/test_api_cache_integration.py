"""
Integration tests for the LLM API caching mechanism.

These tests make real API calls to verify the cache is actually working end-to-end.
"""
import json
import os
import pytest
from httpx import Request
from openai import APITimeoutError
from pydantic import BaseModel, ConfigDict, create_model

from tinytroupe.clients import client, force_api_cache
from tinytroupe import config_manager


class TestAPICacheIntegration:
    """Integration tests for API caching with real API calls."""

    @pytest.mark.core
    @pytest.mark.real_llm
    def test_cache_uses_complete_response_schema(self, tmp_path):
        """A changed schema description must miss cache even with the same class name."""
        api_client = type(client().transport)(
            cache_api_calls=True, cache_file_name=str(tmp_path / "schema-cache.json")
        )
        messages = [{"role": "user", "content": "Return the word requested by the response schema."}]
        formats = [
            create_model(
                "CacheSchemaProbe",
                __doc__=f"Set value to exactly the word {word}.",
                value=(str, ...),
            )
            for word in ("north", "south", "north")
        ]
        assert str(formats[0]) == str(formats[1])
        assert formats[0].model_json_schema() != formats[1].model_json_schema()
        for response_format, expected in zip(formats, ("north", "south", "north")):
            response = api_client.send_message(messages, response_format=response_format)
            assert response["parsed"]["value"] == expected
        assert len(api_client.api_cache) == 2
        assert api_client._cached_calls == 1

    @pytest.mark.core
    @pytest.mark.real_llm
    def test_cache_preserves_response_format_identity(self, tmp_path):
        """Different format names must miss cache even when their schemas match."""
        api_client = type(client().transport)(
            cache_api_calls=True, cache_file_name=str(tmp_path / "format-name-cache.json")
        )
        messages = [{"role": "user", "content": "Return the word requested by the response schema."}]
        formats = [
            create_model(
                name,
                __config__=ConfigDict(title="SharedSchemaTitle"),
                __doc__="Set value to exactly the word north.",
                value=(str, ...),
            )
            for name in ("FirstSchemaProbe", "SecondSchemaProbe", "FirstSchemaProbe")
        ]
        assert str(formats[0]) != str(formats[1])
        assert formats[0].model_json_schema() == formats[1].model_json_schema()
        for response_format in formats:
            response = api_client.send_message(messages, response_format=response_format)
            assert response["parsed"]["value"] == "north"
        assert len(api_client.api_cache) == 2
        assert api_client._cached_calls == 1

    @pytest.mark.core
    @pytest.mark.real_llm
    def test_cache_reuses_response_after_transport_timeout(self, tmp_path, monkeypatch):
        """A real successful retry must remain reusable by the original caller."""
        api_client = type(client().transport)(
            cache_api_calls=True, cache_file_name=str(tmp_path / "timeout-cache.json")
        )
        api_client._setup_from_config()
        endpoint_type = type(api_client.client.beta.chat.completions)
        original_parse = endpoint_type.parse
        attempts = 0

        def timeout_once(endpoint, **parameters):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise APITimeoutError(
                    request=Request("POST", "https://example.invalid/chat/completions")
                )
            return original_parse(endpoint, **parameters)

        monkeypatch.setattr(endpoint_type, "parse", timeout_once)
        response_format = create_model(
            "TimeoutSchemaProbe",
            __doc__="Set value to exactly the word north.",
            value=(str, ...),
        )
        messages = [{"role": "user", "content": "Return the word requested by the response schema."}]
        for _ in range(2):
            response = api_client.send_message(
                messages, response_format=response_format, max_attempts=2, waiting_time=0
            )
            assert response["parsed"]["value"] == "north"
        assert attempts == 2
        assert len(api_client.api_cache) == 1
        assert api_client._cached_calls == 1

    @pytest.mark.real_llm
    def test_cache_with_default_config(self):
        """Test caching behavior using default config settings."""
        api_client = client()
        cache_file_name = config_manager.get("cache_file_name")
        cache_path = os.path.abspath(cache_file_name)
        
        print(f"\n=== Cache file: {cache_file_name}")
        print(f"=== Full path: {cache_path}")
        print(f"=== Current working directory: {os.getcwd()}")
        print(f"=== Client cache_api_calls: {api_client.cache_api_calls}")
        print(f"=== Client cache_file_name: {api_client.cache_file_name}")
        
        # Make a simple API call
        messages = [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Say 'integration cache test' and nothing else."}
        ]
        
        file_existed_before = os.path.exists(cache_path)
        cache_size_before = os.path.getsize(cache_path) if file_existed_before else 0
        print(f"=== Cache file exists BEFORE call: {file_existed_before}")
        print(f"=== Cache file size BEFORE call: {cache_size_before} bytes")
        
        response = api_client.send_message(messages)
        
        file_exists_after = os.path.exists(cache_path)
        cache_size_after = os.path.getsize(cache_path) if file_exists_after else 0
        print(f"=== Response received: {response is not None}")
        print(f"=== Cache file exists AFTER call: {file_exists_after}")
        print(f"=== Cache file size AFTER call: {cache_size_after} bytes")
        
        # If caching is enabled, verify cache file exists and has content
        if api_client.cache_api_calls:
            assert file_exists_after, f"Cache file should exist at {cache_path}"
            assert cache_size_after > 0, "Cache file should not be empty"
            
            # Verify cache file is valid JSON
            with open(cache_path, "r", encoding="utf-8") as f:
                cache_data = json.load(f)
            
            print(f"=== Cache entries: {len(cache_data)}")
            assert len(cache_data) >= 1, "Cache should have at least one entry"
        else:
            print("=== Caching is disabled - use --use_cache flag to enable")

    @pytest.mark.real_llm
    def test_cache_with_response_format_pydantic(self):
        """
        Test caching with response_format (Pydantic structured output).
        
        This specifically tests the case where ParsedChatCompletion[T] is returned,
        which requires special handling for JSON serialization due to generic type parameters.
        """
        api_client = client()
        
        if not api_client.cache_api_calls:
            pytest.skip("Caching is disabled - use --use_cache flag to enable")
        
        cache_file_name = config_manager.get("cache_file_name")
        cache_path = os.path.abspath(cache_file_name)
        
        # Define a Pydantic model for structured output
        class SimpleResponse(BaseModel):
            message: str
            number: int
        
        messages = [
            {"role": "system", "content": "You are a helpful assistant that responds in JSON."},
            {"role": "user", "content": "Say hello and pick a number between 1 and 10."}
        ]
        
        print(f"\n=== Testing cache with response_format (Pydantic)")
        cache_size_before = os.path.getsize(cache_path) if os.path.exists(cache_path) else 0
        
        # First call - should hit the API and cache the result
        response1 = api_client.send_message(messages, response_format=SimpleResponse)
        
        assert response1 is not None, "First call should return a response"
        print(f"=== First response: {response1}")
        
        cache_size_after_first = os.path.getsize(cache_path) if os.path.exists(cache_path) else 0
        print(f"=== Cache size before: {cache_size_before}, after first call: {cache_size_after_first}")
        
        # Verify cache file can be loaded (this would fail with non-serializable objects)
        with open(cache_path, "r", encoding="utf-8") as f:
            cache_data = json.load(f)
        print(f"=== Cache successfully loaded with {len(cache_data)} entries")
        
        # Second call with same params - should hit the cache
        response2 = api_client.send_message(messages, response_format=SimpleResponse)
        
        assert response2 is not None, "Second call should return a response from cache"
        print(f"=== Second response (from cache): {response2}")
        
        # Responses should be equivalent - the parsed content is nested under 'parsed' key
        # Response format: {'content': '...', 'parsed': {'message': '...', 'number': ...}, ...}
        assert "parsed" in response1, "Response should have 'parsed' key with structured output"
        assert "parsed" in response2, "Cached response should have 'parsed' key"
        assert response1["parsed"]["message"] == response2["parsed"]["message"], "Messages should match"
        assert response1["parsed"]["number"] == response2["parsed"]["number"], "Numbers should match"
