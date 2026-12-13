# TinyTroupe 0.9.0: named model profiles

**Breaking change for live programs and notebooks:** `config.ini` no longer
accepts `[OpenAI]`, even when it named Azure, Ollama, OpenRouter or Copilot.
Previously that one section chose a backend for unrelated tasks. Now a
**profile** pairs a provider with one model or deployment and its parameters.
An **assignment** names the profile to use for an operation. Changing the
extractor no longer requires changing every participant.

**Upgrading an existing project?** Start with the
[offline migration skill](../../.agents/skills/migrate-model-config/SKILL.md).
It previews one file, then writes a separate candidate only on request. No
credentials, engine import, network or model calls. In an installed project
open `.agents/skills/migrate-model-config/SKILL.md`; Claude's `troupe` skill,
Copilot and Codex point to the same workflow. To get the skill in an older
kit, follow [Kit installation and updates](studio.md#kit-installation-and-updates).
Saved evidence does not need a conversion: leave run records, publication
inputs and archival notebooks unchanged. Work in a fresh folder for historical
reproduction, or use the skill to replace just an active project's reviewed INI.

| Legacy `[OpenAI]` setting | Where it goes |
|---|---|
| `API_TYPE`, `MODEL`, generation parameters | `[Model:main]`, selected by `[Models] TEXT=main` |
| `VISION_MODEL` / `EMBEDDING_MODEL` | `MODEL` in a same-provider profile assigned to `VISION` / `EMBEDDING` |
| `REASONING_MODEL` | Retired; **not** an implicit verification or extraction model |
| Timeout, retries, backoff, cache | `[Models.Requests]`, optionally overridden per profile |
| `MAX_CONCURRENT_MODEL_CALLS` | `[Models.Requests]` only |
| `MAX_CONTENT_DISPLAY_LENGTH` | `[Simulation]` |

## Choose the provider at the point of use

```ini
[Models]
TEXT = main
EMBEDDING = embeddings

[Model:main]
API_TYPE = openai
MODEL = gpt-6-luna
REASONING_EFFORT = medium

[Model:embeddings]
API_TYPE = openai
MODEL = text-embedding-3-small
```

This mirrors the [packaged defaults](../../tinytroupe/config.ini). Use the
process's **working directory** for project `config.ini`; restart the process
or notebook kernel after editing. Local values overlay packaged ones; omitting
`EMBEDDING` does **not** disable the packaged OpenAI embedding route. For a
local-only, text-only or Copilot-only project, set `EMBEDDING =` explicitly
and avoid features requiring embeddings. See [Ollama](ollama.md),
[Copilot CLI](copilot.md) and [OpenRouter](openrouter.md) for complete routes.
For Azure OpenAI, use `API_TYPE = azure`. For text or vision, put the underlying
model ID in `MODEL` and, if the deployment name differs, set `AZURE_CHAT_DEPLOYMENT`
in that profile. For embeddings, put the deployment name in `MODEL`.
For Azure, `BASE_URL` denotes the bare
resource endpoint, not a deployment request URL. Keep credentials out of all INIs.

| Operation | What happens without a separate assignment |
|---|---|
| `TEXT` | Required; also used for ordinary reasoning and analysis. |
| `VISION` (image input) | Defaults to the effective `TEXT` profile, which must support image input. Set `VISION = vision` and define `[Model:vision]` to change it. |
| `EMBEDDING` | No text fallback. Assign an embedding-capable profile, or explicitly leave the value empty. |
| `IMAGE_GENERATION` (image output) | **No fallback.** To generate images, explicitly define and assign a supported image-generation profile. Do not enable it as part of migration. |

With a separately authorized OpenAI image profile, `client().generate_image(prompt, **options)`
returns the OpenAI SDK image response. The other built-in clients do not send
image-generation requests. Image input and image generation are different operations.

Document indexing and retrieval use the embedding profile, not the participant's
text provider. A saved index can only be reused with the same embedding model
and endpoint. If you change them, or an older index has no recorded identity,
rebuild it from the source documents in the new environment. This is separate
from reading a saved Studio report and may incur embedding costs.

## Change only one component

For example, to use a second configuration of the same text model for
extraction, add the following to the example above. It does not change the
models used for participant replies:

```ini
[Model:analyst]
API_TYPE = openai
MODEL = gpt-6-luna
REASONING_EFFORT = low
TIMEOUT = 240

[ResultsExtractor.Models]
TEXT = analyst
```

The right-hand side is a **profile name**, not a provider or a model ID.
Other consumers include `[TinyPerson.Models]` for participants,
`[ActionGenerator.Models]` for verification/repair and `[TinyPersonFactory.Models]`
for persona generation. Use the exact class name. For consumers that support
instance selection, `model_profiles={"text": "analyst"}` selects a defined
profile for that instance only. Resolution starts at `[Models]`, overlays
class assignments, then instance assignments, then explicit call assignments.
Do not resurrect an older `REASONING_MODEL` as a component assignment: any
such change is a new experimental choice, not a data migration.

For programs that previously called `force_api_type(...)`, assign profiles
instead: a process-wide provider switch would also redirect unrelated model
calls. `client()` now returns a profile-bound client rather than the provider
object itself. Ordinary `send_message` and `get_embedding` calls keep their
names; integrations needing a provider-specific object can use `.transport`.

## Request settings and display

```ini
[Models.Requests]
TIMEOUT = 1200
MAX_ATTEMPTS = 5
WAITING_TIME = 1
EXPONENTIAL_BACKOFF_FACTOR = 5
CACHE_API_CALLS = False
CACHE_FILE_NAME = openai_api_cache.json
MAX_CONCURRENT_MODEL_CALLS = 4

[Simulation]
MAX_CONTENT_DISPLAY_LENGTH = 4000
```

Each profile inherits the request settings unless it overrides that key.
**`MAX_CONCURRENT_MODEL_CALLS` is global only**; it limits the aggregate, not
each provider independently. `TIMEOUT` is a per-attempt request budget in
seconds; it is not a limit on total study time or cost. `[ActionGenerator]
MAX_ATTEMPTS` is separate: it controls action repair, not network retries.
Profiles in one process can share a private cache file; their entries have
separate namespaces. Use separate cache files for concurrent processes.
Output lengths, `NUM_CTX`, `REASONING_EFFORT`, sampling controls and
provider API versions belong in the relevant model profile, **not** in
`[Models.Requests]`. The display limit truncates human-readable output, not
model input. Profile assignment does not imply that a provider supports
every operation or parameter.

## Check before authorizing a run

Inspect the migration skill's parser-only check before importing TinyTroupe
in a separate project. In an already configured engine process, inspect the
effective binding without making a request:

```python
from tinytroupe import config_manager

p = config_manager.resolve_model("text", component="ResultsExtractor")
print(p.name, p.api_type, p.model)
```

Review the provider, endpoint, model/deployment, data that will leave the
machine, number of calls and price for **each** enabled operation. Only then
decide whether to authorize a new run. A kit update, config conversion,
successful resolution or recorded Studio replay is not that authorization.
