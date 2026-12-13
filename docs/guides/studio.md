# TinyTroupe simulation studio

Ask GitHub Copilot **“Start a product brainstorming focus group”** in the
TinyTroupe checkout. It offers to create a separate study before writing
anything. Open that folder in Copilot, Claude Code or Codex. Your question,
program, run records and HTML belong to the folder, not to the conversation.
There is no need to install Copilot to use the other assistants.

The kit includes three shared workflows: [Design and run a study](../../.agents/skills/design-and-run-study/SKILL.md)
plans what evidence to capture, and [Present study results](../../.agents/skills/present-study-results/SKILL.md)
shows how to turn that evidence into a report suited to the question. Use the
second workflow when revising a saved report; a rewrite does not require a new simulation.
Use [Migrate model configuration](../../.agents/skills/migrate-model-config/SKILL.md)
for a new working copy of an older configuration. It needs neither the engine
nor a model account. Replaying or inspecting a recording requires no migration.

### Studio Home: one project, many studies

A **repository** can hold several **projects**. A project collects related
**studies** and shared resources. A study investigates one question and can
have many **runs**. Home lists each study once, with its question, run count
and selected run's status. **Studio Home** in a study takes you back to its
own project; **Projects** on Home lets you switch or start another project.

For a model-free tour, run `tinytroupe project examples` once in a folder of
your choice, then `tinytroupe serve` there. **TinyTroupe General Examples**
contains five notebook-backed studies: product brainstorming, TV ad evaluation,
bottled gazpacho, persona checks, and apartment ad creation. Opening them does
not rerun the notebooks. For connected chat, open the folder with
`tinytroupe_open_studio` instead.

| In Studio Home | From chat or a terminal |
|---|---|
| See the selected project and its shared resources | `tinytroupe home` |
| Open a study | `tinytroupe home --study ID` gives its directory and route |
| Return from a study | `tinytroupe home` in that study gives its project's route |
| Projects → Open project | `tinytroupe project switch ID` |
| Projects → Create project | `tinytroupe project create "Customer research"` |
| New study | `tinytroupe study create "First impressions" --template market-research` |

Chat can navigate the current canvas to any returned `route`, relative to the
**original** local server or bridge URL. In a plain browser, open the same route
on the local server. At the repository root the last project you chose is the
default; inside a project or study, the enclosing project takes precedence.
Explicit study addresses stay put when another tab switches projects. Reopen
Home or refresh it to see work added from chat.
Inside a study with multiple runs, open **Run N of M** above the question to reopen a saved
run, including its own follow-ups and participant chats. Chat uses `tinytroupe
select ID --revision N` for the same operation.

**Cross-run analysis** appears on the project shelf and at the foot of the illustrated study cover once a study has two
saved runs. **Joint findings** answers the research question across runs; **Run diagnostics**
is a separate reading mode, not a neighboring tab. Use the switch at the foot of the cover to change
the entire reader. Joint findings uses the study’s available Overview, Sampling, Materials
and Insights sections, retaining run-specific denominators and citing repeated materials once.
Diagnostics puts one model/run in each column and one aspect in each row. Its Scorecard,
Realism (when evidence exists) and Execution sections separate interview quality,
empirical agreement and pipeline completion. Opening
either view does not select a different run, start inference or change participant chats.
`tinytroupe export --cross-run` writes both perspectives and their cited public turns into one
standalone `outputs/cross-run/report.html`. Ordinary `export` still writes the selected run.

Joint Overview pools compatible rating counts and first choices across finished runs, including
usable results from partial runs. Each response counts once; runs are not equally weighted.
Replays of the same identified source do not add new votes; repeating an interview can produce
a new response, not a new person. A shared reference distribution is shown once, not multiplied
by run count. Open Run diagnostics to compare individual distributions and quality.
Without an editorial review, Studio also groups identical published findings without inferring consensus.
For a richer synthesis, add
`outputs/cross-run/analysis.json` in the study. It contains:

