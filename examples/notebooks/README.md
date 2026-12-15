# 📓 Notebooks

[All examples](../) · [🖼️ Visual gallery](../gallery.md) · [Apps](../apps/) · [Studio studies](../studio/)

Each notebook here is a complete simulation: the Python procedure and its saved
results in one file. You can read the saved output on GitHub without a model
account. Running the cells again calls your configured model provider and can
incur costs.

## Find an example

| What do you want to explore? | Notebook | Studio replay |
|---|---|---|
| Start with the simplest conversation | [Simple Chat](<Simple Chat.ipynb>) | |
| Interview one person in depth | [Interview with Customer](<Interview with Customer.ipynb>) | `customer-interview` |
| Brainstorm with a small group | [Product Brainstorming](<Product Brainstorming.ipynb>) · [with behavior correction](<Product Brainstorming with Behavior Correction.ipynb>) | `focus-group` |
| Choose between ads | [Advertisement for TV](<Advertisement for TV.ipynb>) · [Online Advertisement for Travel](<Online Advertisement for Travel.ipynb>) | `advertising` |
| Write an ad with a focus group | [Create Ad for Apartment](<Create Ad for Apartment.ipynb>) | `apartment-ad` |
| Compare simulated with real survey answers | [Bottled Gazpacho](<Bottled Gazpacho Market Research.ipynb>) · [Storytelling devices](<AI-enabled Children Storytelling Market Research.ipynb>) · [Coupons](<In-Vehicle Coupon Market Research.ipynb>) · [Parmigiano Reggiano](<Parmigiano Reggiano Market Research.ipynb>) | `market-research` · `storytelling-devices` |
| Sample a population for market research | [Travel Product Market Research](<Travel Product Market Research.ipynb>) · [Colombian e-commerce (Spanish)](<Tendencia de Compra en eCommerce Colombia.ipynb>) | |
| Check that a persona fits its brief | [Creating and Validating Agents](<Creating and Validating Agents.ipynb>) | `persona-validation` |
| Customize personas with reusable fragments | [Political Compass](<Political Compass with Persona Fragments.ipynb>) | |
| Watch a group use information to decide | [Investment Firm](<Investment Firm.ipynb>) | |
| See whether someone uses a tool or only talks about it | [Word Processor Tool Usage](<Word Processor Tool Usage.ipynb>) | |
| Follow characters through a story | [Storytelling with Long Narratives](<Storytelling with Long Narratives.ipynb>) | |
| Show people images | [Product, diagnosis and appreciation feedback](<Vision for Product, Diagnosis and Appreciation Feedback.ipynb>) · [DnD adventure](<DnD Adventure with Vision.ipynb>) | |
| Generate synthetic data | [Synthetic Data Generation](<Synthetic Data Generation.ipynb>) · [with tool usage](<Synthetic Data Generation with Tools.ipynb>) | |

A **Studio replay** opens the same saved run in [Studio](../../docs/guides/studio.md),
where you can trace each finding to its source turn. Ask your assistant to open
the corresponding recording by name or ID. Replays never
re-execute the notebook.

To see a study written for Studio rather than a notebook, look at the
[shift-handoff study](../studio/shift_handoff/). It records who passes on a routing
detail, without asking anyone for a rating or a vote.

## Running a notebook

