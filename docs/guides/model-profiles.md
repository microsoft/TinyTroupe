# TinyTroupe 0.10: named model profiles and route checks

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

## Preview routes before authorizing a run

From the directory that will run the study:

```shell
tinytroupe preflight
tinytroupe preflight --config candidate.ini --local-only
```

Inside a Studio study, the default preview reads the study root's `config.ini`,
just like `run`, even from a subfolder. An explicit `--config` path is relative
to the current directory and only changes the preview.

Both print JSON without importing the engine or a provider SDK, checking
credentials, connecting to a provider, or authorizing a run. Inspect `TinyPerson`
(generation), `ActionGenerator` (verification), `ResultsExtractor` (extraction)
and any additional configured component. Each row identifies the operation,
profile/model, route source, packaged versus project assignment, destination
category, and whether it is configured, disabled, unsupported or blocked. For example, an
omitted `EMBEDDING` can still point at the packaged cloud route even when
`TEXT` is local. `VISION` may inherit `TEXT`. The preview describes INI
assignments; instance overrides, model installation and server capabilities
cannot be inferred from them. For private inspection, `--show-destinations`
also prints hosts, ports and Azure deployments, never URL user information,
paths or query strings. Azure embedding deployments are withheld by default.

`preflight --local-only` returns exit status 1 for a blocked route. It does
not change the runtime configuration. To enforce the restriction for Python,
notebooks, direct embeddings and document indexing, set:

```ini
[Models.Requests]
LOCAL_ONLY = True
```

Alternatively `tinytroupe run --allow-model-calls --local-only` tightens the
policy for that run. It cannot weaken the INI setting. The resolver checks
the effective operation, including component/instance overrides, and the
transport rechecks the destination at use. Local-only currently supports only
the built-in Ollama client: loopback HTTP(S), no environment proxy or redirects,
and no explicitly cloud-tagged models. `localhost` connects to `127.0.0.1`
without DNS; use `[::1]` for an IPv6-only service. A LAN server or even an OpenAI profile
pointed at localhost is **not** authorized. This is a restriction on TinyTroupe
model routing, not a network sandbox for arbitrary study Python, document
readers, or the local server. Operate a trusted local-only Ollama server with
cloud disabled and models already installed. Leave unavailable operations blank.

## Bound an authorized run

The study's `config.ini` can hold per-invocation defaults. `tinytroupe preflight`
shows them under `studio` even when **not enforced**. Omit either numeric value
to leave that resource unlimited. With enforcement on, provide at least one
nonnegative integer. Zero prevents new attempts or reservations for that resource.

```ini
[Studio]
ENFORCE_LIMITS = False
MAX_MODEL_CALLS = 100
MAX_OUTPUT_TOKENS = 500000
```

Switch `ENFORCE_LIMITS` to `True` to enforce these values for `tinytroupe run`,
including follow-ups and resumptions. Explicit CLI limits **always** apply;
when both specify a limit the smaller wins. Leaving enforcement off prioritizes
completion. It does not disable `LOCAL_ONLY`, change model retries, authorize
a run or control arbitrary Python, separate interviews or a provider account.
For large studies, estimate cost from a pilot and include extraction, embeddings
and retries. Use provider-side billing controls for a financial ceiling.

Use exactly `[Studio]`, not `[studio]`. Preview the **same overrides** as
the run, for example `tinytroupe preflight --max-model-calls 12`. The `studio`
field describes the configuration; `effective_limits` reports the tighter
limits after flags. A blocked route includes a reason when the provider cannot
count attempts or image generation cannot reserve output tokens. Review the
operations your program actually uses. Preflight describes configured routes;
runtime overrides and registered clients still need dispatch-time checks.

For example, after explicitly approving the program and its profiles:

```shell
tinytroupe run --allow-model-calls --max-model-calls 12 --max-output-tokens 24000
```

These are optional, process-wide allowances for one trusted study and its
joined workers. Generation, verification, extraction and retries share them.
A cache hit consumes neither. Each **uncached attempt** reserves one call and
its full requested output limit (times the number of completions) before
dispatch. Reservations are not refunded on a short reply, timeout or failure.
Choose a realistic per-profile `MAX_COMPLETION_TOKENS` first: a request over
the remaining allowance is rejected rather than silently shortened. Embeddings
reserve a call but no generated text tokens. An output cap refuses image
generation. Copilot CLI and custom transports cannot run under a call or
output cap because their internal requests are unknown.
In Python, `with tinytroupe.clients.model_limits(max_calls=12, max_output_tokens=24000):`
applies the same policy.

Exhaustion stops further attempts. Studio retains the run and its published
turns as partial evidence; an empty stopped run is failed, never completed.
These limits do **not** bound input tokens, provider-side work, wall time or
money. Consult authorized provider pricing separately; an estimate is not a
charge, and unavailable pricing is not zero.

## Check an in-process binding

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

For a support report, share the default preflight JSON after reviewing profile
names/model IDs, the failed operation, exception category and attempt count.
Keep full INIs, endpoint details, HTTP/debug logs, prompts, response caches and
participant checkpoints private. Do not share `--show-destinations` output.

Importing `tinytroupe` does not print your INI. In a notebook, explicitly call
`tinytroupe.utils.pretty_print_config()` for the default text provider, local-only
setting and public generation parameters. This summary excludes arbitrary application
sections, model labels, paths and endpoints. The existing logging configuration
still applies to the host process; treat full console and file logs as private.
