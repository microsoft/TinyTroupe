# GPT-6 Luna migration and external action sampling

**Initial adoption: November 18, 2026.** Adopted `gpt-6-luna` as the default model for
generation, evaluation and analysis, initially with `xhigh` reasoning effort. Vision inherits that model
unless explicitly overridden; embeddings remain `text-embedding-3-small`.
Retain the integrated sampling, grounding, memory, population and reporting
repairs. The remaining checker failure is accepted for now and deferred.

**Current effort policy:** `medium` is the shared default; four straightforward
notebooks explicitly use `low`, as detailed below. Historical measurements
retain their original effort and verification settings.

## Current example status: November 26, 2026

All 22 maintained top-level notebooks now contain saved Luna executions with
all nonempty program cells executed and no saved error outputs. This includes
the complete synthetic-data/tool workflow and the coupon and cheese benchmarks.
These later runs supersede the earlier "prepared, not rerun" status, but were
completed across multiple revisions, not as one matched model comparison.
The historical attempts, failures and measurements below remain unchanged.

The travel and Colombia demographic repair traced briefing, dimensions, plan,
draw and biography. All 180 original biographies preserved their supplied ages;
the bad plans themselves inflated the oldest-age tail. Cohort requirements now
precede planning, fine-grained Census/DANE references replace broad uniform
older-age intervals, and rare categories need not receive guaranteed sample
slots. Both notebooks enable the optional `enforce_sampled_age` contract.
An intermediate rerun exposed four age drifts; the final controlled rerun kept
the corrected plans and draws fixed and verified 180 exact age matches.
Only the age key and required/integer metadata were normalized for that check.
Real generation, interviews and extraction ran with API caching; full-state
snapshot recording was disabled for that validation to avoid another large trace.

| Final saved cohort | Respondents | Age range | Positive product responses |
|---|---:|---|---|
| Travel singles | 50 | 18-71 | 4 Yes |
| Travel parents of children aged 2-4 | 50 | 22-53 | 1 Yes |
| Travel couples | 50 | 20-80 | 17 Yes |
| Colombian household purchasers | 30 | 18-80 | 12 local-store / 18 Mercado Libre choices |

None of these final respondents is a minor. National age references do not
establish purchaser or relationship-cohort calibration, and unusual joint
profiles can remain: one 18-year-old single respondent is already divorced.
The [population guide](../docs/guides/population-sampling.md) explains the
distribution semantics and remaining assumptions. Example completion does not
establish that every offered action alternative or empirical prediction is valid.

### Local release verification

The November 26 release check on Python 3.10.15/macOS completed the non-slow core
suite with **1,233 passed and one platform-specific skip** for the Windows
extended-length export path. Live presentation checks were explicitly enabled:

```bash
TINYTROUPE_PRESENTATION_LIVE=1 pytest --use_cache -m "core and not slow"
```

The run used real model responses with API caching. Regression cleanup corrected
stale verification switches, assertions that added unsupplied facts, and judgments
that lacked the actual conversation or stimulus context. It also made the test
predicate enforce all stated requirements and exclusions. Production semantic
checks were not disabled, and no failing cases were marked as expected failures.

A separate clean environment installed the 0.8.1 wheel and its declared
dependencies, passed `pip check`, and completed a real sampled turn with the
installed package's Luna/medium defaults. The generated API reference includes
presentation and sampled-age enforcement. These are local working-tree results,
not confirmation of remote CI, Windows coverage, or a published release.

This is a user-directed adoption decision with known limitations, **not a claim
of universal superiority over Mini or calibrated prediction of human behavior**.
GPT-6.1 Terra was tested as a distribution checker but is not part of the
adopted configuration.

## Scope and evidence

The investigation combined reduced failure reproductions, matched local
comparisons, real-model regression controls and eight full-example attempts.
The final sampled eight-example comparison concluded seven notebooks and one
failed Tools attempt. Completion sometimes included rejected, uncommitted turns.
Subsequent repairs were initially validated on reduced cases and partial Tools
executions. Later maintained-notebook completion is summarized above; it does
not retroactively turn the failed original comparison into a successful run.

References are recorded historical runs, not a new uniformly matched benchmark.
They use GPT-5 Mini, GPT-4.1 Mini or an unidentified model as noted below.
Populations, implementations, transport and denominators differ. These results
support scoped conclusions, not causal estimates of a model or sampler effect.

## Main findings

Lower empirical error is better. These are the preserved full-comparison results,
not fresh measurements after every later repair.

