# Studio reference

The details behind [Studio](studio.md): how to connect each assistant, the
`tinytroupe` commands, the study folder, and the fields a custom study can
publish. Your assistant uses these on your behalf; you need this page only to
work from a terminal or to write your own study program.

## Connect a host

| Host | Setup and delivery |
|---|---|
| **GitHub Copilot** | Open a trusted project with the current kit, or open the TinyTroupe checkout and name the study folder. Ask the assistant to use `tinytroupe_open_studio`. Start a fresh session after installing or updating the extension. If the app can't find Python, pass the absolute `tinytroupe` executable as `cli` or set `TINYTROUPE_CLI` before starting Copilot. The standalone CLI may require `copilot --experimental` and folder trust. |
| **Claude Code** | From the TinyTroupe checkout, install the optional dependency with `python -m pip install -e ".[claude-channel]"`. From the study folder, run `claude mcp add --scope local tinytroupe -- tinytroupe claude-channel`, then `claude --dangerously-load-development-channels server:tinytroupe`. Review the host's consent prompt; [channel access is a preview](https://code.claude.com/docs/en/channels-reference) and may be disabled by policy. Ask Claude to use `open_studio`. **Send to Claude Code** appears only after the connection check. |
| **Codex or an unconnected browser** | Use `tinytroupe serve` in the project or study, then open the printed URL. **Save request → Copy for chat** saves the question and its source; paste the reference into the study's conversation. Saving it alone doesn't notify an assistant. |

