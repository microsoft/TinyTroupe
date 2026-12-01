# Presentation pipelines

Simulation determines what happens; presentation determines how we see it.
These processors never change action buffers, memory, tool arguments, recipient
stimuli, or validator input. They are not behavioral corrections or interpreters
inside the simulated world.

## Enable translation

```python
from tinytroupe.presentation import PresentationPipeline, PresentationTranslator

monk.presentation_pipeline = PresentationPipeline([
    PresentationTranslator(target_language="English", show_original=False),
])
```

There is no pipeline by default and therefore no translation cost. English is
the default target; other language names are accepted. TALK and THINK are
translated, along with displayed delivery copies of TALK. Tool payloads,
metadata, user input, evaluator questions, and world headings are not translated.

Translations carry a `🌐 Translated from Nepali to English:` heading on its own
line, using the detected source and selected target language. Source detection
shares the translation request, so it adds no separate LLM call. Mixed-language
sources list their languages; uncertain identification is labeled
`Unidentified language` rather than guessed. `show_original=True` adds
an `Original` section. Already-target-language text remains unchanged and
unlabeled. Translation is fallible; inspect originals when accuracy matters.
It preserves the speaker's register rather than deliberately polishing it.

## Composition and filtering

```python
from tinytroupe.presentation import PresentationActionFilter, PresentationTruncator

world.presentation_pipeline = PresentationPipeline([
    PresentationActionFilter(include={"TALK"}, exclude={"THINK"}),
    PresentationTranslator(target_language="Portuguese", show_original=True),
    PresentationTruncator(max_length=1000),
])
```

Stages run in order. A filter returns `None` for hidden records and stops later
stages, avoiding translation costs. Exclusions take precedence over inclusions;
an empty inclusion set hides every action. Hidden actions still execute.

An agent's explicit pipeline overrides its world's pipeline. `None` inherits
the world's pipeline; `PresentationPipeline()` explicitly opts an agent out.
Free agents with `None` have no processing. Displayed speech deliveries use the
speaker's effective pipeline, not the recipient's.

Translate before truncating to preserve context. The existing
`max_content_length` display limit is also applied at the end. Truncation uses
the existing character-prefix convention: the omission marker is additional to
that limit. Full originals remain intact, even when their displayed copies are
shortened.

## Display versus data

Live console/notebook output, `pp_current_interactions`, `pp_last_interactions`,
and the Jupyter chat widget use presentation. For a returned history string,
opt in explicitly:

```python
view = person.pretty_current_interactions(presentation=True)
original = person.pretty_current_interactions()  # No translation calls.
```

`world.pretty_current_interactions(presentation=True)` works similarly.
`person.present_action(action)` returns plain display text, or `None` when
filtered; custom renderers must escape their own markup. Built-in Rich and HTML
views do that themselves. `simplified=False` preserves the raw record layout
while changing only its presented content.

## Cost, errors, and persistence

Each uncached, nonblank eligible text normally requires one model call, even to
discover that it already uses the target language. Detection and translation
share a single request. Transport retries may add cost. The translator uses
the existing configured TinyTroupe client/model, accounting, and optional API cache.

Each translator keeps at most 256 successful results in memory. Its requests
are serialized under an instance-local lock so concurrent identical requests
reuse one result. Text, target language, prompts, model, and generation settings
participate in cache identity. Changing only original visibility or display
length reuses translations. Configure pipeline and client settings between calls.

Expected translation failures raise `PresentationProcessingError` from direct
pipeline calls. Built-in presentation boundaries log them and show a
`Presentation error` marker while original action execution and delivery
continue. Failed results are not cached or passed off as successful translations.

Pipelines and their runtime caches are not saved as persona or simulation state.
Checkpoint restoration into an existing object preserves its attached pipeline.
Newly loaded agents require explicit attachment. Buffered communications retain
originals and are re-rendered with current presentation settings on replay,
without rerunning actions.

## Custom processors

Implement `PresentationProcessor.process(output)` and return a
`PresentationOutput` or `None`. Records are frozen; use `dataclasses.replace`
to change display text. Source, target, action type, and original text must stay
unchanged. Raise `PresentationProcessingError` for expected operational failures;
unrelated programming exceptions are not swallowed.

`TinyStyler` remains a general text transformer. A future `PresentationStyler`
could adapt it here, but styling and enrichment are not included in this version.

## Validation

Deterministic integration tests are in `tests/unit/test_presentation.py`.
Real-model checks are in `tests/unit/test_presentation_live.py`; explicitly set
`TINYTROUPE_PRESENTATION_LIVE=1` to authorize those API calls, then run them with
`pytest --use_cache`. They verify translation meaning and preservation of original
history, not empirical accuracy of simulated people. The core and full GitHub
Actions workflows set this flag explicitly alongside their configured API key.
The core workflow excludes the slow full monk-validation scenario; the full
workflow includes it.