- `headline`, `summary`, `limitations`, `source`: the joint result, scope and provenance.
- `themes`: objects with `title`, `detail` and optional `voices`. Each voice names a reviewed
  `run` (full ID), `turn` (public spoken ID), `excerpt` (exact substring) and optional
  `emphasis` (exact phrases in order). IDs such as `t3` can recur across runs.
  Overview previews up to three themes with an inspectable public turn and its source run;
  `overview` optionally supplies shorter editorial text. Individual findings accept the same
  optional text. When a partial run has a saved `outputs/<run-id>/editorial-review.json`
  with `findings` in the normal run format, its highlights are identified as retrospective.
- `runs`: keyed by full reviewed run ID, each with a diagnostic `note`. Optionally add
  `measure: {"label": "...", "rule": "..."}` at the top level and a `result: [valid, assessed]`
  per run. Omit an unmeasured result; don't report it as zero.
  For a missed rating verified in a saved interview, a run entry can supply `recovered_ballots`:
  each names `turn`, `score` (a scale key) and `quote` (an exact public excerpt expressing that score).
  Recoveries enter the pooled reading separately from original ballots; diagnostics retains the
  original tally. Do not count contradictory answers or recover a slot already counted.
- `diagnosis` and `next_test`: what differed on a named criterion and what would distinguish
  model effects from changes in sampling, materials, execution or extraction.
- Optional `sampling_note` interprets the joint sample table. `realism` contains an editorial
  `summary` and `criteria`, each with an `aspect` and `cells` keyed by reviewed run ID.
  Each cell gives `judgment`, `reason` and optionally supporting public `turns` in that run.
  When the evidence supports a visual judgment, also set `rating` to `strong` (✓ meets the
  criterion), `mixed` (◐ material strengths and limits), or `concern` (! a clear shortfall).
  Use the same criterion for every run in a row. The Scorecard puts these editorial marks
  below the measured bars; Realism keeps the reasons and citations. Omit `rating` rather
  than guessing from the wording or model. A missing rating is not a failure. Bars for
  control mismatch run from 0% to 100%: shorter means closer to that run’s named control.
  Optional `context: {label, url, scope}` names an HTTPS reference and what it can establish.
  Use these qualitative judgments for plausibility, not as probabilities of resembling humans.
  When a run records comparable ratings and a named `rating_control`, diagnostics measures
  its distribution mismatch against that control. Missing assessments stay unscored.

A newer finished run contributes compatible counts immediately on reopening the view and
appears in diagnostics, even if the editorial review has not yet been refreshed.
The review is a study artifact, never a run.

Even the **first run** has a **Study findings / Simulation quality** switch in its header.
Quality checks use only that run's recorded sample, denominators, public evidence links,
execution and any named rating control. Missing empirical evidence stays unmeasured.
To add a qualitative assessment, set `quality_review` in the run, or save a retrospective
`outputs/<run-id>/quality-review.json` without changing its history. Supply a `summary`,
the review `source`, and `criteria`: each has `aspect`, `judgment`, `reason`, and optionally
`turns` (public spoken IDs in this run). The ordinary offline export retains the switch.

A new project lives at `projects/<project>/`, with `studies/<study>/` for
each study's brief, program, inputs and outputs. Each study can still travel
independently. The optional `shared/` folder takes ordinary files: for
example, two study programs can both read
`Path(__file__).resolve().parents[2] / "shared" / "personas.json"`. Home lists
the resources by name; it does not serve their contents. Sharing a persona
definition does not share simulation memory, interview history or drafts.
An existing standalone study gets its own Home without moving files. Project
and study creation never replace existing directories or start model calls.

### Try the focus group without a model account

Install TinyTroupe from this checkout (`python -m pip install -e .`) or from a
revision containing the studio. The installed command is `tinytroupe`.

```console
tinytroupe project init word-workshop --template focus-group
cd word-workshop
tinytroupe replay
tinytroupe serve
```

Open the printed local URL beside chat. In Copilot hosts with a browser canvas,
the assistant opens it in the side pane. A browser tab beside Claude Code,
Codex or a terminal shows the same page, including for non-Git folders.
Studio and newly exported HTML reports use the light palette regardless of your system appearance.
Leave the server running while viewing; interrupt it when finished. A second
terminal in the same study can run `tinytroupe context` or `tinytroupe export`.
In this project `replay` creates a **recorded excerpt** of the Product Brainstorming notebook,
not a new run of your brief. Exact turn references lead back to notebook
outputs; the two findings are editorial interpretations.

