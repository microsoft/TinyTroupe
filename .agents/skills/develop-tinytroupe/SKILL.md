---
name: develop-tinytroupe
description: Develop the TinyTroupe library, including its studio, project kit and skills. Not for authoring a user's simulation.
---

Follow the checkout's mode contract. Read `docs/guides/architecture.md`,
then the nearest implementation, its tests and the relevant notebooks before
changing behavior. Keep engine semantics in `tinytroupe/`; the lightweight
studio must also open recorded studies without importing the model client.
Update portable skills here, not in an installed simulation kit. Update the
kit version when changing its managed content. Exercise initialization from
an installed wheel, a recorded study, canvas-to-chat requests, and offline
updates for studio changes. Check the rendered result, not just the HTML
string. Run applicable core tests. For simulation display changes, follow
the terminal/Studio parity checklist in `AGENTS.md`; `tinytroupe.events`
must stay importable offline. When a change makes `AGENTS.md`, the
architecture guide or a skill inaccurate, update it in the same change and
run `tests/unit/test_agent_instructions.py`.
