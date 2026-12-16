---
name: design-and-run-study
description: Design or operate a TinyTroupe study, from research question and population through an approved run, checkpoint continuation or follow-up.
---

Start with the behavior the researcher wants to observe. For example, two
colleagues might leave a handoff unfinished, seek clarification, use a tool,
or do nothing. Record what occurs, including silence, refusal or an unfinished
task. Don't require everyone to speak, vote, reach consensus or produce a
number. A sequence of actions or a created artifact can answer the question.
Use TinyTroupe directly in an existing Python program if that fits; a notebook,
assistant or Studio project isn't required to use the library.

In a study project, start at `tinytroupe home` to find its studies and shared resources.
Navigate to Home or open a study in the same connected canvas using the `route`
returned by `tinytroupe home` or `tinytroupe home --study ID`, relative to the
bridge's original private URL. For a different project use `tinytroupe project
switch ID` or `tinytroupe project create "Name"`; add a study with `tinytroupe
study create "Name" --template NAME`. Work in the returned study directory.
Read `brief.md`, `simulation.py`, and `tinytroupe context`. Agree on the
population, sampling limitations, materials, procedure, useful evidence and
possible confounds. Put source materials in `inputs/` if useful. Other
programs and libraries may produce inputs or consume results directly.

**Plan backwards from the report.** In the brief, name the reader's question,
the result that would answer it, and what this study cannot establish. Read
the companion `present-study-results` skill before choosing an extractor.
Capture the evidence the reader will need, not just a summary:

- For choices or ratings, define the alternatives, scale direction, unit of
  analysis and valid-response rule. Retain counts (including zero), missing
  answers and the participant's recorded selection for that question. If
  comparing with a control, identify its source, denominator and whether
  observations are paired or independent. Do not fabricate individual ballots
  from an aggregate.
- For discussions, preserve the sequence of public turns, stable speaker and
  turn identifiers, phase and source. Keep stimuli, private thoughts, extractor
  reasoning, generated artifacts and participant speech distinct. Save the
  final synthesis *as well as* the exchanges it summarizes.
- For sampled populations, record the sampling frame, target, strata or quotas,
  realized composition and generation order when known. Publish only permitted
  simulated participant fields. A public `sample.members` entry with a unique
  name, `outcome` and a sample-level `outcome_label` lets Studio place the
  recorded selection beside that speaker's citations.
- For the study header, publish the simulation `model` and `backend` before
  fieldwork. Record key provider settings and their source in `model_settings`
  for custom engines; distinguish configured values from per-call overrides.
  Name a separate report model only when known. Mark explicitly model-free
  runs; never infer historical settings from the current configuration.
- For every live study, declare the phases with `publish.plan(...)`. Break long
  phases into their known activities: on the first `publish.substep(...)` pass
  `plan=[...]`, and publish measured `done, total` counts as work lands.
  Advance only at real boundaries. Studio records phase/substep start and
  duration and rolls measured progress into both the phase and overall bars.
  In chat, report the same completed/total counts and local start plus elapsed
  or final duration. For counted work with at least one completed item, also
  give the average: that step's wall time divided by its completed count,
  not the target. This is not an ETA. If a total or timestamp is unknown, say so; never derive
  progress from time, retries or model tokens. Publish actual events and mark partial or failed
  steps honestly. For replays use documented `procedure_steps`, not simulated
  progress, reconstructed timing or invented dialogue.

Open a connected studio with Copilot's `tinytroupe_open_studio` or Claude's
TinyTroupe channel `open_studio`. Without one, use `tinytroupe serve`.
Open the URL in the browser canvas or beside chat. For an offline tour use `tinytroupe replay`; see
`tinytroupe replay --help` for the available notebook studies. Replays
present recorded results, not a new simulation. For a real simulation show the
program, `tinytroupe preflight` routes for participants, verification, extraction
and any embedding or media operations, plus population, rounds and expected cost.
Unknown pricing is not zero. For a legacy `[OpenAI]`
file, follow `migrate-model-config` in a new working folder first. Obtain
explicit authorization before `tinytroupe run --allow-model-calls`.

**Allowances.** Show whether `[Studio] ENFORCE_LIMITS` is on (default off).
Configured `MAX_MODEL_CALLS` and `MAX_OUTPUT_TOKENS` apply only when on.
For large, parallel or expensive studies, estimate calls including retries,
verification, extraction and embeddings. Offer a small pilot and a per-run
allowance. Help set the INI with permission or add approved `--max-model-calls N`
and/or `--max-output-tokens N`. Pass the same flags to `tinytroupe preflight`
and read `effective_limits` and the status of each required route before approval.
Use the exact `[Studio]` section name. Explicit flags always bind; the tighter limit
wins. These bound uncached attempts and reserved output, not money. Copilot CLI
and custom transports cannot enforce them. Explain this before approval; do not
silently drop a limit or switch providers.

**Continuations.** Before long work, offer `[Studio] PRIVATE_RUN_BUNDLES = True`
only after checking that copying the program, brief, inputs and private state is
appropriate. Keep secrets out of those files. For custom work implement
`resume(run, publish, state)` and `publish.checkpoint(state)` at completed,
repeat-safe units. Never checkpoint an ambiguous external write. A stopped run
is not permission to repeat it. Inspect the parent, latest checkpoint and any
later work; reconcile uncertain effects first. Show what might be repeated
or billed and obtain fresh approval for `tinytroupe run --resume RUN_ID
--allow-model-calls` plus applicable limits. Follow `continued_by` rather than
reusing a consumed parent. By default only two recovery boundaries are kept per
invocation. Never select an earlier `--checkpoint SHA256` without explaining
the additional work and obtaining explicit approval. The child includes earlier evidence,
not a new sample. Do not alter saved files to force compatibility.

For a selected follow-up inspect the saved request and parent turn; pass its ID with
`--request ID`. A new run is not a continuation of the participants' memory
unless the project program explicitly restores it. Verify the resulting
record. Never fabricate results or silently retry a partially completed run.
Hand the selected run, source locations and known evidence gaps to
`present-study-results`. If the report seems thin, inspect what was recorded
before proposing another simulation.