### Compare three TV advertisements

```console
tinytroupe project init tv-screen-test --template advertising
cd tv-screen-test
tinytroupe replay
tinytroupe serve
```

The TV replay uses all 30 extracted choices from **Advertisement for TV**,
not the single-agent warm-up. The ranked bars show the share of valid votes;
the ballot strip shows each recorded choice. Read the three original ads
and follow the evidence links for examples of why different people chose
differently. A winner means *most selected by this simulated group*, not
higher real-world sales. The installed examples are also available explicitly
with `tinytroupe replay --example advertising` or `--example focus-group`.
`tinytroupe export` keeps the charts and artwork in the offline HTML report.
For a *new* advertising run, edit the brief and program; the live starter
creates and compares apartment ads rather than replaying the TV results.

### Compare bottled gazpacho with a human survey

Initialize a `--template market-research` project, then run `tinytroupe replay`
and `tinytroupe serve` inside it. Or use `tinytroupe replay --example market-research`
in an existing project. This example compares the [baseline notebook](../../examples/Bottled%20Gazpacho%20Market%20Research%205.ipynb)
with the `Vote` column of the [July 19 survey](../../data/empirical/07.19.2025%20-%20Market%20Research%20-%20Bottled%20Gazpacho%20-%20Raw%20Data.csv).
Compare all five ratings, not just the means. Each group contributed 50 valid
responses; only aggregate human votes travel with the example. This is an
offline replay, not the separate behavior-correction experiment or a sales forecast.

The study opens on **Overview**. The paired bars use one zero baseline so you
can compare the shapes of the simulated and survey distributions at a glance.
The table directly below gives the counts and shares for every rating and the
signed percentage-point errors against the human survey. The mean was close
(2.82 vs. 2.86), but the simulation missed both extremes. The observed distributions
are 46% apart in total variation: that share would have to move between ratings
to match the survey. Sample standard deviations and the notebook’s statistical
tests distinguish similarity in the mean from similarity in the distribution.
The steps below explain how the sample was built, questioned and compared.
**Insights** pairs contrasting voices from the simulation with questions
to test. Each citation shows that shopper’s recorded purchase intent on the
1–5 scale, outside the quotation. Select the speaker to read the response in
context. All 50 spoken answers are available in the interactive study; the
offline export includes only cited speech. None of these voices explain the
human respondents’ choices. **Sampling** separates the factory’s planned
age bands from the ages in the 50 generated profiles. Scrub the **Generation
timeline** to see the sample at a particular generation event, or inspect that
agent. The order and times are from the notebook log, not a newly running
simulation. Browse by age band, search profiles, or filter by extracted intent.
The extractor’s interpretation is labeled separately from the participant’s
spoken words. No individual human survey records appear in the explorer.

Other studies can add the `population` block to `run["default_blocks"]`.
Publish a `run["sample"]` object with a `frame`, optional numeric `target`,
`group_label`, and optional `plan` rows (`label`, `group`, integer `count`).
Append public `members` with unique `name` and optional `group`, `bio`, `outcome`
and extractor `note`. Use `ordered: true` only for a known generation sequence;
`at` is the optional recorded time per member. Call `publish()` as new agents
arrive to update the live counts. This component reads published fields only,
not checkpoints. Exports include the final aggregate composition and sampling
method, not the participant directory. The Gazpacho fixture can be rebuilt offline
with `python examples/studio/build_gazpacho_sample.py`.

**Technical details** on a study cover reveals the selected run’s model, backend and
recorded settings in place, including in the script-free export. **Simulation quality**
shows the key settings directly. Joint reports similarly keep the per-run model list
under **Source models and settings**, so a long history does not bury the aggregate.
TinyTroupe snapshots a public
allowlist of configured values when a live program publishes its matching `model`
and `backend`. These are configuration values, not proof of every request’s
overrides. For other engines, set `run["model_settings"]` with `parameters` and
a short public `source`. A separate `report_model` identifies the model that
wrote the synthesis; `model_free: true` explicitly marks a run without inference.
Never put endpoints, credentials, prompts or private memories in this metadata.
For a finished run, verified historical settings can be supplied in
`outputs/<run-id>/model-settings.json` with the same fields, without changing
the run or its interview authorization. Missing information stays unrecorded.

