# How closely does a fresh, behavior-corrected simulation reproduce shoppers’ interest in bottled gazpacho?

Open the [saved Studio report](report.html) in a browser to read this run offline.
It needs no installation, model account or notebook replay.

Compare the full distribution of stated purchase intent with the separate July 2025 survey.
A similar average can conceal missing extremes. This is a benchmark of one simulated sample,
not a demand forecast, evidence of purchases or a test of the causal effect of correction.

## Who is sampled?

Generate 50 new American adult consumers using the revised [sampling specification](inputs/sampling.txt).
The 11 observed age-band and gender combinations are weighted together within behavioral profiles,
not quotas or matched pairs. Exact ages, most preferences, constraints and their correlations are
unmeasured. The YouGov tomato allocation (21/17/7/2/3/0) and Gallup-inspired vegetarian-or-vegan
proxy (two slots, at most one vegan) are unvalidated transfers, not facts about these respondents.
Inspect the dimensions, directives, draws and generated profiles. Do not replace a draw to improve agreement.

## What do the shoppers see?

Send the [original introduction and product question](inputs/instrument.json), then the private
honesty cue, before one parallel world step. Do not broadcast untargeted replies. No price,
bottle size, pictures, prior responses or human outcomes are shown. Participants may remain silent.
Use external action sampling, reasoning, persona checks, distribution and turn grounding, regeneration
and threshold 5. Request and correction settings are both 5; factory retries are separate.

## What counts?

Keep one slot per shopper. Count only one unambiguous 1 (never) to 5 (certain) rating linked to
that speaker’s exact public words. The program checks for a numeric declaration in the
quotation and rejects conflicting declarations across that speaker’s replies. Unrecognized
phrasings stay unverified. Keep missing answers, unsupported extractions and technical
failures distinct. Never infer a score from sentiment. Compare valid shares, signed differences
in percentage points, total variation distance, mean and sample spread. Also report 4–5, 3 and
1–2. The notebook’s exploratory screen (>10% positive and <50% negative among all asked) is not
a business recommendation. Read [survey totals](inputs/survey.json) only after extraction.

## Provenance and reuse

[Notebook](../../notebooks/Bottled%20Gazpacho%20Market%20Research.ipynb), original pre-move Git blob
`672126363ed0cc5c8c71b749980455322c3e130b`, zero-based cells 6–7 (sampling), 9 (instrument),
11 (extraction), 13 (screen), 15–17 (factory and correction), 28–31 (world), 35–40 and 46
(ratings and reference). Saved outputs predate revisions. This example uses the revised
specification, not the archived sample, responses or reanalysis. It adds quotation checks and
replaces notebook profiling, chat and significance tests with a descriptive Studio comparison.
The survey file does not establish identical field conditions. Neither sample represents the US.

For a fresh study, initialize a separate `custom` Studio folder and replace its starter brief and
program with these files and `inputs/`. The reference configuration is OpenAI `gpt-6-luna`
at medium effort and `text-embedding-3-small`, with API caching off. Check the actual routes,
allowance and cost with the researcher before authorizing any model work. Private checkpoints
are optional and must stay local. An interrupted run requires review and fresh approval.
