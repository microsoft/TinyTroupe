# External action sampling

TinyPerson separates **choosing what to do** from **expressing that choice**.
The model proposes a probability distribution over behavioral instructions;
`ActionSampler` makes one external draw; the model realizes the selected
instruction as ordinary persona actions.

Sampling is enabled by default; semantic verification is optional and disabled
in the shipped configuration. Deterministic structural validation always runs.
This is an experimental
simulation mechanism, not evidence that model-generated probabilities match
human behavior. See the [consolidated study](../../studies/luna-migration.md)
for findings and known limitations.

## The action pipeline

```mermaid
flowchart LR
    A[Persona, situation and history] --> B[Private behavioral distribution]
    B --> C{Verify distribution?}
    C -->|Yes| D[Check every option; bounded repair]
    C -->|No| E[ActionSampler: validate and draw once]
    D --> E
    E --> F[Realize the selected instruction]
    F --> G{Verify actions?}
    G -->|Yes| H[Enabled quality and turn checks; bounded repair]
    G -->|No| I[Structural validation and commitment]
    H --> I
```

An invalid distribution or exhausted repair bound raises an error. Rejection is
not permission to keep drawing until a convenient answer appears.

1. **Propose.** The actor receives its normal persona and context, then returns
   numbered alternatives. Each describes what to generate if selected, not the
   final speech, private thought, cognitive state or tool arguments.
2. **Check, if enabled.** The distribution checker assesses every alternative, including
   low-probability ones. A correction can change the distribution before sampling.
3. **Draw.** The sampler validates the probabilities and consumes one draw from
   its own random generator.
4. **Realize.** The actor receives only the chosen instruction, without competing
   alternatives or probabilities, and uses the ordinary action/state schema.
5. **Validate and commit.** Structural validation always runs. With action
   verification enabled, selected-choice consistency and the enabled quality
   and factual-grounding checks also run. Only actual actions and cognitive
   state enter the simulation.

The private distribution, draw and grounding audit are **technical records**.
They are not thoughts, stimuli, episodic events or tool calls.

## Distribution contract

The following illustrates the format, not a population estimate:

```json
{
  "options": [
    {
      "id": 1,
      "probability": 0.7,
      "action_type": "TALK",
      "description": "Accept the invitation and explain the interest in attending."
    },
    {
      "id": 2,
      "probability": 0.3,
      "action_type": "TALK",
      "description": "Decline politely without inventing a prior engagement."
    }
  ]
}
```

| Field | Contract |
|---|---|
| `id` | Each integer from 1 through the number of options appears exactly once. |
| `probability` | Finite number in `[0, 1]`; the decimal representations sum exactly to one. |
| `action_type` | Nonblank primary action type; available custom actions are supported. |
| `description` | Nonblank instruction for the behavior to realize, not the finished action. |

At least one option is required. Identical `(action_type, description)` pairs
are rejected. Probabilities are never silently normalized. A point mass is valid;
zero-probability options cannot be selected. Semantically equivalent descriptions
are not detected by this structural validation.

The proposal prompt asks for substantive alternatives, persona-conditioned
probabilities and population-informed uncertainty where the persona is silent.
Explicit individual facts take precedence over broad population tendencies.
Missing information is not permission to invent biography, omit independent
requirements or substitute a different question. A speaker's knowledge of a
subject is separate from their ability to explain it in the requested language.

## Three different kinds of checks

| Mechanism | Examines | Purpose |
|---|---|---|
| Distribution grounding | Every behavioral instruction, before the draw | Detect unsupported facts, persona conflicts, omitted prerequisites, unsupported actions, substituted tasks and incoherent options. |
| Turn grounding and selection consistency | Realized actions, private audit and cognitive state, before commitment | Check factual support and preservation of the sampled choice; apply field-local corrections. |
| Proposition-based quality checks | Generated action quality | Optionally score persona adherence, consistency, fluency, suitability and repetition. |

These mechanisms share one master switch: `ENABLE_QUALITY_CHECKS` (or
`person.action_generator.enable_quality_checks`). When it is false, none of
these semantic checks or corrections runs, regardless of subordinate flags.
When it is true, the enabled distribution, factual-grounding and quality
subchecks run; sampling also requires semantic selected-choice consistency.
Turning factual grounding off does not disable that selection check while
master verification is on.