Each tab should answer a distinct reader question. Empty sections don't get
tabs; a standalone cast appears as a short roster at the end of Overview,
not a duplicate of Participant files or chat. If Overview is the only view,
Studio omits the tab strip. Comparisons and measured results go
directly in Overview, the population explorer in Sampling, and editorial themes and the
conversation in Insights. A composed side-by-side row stays together in its first
block’s tab. Views keep their own links, including links directly to a turn.
For recorded studies, provide `run["procedure_steps"]` as a list of `title`,
`detail` and optional `source` fields; for live runs, Overview uses the actual
published milestones. A finding may supply `excerpts` (cited spoken turn IDs
mapped to verbatim substrings) and a `next_question` to distinguish a proposed
experiment from what the study established. To help readers skim, a finding
can add `excerpt_emphasis`, keyed by those same turn IDs, e.g.
`{"g64": ["$2–3 on sale"]}`. Choose a short phrase or two, exactly as spoken
and in reading order. Keep negations and conditions that change the meaning.
Studio adds editorial bold only inside the snippet; the source turn stays plain.
When a cited speaker matches a public sample member by exact name, Studio shows
that member’s recorded `outcome` next to the link. Set `sample.outcome_label`
to name the measure and scale (for example, `Purchase intent (1–5)`).
Missing selections stay absent; Studio never infers them from speech or group counts.
Export remains a script-free linear
report, with section links instead of tabs.

For a set of proposals, use the `concepts` Overview block rather than putting
a numbered list in a single draft's source brief. Set `run["concepts"]` to
`title`, `summary`, `source` and an `items` list. Each item has a `title`,
`workflow` and `tradeoff`; an optional `original` with those same three fields
keeps source wording alongside a concise editorial reading. An optional `lead`
(`title`, `text`, `source`) introduces the finding separately from the proposals.
The order reflects the source, not a vote.

For a two-group `comparison` on a numeric integer rating scale, set
`run["rating_control"]` to the control group’s key. Publish a count for every
rating in both groups, including zeroes. Studio compares each group’s share of
its own valid responses, not individual respondent pairs. Other comparisons
remain descriptive tables; they do not acquire an implicit control.

### Inspect a persona or a generated draft

Attach a qualification to the result it changes, not only to the final limitations
paragraph. `source_checks` is an optional mapping from report block to a list of
`{"claim": "...", "finding": "..."}` entries. The finding must match one published
finding title in that run; its explanation and public evidence appear with the result.
For `draft`, each claim must occur verbatim, uniquely and without overlap in the
draft text. The phrase links directly to the note, without rewriting the artifact.
For a past run, save the same mapping in `outputs/<run-id>/source-checks.json`
instead of revising the run. Do not infer verification from silence or sentiment.
Leave checks absent for studies that do not need them.

Two further notebook replays work in any initialized study folder:

- `tinytroupe replay --example persona-validation` shows the [banker and monk](../../examples/Creating%20and%20Validating%20Agents.ipynb),
  and their scores in a persona-by-brief table. Select a score to compare the original
  expectations with the validator’s explanation. “Not tested” marks an absent interview,
  not a zero. Compare the monk under the monk and banker expectations; the score measures fit, not realism.
- `tinytroupe replay --example apartment-ad` shows the [apartment focus group’s extracted listing](../../examples/Create%20Ad%20for%20Apartment.ipynb)
  beside the original property brief. Trace the proposed virtual tour into the final copy.
  Unlike the TV example, there was no ballot or winning ad.

Use `tinytroupe serve` to explore the selected replay, or `tinytroupe export` for a standalone report.

### Read a conversation