| Example | Main result | Interpretation |
|---|---|---|
| Gazpacho | 48/50 responses. Human-distribution error 0.298 versus GPT-5 Mini's 0.440; mean-rating error 0.098 versus 0.240. | Strongest empirical improvement; incomplete response coverage remains relevant. |
| Children's storytelling | 47/50 responses. First-choice error 0.471 versus GPT-5 Mini's 0.420; ranking error 0.188 versus 0.220. | Mixed accuracy despite greater diversity. |
| Colombia shopping | 28 public responses, 27 choices: 14 local and 13 online, versus GPT-5 Mini's 21/9. | No human reference establishes which proportions are better. |
| Brainstorming | 18/22 proposed turns committed; coherent ideas and consolidation. Reference recorded as GPT-5 Mini295. | Useful task delivery; original structural failures were later repaired in reduced checks. |
| Investment | 27/34 distinct proposed turns committed; reference is GPT-4.1 Mini. | Promising content; seven structural rejections generated 34 exception encounters, not 34 distinct failed proposals. |
| Banker / monk | All seven proposed turns committed; lower model-evaluator scores than the unidentified historical reference. | Not an attributable Mini comparison or a human accuracy measure. |
| Travel | 149/150 proposals committed; 148 binary answers and one appropriate infant nonanswer. Yes rates: 16% singles, 2% families, 26% couples. | The earlier all-No collapse improved; calibration and representative populations remain unproved. |
| Tools | Original full attempt failed at report writing. Later partial runs exported reviewed reports; reduced actual-library report and state-repair paths pass. | The retained failure is not erased; current full-workflow completion remains unverified. |

External sampling increased observed diversity in all four survey families
relative to the retained unsampled Luna runs. It did not establish empirical
calibration: Children assigned only 10.6% expected probability to
dedicated-device-first choices, compared with 50% in the human survey.

Travel's outcome-withheld review covered 150 distributions and 284 options:
103 acceptable, 21 minor, four material and 22 uncertain distribution judgments.
The four material alternatives omitted a required child-friendly venue condition;
none was selected. Review of all 150 final proposals found 108 acceptable,
41 minor, one uncertain and no established material realization defect.
Good sampled outputs therefore do not prove that the entire offered distribution
is valid.

Travel cohorts contained 17 minors and 17 people aged 90 or older. The example
also assigned every family a common loving-parent fragment. These are important
population-definition and experimental-design limitations, not evidence that
every corresponding persona action was unfaithful.

## Adopted mechanisms and fixes

| Area | Consolidated behavior |
|---|---|
| Action sampling | Private numbered behavioral instructions, strict probabilities, one external seeded draw and ordinary persona realization. Technical records stay out of memory. |
| Pre-sampling validation | Always validate structure. When semantic verification and distribution checks are enabled, check every option, repair within a fixed bound, then draw. Invalid output, unchanged repair or exhaustion raises without consuming randomness. |
| Turn grounding | When semantic verification is enabled, check complete original context and incoming state before commitment. Repair only diagnosed string fields, preserve the selected choice and fail explicitly on no progress. |
| Turn lifecycle | Preserve a choice across single-action steps. Selected DONE can include private THINK, not external activity. Require an actual final DONE rather than synthesizing one. |
| State and memory | Retain unresolved active goals without reviving completed work; preserve full selected history, current state, image evidence and semantic indexes. Do not redeliver handled text as a new stimulus. |
| Evidence and ownership | Distinguish public speech, private thought, received instructions, proposed work and completed external outcomes. Private-audit repairs receive literal source-location hints, not fabricated quotations. |
| Population generation | Preserve compatible sampled facts, requirement precedence and source scope; validate structural plans and mandatory persona fields with bounded correction. Structural validity is not population fidelity. |
| Extraction and analysis | Preserve public-answer provenance, conditions, decision authority and missing responses; distinguish ordinal observations from category mappings. Share profiling themes without losing source occurrences. |
| Tools and reporting | Emit actual failure observations before re-raising; enforce the Word processor's expansion minimum and verify real exports. Markdown tables remain editable DOCX tables. |
| Transport and persistence | Keep retry/cache identities stable, include response schemas and reasoning settings in cache identity, save caches atomically, and reject incompatible sampling checkpoints. |

Legitimate waiting, refusal and conditional alternatives remain valid when
supported. No adopted rule prescribes survey answers, matches a target histogram,
adds unlimited retries or silently accepts a failed semantic check.

