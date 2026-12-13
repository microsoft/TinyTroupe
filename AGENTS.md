# Working with TinyTroupe

Read the [README](README.md) and [responsible use guidance](RESPONSIBLE_AI_FAQ.md).
TinyTroupe simulates people. The assistant operates the experiment; it must not
invent participant responses and present them as a TinyTroupe run.

## Choose the workspace before the operation

If the nearest workspace has `.tinytroupe/project.json` or `.tinytroupe/kit.json`, follow that folder's
`AGENTS.md` instead. It is always a user project, even inside a checkout or
when linked to a local clone. Do not announce modes there.

In the library checkout, announce entry and every actual change as a separate
prominent chat heading, **once per transition**:

- **🎭 ENTERING USER MODE — Working on your simulation.** Use the public
  library. Writing study-specific Python, extractors, and integrations is normal
  study work. For a new project, first offer a separate sibling folder and
  the `start-simulation-project` skill. Work here only when preferred; keep
  study files in their own folder, never scaffold over this checkout.
- **🛠 ENTERING DEVELOPMENT MODE — Working on TinyTroupe itself.** Use this
  for an explicit request to change the library, kit, shared skills or studio.
  Follow `develop-tinytroupe`. Return to the prior mode after a scoped task;
  an explicit persistent switch lasts until changed in this conversation.

Default to User Mode for simulations. Never turn a missing study capability
into unsolicited library development. Clarify ambiguous scope before editing.
Modes govern the assistant's behavior, not filesystem permissions.

## Skills and canvas

The portable workflows live in `.agents/skills/`. Copilot is the reference
host; Claude Code and Codex use the same operations without launching Copilot.
For a legacy `[OpenAI]` configuration, follow
[migrate-model-config](.agents/skills/migrate-model-config/SKILL.md) before
importing the engine. Work on a new copy, not on saved studies or publications.
Follow [the studio guide](docs/guides/studio.md) for manual commands and the
project format. For a connected study prefer `tinytroupe_open_studio` (Copilot)
or the TinyTroupe channel's `open_studio` (Claude Code); `tinytroupe serve` is
the manual fallback. Open the local studio URL in the assistant's browser side pane
when available; otherwise give the researcher the URL. Read current context
and pending requests before acting. Never start a model-backed run implicitly.

Studio Home belongs to a project. Use `tinytroupe home` for studies, shared
resources, and navigation; `project switch` changes the project, while
`select` changes only a study's active run. Use the same CLI operations behind
the Home controls from chat. Address follow-ups by their originating study,
not the most recently visited Home.

For live studies, declare phases and known substeps before reporting their
progress. Publish measured counts at real work boundaries so both the phase
and overall bar advance. In chat, use the same counts, local start time and
elapsed or final duration as Studio. For measured work, also report that phase
or substep's elapsed time per completed item once at least one has landed.
Do not turn time or retries into progress.

## Keep terminal and Studio events in step

When changing a communication type, route, or its meaning in `TinyPerson`,
`TinyWorld`, a faculty, or the Rich formatter, update `tinytroupe_events.py`
and check the Studio transcript against the same structured event. Never
parse terminal output to populate live studies. Keep sender and recipient,
speech and stimulus, and simulated thought and public evidence distinct.
Check both a mixed-event replay and its citation-only offline report.

Build Studio layouts from `tinytroupe_studio.components`. Each demo declares
its own `default_blocks`; templates provide defaults for new runs. Register
a reusable block once, not a new page or a template-name branch. Use the
shared event renderer for an event shown outside the transcript too.