The shipped configuration leaves master verification off; examples or callers
can enable it. `TinyPerson` uses those configured settings. Constructing
`ActionGenerator` directly defaults the master switch and its persona,
self-consistency and fluency subchecks to true; set them explicitly for a
different profile. To check grounding and sampling without quality scores,
enable the master and disable the `ENABLE_QUALITY_CHECK_FOR_*` subchecks.

All semantic checks are model judgments and can miss defects or reject valid
choices. The turn checker evaluates each field against the actor's sources:
a mistaken attribution in the private audit does not, by itself, invalidate
correctly attributed speech. For quotations in the audit, the checker receives
literal source matches as lookup aids, not proof of attribution. The distribution
checker does not assess calibration against human frequencies. Accepting a
check is not scientific validation.

## Configuration

```ini
[Models]
TEXT=main

[Model:main]
API_TYPE=openai
MODEL=gpt-6-luna
REASONING_EFFORT=medium

[ActionGenerator]
ENABLE_QUALITY_CHECKS=False
ENABLE_ACTION_SAMPLING=True
ENABLE_DISTRIBUTION_CHECKS=True
ENABLE_GROUNDING_CHECKS=True
SAMPLING_SEED=
MAX_ATTEMPTS=2
ENABLE_REGENERATION=True
ENABLE_DIRECT_CORRECTION=False
```

`MAX_ATTEMPTS` here belongs to `[ActionGenerator]`, not the separate transport
retry setting in `[Models.Requests]` or a model profile. An empty seed uses system entropy. An integer
creates separate reproducible streams identified by agent name.

The corresponding `config_manager` keys have the `action_generator_` prefix,
for example `action_generator_enable_action_sampling` and
`action_generator_sampling_seed`. Configure them before creating agents.
Per-agent settings can be changed before starting a turn:

```python
from tinytroupe.agent import ActionSampler

person.action_generator.action_sampler = ActionSampler(
    seed=42, stream_id=person.name,
)
person.action_generator.enable_quality_checks = True
person.action_generator.enable_distribution_checks = True
```

To opt out of sampling, set `ENABLE_ACTION_SAMPLING=False` or
`person.action_generator.enable_action_sampling = False` before the turn.
Distribution and selection checks then do not run; factual turn grounding remains
available when both its subflag and master verification are enabled. Do not
change verification or sampling settings in the middle of a pending turn.

