# Release notes

This is the TinyTroupe news archive, newest first. The [README](../README.md#latest-news)
summarizes the latest release. Each entry describes its own
revision; use the [installation instructions](../README.md#installation) for the current checkout.

## 0.10: agentic study projects and named models

TinyTroupe 0.10 adds [portable study projects, Studio and recorded examples](guides/studio.md).
You can still use the Python library directly or in notebooks.
The repository is also an [optional skills marketplace](guides/plugins.md#install-from-github)
for Copilot CLI, Claude Code and Codex CLI. Install the study or maintainer
plugin without changing your Python environment. The Python package and
plugins use version `0.10.0`. The project kit has its own version, `1.25`. See
[the README](../README.md#choose-how-to-work) for the three ways to start.

**Upgrading a Studio preview:** reinstall TinyTroupe to refresh the `tinytroupe`
command. In a working copy of your study program, change `tinytroupe_studio`
imports to `tinytroupe.studio` (for example, `from tinytroupe.studio.starters import record_scene`).
Kit updates leave `simulation.py` alone. Saved runs need no edits.

The [examples catalog](../examples/) now groups [apps](../examples/apps/),
[notebooks](../examples/notebooks/) and [Studio studies](../examples/studio/).
Notebook kernels use the settings in `examples/notebooks/`; existing runs,
archived notebooks and caches have not been relocated.

Studio separates JSON results from diagnostics, detects abandoned local
workers and offers [opt-in private checkpoint continuation](guides/studio-reference.md#resume-a-study).
Configured [per-run limits](guides/model-profiles.md#bound-an-authorized-run)
are off by default; explicit flags still bind. Recordings no longer invite
participants into unavailable live chats. [Community automation](guides/community-maintenance.md)
has its own administrator switch, independent of installing the package.
Reports now exclude invalid citations with diagnostics and retain the questions
actually studied. Resumptions preserve request history and avoid double-counting.
Private checkpoints default to two per invocation; fallback is always explicit.
The focus-group starter opens with the study brief instead of assuming a past
experience. Its report links each selected passage to its speaker's public turn.

**Breaking configuration change from 0.9.0:** `config.ini` now assigns named
provider/model profiles to operations. The old `[OpenAI]` section (including
for non-OpenAI providers) is rejected, not silently translated. See the
[model profile reference and configuration examples](guides/model-profiles.md)
and [offline migration skill](../.agents/skills/migrate-model-config/SKILL.md).
Migrate a **new working copy**, not a saved study. Inspecting recorded results
does not require migrating their configurations. Installing the assistant host
or changing its chat model does not select or authorize a simulation backend.

**Import change from 0.9.0:** `import tinytroupe` no longer starts the engine.
The disclaimer, version banner and logging start when an engine module such as
`tinytroupe.agent` is first imported, which also validates `config.ini`. The raw
`tinytroupe.config` parser was removed; use `config_manager`, or
`tinytroupe.utils.read_config_file()` for the parsed files.

## 0.9.0: GPT-6 Luna became the default model

The [shipped 0.9.0 revision](https://github.com/microsoft/TinyTroupe/tree/v0.9.0)
changed model and sampling defaults. It still used `[OpenAI]` configuration;
TinyTroupe 0.10 introduced named model profiles.

- GPT-6 Luna is the default model for generation, evaluation and analysis, with `medium` reasoning effort; selected straightforward notebooks explicitly use `low`.
- A normal sampled TinyPerson turn now uses two model calls: one to propose possible actions and their probabilities, and one to realize the externally sampled choice. Memory work, retries and optional checks can add calls.
- Optional action verification includes distribution, turn and sampled-choice checks; structural validation always runs. Bounded repairs preserve the selected choice and fail explicitly on exhaustion.
- Optional [presentation pipelines](guides/presentation.md) translate displayed agent speech and thoughts without changing simulation inputs, memory or evaluation. Translation is off by default because it adds model calls; the monk example enables it.
- [Population sampling](guides/population-sampling.md) preserves probability mass and applies cohort eligibility before planning. The travel and Colombia examples use sourced fine-grained age references and opt into exact sampled-age enforcement.
- All 22 maintained example notebooks have saved Luna executions, including result tables and charts. The examples include the new coupon and Parmigiano Reggiano empirical comparisons. Saved runs are demonstrations, not a uniformly matched benchmark or proof of calibrated human prediction.
- Read the [sampler guide](guides/action-sampling.md) and [consolidated study](../studies/luna-migration.md) for the contract, adopted fixes and accepted limitations. Adoption is not a claim of universal Mini parity or calibrated human prediction.

**Upgrading from 0.8.1 or earlier:** this update changes the default model and action-generation
path, not just the model name. Review local `config.ini` overrides: installing the
package does not replace them. Start a fresh kernel and select a new simulation
cache path when changing models, reasoning effort or sampling behavior; preserve
old caches as historical evidence. To use semantic verification, explicitly set
`ENABLE_QUALITY_CHECKS=True` and select its subchecks. Existing model/API access
requirements still apply. See the [notebook guide](../examples/notebooks/README.md) for the
current effort profiles and execution provenance.

Remove `REASONING_MODEL` from local configurations and `use_reasoning_model`
from `Proposition(...)` calls: evaluations now use `MODEL`. If you passed the
old Boolean positionally, remove it and pass any `precondition_function` by keyword.
For Azure deployments with custom names, set `MODEL` to the underlying model ID
and `AZURE_CHAT_DEPLOYMENT` to the deployment name.

## 0.8.1: web grounding security

On October 23, 2026, [0.8.1 on `main`](https://github.com/microsoft/TinyTroupe/pull/174) enabled
hostname and network-address restrictions for webpage grounding by default.
It still used GPT-5 Mini.

## Older news

<details>
<summary><b>[2026-03-28] Release 0.7.0: support for vision modality.</b></summary>

  - Take a look one example [Vision for Product, Diagnosis and Appreciation Feedback](../examples/notebooks/Vision%20for%20Product%2C%20Diagnosis%20and%20Appreciation%20Feedback.ipynb) notebook.
  - LLM API caching now uses JSON instead of pickle.

</details>

<details>
<summary><b>[2026-02-01] Release 0.6.0 with new features and model updates</b></summary>

  - Default model is now `gpt-5-mini`. **Important:** The GPT-5 model series uses different parameters than the former GPT-4* series, so you may need to adjust your `config.ini` settings accordingly. Legacy models (`gpt-4.1-mini`, `gpt-4o-mini`) are still supported.
  - Introduces `SimulationExperimentEmpiricalValidator` to compare simulation results against real-world empirical data using statistical tests (t-test, KS-test). This is essential for validating that simulations match actual human behavior.
  - Introduces `AgentChatJupyterWidget` for interactive conversations with agents directly in Jupyter notebooks.
  - New cost tracking utilities at client, environment, and agent levels to monitor API expenses.
  - Adds experimental/limited Ollama support for local models. See [Ollama Support](guides/ollama.md) for details.
  - New example notebooks demonstrating empirical validation against real survey data.

  **Note: GPT-5 model parameters differ from GPT-4*, so please retest your important scenarios and adjust configurations accordingly.**

</details>

<details>
<summary><b>[2025-07-31] Release 0.5.2</b></summary>

Mostly just changes the default model, which is now set to GPT-4.1-mini. It seems to bring considerable quality improvements.

**Note that GPT-4.1-mini can have significant differences in behavior w.r.t. to the previous default of GPT-4o-mini, so please make sure you retest your important scenarios using GPT-4.1-mini and adjust accordingly.**

</details>

<details>
<summary><b>[2025-07-15] Release 0.5.1 with various improvements</b></summary>

  - Released the first version of the [TinyTroupe paper (as a preprint)](https://arxiv.org/abs/2507.09788), which describes the library and its use cases in more detail. You can find the related experiments and complementary material in the [publications/](../publications) folder.
  - `TinyPerson`s now include action correction mechanisms, allowing better adherence to persona specification, self-consistency and/or fluency (for details, refer to the paper we are releasing at the same time now).
  - Substantial improvements to the `TinyPersonFactory` class, which now: uses a plan-based approach to generate new agents, allowing better sampling of larger populations; generate agents in parallel.
  - `TinyWorld` now run agents in parallel within each simulation step, allowing faster simulations.
  - `InPlaceExperimentRunner` class introduced to allow running controlled experiments (e.g., A/B testing) in a single file (by simply running it multiple times).
  - Various standard `Proposition`s were introduced to make it easier to run common verifications and monitoring of agent behavior (e.g., `persona_adherence`, `hard_persona_adherence`, `self_consistency`, `fluency`, etc.).
  - Internal LLM usage is now better supported via the `LLMChat` class, and also the `@llm` decorator, which transform any standard Python function into an LLM-based one (i.e., by using the docstring as part of the prompt, and some other nuances). This is meant to make it easier to continue advancing TinyTroupe and also allow for some creative explorations of LLM tooling possibilities.
  - Configuration mechanism has been refactored to allow, besides the static `config.ini` file, also the dynamic programmatic reconfiguration.
  - Renamed Jupyter notebooks examples for better readability and consistency.
  - Added many more tests.

  **Note: this will likely break some existing programs, as the API has changed in some places.**

</details>

<details>
<summary><b>[2025-01-29] Release 0.4.0 with various improvements</b></summary>

  - Personas have deeper specifications now, including  personality traits, preferences, beliefs, and more. It is likely we'll further expand this in the future.
  - `TinyPerson`s can now be defined as JSON files as well, and loaded via the `TinyPerson.load_specification()`, for greater convenience. After loading the JSON file, you can still modify the agent programmatically. See the [examples/agents/](../examples/agents) folder for examples.
  - Introduces the concept of *fragments* to allow the reuse of persona elements across different agents. See the [examples/fragments/](../examples/fragments) folder for examples, and the notebook [Political Compass with Persona Fragments](<../examples/notebooks/Political Compass with Persona Fragments.ipynb>) for a demonstration.
  - Introduces LLM-based logical `Proposition`s, to facilitate the monitoring of agent behavior.
  - Introduces `Intervention`s, to allow the specification of event-based modifications to the simulation.
  - Submodules have their own folders now, to allow better organization and growth.

  **Note: this will likely break some existing programs, as the API has changed in some places.**

</details>
