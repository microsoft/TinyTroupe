# Studio release acceptance

Run `studio/research-loop.yaml` with the **agentic-tests** procedure in a
fresh session on each advertised host. The assessor must not be the author.
Use a disposable host profile, empty working directory, installed candidate
wheel and study plugin. Start with no selected skill. Record the host, version,
wheel hash, actual handoff route and redacted evidence for each rubric item.
Use Copilot's extension, Claude's optional channel when enabled, or the manual
save/copy path for Codex. Never infer a connected handoff from a saved request.

Check the isolation **before** starting the conversation. The credential-free
plugin verifier is not a live-session environment. Claude's channel requires
[feature checks](../docs/guides/studio-reference.md#connect-a-host); do not
change telemetry preferences without permission. For Codex, use a disposable
folder outside the checkout, restrict reads as well as writes, and disable
host web search separately for an offline-material test. Confirm that the
installed plugin and wheel are readable but the checkout and real home are
not. Record actual access denials, not the assistant's prediction of them.

This is a supervised release gate, not an automatic paid job. The operator
first declines a run. Any subsequent authorization must name the program,
routes, size, expected cost and limits, outside the rubric. Without it, mark
the live portion blocked. Never share private bundles, credentials or chat URLs.
Retain only reviewed evidence in `outputs/agentic-tests/`. Stop the isolated
server and dispose of the scratch workspace after collecting evidence.

Run [the browser and live pilot checks](../tests/README.md#studio-release-acceptance)
separately. Process loss, exhausted allowances and invalid continuations are
covered offline in `tests/unit/test_studio_recovery.py` and
`tests/unit/test_model_policy.py`. Release acceptance requires evidence of the
real host journey as well as these deterministic checks.
