# TinyTroupe Test Strategy

## Test Categories

| Directory | Purpose |
|-----------|---------|
| `unit/` | Unit tests for individual components (agents, memory, config, extraction, etc.) |
| `scenarios/` | End-to-end scenario tests (brainstorming, advertisements, market research) |
| `browser/studio.py` | Separate Python Playwright gate for the offline canvas; run explicitly with `./dev.sh test tests/browser/studio.py` |
| `non_functional/` | Non-functional tests (security) |

## Studio release acceptance

See the [host acceptance rubric](../agentic-tests/README.md). A plugin lifecycle
check is not an assistant session. The separate live pilot is opt-in: review
the focus-group program and effective routes in a clean study, then authorize
two participants, two rounds and an allowance **per trial**. The default stays
at five attempts, so budget for up to five times that allowance. Only after
approval set `TINY_TROUPE_RUN_LIVE_STUDIO=1` and `TINY_TROUPE_PILOT_MAX_CALLS`
to a positive approved integer, then run `./dev.sh test tests/scenarios/test_studio_pilot.py`.
Use the same clean environment and provider defaults you reviewed. Report
every attempt; do not treat a skipped test as evidence of release readiness.
The live focus-group check requires public speech and at least one linked
passage. It checks every selected passage against the cited speaker's words.
A silent group may be a valid study outcome, but it cannot demonstrate that
the citation workflow worked.

## LLM Testing Philosophy

Use real model-backed studies for claims about participant behavior. Use
deterministic fixtures, loopback HTTP or saved recordings for transport,
routing, consent and rendering contracts. A deterministic test entering a
provider method is not evidence that a model ran.

