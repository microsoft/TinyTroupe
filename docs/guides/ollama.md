# Ollama support in TinyTroupe 0.10.0rc1

Ollama support is experimental. Choose a model that supports the operations
and response formats your study needs. A successful route check does not
establish model capability or the validity of simulated behavior.

## Usage Instructions
For local-only inference, disable cloud features when starting the **server**:
```shell
OLLAMA_NO_CLOUD=1 ollama serve
```

With the server running, use a second terminal to obtain the desired model
before the study (`ollama pull gemma3:1b` requires network access).

For a local-only study, put the following in the working directory's `config.ini`:
```ini
[Models]
TEXT=local
EMBEDDING=

[Models.Requests]
LOCAL_ONLY=True

[Model:local]
API_TYPE=ollama
MODEL=gemma3:1b
BASE_URL=http://localhost:11434/v1
NUM_CTX=65536
```

The blank `EMBEDDING` is deliberate: it disables the packaged OpenAI embedding
route. If a cloud route is accidentally inherited or selected later,
`LOCAL_ONLY` refuses it instead of sending the request. To index documents,
assign `EMBEDDING` to a separate Ollama profile naming a locally installed
embedding model. No OpenAI key is needed to select either local profile.
See [model profiles](model-profiles.md) before adding a different provider.

## Context window

TinyTroupe requests `NUM_CTX=65536` by default for Ollama. This is the window
for the **prompt and generated tokens together**, not an output-token cap.
Override it under `[Model:local]` in the working `config.ini` for a smaller model or
less memory. The OpenAI-compatible endpoint may ignore per-request `num_ctx`;
set `OLLAMA_CONTEXT_LENGTH=65536` when **starting the Ollama server**, or
choose a model tag configured with `PARAMETER num_ctx 65536`. Changing a file
does not resize a model already serving a request.

`ollama show MODEL` reports what the model supports. With the model loaded,
use `ollama ps` (against the same `OLLAMA_HOST` as the study) to check the
context actually allocated. Larger contexts use more memory.

## JSON replies and completion diagnostics

The person factory requests JSON objects automatically. For a custom call to
`client().send_message(...)`, pass `response_format={"type": "json_object"}` for
JSON, or supply a chat completions `json_schema` format or a Pydantic model
class to constrain the fields. Omitting the format leaves the output unconstrained.
Dictionary schemas use `jsonschema` 4.18+ and `referencing`; use local definitions
and references, not external schema URLs.
Always validate the result: an interrupted generation can still be incomplete.

The returned message includes `finish_reason` when Ollama supplies it.
`length` indicates a generation limit; `stop` indicates normal termination,
not that the content passed validation. At INFO level, the client logs the
reason and available prompt/completion token counts before the caller parses
the content. Cache hits are labeled separately.

Ollama now validates each chat envelope before caching it. It also checks
requested JSON output and Pydantic results; it does not judge agreement,
refusal or whether a participant takes action. An interrupted or unconfirmed
partial JSON reply can still be returned as a message, but is not cached.
An explicitly requested typed result cannot stand in for truncated output:
the client raises `OllamaTruncationError` for a reported length limit.

A malformed cached entry is removed on use without discarding other entries
or using up a wire attempt. Malformed fresh responses and transient HTTP
failures retry up to `MAX_ATTEMPTS` (including the first request); a terminal
HTTP error or cancellation is not replayed. Exhaustion raises an explicit
error instead of returning `None`. To inspect routes without any request, use
`tinytroupe preflight --local-only`. See [model profiles](model-profiles.md)
for aggregate limits and what local-only does and does not guarantee.

## Acknowledgments
Thanks to user https://github.com/P3GLEG for sending the initial Ollama support PR.
