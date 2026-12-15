# Working with AI assistants

TinyTroupe is a Python library you can use on your own. An AI assistant such as
GitHub Copilot, Claude Code or Codex can also work with it for you, in two ways:

- **On your studies:** setting up a project, designing and running simulations,
  and reporting what happened. This is [Studio](studio.md).
- **On TinyTroupe itself:** developing the library, its skills and Studio, and
  helping maintainers with community contributions.

## Skills, the CLI and the canvas

Three pieces work together:

```mermaid
flowchart LR
  You -- asks in chat --> A[AI assistant]
  A -- follows --> S[Skills]
  A -- runs --> C["tinytroupe CLI"]
  C -- reads and writes --> F[Study folder]
  F -- shown in --> V[Studio canvas]
  V -- follow-up questions --> A
```

| Piece | What it is |
|---|---|
| **Skill** | A `SKILL.md` file of instructions that teaches the assistant *how* to do a task: what to ask you, which files to prepare, which commands to run and what evidence to check. You don't run a skill; you ask for an outcome and the assistant follows it. |
| **`tinytroupe` CLI** | The command-line tool installed with the Python package. It creates projects and studies, replays recordings, previews model routes, runs approved simulations and exports reports. The assistant normally runs it for you; the [Studio reference](studio-reference.md#commands-and-project-files) lists the commands if you prefer a terminal. |
| **Studio canvas** | The visual reader beside chat. It shows a study's results, sample and transcript, and lets you send a question about any recorded turn back to the assistant. |

Everything that matters lives in the study folder: the brief, the editable
program, inputs and run records. The chat is disposable; the folder is not.

## Study skills

These are the skills an assistant uses for your simulations.

| Skill | Ask, for example | What the assistant does |
|---|---|---|
| [`start-simulation-project`](../../.agents/skills/start-simulation-project/SKILL.md) | “Set up a separate study folder for a shift-handoff study.” | Agrees on a folder and a starting template, previews the files it will add, then creates the study. |
| [`design-and-run-study`](../../.agents/skills/design-and-run-study/SKILL.md) | “Draft the procedure. Show me what would run; don't start it.” | Writes `brief.md` and `simulation.py`, shows routes and applicable limits with `tinytroupe preflight`, and runs only after you approve. |
| [`present-study-results`](../../.agents/skills/present-study-results/SKILL.md) | “Which turn supports this finding? Export the report.” | Reads the recorded run, checks each claim against its evidence, arranges the canvas and exports a standalone report. No new simulation is needed. |
| [`migrate-model-config`](../../.agents/skills/migrate-model-config/SKILL.md) | “Migrate my old `config.ini`.” | Converts a legacy `[OpenAI]` configuration to [model profiles](model-profiles.md), offline, in a new copy. |

## Development and maintainer skills

A separate set serves people who work on TinyTroupe itself:
[`develop-tinytroupe`](../../.agents/skills/develop-tinytroupe/SKILL.md) for changes
to the library, Studio, kit or skills, and `maintainer-status` and `maintainer-intake`
for community maintenance. None of them is needed to run a study.

## Modes and workspaces

The assistant behaves differently depending on where it works. The repository's
[AGENTS.md](../../AGENTS.md) defines this:

| Workspace | Mode | What the assistant does |
|---|---|---|
| A **study project** (a folder created by Studio) | Always **User Mode** | Works on your study: programs, inputs, custom extractors and reports. It never changes TinyTroupe itself. |
| The **TinyTroupe checkout** | **User Mode** by default; **Development Mode** on explicit request | In User Mode it offers to create a separate study folder. In Development Mode it changes the library and announces each mode switch prominently. |

Modes set the scope of the work, not file permissions.

## Where the skills come from

- **The TinyTroupe checkout** has all skills in [`.agents/skills/`](../../.agents/skills/), plus `AGENTS.md`.
- **A study project** gets its own copy through the **Studio kit**: `AGENTS.md`,
  the study skills and the integrations for each host. Later conversations in
  that folder pick up the work where it stopped.
- **Plugins** are an optional third route. [Add `microsoft/TinyTroupe` as a
  marketplace](plugins.md#install-from-github) in Copilot CLI, Claude Code or
  Codex CLI. Install `tinytroupe-study` or `tinytroupe-maintainer` before any
  project exists, even if you use a [custom Python build](plugins.md#use-a-fork-or-local-checkout).

None of these installs the Python package or the CLI; [install TinyTroupe](../../README.md#installation) for that.

## Supported assistants

All three hosts use the same skills. They differ in how the canvas talks back to chat:

| Host | Canvas connection |
|---|---|
| **GitHub Copilot** (reference host) | A project extension opens Studio in the side pane. **Send to GitHub Copilot** queues a question in the same conversation. |
| **Claude Code** | An optional channel (research preview) delivers canvas questions to an interactive session after a connection check. |
| **Codex**, or any browser | No live connection: use **Save request → Copy for chat** and paste the reference into chat. |

See [Connect a host](studio-reference.md#connect-a-host) for setup.

## What stays under your control

- **You approve live runs.** Opening, replaying, inspecting and exporting never
  call a simulation model. Starting or resuming needs explicit authorization;
  a canvas question never starts a run. [Allowances](model-profiles.md#bound-an-authorized-run)
  are optional. Ask the assistant to help set them for expensive deployments.
- **The assistant is not the simulation's model provider.** Your assistant
  subscription does not pay for simulation calls; the [model profiles](model-profiles.md)
  in `config.ini` decide where those go.
- **The participants speak for themselves.** In a live run, TinyTroupe's engine
  generates each simulated person's actions. The assistant operates the study
  and reports what was recorded; it never writes participants' responses.

## Help for maintainers

From a trusted checkout of the official `main` branch, a maintainer can ask
**“What needs me?”** for a read-only summary of pending decisions and work in
progress. Acting on an issue, a pull request or a batch is a separate request:
the assistant previews the exact set first and waits for your authorization.
The GitHub workflows, not the assistant, carry out intake, and they need
administrator-provisioned access. See the [maintainer runbook](community-maintenance.md#what-needs-me-read-first-authorize-a-frozen-set).
