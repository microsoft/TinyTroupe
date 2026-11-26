# Examples

The active notebooks in this directory use the shared
[`config.ini`](config.ini): GPT-6 Luna for generation, evaluation and analysis,
`medium` reasoning effort, external action sampling, and optional semantic action
verification disabled by default. Structural validation remains mandatory.
The library and repository-root defaults also use `medium`.
Vision inherits the main model; embeddings remain `text-embedding-3-small`.
The separate `ollama/` examples retain their explicit provider-specific purpose.

**Prepared, not rerun by consolidation:** active notebooks were originally
cleared for manual execution. Subsequent user-run outputs are preserved and
may describe older settings. Historical outputs were preserved in the local
study archive before the original clearing.

## Reasoning-effort profiles

Each maintained notebook explicitly sets its effort in its first setup cell,
before any model calls. The user-selected conservative split is:

| Effort | Notebooks |
|---|---|
| `low` | Product Brainstorming (ordinary version), Simple Chat, Interview with Customer, Create Ad for Apartment |
| `medium` | All other maintained notebooks, including behavior-correction brainstorming, TV/travel advertisements, population and market research, tools, vision and long narratives |

This setting applies to the whole notebook's model calls, including generation,
evaluation and extraction; there is no separate checker model or effort setting.
The low-effort pilot covered short introduction and brainstorming turns, not
every operation in these notebooks. These profiles are operating choices, not
proof of equivalent quality on every workflow.

The setup uses `tinytroupe.config_manager.update("reasoning_effort", "low")`
(or `"medium"`). Change that value deliberately for a different profile and
start a fresh kernel. Startup configuration output precedes this runtime
override, and saved outputs may reflect an earlier setting.

## Running a notebook

1. Install TinyTroupe in the intended environment and configure your API access.
2. Start Jupyter from this `examples/` directory, using a fresh kernel.
3. Review the population size, model settings and API cost before running.
4. Run cells in order. Inspect rejected turns and missing responses as well as
   the final notebook output.

For a local checkout, install with `python -m pip install -e .` from the repository
root in the environment selected as VS Code's notebook kernel. Editable
installation makes source updates available without reinstalling; restart the
kernel to load them. Python interpreter and notebook-kernel selection are
separate in VS Code, so check the notebook's kernel picker.

The ordinary Product Brainstorming notebook explicitly uses the low-effort profile:
normally two model calls per sampled turn, excluding memory work and retries.
Examples that explicitly set `enable_quality_checks=True`, including the
behavior-correction variant, Gazpacho and the children's-storytelling studies,
still run their enabled semantic checks. To enable verification for newly
created agents, set
`config_manager.update("action_generator_enable_quality_checks", True)` first;
for an existing agent, set `person.action_generator.enable_quality_checks = True`.
Distribution and factual-grounding flags are subordinate to that master switch.
Sampled-choice consistency is included automatically when both verification
and sampling are enabled.

Examples that checkpoint simulation state now use effort-specific paths such as
`outputs/luna/medium/`, creating the parent directory before starting the cache.
This avoids reusing earlier higher-effort runs from `outputs/luna/`. Old caches
are preserved, not moved or deleted. If you change a notebook's effort, also
select a fresh matching simulation-cache path: restoring simulation state can
bypass inference even though the lower-level API cache distinguishes effort
settings. A seed reproduces draws for identical distributions, not newly
generated model responses.

See the [sampler guide](../docs/guides/action-sampling.md) for configuration,
diagnostics, reproducibility and failure behavior, and the
[consolidated study](../studies/luna-migration.md) for known limitations.

## Translated monk presentation

**Creating and Validating Agents** attaches an English `PresentationPipeline`
to the monk before validation. Only displayed speech and thoughts are translated;
the evaluator still receives the original speech. Translation is otherwise off.
Set the translator's `show_original=True` to show both languages. See the
[presentation guide](../docs/guides/presentation.md) for composition, costs,
filtering, and failure handling. Existing saved outputs are historical; rerun
the monk cells to exercise the new view.

## Maintained example versions

Keep notebooks in the root of `examples/` saved with their executed outputs,
including result tables and charts. Supporting data and caches belong under
`outputs/`; they are not a substitute for visible results in the example itself.

## Coupon study

[In-Vehicle Coupon Market Research](<In-Vehicle Coupon Market Research.ipynb>)
follows the same survey workflow with 50 synthetic people and one shared
20%-off takeaway coupon scenario. It downloads the CC BY 4.0 UCI dataset,
samples complete demographic-and-habit profiles without exposing acceptance
outcomes to agents, and compares human and synthetic acceptance rates.
This is an MTurk-cohort benchmark, not a nationally representative survey or
an estimate of actual coupon redemption.

Run from `examples/` in a fresh kernel. The study uses GPT-6 Luna with medium
reasoning effort and quality checks; a full run incurs model costs. Raw data,
generated personas, caches, response tables, provenance and charts are stored
under ignored `outputs/luna/medium/coupon_market_research/` directories.
Changing the notebook, sample, scenario or explicit model settings selects a
different run directory. The notebook in `examples/` includes the completed
study's outputs; additional execution records are retained with the study data.
The study stops before analysis if an interview fails technically; saved
participant state includes memory and cognitive state for diagnosis. Such
failures must not be counted as ordinary survey nonresponses.

## Cheese study

[Parmigiano Reggiano Market Research](<Parmigiano Reggiano Market Research.ipynb>)
uses the CC BY 4.0 RADIANT workbook: 50 synthetic consumers drawn from the
170-person Italian control group answer their six original product-choice
cards. Products vary in price, ageing, feed, mountain certification, purchase
channel and environmental impact; the third option is no purchase.

The notebook retains its executed outputs in `examples/`. It uses GPT-6 Luna /
medium with quality checks and incurs model costs. Excel import uses `openpyxl`,
included in the project dependencies. Supporting artifacts and caches are under
`outputs/luna/medium/cheese_market_research/`.

Comparisons preserve respondent clusters, distinguish missing speech from
technical failures, and report per-card disagreement as well as pooled shares.
This is a text reconstruction of stated choices, not an exact reproduction of
the graphical survey or an estimate of real purchases or causal price effects.

## Gazpacho

The single active Gazpacho example is
[Bottled Gazpacho Market Research 5 (with behavior correction)](<Bottled Gazpacho Market Research 5 (with behavior correction).ipynb>).
It retains the reviewed population setup, explicit ordinal scale and handling
of genuine nonresponses. Its historical title is preserved for existing links.

Superseded Gazpacho notebooks are in [`archive/`](archive/). When a different
version already existed there, the additionally archived copy is under
`archive/2026-11-18/`; no distinct version was overwritten. Archived notebooks
retain historical outputs and are not maintained Luna examples.