If Claude reports “Channels are not currently available”, an MCP connection
alone does not confirm delivery. Check [Claude's channel prerequisites](https://code.claude.com/docs/en/channels)
and [feature-flag requirements](https://code.claude.com/docs/en/env-vars#features-that-need-feature-flag-fetching).
For example, `DO_NOT_TRACK=1` can disable the required feature checks. Keep
your privacy settings if preferred and use **Save request → Copy for chat**.

A connected URL belongs to the conversation that opened it. Don't forward it.
If disconnected, reopen Studio and check the pending request before resending.
`tinytroupe context` exposes its run, turn and revision; `tinytroupe answer ID
"Response" --revision N` records an answer. Starting a new simulation for a
request requires separate authorization (`run --request ID --allow-model-calls`).
The new run doesn't inherit participant memory unless the study restores it.

## Commands and project files

These are the operations the assistant normally performs. Run project commands
in the intended workspace; run `replay`, `context`, `preflight` and `export`
in the study folder. `tinytroupe --help` lists the available commands.

| Task | Command |
|---|---|
| Explore the [seven recordings](studio.md#studio-home-one-project-many-studies) | In a new folder, `tinytroupe project examples`, then `tinytroupe serve` for a manual browser view. Refreshing an earlier example collection selects or adds current recordings; it doesn't replace saved runs or authored study files. |
| Open one recording | `tinytroupe project init my-replay --example focus-group`; in `my-replay`, run `tinytroupe replay`. `--example` installs the recorded edition. `--template` instead starts a procedure to edit: `focus-group`, `advertising`, `market-research` or `custom`. |
| Create a project and study | `tinytroupe project create "Customer research"`, then `tinytroupe study create "First impressions" --template market-research`. For a standalone study, use `tinytroupe project init handoff --template custom --preview`, review the additions, then omit `--preview`. |
| Navigate | `tinytroupe home` lists studies and shared resources. `home --study ID` returns a directory and `route` relative to the original server or bridge URL. `project switch ID` changes the selected project; `select ID --revision N` changes only the active run in a study. Get the revision from `context`. |
| Run a live study | Inspect the trusted Python program, `tinytroupe preflight` and the [call limits](model-profiles.md#bound-an-authorized-run). Only after authorization, use e.g. `tinytroupe run --allow-model-calls --max-model-calls 12`. This caps uncached attempts, not cost or completion. `--local-only` restricts model dispatch, not arbitrary Python I/O. |
| Share an offline report | `tinytroupe export` writes `outputs/<run-id>/report.html`; `tinytroupe export --cross-run` writes `outputs/cross-run/report.html`. Neither needs new inference. Review the report rather than sharing the entire workspace. |

A project can keep reusable materials in `shared/`; each `studies/<study>/` has
its own `brief.md`, `simulation.py`, optional `inputs/`, and `outputs/<run-id>/run.json`.
Sharing a persona definition does not share its memories. `.tinytroupe/workspace.sqlite`
holds local selections and follow-ups. For linked kit updates, see [preview and
apply a reviewed revision](distribution.md#keeping-a-linked-kit-up-to-date).
For a legacy `[OpenAI]` configuration, [migrate a new working copy](model-profiles.md);
neither a replay nor a kit update modifies the saved configuration.

## Resume a study

In the study's `config.ini`, opt in **before** starting:

```ini
[Studio]
PRIVATE_RUN_BUNDLES = True
CHECKPOINT_RETENTION = 2
```

The default is off. Each invocation stores a write-once, SHA-256-checked
snapshot under `.tinytroupe/bundles/<run-id>/`: program and input bytes
(base64 in JSON), the brief, versions and dependency inventory, and a digest
of the non-Studio configuration and destinations. A checkpoint may contain
private participant memories. Do not put secrets in the program or inputs.
The built-in focus group checkpoints a round only after every participant's
action completes. Silence is a valid outcome; a failed worker stops the pilot
before the next checkpoint.

The opening discussion uses the brief as written, without adding a personal
recall task. Put the timing and round instructions in the brief. The report
shows selected public passages in speaking order, not an uncited synthesis.
Each passage must match a distinct turn by that speaker. An ambiguous or
unmatched quotation stops extraction; an empty selection is not a position.

The bundle does not copy environment variables or the study's `config.ini`.
It is local, ignored by Git, **not encrypted**, and not included in exports.
It does not capture arbitrary imported modules, external services or `shared/`
resources. Pin those separately. Keep the folder on trusted storage; delete it
when retention ends, understanding that this removes the ability to resume.

The research snapshot and run evidence are separate from recovery checkpoints.
For each **new invocation**, Studio retains the two latest distinct, verified
boundaries. A superseded checkpoint is retired only after the replacement is
published. Set `CHECKPOINT_RETENTION = all` to retain every distinct boundary;
each saves the full state and can consume substantial disk space. Changing the
setting does not prune earlier runs. Allow space for the snapshot, two retained
states and the next write. A crash can leave an extra unpublished file.

Use `tinytroupe context` after an interruption. A local worker's lost lock
closes the run and its request as partial or failed on the next workspace
access. `last_published_at` is the last confirmed write by the worker;
`recovered_at` records detection, not the time of death. A recovered
record's `finished` closes the registry entry; it is not a duration endpoint.
Studio does not calculate the interrupted step's pace from detection time. A portable
copy without its local ownership index cannot establish whether a worker died.
No process restarts automatically.

For a failed or partial run with `checkpoint_sha256`, review the parent and
what may have run since that checkpoint. In-flight service calls might already
have been charged. Reconcile external effects before proceeding. After fresh
approval, from the same study directory:

```sh
tinytroupe run --resume RUN_ID --allow-model-calls --max-model-calls 12
```

`checkpoints` lists retained SHA-256 identifiers, newest first. A missing or
corrupt latest boundary stops execution. Studio never silently tries an older
one. To explicitly select a retained boundary, add `--checkpoint SHA256`
to the same command after reviewing and approving the extra work. The child
records this choice as `resumed_checkpoint`. A rejected request or a missing
top-level `resume(run, publish, state)` function does not claim a new attempt.

The CLI checks the saved hashes against the current files and runtime. Restore
the original inputs rather than editing historical records. Previously bounded
resources require fresh limits; allowances start over for each invocation.
Only one continuation per parent is allowed. The new run inherits evidence up to
the checkpoint, not later partial work. Its `resumed_from` links the unchanged
parent. Follow that chain to inspect earlier usage. Do not add the parent and
child together as independent respondents. This is not deterministic replay.
`continued_by` in context points to the latest descendant. The original request
tracks the latest attempt's status and result; each prior run keeps its own outcome.

New pilot templates provide the hook for you. Existing study programs are not
overwritten by kit updates. Custom studies define both entry points:

```python
def study(run, publish):
    publish.plan("Read inputs", "Analyze")
    values = read_inputs()
    publish.next_step()
    publish.checkpoint({"values": values})
    analyze(run, values)

def resume(run, publish, state):
    analyze(run, state["values"])
```

`read_inputs` and `analyze` stand for your study functions. Save JSON data
after a completed repeat-safe unit, outside open scenes, with workers joined.
Return from the final stage normally. With snapshots off, `checkpoint` does
nothing. A checkpoint saves the public record and private state, not Python's
stack, open connections or arbitrary objects. Never reconstruct memories from
the transcript or automatically retry an uncertain real-world write.

`run` writes one JSON result to stdout on success. Diagnostics and study output
go to stderr. Early exits, including `sys.exit(0)` inside the procedure, are
failures. Inspect `context` rather than retrying blindly.

## Publish a custom run

Studio checks turn references, speaker/action type, verbatim excerpts and
ordered emphasis before publishing progress, checkpointing or completing.
An invalid finding stops the procedure. The original partial record remains
on disk for inspection. `context`, Studio and both export types omit rejected
findings and report their positions and reasons in `evidence_issues`. Valid
findings remain readable. A structurally valid citation is not proof that an
interpretation is scientifically justified.

Implement `study(run, publish)` in `simulation.py`. A run is one invocation;
keep inputs, configuration and source references, and don't reuse a run ID
for a retry. The [shift-handoff program](../../examples/studio/shift_handoff/simulation.py)
shows how to capture an ordered exchange without requiring a vote or even a reply.

**Progress.** Declare phases with `publish.plan("Prepare cast", "Run interviews",
"Extract findings")`. Call `publish.next_step()` at real boundaries and
`publish.units(done, total)` for measured work. On the first `publish.substep(...)`,
pass `plan=[...]` for known activities; report `done, total` as work lands.
Call `publish()` when report data changes. Studio weights planned phases equally.
Elapsed time per completed item is not an ETA; retries, time and model tokens
aren't progress. For a replay, use `procedure_steps` with a `title`, `detail`
and optional `source`, not reconstructed live milestones.

For verified observations of an older run, a run-scoped `phase-observations.json`
can supply `started`/`finished` ISO timestamps by step ID and `substeps` by
label. Native timings take precedence. `progress-notes.json` can annotate stage
IDs with `{as_of, text, confirmed}` checklist entries; notes don't override producer counts.

**Evidence.** Capture engine events with `record_scene(run, world_or_person,
round_number)` from `tinytroupe.studio.starters`. For an external source, a
turn in `run["turns"]` has `id`, `speaker`, `round` and `text`; structured
events also carry `kind`, `type` and optional `target`. The source of a stimulus
is not its recipient. Cite public speech in a finding's `evidence` and other
public actions in `event_evidence`; don't quote thoughts, prompts or an
extractor's summary as participant speech. A tool request is not proof of its outcome.

| Optional run data | What to publish |
|---|---|
| `sample` | A `frame`, optional numeric `target`, `group_label`, and `plan` rows (`label`, `group`, `count`). Add public `members` with a unique `name` and optional `group`, `bio` or recorded `outcome`. Set `outcome_label` for the measure. Use `ordered: true` and member timestamps only when the sequence and times are known. Export includes aggregate composition, not the participant directory. |
| `findings` | Give each finding a `title`, `detail` and supporting turn IDs. Optional `excerpts` map spoken IDs to exact substrings; `excerpt_emphasis` maps those IDs to exact phrases in order. Keep qualifications. `next_question` proposes a follow-up, not a result. |
| `source_checks` | Map a block name to `{"claim": "...", "finding": "..."}` entries. The finding title must match; for `draft`, each claim must match one unique, non-overlapping phrase in the artifact. For a retrospective note, use `outputs/<run-id>/source-checks.json`. |
| `concepts` | A `title`, `summary`, `source` and `items` with `title`, `workflow`, `tradeoff`. Optional `original` preserves source wording; `lead` introduces the interpretation. Item order isn't a ranking. |
| `rating_control` | For comparable integer rating scales, identify the control group's key and include every category, even zero counts. Compare shares of each group's valid responses; retain missing answers separately. A CSV alone doesn't establish comparability. |
| `model_settings` | For a custom engine record public `parameters` and their `source`. Separate participant and report models; use `model_free: true` for no inference. Never publish credentials, endpoints, prompts or private memories. Verified historical settings can go in `outputs/<run-id>/model-settings.json`; current config is not evidence of old settings. |

**Post-run interviews.** Unlike an assistant follow-up, each sent interview
turn generates a new reply under the original participant's verified model
and destination. **Simulation memory** uses a private copy of saved state;
**Fresh memory** uses the persona without simulation history. Model-free
runs, notebook replays and records without a valid private binding are
ineligible. Live runs can checkpoint eligible named agents automatically;
use `checkpoint_people(Path.cwd(), run, participants)` from
`tinytroupe.studio.interview_engine` for an explicit cast, or set
`run["interview_people"] = []` to opt out. `.tinytroupe/interviews/` can contain
private stimuli and thought text; neither it nor subsequent replies belongs
in an exported research report.

## Compose the canvas

Set `run["default_blocks"]` to the blocks that answer the study's question.
For example, `[["comparison", "findings"], "conversation"]` puts results and
findings together, with the transcript below. Each block appears at most once.
`tinytroupe context` lists available blocks. To change the local layout without
rewriting a run, use `tinytroupe compose comparison+findings conversation
--revision N`. A local composition takes precedence over run and template defaults.

For custom HTML, use [`StudyComponents`](../../tinytroupe/studio/components.py).
`parts.block("conversation")` renders cited evidence in report mode;
`parts.event("t2", scope="highlight")` can show the same event elsewhere.
Give repeated events distinct scopes. Add `parts.sources()` if findings need
citation targets without a transcript. The [transparent stickers](../assets/stickers/)
are optional illustrations, never evidence or participant portraits.

## Compare saved runs

The heading comes from the saved run questions, never an edited brief.
Different questions receive a neutral heading. For each comparable measure,
an unfinished or empty continuation does not displace its parent's counts.
A later contribution replaces an earlier one only when it preserves earlier
counts, coverage and identified ballots. Check the contribution notes for any
conflicts. The original records remain available for inspection.

**Joint findings** answers the study question across runs; **Run diagnostics**
compares the evidence and execution of each run. Pool counts only for compatible
questions, measures and materials. Don't count a replay of the same observations
as new people or multiply a shared control by the number of runs. A matching
option label does not make different ads the same stimulus. If comparing
strategies across different ads, define a common `first_choice_measure` with a
`label` and an explicit map of each run's options to `categories`.

To add a reviewed synthesis, write `outputs/cross-run/analysis.json`:

| Field | Contents |
|---|---|
| `headline`, `summary`, `limitations`, `source` | The joint result, its scope and provenance. |
| `themes` | Each has a `title`, `detail`, optional short `overview`, and optional `voices`. Each voice cites a full `run` ID, public spoken `turn` ID and exact `excerpt`; optional `emphasis` preserves phrase order. Turn IDs can recur in different runs. |
| `runs` | Key entries by full run ID and give each a diagnostic `note`. An optional top-level `measure` (`label`, `rule`) defines each run's `result: [valid, assessed]`. Omit unmeasured values. `recovered_ballots` must cite the original `turn`, `score` and exact `quote`; don't fill an already-counted or contradictory answer. |
| `diagnosis`, `next_test` | What differed and what would distinguish a model effect from a change in sampling, procedure or extraction. |
| `sampling_note`, `realism`, `context` | Optional. A realism review supplies `summary` and `criteria`. Each criterion names an `aspect` and per-run `cells` with `judgment`, `reason`, optional supporting `turns` and optional `rating` (`strong`, `mixed`, `concern`). A reference `context` has `label`, HTTPS `url` and `scope`. A missing assessment is not a failure. |

For one run, use `quality_review` or `outputs/<run-id>/quality-review.json`
with `summary`, `source` and `criteria` (`aspect`, `judgment`, `reason`, optional
public `turns`). A partial run can carry retrospective `findings` in
`outputs/<run-id>/editorial-review.json`. If extraction stopped before the first
finding, Insights and the export label these findings as a retrospective review.
Keep interpretations separate from
the recorded events and counts. See the [reporting skill](../../.agents/skills/present-study-results/SKILL.md)
for how to choose evidence and verify the exported report.