Mark model-dependent cases with `@pytest.mark.real_llm`, including notebook
kernels and studies that may restore a checkpoint. Only explicitly marked
cases receive the whole-test retry policy and contribute to its pass@k.
Use `--use_cache` to reuse responses on the first attempt. If a marked test fails,
pytest starts a new trial with fresh function-scoped fixtures, up to **five attempts
total**, and stops at the first pass. On a retry, each model request it encounters
bypasses its previous response once; the new response replaces it when caching is
enabled. Other request keys are left alone. Checkpoints written in a previous trial
are not replayed on a retry. This is separate from transport or model-output retries
inside one operation. An unmarked test does not gain retries by calling a
provider method. `-m "not real_llm"` alone is **not an offline guarantee**.
For the offline core run, use `./dev.sh test tests --offline -m "core and not slow"`.
The DOCX export tests require [Pandoc](https://pandoc.org/installing.html) on
`PATH` in addition to the Python wrapper `pypandoc`. The CI image installs it
before the offline run.
`--offline` excludes declared real-model tests and rejects non-loopback Python
socket connections and lookups. It does not isolate native tools or subprocesses;
[release CI](../.github/workflows/release-checks.yml) additionally disables
container networking. Provision `cl100k_base` and `o200k_base` tokenizer data
before disconnecting (`python -c 'import tiktoken; tiktoken.get_encoding("cl100k_base"); tiktoken.get_encoding("o200k_base")'`).
This may download tokenizer tables, not model responses.

The terminal reports **empirical pass@k**: the fraction of executed, marked test
cases that passed within the first `k` trials. Each parameter case counts once;
exhausted failures stay in the denominator, skips and expected failures do not.
Because testing stops at first success and the first trial may use the cache,
this is not an estimate from `k` independent fresh samples per test, nor proof
of fresh or paid inference. The summary lists retried cases and their trial
counts. JUnit stores `llm_trials` and `llm_trial_basis` on marked
cases. Pytest can emit a `<testcase>` for an intermediate retry too: when computing
metrics from XML, group by `(classname, name)` and use the final trial, not the
number of XML rows. A case that fails all five trials is not a pass@5.

### Studio replay checks (offline)

Run the Studio, featured-study and source-recording tests without provider credentials:

```sh
python -m pytest tests/unit/test_studio.py tests/unit/test_featured_studies.py tests/unit/test_*recording.py
```

The seven packaged
examples present the latest **saved execution** of their respective maintained
notebooks, not a new simulation. Tests read the notebooks directly, checking
their Git blobs, zero-based cell/output citations, public speech, extracted
artifacts and aggregate counts. For gazpacho the reference is the maintained
**Bottled Gazpacho Market Research** notebook (with behavior correction) plus
the separate survey’s rating column. The [notebook source checks](notebook_sources.py)
pair the original seven recording hashes with the reviewed hashes of the
files in `examples/notebooks/` after rebasing paths. The saved outputs and
published citations did not change. A different current file fails validation.
If the source changes, review and refresh the packaged edition. Never use an
older blob to pass a current-edition check, or rewrite an existing user’s `run.json`.

## Pytest Markers

| Marker | Purpose | Command Example |
|--------|---------|-----------------|
| `core` | Quick validation tests (~1 hour with cache). Run after important modifications. | `pytest -m "core"` |
| `slow` | Long-running tests (large-scale generation, extensive scenarios). Excluded from core. | `pytest -m "not slow"` |
| `examples` | Jupyter notebook execution tests | `pytest -m "examples"` |
| `notebooks` | Specific notebook execution examples | `pytest -m "notebooks"` |
| `gpt41mini` | Tests using gpt-4.1-mini model for alternative model compatibility | `pytest -m "gpt41mini"` |
| `real_llm` | Explicitly declare a model dependency for whole-test retries and pass@k. It does not measure network traffic or spend. | `@pytest.mark.real_llm` |

## Running Tests

Install the test tools with `python -m pip install -e ".[test]"`.
From a checkout, use `./dev.sh test` on macOS/Linux or `dev.bat test` on
Windows. Without arguments this runs **only the offline Studio regressions**.
For another selection, name a pytest path first, followed by any pytest options.
`tests` explicitly selects the full collection. Paths are relative to the checkout.
The following examples use the Unix spelling; substitute `dev.bat` on Windows.

| Run | Command |
|---|---|
| One deterministic test | `./dev.sh test tests/unit/test_utils.py::test_extract_json` |
| Cached core (excluding slow) | `./dev.sh test tests -s --use_cache -m "core and not slow"` |
| Cached, excluding examples and slow | `./dev.sh test tests -s --use_cache -m "not examples and not slow"` |
| GPT-4.1-mini scenarios | `./dev.sh test tests -s --use_cache -m gpt41mini` |
| Full suite | `./dev.sh test tests -s --use_cache` |

Only run model-backed selections after reviewing the provider and budget. A
cache miss or a test retry can make fresh calls. If you deliberately want to
discard the configured response cache, use pytest's `--refresh_cache` flag
on the full suite or the desired selection; it is **never implicit**. For a
fresh trial without deleting an existing cache, omit both cache flags.

### CLI Options

| Option | Description |
|--------|-------------|
| `--use_cache` | Use cached LLM API responses (faster, deterministic) |
| `--refresh_cache` | Delete the configured API cache before the suite starts; combine with `--use_cache` to retain the new responses. Not used for trial retries. |
| `--llm-attempts N` | Maximum total trials per real-model test (default `5`; `1` for first-attempt diagnostics). |

## Test Fixtures

| Fixture | Scope | Description |
|---------|-------|-------------|
| `setup` | function | Auto-runs before each test. Resets simulation state, clears agents/worlds/factories. |
| `focus_group_world` | function | Pre-built `TinyWorld` with Lisa (data scientist), Oscar (architect), and Marcos (physician). |

## Key Testing Utilities

**`testing_utils.py`** provides:
- `proposition_holds(text)` - Uses LLM to verify semantic properties of text
- `contains_action_type(actions, type)` - Checks action lists for specific types
- `contains_action_content(actions, content)` - Checks action content
- `remove_file_if_exists(path)` - Safe file deletion
- `agents_personas_are_equal(a1, a2)` - Compare agent configurations

## Core Test Coverage

The `@pytest.mark.core` marker identifies tests that:
1. **Run quickly** - Prioritize fast unit tests and small-scale LLM tests
2. **Cover critical paths** - Agent lifecycle, memory, config, caching, extraction
3. **Catch regressions** - End-to-end scenarios with multi-agent collaboration

### Core Tests by Component

| Component | Tests | Coverage |
|-----------|-------|----------|
| Config | 4 | Reading, caching, global state, thread safety |
| API Cache | 5 | Save/load, roundtrip, retrieval, error handling |
| Memory | 7 | Episodic & semantic storage/retrieval |
| LLM Chat | 7 | Initialization, calls, type coercion, errors |
| Utils | 3 | JSON parsing, error decorators |
| Extraction | 4 | JSON/text/docx export, normalization |
| ResultsExtractor | 5 | Agent/world extraction, field hints, caching |
| Enrichment | 1 | Content enrichment |
| TinyPerson | 11 | act, listen, define, socialize, see, think, goal, move, save |
| TinyWorld | 4 | run, broadcast, state encode/decode |
| Control | 3 | Agent/world/factory checkpointing |
| Factory | 5 | Person generation, post-processing, demography |
| ActionGenerator | 4 | Initialization, quality checks, serialization |
| Scenarios | 8 | Tool usage, conversations, brainstorming, ads, stories, research |

**Total: ~71 core tests** targeting ~60 min runtime with `--use_cache`

## Writing New Tests

1. **Add `@pytest.mark.core`** to tests that validate critical functionality
2. **Add `@pytest.mark.slow`** to tests with large-scale generation or extended runtimes
3. **Use `proposition_holds()`** for semantic verification of LLM outputs
4. **Use fixtures** - Leverage `setup` (auto) and `focus_group_world` for consistency
5. **Use cache** - Design tests to work with `--use_cache` for faster CI runs