The transcript follows the order in which the simulation emitted events.
Read **All events** to see what arrived, what an agent did next, and when the
world advanced or an intervention triggered. Switch to **Speech only** to
read the participants’ own words. A delivered message is not a second vote or
a second speaker. Inner events mark that an agent thought, not something
anyone heard; the starter does not record the agent’s thought text, cognitive
state, or image bytes. Image references and simulation times, when present,
are available in event details.

The Persona Checks replay includes three short notebook sequences. Older
replays contain selected speech only: the studio does not reconstruct the
missing events. A turn link always identifies the same event in its saved run.

### Watch a run unfold

Keep Studio open while the study runs. **Run progress** shows the study’s
actual milestones. Expand a step to watch the same structured actions, stimuli
and world events as the transcript, including events from a scene that is
still running. When a study publishes a new `sample.members` entry, the step
adds the name to a compact board. Names wrap to fit the canvas; once the board
fills, it scrolls without pushing the next step down. Select a name to see
the public profile and sampling group. Profiles are counted separately from conversation events.
Runs that did not record a publication step show their cast at the top of Run
progress instead. Each new live phase and substep records its UTC start and finish.
Run progress shows the start in your local time and the elapsed duration, which
stops when the phase completes or is interrupted. Retries and count updates
within a phase do not reset its timer. After the first completed item, a counted
phase or substep shows its average wall time per item: time since **its own
start** divided by its completed count. This includes waiting and retries,
stops at the recorded end, and is not an ETA. Pending steps and untimed recordings
have no invented timestamps. For an older run, an optional run-scoped
`phase-observations.json` can supply verified `started`/`finished` ISO timestamps by
step ID, with `substeps` keyed by label. These appear as **Observed start**;
native timing takes precedence. The view polls for saved changes about every two seconds.
A moving light without a count means *work is underway*, not an estimated
percentage. With a known denominator the bar shows completed units. Interrupted
steps stay marked; steps not reached are not credited.

Report sections appear when their data is first published. For example, an
advertising study can show the ad copy before any ballots, then a provisional
ranking as responses arrive. **Participant files** opens a collapsed side
panel with published profiles and activity. It never reads private memory
checkpoints. The monitor and sidebar are not included in an exported report.
Older recordings without milestone data remain recordings, not simulated live runs.

The built-in pilots publish their own steps. A custom `study(run, publish)` can
declare `publish.plan("Prepare cast", "Run interviews", "Extract findings")`,
call `publish.next_step()` at each boundary, and use `publish.units(done, total)`
for measured work within the current step. Continue to call `publish()` when
report data changes; capture engine events inside `record_scene(run, person,
round_number)` from `tinytroupe_studio.starters`. To publish additional profile
details, set `run["agent_details"]` to a mapping of names to public text fields.
Only include details intended to be visible. Without a plan, Studio tracks a
single execution step rather than guessing the study’s procedure.

Declare known activities with the first one, for example
`publish.substep("Choose groups", plan=["Choose groups", "Assign names"])`,
then `publish.substep("Assign names", done, total)`. With a fixed plan Studio
also shows upcoming activities and refuses to silently skip one. For a factory,
use `factory.initialize_sampling_plan(on_progress=partial(publish.substep, plan=factory.SAMPLING_SUBSTEPS))`
with `partial` from `functools`. A name is not a generated profile; cache restores
do not reenact these steps. An already-running study's `phase-observations.json`
may supply a verified `substep_plan` under its stage ID; pending labels are not
evidence of work.

Expand a phase to see its indented checklist. A checkmark means the phase or
substep finished; an active or interrupted item keeps its status instead.
The overall bar gives each planned phase equal weight. A phase with a measured
unit count uses that fraction; otherwise its declared substeps count equally,
including the measured share of the current one. For example, three completed
substeps plus 25 of 50 names on the fourth gives 87.5% of that phase. Neither
bar predicts runtime. Without a known denominator Studio shows completed work
without guessing a fraction from the clock, retries, or the number of activities
seen so far.
For a run already in flight, optional `outputs/<run-id>/progress-notes.json`
can annotate stage IDs with lists of `{as_of, text}` operator observations.
To present an observed checklist, supply one entry per milestone (including
unfinished ones), each with a boolean `confirmed`. If the running step has no
producer-supplied progress, its bar shows confirmed milestones out of that
checklist, **not** elapsed time or people generated. Notes never alter the
execution record or override a producer's counts.

