# Architecture

This guide is for people and AI assistants who change TinyTroupe itself. It
maps the engine, the contracts that hold it together and the places to extend
it. For using the library, read the [Python API guide](python-api.md); for the
rules that govern changes, read [`AGENTS.md`](../../AGENTS.md).

Keep this guide true: when a change adds, removes or reshapes a module, a
contract or an extension point described here, update the guide in the same
change. `tests/unit/test_agent_instructions.py` fails when a package under
`tinytroupe/` is missing from the map below, or when a path cited here or in
`AGENTS.md` no longer exists.

## The engine at a glance

| Module | Responsibility |
|---|---|
| `tinytroupe/agent/` | Simulated people. `TinyPerson`, its memories, mental faculties, the action generator and the external action sampler, grounding checks, evidence boundaries and data-only interview branches. |
| `tinytroupe/environment/` | `TinyWorld` and `TinySocialNetwork`: time steps, who can reach whom, and delivery of actions between agents. |
| `tinytroupe/factory/` | `TinyPersonFactory`: personas and populations from a context or demographic data, through an explicit sampling space and plan. |
| `tinytroupe/enrichment/` | `TinyEnricher` and `TinyStyler`: expand or restyle content with a model. |
| `tinytroupe/extraction/` | `ResultsExtractor`, the normalizer, reducer, reporter and artifact exporter: structured results from simulations. |
| `tinytroupe/validation/` | `TinyPersonValidator`, simulation validation against empirical data, propositions and the validation chamber. |
| `tinytroupe/experimentation/` | In-place experiments, randomization, propositions and statistical tests. |
| `tinytroupe/steering/` | `TinyStory` and interventions that change a simulation while it runs. |
| `tinytroupe/tools/` | `TinyTool` and built-in tools that agents can use, such as `TinyCalendar` and `TinyWordProcessor`. |
| `tinytroupe/presentation/` | Presentation pipelines, such as translation, that change only what is displayed. |
| `tinytroupe/clients/` | Provider clients (OpenAI, Azure, Ollama, OpenRouter, Copilot) and the request policy. |
| `tinytroupe/ui/` | Jupyter widgets for interactive exploration. |
| `tinytroupe/studio/` | The `tinytroupe` command, study kit and canvas. Recorded studies open without starting the simulation engine. |
| `tinytroupe/utils/` | Shared helpers: JSON serialization, model calls (`LLMChat`, the `llm` decorator), rendering, parallelism, concurrency limits, embeddings, media and web access. |
| `tinytroupe/examples/` | Built-in agent definitions, fragments and their loaders. |
| `tinytroupe/configuration.py` | `config_manager`: settings and per-component model routing, read lazily on first use. |
| `tinytroupe/model_profiles.py` | Named model profiles and their assignment to operations and components (standard library only). |
| `tinytroupe/events.py` | The event vocabulary shared by the terminal and Studio (standard library only). |
| `tinytroupe/runtime.py` | Engine start-up: disclaimer, logging and the embedding model, run once when `tinytroupe.utils` is first imported. |
| `tinytroupe/control.py` | Simulation transactions, caching and checkpoints. |
| `tinytroupe/profiling.py` | Population profiles: distributions of age, interests, beliefs and other characteristics. |
| `tinytroupe/config.ini` | Packaged defaults, overridden by a `config.ini` in the working directory. |

The [agentic capabilities guide](agentic-capabilities.md) describes Studio.
`tinytroupe/studio/workspace.py` coordinates run ownership
and follow-up status. A per-worker SQLite lock distinguishes an idle local
worker from a dead one. `tinytroupe/studio/bundles.py` stores opt-in private
snapshots and committed JSON boundaries separately from public reports.
SQLite journals the initial record with the request claim before the portable
file is written. A subsequent transaction can finish that write without starting
the program again. Continuations get new run IDs; request receipts point to the
latest attempt. `tinytroupe/studio/evidence.py` validates publication and
filters invalid findings from readers without editing historical records.
Pools count inherited observations once per compatible measure.
These snapshots are not the engine's transaction replay cache.

## How a person acts

```mermaid
flowchart LR
  S[Stimulus<br/>listen · see · think] --> O[_observe]
  O --> M[(Episodic memory)]
  M -. consolidation .-> SM[(Semantic memory)]
  O --> A[act]
  A --> G[ActionGenerator]
  G --> D[Proposed actions<br/>and probabilities]
  D --> X[ActionSampler<br/>validates and draws once]
  X --> R[Realized turn<br/>with optional checks]
  R --> W[TinyWorld routes<br/>TALK · SHOW · REACH_OUT]
  W --> S
```

1. `TinyPerson.listen`, `see` and `think` turn inputs into typed stimuli,
   keeping their source, and store them in episodic memory. Consolidation can
   later populate semantic memory.
