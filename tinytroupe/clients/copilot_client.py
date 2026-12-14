"""Text inference through the GitHub Copilot CLI, independent of Studio."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from pydantic import BaseModel

from tinytroupe import config_manager, utils
from tinytroupe.model_profiles import ModelRequestError
from .openai_client import LLMCacheBase
from .request_policy import model_call_slot


def _prompt(messages, response_format):
    """Serialize role boundaries as data: the CLI accepts one prompt, not chat messages."""
    if not messages or any(not isinstance(m.get("content"), str) for m in messages):
        raise ValueError("The Copilot backend requires text messages; image input is not supported.")
    instruction = ("Return only the next assistant message in the following TinyTroupe conversation. "
                   "Honor the supplied roles in order. Do not use tools.")
    if isinstance(response_format, type) and issubclass(response_format, BaseModel):
        instruction += "\nReturn only JSON matching this schema:\n" + json.dumps(response_format.model_json_schema())
    elif response_format == {"type": "json_object"}:
        instruction += "\nReturn only a JSON object."
    elif response_format not in (None, {"type": "text"}):
        raise ValueError("Copilot supports plain text, json_object and Pydantic response models.")
    return instruction + "\n\n" + json.dumps(messages, ensure_ascii=False)


def _parse_events(output, model):
    """Accept only a completed, tool-free reply attributed to the requested Copilot model."""
    reply = None
    completed = False
    usage = {}
    for line in output.splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            raise ValueError("Invalid Copilot CLI JSON events. Check the installed CLI version.") from None
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            raise ValueError("Malformed Copilot CLI event.")
        kind, data = event["type"], event.get("data", {})
        if not isinstance(data, dict):
            raise ValueError("Malformed Copilot CLI event data.")
        if kind.startswith("tool.execution") or data.get("toolRequests"):
            raise RuntimeError("Copilot requested a tool during a text-only inference call.")
        if kind == "session.error":
            raise RuntimeError("Copilot reported a session error. Check CLI authentication and model access.")
        if kind in ("assistant.message", "model.call_start", "model.call_final_result"):
            if (data.get("model") != model or data.get("isByok")
                    or (kind == "assistant.message" and data.get("providerId") != "copilot")):
                raise RuntimeError("Copilot did not confirm the requested model and provider.")
            if kind == "assistant.message" and data.get("phase") in (None, "final_answer"):
                reply = data.get("content")
        if kind == "session.usage_checkpoint":
            for entry in data.get("providerModelMetrics", []):
                if entry["modelId"] == model:
                    usage = entry["metrics"].get("usage", {})
        if kind == "result":
            completed = event.get("exitCode") == 0
    if not completed or not isinstance(reply, str) or not reply.strip():
        raise RuntimeError("No completed, model-attributed answer in Copilot CLI output.")
    return reply, usage


def _invoke(prompt, model, effort, timeout):
    """Use stdin rather than process arguments for potentially large, private histories."""
    executable = shutil.which("copilot")
    if not executable:
        raise RuntimeError("Install GitHub Copilot CLI and put 'copilot' on PATH to use API_TYPE=copilot.")
    args = [executable, "--model", model, "--output-format", "json",
            "--available-tools", "", "--disable-builtin-mcps", "--no-custom-instructions",
            "--no-ask-user", "--no-auto-update", "--sync-session=off"]
    if effort is not None:
        args.extend(["--reasoning-effort", effort])
    # Do not inherit provider overrides, project hooks, plugins, or an existing session.
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("COPILOT_") or k == "COPILOT_GITHUB_TOKEN"}
    with tempfile.TemporaryDirectory() as folder:
        env.update(COPILOT_HOME=str(Path(folder) / ".copilot"), COPILOT_PLUGIN_DIR_ONLY="true",
                   COPILOT_ALLOW_ALL="false", COPILOT_AUTO_UPDATE="false")
        try:
            result = subprocess.run(args, input=prompt, cwd=folder, env=env, capture_output=True,
                                    encoding="utf-8", timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            raise TimeoutError("Copilot CLI inference timed out; the request was not replayed.") from None
    if result.returncode:
        # CLI diagnostics can contain private prompts, paths or credentials.
        raise RuntimeError(f"Copilot CLI exited with status {result.returncode}. "
                           "Check CLI version, token authentication, model access and reasoning effort.")
    return _parse_events(result.stdout, model)


class CopilotClient(LLMCacheBase):
    """One isolated Copilot CLI invocation per uncached TinyTroupe request."""

    @config_manager.config_defaults(cache_api_calls="cache_api_calls", cache_file_name="cache_file_name")
    def __init__(self, cache_api_calls=None, cache_file_name=None):
        super().__init__()
        self.reset_cost_stats()
        self.set_api_cache(cache_api_calls, cache_file_name)

    def reset_cost_stats(self):
        with self._cache_lock:
            self._stats = dict(input_tokens=0, output_tokens=0, total_tokens=0, model_calls=0, cached_calls=0)

    def get_cost_stats(self):
        """Report CLI-reported token counts, not a dollar price for Copilot credits."""
        with self._cache_lock:
            return self._stats.copy()

    @config_manager.config_defaults(model="model", timeout="timeout", reasoning_effort="reasoning_effort")
    def send_message(self, current_messages, dedent_messages=True, model=None, temperature=None,
                     max_completion_tokens=None, top_p=None, frequency_penalty=None, presence_penalty=None,
                     stop=None, timeout=None, max_attempts=None, n=1, response_format=None,
                     enable_pydantic_model_return=False, reasoning_effort=None):
        if config_manager.local_only:
            raise ModelRequestError("Local-only policy refuses Copilot CLI inference.")
        if not model or model == "auto" or model.startswith("-"):
            raise ValueError("Set MODEL to an explicit Copilot model ID, not Auto.")
        # Some existing extractors explicitly pass neutral penalties or temperature.
        if (n != 1 or stop is not None or top_p is not None or max_completion_tokens is not None
                or temperature not in (None, 1.0) or presence_penalty not in (None, 0)
                or frequency_penalty not in (None, 0)):
            raise ValueError("Copilot CLI does not expose the requested API sampling or output controls.")
        messages = current_messages
        if dedent_messages:
            messages = [{**m, "content": utils.dedent(m["content"])} if isinstance(m.get("content"), str)
                        else m for m in current_messages]
        prompt = _prompt(messages, response_format)
        key = "copilot:" + hashlib.sha256(json.dumps([model, reasoning_effort, prompt]).encode()).hexdigest()
        self._thread_local.last_cache_key = key
        with self._cache_lock:
            text = self._cached_payload(key)
            if text is not None:
                self._stats["cached_calls"] += 1
        fresh = text is None
        if fresh:
            with model_call_slot(opaque=True):
                text, usage = _invoke(prompt, model, reasoning_effort, timeout)
            with self._cache_lock:
                self._stats["model_calls"] += 1
                for dst, src in (("input_tokens", "inputTokens"), ("output_tokens", "outputTokens")):
                    self._stats[dst] += usage.get(src, 0)
                self._stats["total_tokens"] = self._stats["input_tokens"] + self._stats["output_tokens"]
        parsed = None
        if response_format not in (None, {"type": "text"}):
            text = text.strip()
            if text.startswith("```") and text.endswith("```") and "\n" in text:
                text = text.split("\n", 1)[1][:-3].strip()
            if isinstance(response_format, type):
                parsed = response_format.model_validate_json(text)
            elif not isinstance(json.loads(text), dict):
                raise ValueError("Expected a JSON object from Copilot.")
        if fresh and self.cache_api_calls:
            with self._cache_lock:
                self.api_cache[key] = text
                self._save_cache()
        return parsed if enable_pydantic_model_return and parsed is not None else {"role": "assistant", "content": text}

    def get_embedding(self, text, model=None):
        raise NotImplementedError("Copilot CLI does not provide embeddings.")
