# Studies

This directory contains consolidated research findings that explain adopted
mechanisms and their limitations. It is not a store for experimental runs.
To design and run your own study, use the [Studio guide](../docs/guides/studio.md#author-a-study).

- [GPT-6 Luna migration and action sampling](luna-migration.md): adoption decision,
  main comparisons, fixes retained, known weaknesses and future work.

## Focus-group pilot: time frame and citations

On 15 December 2026 we ran two fictional document reviews with the same
two-person, two-round starter before and after revising it. The assistant hosts
prepared the briefs; OpenAI `gpt-6-luna` generated the participant turns and
selected evidence. Each fresh run used ten uncached requests, including two
extractions. Within each pair the brief and study program were byte-identical.

| Brief | Original run | Revised run |
|---|---|---|
| Office relocation memo | `8976e6b8`: the opening added a request for a past incident. A finding about Oscar's proposal cited `t5` but omitted his later warning in `t16`. | `41ef5914`: the opening matched the brief. Iris's passages linked to `t7` and `t16`, Oscar's to `t6` and `t19`. |
| Library hours memo | `883eeeb7`: the opening also asked for a past incident. Iris's summary combined her earlier proposal and later objection but cited only `t16`. | `e8542afc`: the opening matched the brief. Iris's passages linked to `t8` and `t19`, Oscar's to `t5` and `t16`. |

We adopted a brief-led opening and verbatim, speaker-checked passages instead
of a synthesis backed by a single quotation. In both revised exports, every
selected passage was present in its linked public turn. An exact match checks
attribution, not whether a selection is complete, representative or true.
These are separate simulations with new responses, not controlled estimates
of behavioral improvement. The original exports were not rewritten.

## Evidence storage

Keep study summaries concise and distinguish observations, interpretations and
adoption decisions. Record the evaluated scope and reference model; never turn
a stopped run, rejected candidate or missing comparison into a pass.

Raw requests, responses, caches, generated populations, notebook executions,
per-iteration scripts and intermediate reviews belong in a local archive outside
the checkout. The migration archive is stored alongside this checkout as
`../TinyTroupe-local-studies/2026-11-18-luna-consolidation/`; its manifest records
original paths, content hashes and the locations of already-local session
evidence. That archive is not required to use or test the library.

Moving files out of the working tree does not remove them from earlier Git
commits. Review existing branch history before publishing if raw study material
must not be included; history rewriting requires a separate explicit decision.

Small, focused fixtures needed by maintained regression tests remain in
`tests/data/`. Public example notebooks live under `examples/notebooks/`; superseded
Gazpacho variants are under `examples/archive/`.