2. `TinyPerson.act` asks the `ActionGenerator` for the next actions. The model
   proposes alternatives with probabilities; the `ActionSampler` validates the
   distribution and makes one reproducible draw, without renormalizing it; the
   actor then realizes only the selected choice. Optional distribution, turn
   and quality checks can trigger bounded regeneration or correction. See the
   [action sampling guide](action-sampling.md).
3. `TinyWorld` runs agents sequentially or in parallel and delivers each
   action: `TALK` to the target's `listen`, `SHOW` to its `see`, with the
   speaker as source. Speaker and recipient stay distinct.
4. Agents and the world emit structured events (`tinytroupe/events.py`) that
   both the Rich terminal display and Studio render.

## Contracts that hold the engine together

- **Serialization.** Stateful classes extend `JsonSerializableRegistry` and
  declare `serializable_attributes`. Derived runtime state is rebuilt in
  `_post_init`: deserialization calls it automatically, and the class decorator
  `@utils.post_init` makes construction call it too, as `TinyPerson` does.
  State, including the action sampler's random-number position, must survive a
  `to_json` and `from_json` round trip.
- **Transactions and caching.** Only `TinyPerson`, `TinyWorld` and
  `TinyFactory` own transactions: their state-changing methods that a
  simulation must replay are decorated with `@transactional`, and changes in
  their components (memories, faculties, tools) happen inside those calls.
  Between `control.begin` and `control.end`, each call is matched to the cache
  by its position, function name and the text of its arguments; a hit restores
  the recorded state and output without running the call. The previous state
  is not compared, so a cache replays old results even after the
  implementation, a prompt or the configuration changes. Validate changed
  behavior with a fresh simulation cache, and keep call order deterministic.
  Model-response caching is separate; see the
  [runtime configuration guide](runtime-configuration.md).
- **Configuration and model routing.** Read settings through `config_manager`;
  `config_manager.config_defaults` fills `None` parameters from configuration.
  Resolve models per operation and component through
  [named model profiles](model-profiles.md); never assume one global model.
- **Model calls and prompts.** Prompts are Mustache templates in the
  `prompts/` folder beside their module, rendered with `chevron`. Responsible-AI
  instructions are added to prompts by `add_rai_template_variables_if_enabled`
  unless the configuration turns them off. Call models through `LLMChat`, the
  `llm` decorator or `tinytroupe.clients`, passing the component and operation.
- **Logging.** Use `logging.getLogger("tinytroupe")`.
- **Parallelism.** `tinytroupe/utils/parallel.py` provides the thread-pool
  helpers and `tinytroupe/utils/concurrency.py` limits concurrent model calls.
  Shared state touched by parallel agent actions must be thread-safe.
- **Events and presentation.** Event capture is scoped per owner and never
  stores full model responses. Presentation pipelines change only what is
  displayed, never agent inputs, memory, tools or evaluator input.
- **Import boundary.** `import tinytroupe` has no side effects;
  `tinytroupe.events` and `tinytroupe.model_profiles` use only the standard
  library, so Studio can replay recordings without the engine's dependencies.
- **Security defaults.** Web grounding restricts destinations unless the
  experimenter opts in, and local-only routing refuses remote providers. New
  external access needs the same explicit, bounded opt-in.

## Extend, don't reinvent

| To add… | Extend |
|---|---|
| A cognitive ability | `TinyMentalFaculty` in `tinytroupe/agent/mental_faculty.py` |
| Something agents can use | `TinyTool` in `tinytroupe/tools/tiny_tool.py`, exposed through `TinyToolUse` |
| A knowledge source | the grounding connectors in `tinytroupe/agent/grounding.py` |
| Population generation | `TinyPersonFactory` and its sampling helpers in `tinytroupe/factory/` |
| Structured results | `ResultsExtractor` and the components in `tinytroupe/extraction/` |
| Checks on people or simulations | `tinytroupe/validation/` |
| Content generation or restyling | `TinyEnricher` and `TinyStyler` in `tinytroupe/enrichment/` |
| A mid-run change | the interventions in `tinytroupe/steering/` |
| A display transformation | the processors in `tinytroupe/presentation/pipeline.py` |
| A model provider | a client in `tinytroupe/clients/`, routed by model profiles |

## Where the tests are

Unit tests live in `tests/unit/` and scenario tests in `tests/scenarios/`. The
[test guide](../../tests/README.md) explains the markers (`core`, `slow`,
`real_llm`), response caching with `--use_cache` and the retry policy for
model-dependent tests. The tests for these contracts are good places to start:
`test_tinyperson.py` and `test_action_sampler.py` (state and sampling),
`test_api_cache.py` (caching), `test_model_policy.py` (routing) and
`test_studio.py` (the offline Studio).
