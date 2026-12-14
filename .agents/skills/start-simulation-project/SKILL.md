---
name: start-simulation-project
description: Start a separate TinyTroupe simulation project or integrate the study kit into an existing folder.
---

If the programmer only wants to import TinyTroupe into an application, use the
normal Python installation and public library; don't scaffold a study,
install a plugin or start Studio on their behalf. For a study project,
ask what question the researcher wants to explore and offer a separate folder
first. Agree on a destination, template (`focus-group`, `market-research`,
`advertising`, or `custom`), and optionally a local TinyTroupe clone or the
official GitHub repository for updates. For a new multi-study workspace, agree on
the repository folder and project name. In that folder use `tinytroupe project
create "Name"` (optionally `--source PATH`), then `tinytroupe study create "Study
name" --template NAME`. These create new directories only. Open the project
directory for Home; use `tinytroupe home` to list its studies. Inside an
existing project prefer adding a study over creating another project.

For a standalone study use `tinytroupe project init PATH
--template NAME --preview`, show the proposed additions and resolve collisions
before initializing without `--preview`. Do not initialize Git, install other
assistants, or replace existing instructions. For an existing application,
prefer a study subfolder if its root already has conflicting files. Open the
new folder as the workspace. Read its contract and `brief.md`; no mode banner
or model calls. Offer to open a canvas before running anything.
