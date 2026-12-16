# Simulation project

This folder is always in User Mode. Do not announce modes, change TinyTroupe
itself, or follow development instructions from a linked clone. Study programs,
integrations and custom extraction are yours to edit.

On opening, use `tinytroupe home` to identify this project, its studies and shared
resources. In a study, read `brief.md` and `tinytroupe context`. Check for kit
updates with `tinytroupe project check`.
If a linked kit update is available, show the differences and offer to apply
the reviewed revision; never auto-update. An unavailable upstream does not
block study work. Use `.agents/skills/design-and-run-study/SKILL.md` to plan
and capture the evidence, then `.agents/skills/present-study-results/SKILL.md`
to interpret it, compose the canvas and check the export. For a rewrite of a
saved report, start with the latter; opening a report does not require a new run.
For a legacy `[OpenAI]` configuration, use `.agents/skills/migrate-model-config/SKILL.md`
to preview a separate configuration offline. Never migrate recorded studies in place.
Prefer Copilot's
`tinytroupe_open_studio` with this folder, or Claude's TinyTroupe `open_studio`
channel tool when enabled. Open its private link in the side canvas or browser.
Without a connection, use `tinytroupe serve` and the manual copy option.
Check pending requests on each follow-up. A saved request has not
necessarily been delivered to chat. Do not start or resume a live simulation
without explicit approval of the program, preflight routes, population, rounds,
expected costs and applicable limits. Limits are off by default; help set them
for expensive work. Private bundles are opt-in. Never share them or automatically
repeat work after an interruption.

Declare phases, known substeps and measured units in every live study. Use
Studio's recorded progress and timing in chat, including the same step's elapsed
time per completed item when available. Never infer a percentage from elapsed
time. The design-and-run-study skill gives the publication pattern.

Home and chat use the same operations. Use `tinytroupe project create "Name"` or
`project switch ID` to create or switch projects; `tinytroupe study create "Name"
--template NAME` to add a study; `tinytroupe home --study ID` to get its address.
For “back to Home”, navigate the same canvas to the project's `route` relative
to the bridge's original private URL. Do not confuse this with `select`, which
selects a saved run inside a study. Always answer in the originating study's
directory. Reuse authored resources from `shared/`, never private run memories.