See the [sampler guide](../docs/guides/action-sampling.md) for the public contract
and the [runtime reference](../docs/guides/runtime-configuration.md#complete-turn-grounding) for turn-grounding settings.
Semantic distribution, turn, selection and quality checks now share the optional
action-verification master switch. The measurements below retain their original
verification profiles.

## Remaining problems and accepted limitations

1. **Checker disagreement.** The latest integrated reduced set completed 42/43
   cases. It missed a venue-condition omission, over-rejected Teresa's wording
   and left Andrew's care/intention interpretation uncertain.
2. **Failed follow-up screens.** A counterexample treatment matched five of six
   prospective decisions with Luna, rejecting Andrew's supported complete
   conditional choice. Terra also matched five of six: it accepted Andrew but
   rejected Teresa's second option. Neither treatment was integrated. Accepting
   the limitation does not convert either gate into a pass.
3. **Probability calibration.** Population-informed uncertainty remains an
   instruction to the model, not an estimated joint distribution. Diversity,
   plausibility and resemblance to Mini are insufficient substitutes for human
   reference data.
4. **Choice fidelity.** Generated alternatives can still omit independent
   prerequisites or contain unsupported premises, even when the ultimately
   sampled realization is sound.
5. **Quality and efficiency.** Formulaic phrasing, repeated caveats, minor
   omissions, occasional attribution issues and missed acknowledgments remain.
   Large contexts, `xhigh` reasoning and multiple checks can make execution slow.
6. **Validation coverage.** The historical long Tools run was stopped at the user's
   request after 193 collected responses and two reviewed exports; that attempt
   remains stopped. The maintained tool notebook subsequently completed a saved
   full Luna execution. Neither that result nor earlier runs on other revisions
   substitutes for regression checks on the release candidate.

## What the reduced confirmation establishes

- The integrated deterministic sampler/grounding selection previously passed
  224 checks; seven native waiting/refusal controls also passed.
- The final short Tools report reproduction uses the actual commitment,
  tool, enrichment and export path. Seven exact real-model replays produce a
  22,546-character report from a 1,460-character draft, above its 7,300-character
  minimum, matching the previously reviewed output.
- A retained failed turn receives one goals-only correction and passes rechecking
  with two fresh Luna responses; actions and other state remain unchanged.
- Fourteen focused sampler regressions passed for the narrowed Tools closeout.

These were scoped confirmations, not full notebook runs. At consolidation, the
prepared Luna examples were cleared for manual execution. The later saved runs
are summarized in the current-status section above, separately from these
historical reduced checks.

## Targeted latency pilot

On November 18, a subsequent manual Product Brainstorming run took 12 minutes
15 seconds for seven world steps and made 102 model calls including follow-up
and extraction. All used `xhigh`; about 82% of completion tokens were internal
reasoning. Its log also contains two rejected turns whose sampled TALK action
was not realized. This is not a clean full-workflow confirmation.

A separate, user-authorized pilot compared two isolated tasks: a persona-grounded
introduction and a Word feature proposal with explicit privacy, approval and
length constraints. Inputs were identical across profiles, sampling remained on,
and semantic repairs and memory processing were disabled. Quality was assessed
against a prospective rubric, not just the internal checker verdict.

| Profile | Introduction | Constrained proposal | Delivered outputs meeting the rubric |
|---|---:|---:|---|
| `xhigh`, full grounding | 35.0 s | 57.5 s | 2/2 |
| `high`, full grounding | 29.2 s | Rejected after 27.5 s | 1/2; no final proposal for the rejected case |
| `high`, optional grounding off | 23.9 s | 29.9 s | 2/2 |

The reduced profile averaged 26.9 seconds versus 46.3 seconds for the original
`xhigh` pair, an observed reduction of about 42%. The rejected `high` proposal
omitted the no-training constraint from both behavioral alternatives; its check
therefore caught a real instruction-level omission. There was no realization
from which to infer whether the final speech would also have omitted it.
The two `high` profiles generated different alternatives, so their outcomes do
not show that disabling checks improved quality.

Provider caching initially favored the `high` profiles. One additional
warm-cache `xhigh` proposal took 68.6 seconds and met the rubric. Total direct
requests were 24, within the authorized limit. These are small, stochastic
screening results, not an equivalence claim or a reliable speedup estimate.

The reduced profile still used three calls: distribution, realization and
then-mandatory semantic selection-consistency checking. A two-call profile with
all semantic verification optional was **not measured live in this pilot**.
The evidence supports further evaluation of `high` and optional verification,
not a blanket claim of equivalent quality. Raw records remain local.

## Post-pilot consolidation

At the user's direction, `ENABLE_QUALITY_CHECKS` now governs all semantic action
verification. With it off, sampling uses proposal and realization only. With it
on, sampled-choice consistency runs alongside enabled distribution, factual
grounding and Proposition checks. Structural distribution/schema/sequence/type
validation remains mandatory. A previously unchecked pending choice cannot be
retroactively qualified or redrawn by enabling checks.

The user selected `high` for the shared examples configuration while retaining
`xhigh` for the library and repository-root defaults. Quality feedback is also
joined locally instead of spending a model call to combine explanations.
Existing examples that explicitly enable verification continue to do so.
These are configuration and orchestration decisions, not a new scientific
quality-parity result. No full notebook was rerun for this consolidation.

Verification covered 301 targeted deterministic checks and four exact
actual-library replays of the original Luna pilot responses. The two unchecked
cases consumed only proposal and realization; the two checked controls retained
all four requests. Every request matched its recorded original and each replay
preserved the original draw, committed actions and memory-event count. No new
API calls were made. This confirms orchestration, not a fresh latency or
stochastic-quality measurement.

## Low and medium effort follow-up

A second user-authorized pilot on November 18 compared `low`, `medium` and
`high` using the current two-call sampling path. It reused the same introduction
and constrained Word-feature tasks and their prospective rubrics. Each task ran
twice per effort with fresh personas and matched seeds 42 and 43: 12 turns and
24 direct Luna requests. Semantic verification, repairs and memory processing
were disabled; structural validation and the private audit output remained on.
No notebook or production configuration was changed.

The three efforts ran concurrently in each matched wave, with rotating launch
order. Initial requests were identical except for reasoning effort, and the
sampler used the same draw within each wave. Final public replies were reviewed
without effort labels before inspecting timings or token usage.

| Effort | Introduction mean | Constrained proposal mean | Overall mean per turn | Replies meeting every task requirement |
|---|---:|---:|---:|---:|
| `low` | 9.0 s | 12.8 s | 10.9 s | 4/4 |
| `medium` | 12.5 s | 19.0 s | 15.7 s | 4/4 |
| `high` | 14.7 s | 27.5 s | 21.1 s | 4/4 |

`low` reduced mean generation time by 48.2% relative to the contemporaneous
`high` control; `medium` reduced it by 25.4%. The ordering held in all four
matched waves. Every constrained reply explicitly preserved on-device
processing, no training on document contents and author approval before factual
changes. No material difference in final-reply quality was observed against
these rubrics. Internal reasoning averaged 142, 661 and 1,071 tokens per turn
for `low`, `medium` and `high`, respectively.

Provider caching was balanced: the first repetition reported no cached tokens;
the second reported the same cached-token counts across efforts within each
task. This reduces one earlier confound but does not control service load or
stochastic inference. Sampled instructions differed, so the comparison concerns
the whole proposal/realization path, not identical realized choices.

This supports trying `low` for short, ordinary interactions; it does not
establish quality equivalence for long histories, tools, complex reasoning,
semantic checkers or population predictions. All alternatives, the private
audit and probability calibration were outside the final-reply review.
Measured times exclude memory processing and full-notebook orchestration.
Defaults were unchanged during that pilot. Protocol, original requests/responses and the
blinded review are retained locally.

## Adopted effort profiles

After reviewing the low/medium/high pilot, the user chose `medium` as the shared
library, repository-root and examples default. Ordinary Product Brainstorming,
Simple Chat, Interview with Customer and Create Ad for Apartment explicitly use
`low`. The other 18 maintained notebooks explicitly use `medium`, including
behavior-correction brainstorming and population/research, tool, vision and
long-narrative workflows. This is a conservative operating policy, not evidence
that `medium` has already been validated on every complex workflow.

Setup cells and guidance were updated without executing notebooks or changing
saved outputs, execution counts or metadata. Simulation-cache examples use
fresh effort-specific paths so an old run does not masquerade as a new effort
comparison. Earlier caches and archived notebooks remain untouched.

## Areas for improvement

Prioritize matched, explicitly eligible populations and independent human
calibration; measure response coverage alongside preference error. Improve
semantic checker precision and recall using positive as well as negative
controls, without optimizing only for retained failures. Check rare options,
not only sampled outcomes. Measure latency and cost by pipeline stage, and
complete full workflows when deliberately scheduled rather than inferring
success from notebook exit status.

Detailed runs, rejected treatments, original reviews, caches and intermediate
scripts are preserved locally rather than committed with this summary. The
[study index](README.md) records the archive convention. Maintained regression
tests and small supporting fixtures remain part of the repository.
