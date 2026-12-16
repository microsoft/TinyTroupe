# TinyTroupe Studio

Studio lets you run simulation studies by talking to your AI assistant. You
describe what you want to learn; the assistant sets up a study folder, writes
an editable procedure, runs it with your approval and shows the results in a
**canvas** beside chat. [Working with AI assistants](agentic-capabilities.md)
explains the skills and the `tinytroupe` CLI behind this.

**Start with a recording.** Follow a finding back to a speaker, then save a
question for your assistant. A saved question is not a new interview. Recorded
participants are read-only; only eligible live studies offer new chats. When
you are ready for a pilot, review the program, routes and likely cost first.
If a run stops, Studio keeps its evidence. A continuation starts only after
you review the last private checkpoint and approve another invocation.

A few terms:

- A **study** asks one question. Its folder holds `brief.md` (the design),
  `simulation.py` (the procedure, in ordinary Python), optional `inputs/` and
  the recorded `outputs/`.
- A **run** is one recorded execution or replay of a study. Earlier runs are
  kept; selecting one changes what you see, not what happened.
- A **project** groups related studies and can share materials, such as persona
  definitions, in its `shared/` folder.

## Studio Home: one project, many studies

After [installing TinyTroupe](../../README.md#installation), open your assistant
in the TinyTroupe checkout (or anywhere, if you installed the [study plugin](plugins.md)) and ask:

> Set up the recorded examples in a new folder and open Studio Home beside our chat. Don't run a new simulation.

Home lists the project's studies. The seven examples replay the saved results
of the maintained notebooks: no notebook cells run and no model is called.
See the [visual gallery](../../examples/gallery.md) for five side-by-side
comparisons with the notebooks, from a single interview to a survey of 50 shoppers.

<details>
<summary>The seven recordings and their replay names</summary>

| Study on Home | Replay ID |
|---|---|
| Customer interview | `customer-interview` |
| Product brainstorming | `focus-group` |
| TV advertisement evaluation | `advertising` |
| Bottled gazpacho market research | `market-research` |
| Storytelling device rankings | `storytelling-devices` |
| Persona checks | `persona-validation` |
| Apartment ad creation | `apartment-ad` |

</details>

## A study in the assistant side pane

Open **Bottled gazpacho market research → Overview**. The highest purchase-intent
rating got **0 of 50** simulated votes and **7 of 50** human survey votes.
These are stated intentions in separate samples, not purchases.

<a href="../screenshots/studio-pane-distribution.png"><img src="../screenshots/studio-pane-distribution.png" width="600" alt="Overview compares all five purchase-intent ratings for 50 simulated shoppers and 50 human survey respondents, with a chart and exact counts."></a>

Open **Insights → Jeffrey Landry ↗ → Event details**. Jeffrey rated the soup
4 but had never tried it. His turn `g38` cites notebook cell 31, output 38.
Choose **Ask about this turn** to discuss that qualification in chat.

<details>
<summary>See the four clicks: Home → finding → source turn → follow-up</summary>

**Home:** choose the gazpacho replay.

<a href="../screenshots/studio-pane-home.png"><img src="../screenshots/studio-pane-home.png" width="600" alt="Studio Home shows the bottled gazpacho study with one current notebook replay."></a>

**Insights:** select Jeffrey's name beneath the finding.

<a href="../screenshots/studio-pane-insight.png"><img src="../screenshots/studio-pane-insight.png" width="600" alt="The finding shows Jeffrey Landry's and Denise Whitmore's contrasting quotes, ratings and speaker links."></a>

**Event details:** check his words and their source.

<a href="../screenshots/studio-pane-turn.png"><img src="../screenshots/studio-pane-turn.png" width="600" alt="Jeffrey's public TALK turn g38 with its notebook cell and output reference expanded."></a>

**Ask about this turn:** the draft keeps `g38` attached.

<a href="../screenshots/studio-pane-follow-up.png"><img src="../screenshots/studio-pane-follow-up.png" width="600" alt="The unsent question ‘What made Jeffrey hesitate?’ is attached to g38 in the Copilot follow-up form."></a>

</details>

### Try the focus group without a model account

Ask *“Show me Lisa's proposal in Product brainstorming.”* In **Insights**, select
**Lisa Carter · t1** to read her own words. A spoken proposal shows that she made
the suggestion, not that the feature would work or that the group agreed.

<details>
<summary>The same replay from a terminal</summary>

```sh
tinytroupe project init word-workshop --example focus-group
cd word-workshop
tinytroupe replay
tinytroupe serve    # prints a local URL; or: tinytroupe export
```

</details>

## Author a study

Start from what you want to observe, not from a survey:

> Draft a study of what gets lost in a shift handoff. Show me the procedure and budget before running anything.

The assistant writes the question, roles, materials, procedure and limitations
in `brief.md`, and the procedure as a `study(run, publish)` function in
`simulation.py`. Review and edit both. Evidence can be a request, a refusal,
a sequence of actions or a created document; a score or vote is optional.

Studies begin from a **template**, which is a starting procedure, not a skill:

| Template | Starting procedure |
|---|---|
| `focus-group` | Two perspectives discuss the brief. The starter selects verbatim passages from each speaker’s public turns, including later objections. |
| `market-research` | One stimulus, independent ratings, and an optional comparison with survey counts in `inputs/survey.csv`. |
| `advertising` | Two ads built from the same facts, shown in alternating order, then first choices and reasons. |
| `custom` | Your own procedure: an interview, an experiment, a forecast or an external pipeline. |

### Worked custom study: a shift handoff

The [handoff example](../../examples/studio/shift_handoff/) gives only the
outgoing coordinator the new pickup desk. It records who first **says** the desk
name in two ordered rounds: receiving the update is not saying it, and saying
it is not proof the parcel was collected. Ask the assistant to copy its brief and
program into a fresh `custom` study.

### Approve a live run

Before a live run, ask the assistant to show you:

- the program that will run (study code runs with **your** permissions, so run only programs you trust);
- the model routes from `tinytroupe preflight`, which calls no model;
- the number of people and rounds, expected cost and any applicable limits.

Only then authorize it. Allowances are off by default. For an expensive study,
ask the assistant to help set a limit. For example,
`tinytroupe run --allow-model-calls --max-model-calls 12`. The limit caps
uncached model attempts, including retries; it is not a cost budget or a promise
of completion. See [model profiles](model-profiles.md#bound-an-authorized-run) for
token limits and [Ollama](ollama.md#usage-instructions) for local-only runs.

While it runs, **Run progress** shows the steps and counts the study actually
publishes, never a guess from elapsed time. If a run stops, inspect what was
recorded before deciding to try again; a retry never overwrites the original.
For long studies, consider [private bundles and resume](studio-reference.md#resume-a-study)
before starting. A fresh invocation can repeat work after the last checkpoint.

## Read the results

Every run has two views. **Study findings** answers the research question;
**Simulation quality** shows what that run can and cannot establish. Ask the
assistant to explain a finding and show its source. Keep separate what a person
said from what they were told, an action from a claimed outcome, and an extracted
summary from its sources. Agreement among simulated people is not evidence that
real people agree.

With two or more saved runs, **Cross-run analysis** separates *joint findings*,
pooled only where the runs are comparable, from *run diagnostics*.

### One canvas, one conversation

Ask *“Open this study connected to our chat.”* Copilot uses a project extension
and Claude Code an optional channel; in Codex or a plain browser, use
**Save request → Copy for chat**. See [Connect a host](studio-reference.md#connect-a-host).
A question from the canvas asks the assistant about recorded evidence. It never
starts a new simulation, and connected URLs are private to your conversation.

### Talk to a participant after the run

**Ask about this turn** addresses your *assistant*. **+ New chat** instead
interviews a *simulated participant* from an eligible live run (not a notebook
replay). Each message you send authorizes a new reply, which may take several
model calls. The interview is not evidence from the original run.

### Share the result

Ask *“Export this run as an offline report.”* The assistant runs `tinytroupe
export` and writes a standalone `report.html` with the cited evidence. Review it
before sharing; the raw run record and private interview files can contain more.

## Kit installation and updates

The **Studio kit** is what makes a folder a Studio project: `AGENTS.md`, the
study skills and the integrations for each assistant. Every new study gets it.

**Add Studio to an existing repository.** Ask your assistant to set up a study
there, or run `tinytroupe project init PATH --preview` to list the files the kit
would add. The kit never replaces existing files; if some already exist, such as
your own `AGENTS.md`, put the study in a subfolder.

**Keep the kit up to date.** When you create a project you can link it to a
local TinyTroupe checkout or the official repository (`--source`). Ask the
assistant to [check for kit updates](distribution.md#keeping-a-linked-kit-up-to-date)
and review the changes before applying them. Updates never touch your brief,
program, configuration or saved runs.

For the commands, file formats and run-record fields, see the [Studio reference](studio-reference.md).