### Talk to a participant after the run

Choose **+ New chat** in the lower dock and select a participant. **Simulation
memory** is preselected when the run saved that participant’s memory. Press
**Start chat** to continue from the experiment, or choose **Fresh memory** first.
Each conversation gets a named dock slot; select it
to switch without reopening the picker. **Minimize** keeps the slot; **Close**
removes it from the dock. To reopen, select the same participant under **New
chat**. Unsent drafts stay in the browser tab. **Erase chat…** asks before
permanently removing that conversation’s messages and private interview memory.
Erasing does not change the simulation, its original participant checkpoint or
other chats, and is unavailable while a reply is pending. **Ask a follow-up** still addresses your
assistant about the evidence; an **interview** addresses a simulated person.
Opening a pane and writing a draft do not call a model. Before sending, review
the **Simulation model** label. Both memory modes use the backend and model
saved with the run, even if the project's default model changes. The effective
participant text provider (`[TinyPerson.Models]` or the inherited `TEXT`) must
match the recorded backend; configuring only an extractor on that provider
does not authorize an interview. If the backend does not match, the model is unavailable, or the run has no recorded
model (including a model-free rehearsal), Studio won't substitute another
model. Existing messages remain readable. Pressing **Send** authorizes only that
reply, which may require several billable model calls. Opening a pane, reading
past replies, and writing a draft make no model calls. For a custom model-backed study,
record the actual participant `backend` and `model` in `run`; don't set them
for a study that made no model calls.

**Simulation memory** starts from a private copy of the participant's saved
state. **Fresh memory** keeps the same persona but starts without memories of the simulation.
Both modes remember subsequent turns in their own interview. Switching modes
does not rewrite the simulation or erase the other conversation. Notebook
replays do not contain participant checkpoints: if an authored profile is
available (for example Lucas or Evelyn in Persona Checks), explicitly choose
**Fresh memory** to start a chat. Aggregate populations are not individually interviewable.

Live Studio runs automatically checkpoint newly registered TinyPerson agents
named in the population or recorded as speakers. Custom study programs can
choose the cast explicitly by calling `checkpoint_people(Path.cwd(), run,
participants)` from `tinytroupe_studio.interview_engine` before finishing, or
set `run["interview_people"] = []` to skip automatic snapshots. Profiles alone can be
supplied as `run["interview_profiles"]`, a mapping of names to authored
descriptions. Memory snapshots can contain private stimuli and thoughts; they
stay under `.tinytroupe/interviews/`, excluded from Git, HTTP and report exports.
Spoken interview replies are separate from the completed run, available in
the local workspace and `tinytroupe context`, not added to the research report.

### Author a study

| Starter | Procedure and output |
|---|---|
| `focus-group` | Contrast two perspectives, discuss in rounds, then extract proposals and objections tied to speech. |
| `market-research` | Present one stimulus independently, collect purchase-intent ratings and compare distributions. Optional `inputs/survey.csv` has a `rating` column (1–5, blank for missing). Verify question wording, audience, consent and scale before comparing. |
| `advertising` | Create two ads using the same apartment facts, alternate presentation order, then compare first choices, missing votes and reasons. |
| `custom` | Bring a forecast, interview, experiment, or external pipeline. Replace the starter `study()` before running. |

`brief.md` is the research design: question, population, materials, procedure,
measures and limitations. `simulation.py` is ordinary, editable Python.
`inputs/` is optional. Set up [model profiles](model-profiles.md) in the live
program's working `config.ini`: review `[Models]`, the provider and ID in
each `[Model:name]`, and component assignments such as `[ResultsExtractor.Models]`.
An extractor may use a different model than the participants. Never use today's
config to reconstruct what ran in an old study. For a new run,
an assistant subscription does **not** pay for simulation calls. Review the
brief, actual program, rounds, model, extractor calls and budget before
authorizing `tinytroupe run --allow-model-calls`. Never run an untrusted
project program. It has the same privileges as you. No live run is necessary
to open the canvas, change its composition or render a report.