1. [Install TinyTroupe](../../README.md#installation) in the environment you want
   to use as the kernel. Open `examples/notebooks/Product Brainstorming.ipynb`
   in JupyterLab from the repository root. The kernel should run in the
   notebook's directory so it finds the correct settings and shared materials.
2. Read the saved outputs first. For a new execution, review the procedure,
   population size, model profiles and potential costs, then configure the
   required provider access.
3. Use a fresh kernel and run cells in order. Inspect rejected turns and
   missing responses as well as the final output.

For VS Code, select the kernel from the environment where you installed
TinyTroupe; the editor's Python interpreter and notebook kernel can differ.
If you are [developing the library](../../CONTRIBUTING.md#working-in-the-checkout)
with an editable installation, restart the kernel after changing the source.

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

See the [sampler guide](../../docs/guides/action-sampling.md) for configuration,
diagnostics, reproducibility and failure behavior, and the
[consolidated study](../../studies/luna-migration.md) for known limitations.

## Settings and saved runs

The active notebooks in this directory use the shared
[`config.ini`](config.ini): GPT-6 Luna for generation, evaluation and analysis,
`medium` reasoning effort, external action sampling, and optional semantic action
verification disabled by default. Structural validation remains mandatory.
The library and repository-root defaults also use `medium`.
The named `main` profile handles text and, by default, vision; `embeddings`
selects `text-embedding-3-small`. See [model profiles and the migration from
0.9.0](../../docs/guides/model-profiles.md) before reusing an older `config.ini`.
The [Ollama variant](<ollama/Simple Chat.ipynb>) uses its own
[configuration](ollama/config.ini) and working directory.

New notebook caches are written under `examples/notebooks/outputs/`.
Existing caches in `examples/outputs/` stay where they were generated.
Saved cell output and Studio citations may show paths from before the move.

**Saved execution status (November 26, 2026):** all 22 maintained
notebooks contain executed cells and Luna outputs, with no saved error outputs.
Results, tables and charts are saved in the notebooks themselves. These runs
were completed across several revisions, not as one frozen-version benchmark;
inspect each notebook's settings and execution notes before comparing results.
Historical outputs from before the migration remain preserved separately.

## Reasoning-effort profiles

Each maintained notebook explicitly sets its effort in its first setup cell,
before any model calls. The user-selected conservative split is:

| Effort | Notebooks |
|---|---|
| `low` | Product Brainstorming (ordinary version), Simple Chat, Interview with Customer, Create Ad for Apartment |
| `medium` | All other maintained notebooks, including behavior-correction brainstorming, TV/travel advertisements, population and market research, tools, vision and long narratives |

This setting applies to the default text profile, including generation,
evaluation and extraction unless separately assigned (e.g. `[ResultsExtractor.Models]`).
The low-effort pilot covered short introduction and brainstorming turns, not
every operation in these notebooks. These profiles are operating choices, not
proof of equivalent quality on every workflow.

The setup uses `tinytroupe.config_manager.update("reasoning_effort", "low")`
(or `"medium"`). Change that value deliberately for a different profile and
start a fresh kernel. Startup configuration output precedes this runtime
override, and saved outputs may reflect an earlier setting.

## Translated monk presentation

**Creating and Validating Agents** attaches an English `PresentationPipeline`
to the monk before validation. Only displayed speech and thoughts are translated;
the evaluator still receives the original speech. Translation is otherwise off.
Set the translator's `show_original=True` to show both languages. See the
[presentation guide](../../docs/guides/presentation.md) for composition, costs,
filtering, and failure handling. The saved notebook was rerun with this pipeline.
If the monk already answers in English, no translation label is added; a native
language response displays its detected source language beside the translation.

## Maintained example versions

Keep notebooks in `examples/notebooks/` saved with their executed outputs,
including result tables and charts. Supporting data and caches belong under
`outputs/`; they are not a substitute for visible results in the example itself.

The travel-product and Colombian ecommerce studies now restrict respondents to
adults aged 18 or older who participate in the relevant purchasing decisions.
Their notebook-local age references now use fine-grained 2025 counts from the
US Census Bureau and DANE, with sources and derivations recorded in
[`usa_age_2025.json`](../information/populations/usa_age_2025.json) and
[`colombia_age_2025.json`](../information/populations/colombia_age_2025.json).
These preserve the declining older-age tail instead of treating 65+ as a
uniform 65-100 or 65-110 interval. The terminal 100+ category retains its small
source probability; it is not a mandatory member of every small sample.
All-age medians and totals are omitted; the older shared national
reference files remain unchanged. Eligibility appears in
both planning and individual-generation briefings, and invalid generated ages
stop execution rather than being dropped or silently increased.
Both factories also enable `enforce_sampled_age`: a biography must preserve its
exact compiled age, not merely return another eligible adult age.
Travel cohort requirements are supplied to each factory before dimensions and
plans are created, not only to biography generation afterward. National adult
age weights are background, not mandatory margins for parents of toddlers or
other relationship cohorts; unknown conditional frequencies remain modeled
assumptions. The studies use new `*age2025.cache.json` / `*-edad2025.cache.json`
cache names so earlier populations and priors cannot be replayed.
See the [population-sampling guide](../../docs/guides/population-sampling.md) for
distribution semantics and interpretation limits.

Maintained notebooks have descriptive names without version numbers or
parenthetical qualifiers, for example **AI-enabled Children Storytelling Market
Research** (formerly “… Market Research 2”) and **Synthetic Data Generation with
Tools**. Earlier versions stay in [`examples/archive/`](../archive/) under their original
names, and the Studio recordings cite the earlier name next to the revision at
which each notebook was saved.

## Coupon study

[In-Vehicle Coupon Market Research](<In-Vehicle Coupon Market Research.ipynb>)
follows the same survey workflow with 50 synthetic people and one shared
20%-off takeaway coupon scenario. It downloads the CC BY 4.0 UCI dataset,
samples complete demographic-and-habit profiles without exposing acceptance
outcomes to agents, and compares human and synthetic acceptance rates.
This is an MTurk-cohort benchmark, not a nationally representative survey or
an estimate of actual coupon redemption.

Run from `examples/notebooks/` in a fresh kernel. The study uses GPT-6 Luna with medium
reasoning effort and quality checks; a full run incurs model costs. Raw data,
generated personas, caches, response tables, provenance and charts are stored
under ignored `outputs/luna/medium/coupon_market_research/` directories.
Changing the notebook, sample, scenario or explicit model settings selects a
different run directory. The notebook in `examples/notebooks/` includes the completed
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

The notebook retains its executed outputs in `examples/notebooks/`. It uses GPT-6 Luna /
medium with quality checks and incurs model costs. Excel import uses `openpyxl`,
included in the project dependencies. Supporting artifacts and caches are under
`outputs/luna/medium/cheese_market_research/`.

Comparisons preserve respondent clusters, distinguish missing speech from
technical failures, and report per-card disagreement as well as pooled shares.
This is a text reconstruction of stated choices, not an exact reproduction of
the graphical survey or an estimate of real purchases or causal price effects.

## Gazpacho

The single active Gazpacho example is
[Bottled Gazpacho Market Research](<Bottled Gazpacho Market Research.ipynb>).
It retains the reviewed population setup, explicit ordinal scale and handling
of genuine nonresponses. It was previously named “Bottled Gazpacho Market
Research 5 (with behavior correction)”.

Superseded Gazpacho notebooks are in [`examples/archive/`](../archive/). When a different
version already existed there, the additionally archived copy is under
`examples/archive/2026-11-18/`; no distinct version was overwritten. Archived notebooks
retain historical outputs and are not maintained Luna examples.
