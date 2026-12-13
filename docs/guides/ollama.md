# Ollama Support

TinyTroupe now has experimental Ollama support. Yes, even more experimental than the whole experimental project itself! Could be interesting to try with specialized models, besides any other privacy, security or cost considerations. Have fun experimenting!

>[!NOTE]
> Please note that TinyTroupe is developed primarily following OpenAI models, simply for convinience (i.e., we need to choose a default model family, and OpenAI is the most natural for us). Therefore, it might not work as expected if powered by other models. Furtheremore, advanced API capabilities might be occasionally needed, and those might or might not be supported by the Ollama interface. **So please use Ollama support with caution and only when really needd.**

## Usage Instructions
To get it running, execute the following in your terminal:
```shell
ollama pull gemma3:1b
ollama serve
```

For a local-only study, put the following in the working directory's `config.ini`:
```ini
[Models]
TEXT=local
EMBEDDING=

[Model:local]
API_TYPE=ollama
MODEL=gemma3:1b
BASE_URL=http://localhost:11434/v1
NUM_CTX=65536
```

The blank `EMBEDDING` is deliberate: it disables the packaged OpenAI embedding
route. Do not enable vector-based features without an explicitly approved
embedding profile. No OpenAI key is needed to select this local profile.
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
Always validate the result: an interrupted generation can still be incomplete.

The returned message includes `finish_reason` when Ollama supplies it.
`length` indicates a generation limit; `stop` indicates normal termination,
not that the content passed validation. At INFO level, the client logs the
reason and available prompt/completion token counts before the caller parses
the content. Cache hits are labeled separately.

## Acknowledgments
Thanks to user https://github.com/P3GLEG for sending the initial Ollama support PR.