Each run creates `outputs/<id>/run.json`: identifiers, origin and status,
question, population, transcript, findings and limitations. Live pilots
also record the brief, program/input hashes, package/kit/model information and
usage when available. `tinytroupe export` writes self-contained `report.html`
beside it; review it before sharing. Only cited speech is included in the
export by default. The JSON may contain **more** information than the report;
do not distribute it blindly. No real people were interviewed; forecasts and
research insights need independent evidence.

### Reuse the TinyTroupe stickers

The [sticker pack](../stickers/) contains eighteen transparent PNGs derived
from the [cast banner](../TinyTroupe_banner_logo_A_3D_bg-transparent.png) and
the [suitcase stage](../tinytroupe_stage.png). Choose the pose for the action:
the host can welcome or listen, the investigator can examine or take notes,
and the stage can be packed or open. The bulb comes unlit or lit; the
typewriter carries either a blank page or a report. Six backstage cutouts are
available for future layouts: the lectern speaker, director with a script,
reference shelf, calculation console, empty swivel chair, and red cue button.

Use the PNGs in notebooks, slides, or another interface. The studio embeds
compact WebP versions in its HTML so they also work offline. Keep the adjacent
text meaningful without the illustration: these are guides, not participant
portraits, evidence, or a signal that an experiment succeeded.

For an integration, keep the external system as it is. In `study(run, publish)`
append `{"id":"t1","speaker":"…","round":1,"text":"…"}` to `run["turns"]`,
and `{"title":"…","detail":"…","evidence":["t1"]}` to `run["findings"]`.
Call `publish()` at meaningful milestones. The wrapper writes progress and
marks a run completed, partial or failed; never reuse an ID to retry it.
Run state is per invocation, not implicit persistent memory. Save your own
inputs/configuration for exact study reconstruction; model responses may vary.

To capture a live sequence, wrap the scenario operation in
`with record_scene(run, world_or_person, round_number):` from
`tinytroupe_studio.starters`. It does not depend on terminal display settings.
For external sources, a structured turn also has `kind` (`action`, `stimulus`,
`step`, or `intervention`), `type` (for example `TALK` or `CONVERSATION`),
and an optional `target`. `speaker` is the source even for incoming stimuli.
Only `action/TALK` or the untyped speech format can be cited as a quotation.

### Assemble the canvas for your project

The demos use the same components, not five separate pages:

| Demo | Blocks, in reading order |
|---|---|
| Product brainstorming | Findings → conversation → cast |
| TV ads | Vote ranking → creative lineup → findings → conversation |
| Bottled gazpacho | Purchase intent → population and sampling → findings → conversation |
| Persona Checks | Persona checks → findings → conversation |
| Apartment ad | Draft and brief → findings → conversation |

In `simulation.py`, set `run["default_blocks"]` to the layout you want saved
with the run; otherwise the starter supplies one. For example,
`[["comparison", "findings"], "conversation"]` places results and findings
side by side when there is room, with the transcript below. A narrow pane
stacks them in reading order. Each block appears at most once.

`tinytroupe context` lists the available block names and current revision.
To rearrange an existing project without changing its runs, use, for example,
`tinytroupe compose comparison+findings conversation --revision N` with that
revision. This local layout takes precedence over run and starter defaults.
`tinytroupe select ID --revision N` reopens an earlier run.

For a different HTML layout, use `StudyComponents` directly. For example, this
places a highlighted answer above a full set of cited interview excerpts:

```python
from tinytroupe_studio.components import StudyComponents, stylesheet

parts = StudyComponents(run)  # report mode: cited speech only
body = parts.event("t2", scope="highlight") + parts.block("conversation")
html = f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Interview notes</title><style>{stylesheet()}</style><main>{body}</main></html>'
```

Use a distinct `scope` for a repeated event: it changes the HTML anchor,
not the underlying turn ID. `parts.sources()` supplies citation targets
when a layout includes findings but omits the transcript. Interactive
fragments (`interactive=True`) belong in a local Studio with its follow-up
form and script; a standalone report needs neither. In an interactive layout,
`parts.progress()` places the expandable execution monitor and `parts.participants()`
places the collapsed participant inspector. Include `stylesheet(interviews=True)`
for the Studio's interactive styles. Both fragments are empty in report mode.

