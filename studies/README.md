# Studies

This directory contains consolidated research findings that explain adopted
mechanisms and their limitations. It is not a store for experimental runs.
To design and run your own study, use the [Studio guide](../docs/guides/studio.md#author-a-study).

- [GPT-6 Luna migration and action sampling](luna-migration.md): adoption decision,
  main comparisons, fixes retained, known weaknesses and future work.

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
`tests/data/`. Public example notebooks remain under `examples/`; superseded
Gazpacho variants are under `examples/archive/`.
