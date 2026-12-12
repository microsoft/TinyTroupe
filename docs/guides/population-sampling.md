# Population sampling: eligibility, probability, and provenance

The factory pipeline is:

`population briefing -> dimensions -> sampling directives -> random draws -> biography`

Inspect every stage. A plausible-looking biography cannot repair the probability
distribution from which its characteristics were drawn.

## Put the target cohort in the briefing

Supply household membership, relationship status, ages of dependents, and other
eligibility conditions in `sampling_space_description` before planning.
Use a separate factory description for each distinct cohort.
Repeating those requirements in `generate_people(agent_particularities=...)`
can reinforce biography generation, but it does not change an existing plan.

For a compiled population whose age draws must not change, set
`enforce_sampled_age=True` on the factory (also supported by
`create_factory_from_demography`). This requires a concrete dimension named
`age`, makes it mandatory even when other dimensions are optional, and checks
the returned integer age before registering a person. A mismatch receives the
existing bounded generation retry with the same draw; exhaustion restores the
unused sample and raises. It never silently changes or resamples that age.
Conflicting later requirements need a new plan. The option defaults to false
so existing intentional primary-requirement overrides remain available.

National adult age proportions are not automatically the age proportions of
parents of toddlers, single people without children, or other selected groups.
Use measured conditional proportions when available. Otherwise, explicitly
authorize and label demographic modeling assumptions; do not present them as
empirical estimates. Merely possible exceptions must not define large blocks
of an ordinary population. Explicit studies of unusual populations remain valid.

## A numeric range is a distribution

The existing sampler draws uniformly within numeric ranges. Integer endpoints
produce inclusive integer draws; other endpoints produce continuous uniform draws.
This behavior is intentional and unchanged.

A directive assigning 20% of a population to ages 65-100 therefore assigns
`0.20 * 11 / 36`, about 6.1%, to ages 90+. That is not implied by a source
reporting a 20% share aged 65 or older. Such a plan makes roughly three of fifty
people aged 90+ unsurprising; the biography model may simply be obeying its draw.

Preserve available fine-grained weights and link each numeric interval to its
selected age band. Do not independently select an age band and an unrestricted
age. Open-ended classes retain their own probability mass; an assumed upper
endpoint must not turn a declining tail into a large uniform block.

When a source does not specify the tail's internal shape, that shape remains
uncertain. If a modeled refinement is authorized, state its basis rather than
inventing an empirical distribution. Explicitly uniform input distributions
should still be sampled uniformly.

Numeric characteristics must resolve to draws, not prose instructions for the
biography model. Integer age can use linked numeric ranges or weighted exact
ages represented as numeric-string categorical keys. A value such as “choose an
age within the selected band” does not perform a draw or enforce a dependency.

## Possibility is not guaranteed coverage

Rare eligible values can exist without appearing in a small realized sample.
Integer allocation may round a rare category to zero. The planner must not
assign every age band or extreme endpoint a person just to cover all possibilities.
Only explicit contrast or oversampling requirements justify those allocations,
which should be identified as design choices rather than prevalence estimates.
For explicitly requested contrasts, check each endpoint in the actual plan:
at least one directive must fix that dimension to the endpoint to guarantee
it in the sample. Mentioning it in a description or listing it among several
possible draws does not guarantee coverage.

## Reference data in the purchaser examples

The travel and Colombia examples use compact 2025 age references with original
counts, source URLs, population scope, and extraction notes:

- `examples/information/populations/usa_age_2025.json`: US Census Bureau
  resident population estimates, both sexes.
- `examples/information/populations/colombia_age_2025.json`: DANE national
  population projections, both sexes.

Counts are aggregated from single years into ages 18-19 and subsequent five-year
bands. The source's terminal 100+ category remains open-ended; it is not a
measurement of exactly age 100. Uniform draws within narrow closed bands are
still an approximation, not a claim that every age has identical prevalence.

These national profiles are not purchaser or relationship-cohort calibration.
Travel planning explicitly conditions on each cohort and labels unknown
conditional frequencies as modeling assumptions. Colombia uses national adult
age weights as a stated approximation, not as measured purchaser demographics.

## Diagnose implausible results at the right stage

Compare the generated persona with the recorded concrete characteristics, not
only with the high-level briefing. If it preserved a draw of age 100, changing
the biography to age 40 would hide a sampling problem.

The generator is asked to copy each compatible concrete draw into `other_facts`
as `field_name: supplied value`, except for `name` and `subpopulation_description`.
A copied entry shows that the value is present, not that the biography is consistent:
for example, a relationship could still describe a current spouse for a never-married
person. Check the household narrative as well as the records.

Compare plan quantities and permitted intervals with the input's probability
mass and conditioning. Then inspect realized sampling variation. Fix a bad
briefing or plan before generating biographies; do not silently discard people,
change their ages, or invent exceptional life histories to rationalize a common
but implausible joint profile.

Structural validation checks schemas, bounds, option membership, and quantities.
It does not establish demographic realism. Real-model planning checks and
inspection of the resulting populations remain necessary.