### One canvas, one conversation

A canvas follow-up saves its source run, selected turn, revision, and question.
Ask your assistant **“Open this study connected to our chat.”** Use the link it
opens, not a previous `tinytroupe serve` tab.

- **GitHub Copilot (recommended):** Open a trusted study repository with the current
  kit, or open the TinyTroupe checkout and name the study folder. The project
  extension provides `tinytroupe_open_studio`. Start a fresh session after installing
  or updating the extension. In the standalone Copilot CLI, extension loading
  may require `copilot --experimental` and folder trust (`copilot help extensions`
  describes the installed version). If the desktop app doesn't inherit your
  Python environment, supply the absolute installed `tinytroupe` executable via the
  tool's `cli` argument or set `TINYTROUPE_CLI` before starting Copilot.
  For a non-Git study, open it from the extension-enabled TinyTroupe checkout.
  **Send to GitHub Copilot** queues the question in that same conversation.
- **Claude Code:** Install the optional Python dependency (`python -m pip install
  -e '.[claude-channel]'` from the TinyTroupe checkout). From the study folder,
  register this server once and launch an **interactive** session:

  ```console
  claude mcp add --scope local tinytroupe -- tinytroupe claude-channel
  claude --dangerously-load-development-channels server:tinytroupe
  ```

  Use the absolute `tinytroupe` executable in the registration if needed. Review
  the custom-channel consent prompt. [Channels are in research preview](https://code.claude.com/docs/en/channels-reference);
  organization policy may disable them. The `open_studio` tool checks the channel
  with a one-time challenge: **Send to Claude Code** appears only after Claude
  receives it and confirms. A notification alone does not prove receipt; the
  saved reply is confirmation. No remote permission prompts are enabled.
- **Plain browser server, Codex, or unavailable integration:** **Save request**
  then **Copy for chat**. Paste the reference into the study's conversation;
  saving alone never wakes an assistant. Exported HTML is read-only.

Connected links are private loopback capabilities: do not forward them. Each
belongs to the conversation that opened it and expires when its provider
exits. Questions and answers persist in the study. If disconnected, open a
fresh studio and inspect the pending question before copying it to chat;
requests are not automatically replayed. Asking a question does not authorize
running a simulation. Chat reads `context`, then either `tinytroupe answer ID
"Response" --revision N`, or, with separate authorization, `tinytroupe run
--request ID --allow-model-calls`. The new run links to the original and
provides the selected excerpt to a fresh cast. A duplicate request cannot
start the same follow-up twice. Local interaction state lives in
`.tinytroupe/workspace.sqlite`. Keep it to resume requests across sessions.

### Kit installation and updates

Use `project init PATH --preview` to inspect file additions in an existing
app. Use a subfolder or reconcile conflicting instructions yourself; the kit
will not replace an existing file. A standalone study never enters Development
Mode, even when its upstream is a local TinyTroupe clone. The mode rules for
working *in* the library live in [AGENTS.md](../../AGENTS.md).

At initialization, optionally pass `--source /path/to/TinyTroupe` or
`--source https://github.com/microsoft/TinyTroupe`. The local path is ignored
by Git. With no source the kit remains usable offline. `tinytroupe project
check` presents file differences and a revision; project instructions ask the
assistant to check on open. After review use `tinytroupe project update
--revision HASH`. Network errors, incompatible protocols or local edits are
not an instruction to replace the project. Updates target managed instructions
and skills and the Copilot extension, **not** briefs, study programs, outputs or your installed library.
Online updates require a revision of upstream `main` that includes the kit.

For the breaking 0.9.0 config change, install the matching TinyTroupe library
in the **new** environment first. The migration skill shipped in kit 1.19;
use kit 1.20 or newer to preserve custom Azure deployment names. A local linked clone can supply
the updated kit offline. For an unlinked or archived study, initialize a
fresh folder from the installed wheel and use **its** migration skill with the
old INI as read-only input. Kit updates install instructions and the helper;
they do **not** rewrite `config.ini` or migrate existing runs.
