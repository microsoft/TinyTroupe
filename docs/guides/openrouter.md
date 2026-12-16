# Use OpenRouter with TinyTroupe

Use one [OpenRouter API key](https://openrouter.ai/keys) to select models from
different providers. Set `OPENROUTER_API_KEY` in the environment where you run
TinyTroupe. Do not put the key in `config.ini`. You do not need an OpenAI or
Azure key.

Put this in `config.ini` in the process's working directory (the study directory
for a Studio run). Restart the Python process or notebook kernel after switching backends.

```ini
[Models]
TEXT=router-chat
EMBEDDING=router-embeddings

[Model:router-chat]
API_TYPE=openrouter
MODEL=qwen/qwen3-30b-a3b-instruct-2507
MAX_COMPLETION_TOKENS=4096

[Model:router-embeddings]
API_TYPE=openrouter
MODEL=openai/text-embedding-3-small
```

Use full model IDs from
the [OpenRouter catalog](https://openrouter.ai/models), not Ollama tags or
Azure deployment names. Text also handles analysis unless assigned otherwise.
For images, assign `VISION` to a profile that supports image input. For
semantic memory, choose an [embedding model](https://openrouter.ai/api/v1/embeddings/models);
if you do not intend to embed documents, use `EMBEDDING=` instead.
See [model profiles](model-profiles.md) for component assignments.

Chat and embeddings go to `https://openrouter.ai/api/v1`, including embeddings
used by TinyTroupe's document index. Requests leave your machine and may be
billed by OpenRouter; check the selected model's price and data policy before
sending study material. TinyTroupe does not substitute direct OpenAI requests.

For person generation or rating extraction, choose a model with JSON or
structured-output support. TinyTroupe asks OpenRouter to route structured
requests only to providers that support the requested parameters.
`MAX_COMPLETION_TOKENS` is sent as `max_tokens`: pick an output budget supported
by the selected model. It is not the context-window size.
