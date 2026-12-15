# Runtime configuration

Start with [model profiles](model-profiles.md) to choose which service handles
each operation. OpenAI uses `OPENAI_API_KEY`; Azure's key-based connection uses
`AZURE_OPENAI_KEY` and `AZURE_OPENAI_ENDPOINT`; OpenRouter uses
`OPENROUTER_API_KEY`. Put credentials in the environment, not `config.ini`.
Local providers and recorded Studio replays do not require these keys. Use
available provider content filters; for Azure, see its
[content filtering guidance](https://learn.microsoft.com/en-us/azure/ai-services/openai/concepts/content-filter).

## Caching
Calling LLM APIs can be expensive, thus caching strategies are important to help reduce that cost.
TinyTroupe comes with two such mechanisms: one for the simulation state, another for the LLM calls themselves.


### Caching Simulation State

Imagine you have a scenario with 10 different steps, you've worked hard in 9 steps, and now you are
just tweaking the 10th step. To properly validate your modifications, you need to rerun the whole
simulation of course. However, what's the point in re-executing the first 9, and incur the LLM cost, when you are
already satisfied with them and did not modify them? For situations like this, the module `tinytroupe.control`
provides useful simulation management methods:

  - `control.begin("<CACHE_FILE_NAME>.cache.json")`: begins recording the state changes of a simulation, to be saved to
    the specified file on disk.
  - `control.checkpoint()`: saves the simulation state at this point.
  - `control.end()`: terminates the simulation recording scope that had been started by `control.begin()`.

### Caching LLM API Calls

Set `CACHE_API_CALLS=True` under `[Models.Requests]` in `config.ini`, or
override it in a specific `[Model:name]` with a private `CACHE_FILE_NAME`.

LLM API caching, when enabled, works at a lower and simpler level than simulation state caching. Here, what happens is very straightforward: every LLM call is kept in a map from the input to the generated output; when a new call comes and is identical to a previous one, the cached value is returned.

API caches are UTF-8 JSON objects. Saves write a unique sibling file, flush and
sync it, then atomically replace the destination, so an interrupted write does not
truncate the previous cache. Failed writes leave the previous file intact and
remove the sibling file when cleanup can run; abrupt termination can leave an
unused `.tmp` sibling. This is not a backup or multi-process cache-merging mechanism:
use separate cache paths for independent clients/processes and reconfigure only
between requests.

A missing file starts an empty cache. An existing empty, malformed, non-UTF-8, or
non-object file raises an error instead of silently discarding cached responses.
Failed cache configuration disables caching, clears its in-memory entries, and
removes the client's save target. Preserve the damaged file, restore a verified
JSON object or choose a distinct new path, and call `set_api_cache(True, path)`
successfully before continuing. Starting a new cache can incur fresh API costs
and does not resume a previous simulation population.

## Config.ini

The library reads its packaged configuration, then the `config.ini` in the
working directory. Each model profile pairs `API_TYPE` with `MODEL`; a model
ID alone does not select a provider. See the [profile reference, examples and
upgrade instructions](model-profiles.md).

Key configuration sections include:
- **[Models]**: Operation assignments (`TEXT`, `EMBEDDING`, optional `VISION` and `IMAGE_GENERATION`)
- **[Model:name]**: Provider, model ID or deployment, generation and request parameters
- **[Models.Requests]**: Timeout, retries, backoff, cache and the global concurrency limit
- **[ResultsExtractor.Models]**, etc.: Optional operation assignments for a particular component
- **[Simulation]**: Parallel execution, safety and `MAX_CONTENT_DISPLAY_LENGTH`
- **[Cognition]**: Memory management settings
- **[ActionGenerator]**: External action sampling, quality control, and correction
- **[WebGrounding]**: Webpage destination allowlist and SSRF safeguards
- **[Logging]**: Log level configuration

### External action sampling

TinyPerson separates **choosing what to do** from **expressing or performing it**:

`persona + situation + history -> private distribution -> optional checks -> ActionSampler -> ordinary actions`

By default, the model proposes numbered behavioral instructions with probabilities.
When action verification and distribution checks are enabled, the checker
assesses every alternative before `ActionSampler` makes one external draw.
The actor then realizes only the selected instruction in its own style.
Distributions and draws remain technical records, never thoughts or episodic
history. Regeneration and repair retain the pending choice rather than rerolling.

```ini
[ActionGenerator]
ENABLE_QUALITY_CHECKS=False
ENABLE_ACTION_SAMPLING=True
ENABLE_DISTRIBUTION_CHECKS=True
SAMPLING_SEED=
```

An empty seed uses system entropy; an integer gives agents separate reproducible
streams. Inspect `person.action_generator.action_sampler.last_selection` for
the latest distribution and draw, and `last_distribution_diagnostics` on the
generator for rejected options. Persist records before the next turn if a
complete sampling audit is needed.

Set `ENABLE_ACTION_SAMPLING=False` to opt out before starting a turn. Factual
grounding remains available under the master verification switch. Sampling checkpoints retain the
generator, pending choice and RNG state; use a fresh simulation cache rather than
loading an older checkpoint without that state. Saving a resumable person
specification requires both memory and mental state.

The [action-sampling guide](action-sampling.md) documents the schema,
configuration, three distinct checker mechanisms, bounded failures, serialization,
single-action mode and model-call costs. Model-estimated probabilities and more
diverse answers are not proof of human calibration; see the
[consolidated study](../../studies/luna-migration.md).

### Complete-turn grounding

TinyPerson checks factual turn grounding when both `[ActionGenerator]`
`ENABLE_QUALITY_CHECKS=True` and `ENABLE_GROUNDING_CHECKS=True`. The grounding
subflag defaults to true, but master verification defaults to false. When
enabled, before any action or cognitive-state commitment it checks the complete proposal against the original actor context
and incoming cognitive state. The checker returns typed defects for every
proposal field. A correction can replace only diagnosed string fields; every
other value, including supported opinions, remains unchanged. Corrections are
checked again against the original context, not treated as new simulated events.
Images are supplied as actual image inputs, using the configured vision model.
Inline image bytes are supplied once as image data, not duplicated as base64
text in the checking or repair context; a source pointer links each image to
its original position.

When a factual diagnosis targets the private `reasoning` audit, its repair also
receives literal source-location hints for quoted spans: exact matches and,
where available, nearby original lines. These are lookup aids, not factual
verdicts. Presence does not establish correct attribution, and absence can
reflect escaping or ordinary paraphrase. The complete original evidence remains
authoritative. These hints do not change checking, ordinary action/state repairs,
or selection-only checks, and cannot detect an otherwise missed quotation error.

When enabled, this normally adds **one model call per generated response** (a complete turn,
or one step in single-action mode). Single-action checking preserves the
distinction between private consideration and a delivered answer; it must not
turn THINK into TALK merely to make a false completion claim true. The native
actor prompt follows `enable_multi_action_output`: single-action responses
continue the same turn from committed history and describe state after that
one action, rather than claiming completion of a whole sequence. If regeneration or
direct correction is enabled, it permits at most `MAX_ATTEMPTS` field repairs,
each followed by another check (default: two repairs, at most five additional
calls). With both correction switches disabled it only checks and raises on
rejection. The native client's transport retries and API cache still apply.
`CONTINUE_ON_FAILURE` applies only to soft-quality scoring: grounding exhaustion
raises `tinytroupe.agent.turn_grounding.TurnGroundingError` before commitment,
with `proposed_turn` and `diagnostics` available for inspection. It does not
silently resample through TinyPerson's malformed-response retries.
An unchanged repair raises immediately: repeating the identical check is not
evidence that a rejected proposal was corrected, with or without API caching.
Goal repairs distinguish proposing a next step from completing an active duty.
An unresolved incoming goal remains pending unless explicitly retained elsewhere
in the proposed state; completed, withdrawn or historical-only tasks are not
automatically revived.
Oversized grounded turns are rejected rather than truncated into a different,
unchecked action sequence with a synthesized DONE.
When basic repetition prevention is enabled, repetitive nonterminal actions
also reject the whole turn before commitment, instead of replacing an approved
action with an unchecked DONE. Repeated explicit DONE actions remain valid.

For an unavailable recipient, the actor treats REACH_OUT as an attempt and
ends that turn before dependent TALK or SHOW actions. It waits for a later social
context to confirm accessibility, preserving the interaction as unfinished;
it does not invent an unknown full name or assume delivery succeeded.

Set `ENABLE_GROUNDING_CHECKS=False`, or
`person.action_generator.enable_grounding_checks = False`, to opt out explicitly.
The option is also accepted by the `ActionGenerator` constructor and is retained
in `ActionGenerator` serialization and TinyPerson specifications. Specifications
without generator settings use the configuration default. With action sampling
and master verification enabled, opting out of factual grounding retains the
private selected-choice consistency check. Setting `ENABLE_QUALITY_CHECKS=False`
disables all semantic checks and corrections, including that check, without
disabling schema, probability, action-sequence or sampled-primary-type validation.
The separate `enable_reasoning_step` audit controls an output field, not this
verification switch.

Pending work means explicitly active unfinished incoming work and unresolved
current requirements. Earlier historical requests are not automatically revived.
An obligation retained explicitly in context or attention is not considered
erased just because goals omits it; DONE alone does not preserve it. This is an
output-consistency policy, not a theory of human memory or a requirement to give
particular answers. Model-based checking is fallible: a successful check is not
scientific validation or proof that every semantic defect was detected.

`MAX_CONTENT_DISPLAY_LENGTH` shortens human-readable interaction output, not the
model-visible episodic memory. The selected memory window
(`EPISODIC_MEMORY_FIXED_PREFIX_LENGTH` and `EPISODIC_MEMORY_LOOKBACK_LENGTH`)
retains the full content of its events. Large documents can therefore increase
prompt size and cost. When a middle block actually falls outside this window,
the actor prompt includes an explicit memory-gap notice; a fully retained history
does not carry an omission warning.

The Investment Firm example uses a 100-event lookback for its finite meeting so
the final summary can retain earlier document-based answers. Global memory-window
defaults are unchanged.

Actor system instructions and turn-control cues are sent as plain text, without
an additional JSON-string wrapper. Structured stimulus objects are still encoded
as JSON, with image references resolved into multimodal content when present.
Multi-action turns must contain a nonempty sequence with exactly one final `DONE`.
Incomplete or malformed sequences are rejected before commitment and use the
existing bounded actor retry, rather than silently appending `DONE` and losing a
pending reply. An explicit `DONE` without public speech remains valid; this check
does not force answers or manufacture survey ratings.

Contextual semantic-memory retrieval uses a separate, bounded embedding query.
It includes the current cognitive state and short event previews, not repeated
historical cognitive states. Oversized queries are shortened with a warning to
fit the embedding endpoint; stored memories and the agent's document-reading
prompt remain complete.

Agent prompts also include the current cognitive state: time, location, context,
goals, attention, emotions, relevant semantic memories, and reachable contacts.
Removing a contact from accessibility also removes it from the prompt's social context.

The returned cognitive-state schema explicitly describes the state at the end of
the response's action sequence. An answered question is no longer unfinished work,
while genuinely pending tasks and durable goals remain. Attempting a tool action
does not establish that its external outcome succeeded; actual feedback is required.

After its bounded execution attempts fail, `TinyTool` gives the agent a text-only
failure observation and re-raises the original exception. Successful recovery and
unrecognized actions do not produce failure observations. Partial side effects
are not rolled back; a failure to store the observation is logged without
replacing the original tool error.

Structured response format identities and their schemas, including descriptions,
participate in API cache keys. Cached responses are not reused after a schema
change that retains the same Python class name, or between differently named
formats that share an identical schema.

For document consultation, agents use `LIST_DOCUMENTS`, then put an exact listed
document name in the `CONSULT` action's `content` field and leave `target` empty.
Missing documents produce explicit corrective feedback rather than a successful-read claim.

Models used by default:
- `[Models] TEXT=main` selects `[Model:main] MODEL=gpt-6-luna` for generation, evaluation and analysis.
- `[Models] EMBEDDING=embeddings` selects `[Model:embeddings] MODEL=text-embedding-3-small` for text similarity.

`REASONING_EFFORT=medium` is the shared default for `gpt-6-luna`.
[OpenAI's Luna model reference](https://developers.openai.com/api/docs/models/gpt-6-luna)
lists `none`, `low`, `medium`, `high`, `xhigh` and `max`. Higher effort may
increase latency and token usage; the maintained notebooks use `low` or `medium`.
`TIMEOUT=1200` gives large reasoning requests a
20-minute response-read budget per attempt; a response that arrives sooner
does not wait for that budget. This is not a wall-clock limit for the simulation:
`MAX_ATTEMPTS` and retry delays can extend total execution time. Set `TIMEOUT`
explicitly when a shorter response budget is appropriate.
The vision model also defaults to the main model unless
`VISION` is assigned a profile explicitly. When choosing a different model, select a
reasoning effort supported by its endpoint.

For a custom Azure chat deployment, keep the canonical model ID separate from
the name Azure routes to. For example, in your local `config.ini`:

```ini
[Model:main]
API_TYPE=azure
MODEL=gpt-6-luna
AZURE_CHAT_DEPLOYMENT=research-luna
REASONING_EFFORT=medium
```

Omit `AZURE_CHAT_DEPLOYMENT` if the deployment is named `gpt-6-luna`. The
override applies to text and vision calls using this profile, not to other
profiles or to embeddings.

Historical publication configurations retain their original model selections.
The library, repository-root and shared examples configurations all use
`medium`. Ordinary Product Brainstorming, Simple Chat, Interview with Customer
and Create Ad for Apartment explicitly select `low` in their setup cells;
the remaining maintained notebooks select `medium`. See the
[examples guide](../../examples/notebooks/README.md#reasoning-effort-profiles) for the scope,
including the behavior-correction variant, which retains `medium`.
The small latency pilot is documented
in the [consolidated study](../../studies/luna-migration.md), not a quality-equivalence
guarantee.

OpenAI and Azure OpenAI use the context window of the selected model or
deployment; TinyTroupe does not truncate cloud requests to Ollama's `NUM_CTX`.
[GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) supports a
1,050,000-token window (up to 922,000 input and 128,000 output tokens).
`MAX_COMPLETION_TOKENS=128000` limits **output**, not the prompt. For Azure
chat, use the canonical model ID in `MODEL` and its deployment name in
`AZURE_CHAT_DEPLOYMENT` if different, as in the example above.

We provide an example of a `config.ini` file, [./examples/notebooks/config.ini](../../examples/notebooks/config.ini), which you can use as a template for your own, or just modify to run the examples.

### Webpage grounding security

Webpage grounding uses a **default-deny allowlist** to reduce server-side request
forgery (SSRF, CWE-918) risk. The shipped [`tinytroupe/config.ini`](../../tinytroupe/config.ini)
contains these defaults:

```ini
[WebGrounding]
ENFORCE_SECURITY=True
ALLOWED_HOSTS=microsoft.com,www.microsoft.com,google.com,www.google.com,wikipedia.org,www.wikipedia.org,en.wikipedia.org,python.org,www.python.org,docs.python.org
ALLOW_LOCALHOST=False
ALLOW_PRIVATE_NETWORKS=False
```

All other hosts are denied. Allowlist entries do not bypass network-address
checks or imply that fetched content is trustworthy.

| Setting | Behavior |
|---------|----------|
| `ENFORCE_SECURITY` | Enables hostname and resolved-address restrictions. Defaults to `True`. |
| `ALLOWED_HOSTS` | Comma-separated exact hostnames or IP addresses. Defaults to the starter list above; an empty value denies all destinations. |
| `ALLOW_LOCALHOST` | Permits allowlisted destinations to resolve to IPv4/IPv6 loopback addresses. Defaults to `False`. |
| `ALLOW_PRIVATE_NETWORKS` | Permits allowlisted destinations to resolve to RFC 1918 private IPv4 or IPv6 unique-local addresses. Defaults to `False`. |

**Customizing the allowlist.** Defaults are read from the package's
`tinytroupe/config.ini`, then overridden by a `config.ini` in the current working
directory. An override replaces the entire `ALLOWED_HOSTS` value; it does not
append to the starter list. For example, this local configuration allows only
Python's documentation host, while retaining the default security restrictions:

```ini
[WebGrounding]
ALLOWED_HOSTS=docs.python.org
```

`ALLOWED_HOSTS` is a comma-separated list of exact hostnames or IP addresses, not
URLs or wildcard patterns. Subdomains and redirect destinations must be listed
separately. An empty `ALLOWED_HOSTS` denies all destinations. Allowlisting a
hostname does not permit it to resolve to prohibited addresses. Loopback
addresses require `ALLOW_LOCALHOST=True`; private-network addresses require
`ALLOW_PRIVATE_NETWORKS=True`.
These exceptions still require an allowlist entry. Other non-public addresses,
including link-local destinations, remain blocked while enforcement is enabled.
Known cloud platform endpoints `168.63.129.16` and `fd00:ec2::254` are also blocked,
even when private-network access is enabled.

The policy applies to constructor, explicit-add, and deserialization-triggered
webpage fetches. It checks DNS results at every redirect and connects directly
to a checked address, requiring TLS 1.2 or newer for HTTPS and preserving
certificate and hostname verification. Environment
HTTP proxies are not used. Requests have a 30-second socket timeout, at most
five redirects, and a 10 MiB response limit. Denied destinations raise
`PermissionError`; failed fetches are not marked as loaded.

For trusted environments only, `ENFORCE_SECURITY=False` disables the hostname and
network-address restrictions and logs a warning. **This reintroduces SSRF risk,
including access to internal services.** Only HTTP/HTTPS URLs without embedded
credentials are supported in either mode. These settings affect webpage
grounding, not OpenAI, Azure OpenAI, or Ollama connections.

Policy is application configuration, not part of serialized agent data. Only
trusted application code should change it. Programmatic equivalents are
`web_grounding_enforce_security`, `web_grounding_allowed_hosts` (a comma-separated
string), `web_grounding_allow_localhost`, and
`web_grounding_allow_private_networks`. Web-grounding examples using hosts outside
the starter list require an explicit allowlist before they can fetch content.

Set these values **before constructing a connector or loading an agent that
contains web URLs**, since those operations can immediately fetch pages. For
example, to add `learn.microsoft.com` without removing the current allowlist:

```python
from tinytroupe import config_manager
from tinytroupe.agent.grounding import WebPagesGroundingConnector

allowed_hosts = config_manager.get("web_grounding_allowed_hosts")
config_manager.update(
    "web_grounding_allowed_hosts", f"{allowed_hosts},learn.microsoft.com"
)
connector = WebPagesGroundingConnector(
    web_urls=["https://learn.microsoft.com/en-us/"]
)
```

**Troubleshooting.** A `PermissionError` mentioning `ALLOWED_HOSTS` means the
requested host, or a redirect destination, is not listed. Approve only the exact
hosts you intend to fetch. A `PermissionError` mentioning a prohibited address
means DNS resolved the host to a blocked destination; adding it to the allowlist
does not override that restriction. For intentional local development, allowlist
the local hostname or IP and enable `ALLOW_LOCALHOST=True` rather than disabling
all enforcement. Invalid URLs/configuration, HTTP errors, timeouts, and response
or redirect limits also raise errors rather than silently omitting content.

### Programmatic Configuration Override

In addition to the static `config.ini` file, you can also override many configuration values programmatically using the `config_manager`. This is useful for dynamic configuration changes during runtime or for experiment-specific settings:

```python
from tinytroupe import config_manager

# Override configuration values programmatically
config_manager.update("action_generator_enable_quality_checks", True)
config_manager.update("action_generator_quality_threshold", 6)
```

This approach allows you to:
- **Experiment with different settings** without modifying configuration files
- **Apply configuration changes dynamically** during simulation execution
- **Override specific parameters** while keeping the rest of the configuration intact
- **Implement conditional configurations** based on runtime conditions

The programmatic overrides take precedence over the values in the `config.ini` file, allowing you to fine-tune behavior for specific use cases or experiments.