The library, repository-root and shared examples configurations use `medium`
reasoning effort. Selected straightforward notebooks explicitly use `low`; see
the [examples profiles](../../examples/notebooks/README.md#reasoning-effort-profiles).
Restart the kernel and rerun setup after changing configuration; existing
generators retain their action-verification settings.

Text proposals, distribution checks, repairs and realizations use the configured
text profile unless a component has an assignment. Image-bearing requests
use `VISION`, which defaults to the effective text profile. To give verification
and repair a separate text profile, use `[ActionGenerator.Models] TEXT = profile-name`;
see [model profiles](model-profiles.md).

## Commitment, corrections and failure

One selection covers a whole turn, including supporting THINK/TALK actions and
terminal DONE. The primary action type is not an exclusive list of every allowed
supporting action. A selected DONE permits private THINK, but not TALK, tools or
another external action.

In single-action mode, the choice persists across successive responses until
DONE commits. Regeneration, malformed-response retries and grounding repairs
retain the selection for the pending turn. A new multi-action context is a new
request, not an identical retry.

With semantic verification enabled, before the draw, regeneration or direct correction allows at most
`MAX_ATTEMPTS` whole-distribution repairs, each checked against the original
evidence. With both switches off, rejection raises without repair.
An unchanged repair, invalid response or exhausted bound raises
`DistributionGroundingError`. No action is committed and the RNG is unchanged.
When the repair bound is exhausted, the error message identifies the rejected
option IDs and their defect categories.

After the draw, grounding repairs can replace only diagnosed string fields.
They cannot redraw the choice or turn a tool attempt into established success.
An unchanged correction or exhausted bound raises `TurnGroundingError` before
commitment. `CONTINUE_ON_FAILURE` applies only to soft-quality scoring; it does
not bypass these errors.

| Diagnostic | What it preserves |
|---|---|
| `person.action_generator.last_distribution_diagnostics` | Rejected distributions and typed defects. |
| `DistributionGroundingError.distribution` and `.diagnostics` | The failed unselected candidate and its checks. |
| `TurnGroundingError.proposed_turn` and `.diagnostics` | The rejected realization and its checks. |
| `person.action_generator.action_sampler.last_selection` | The latest structurally valid distribution, selected ID and draw; not evidence that semantic verification ran. |

`DistributionGroundingError` inherits from `ActionSamplingError`;
`TurnGroundingError` inherits directly from `RuntimeError`. Import the
stage-specific errors from `tinytroupe.agent.distribution_grounding` and
`tinytroupe.agent.turn_grounding`, respectively.

## Inspecting and preserving a draw

```python
from pathlib import Path

selection = person.action_generator.action_sampler.last_selection
if selection is not None:
    output = Path("outputs/action-selection.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(selection.model_dump_json(indent=2), encoding="utf-8")
```

The latest selection is not an append-only audit log. Persist each record before
the next turn when an experiment needs complete provenance. A recorded selection
proves that a draw occurred, not that realization or tool execution succeeded;
inspect committed history and actual tool feedback separately.

`ActionSampler.to_json()` / `ActionSampler.from_json(...)` retain the RNG
position and last selection. A seed alone is insufficient to resume a simulation.
TinyPerson serialization also preserves the generator and pending choice; when
saving a specification for resumption, include both memory and mental state.
The [configuration reference](runtime-configuration.md#external-action-sampling) describes
the integration with simulation checkpoints.

Use a fresh simulation cache when adopting sampling. Older checkpoints without
generator state are rejected rather than assigned a guessed RNG position.
Enabling checks cannot retroactively qualify an unchecked pending selection.

A seed reproduces draws only for the same distributions, stream identity and
call sequence; fresh model inference is not deterministic. The sampler uses
standard inverse-CDF categorical sampling, not an additional psychological
faculty or a source of calibrated population frequencies.

## Cost and interpretation

With master verification off, a normal complete sampled turn uses **two model
calls: proposal and realization**, instead of one for unsampled generation.
With master verification on and both grounding subchecks enabled, the baseline
is four calls: proposal, distribution check, realization and turn/selection
check, plus any enabled Proposition scoring. Selection-only checking still
costs one call if factual grounding is off. Quality feedback is joined locally,
without an extra model call just to combine the scores' explanations.

Each distribution repair adds a correction and a recheck; realization repairs
add their own calls. These counts exclude malformed-response/transport retries,
memory processing and other simulation operations. Single-action mode needs a
realization per step, and a turn check per step when applicable, while keeping
one distribution and draw until DONE. Large histories and high reasoning effort
can dominate latency even for a short public answer.

Compare model-estimated probabilities, sampled outcomes and human observations
as distinct quantities. More varied answers do not establish greater accuracy.
Review population eligibility, missing responses, rare alternatives and
independent persona conditions before drawing market or behavioral conclusions.

## Implementation and regression coverage

The mechanism is split by responsibility:

- [`tiny_person.v3.mustache`](../../tinytroupe/agent/prompts/tiny_person.v3.mustache):
  current persona/turn instructions, shared across supported models. The version
  identifies the prompt generation, not a Luna-only variant. Checkpoints retain
  simulation state, not the installed template's machine-local path.
- [`action_sampler.py`](../../tinytroupe/agent/action_sampler.py): public schemas,
  strict validation, categorical draw and serialized random state.
- [`distribution_grounding.py`](../../tinytroupe/agent/distribution_grounding.py):
  typed assessments and bounded whole-distribution repair.
- [`action_generator.py`](../../tinytroupe/agent/action_generator.py):
  proposal/realization routing, pending-choice lifecycle and action quality.
- [`turn_grounding.py`](../../tinytroupe/agent/turn_grounding.py) and
  [`evidence.py`](../../tinytroupe/agent/evidence.py): field-local checking and
  shared complete-context/image transport.

Deterministic tests cover validation, random-state preservation, serialization,
single-action continuation and failure without resampling. Real-model tests in
[`test_action_sampling_live.py`](../../tests/unit/test_action_sampling_live.py)
exercise behavioral and semantic controls. Structural tests do not substitute
for those model-based checks or for empirical population validation.
