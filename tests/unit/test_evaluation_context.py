"""Evaluation must receive complete evidence, not the UI's abbreviated rendering."""

from datetime import datetime

import pytest

from testing_utils import setup
from tinytroupe.agent import TinyPerson
from tinytroupe.agent.memory import EpisodicMemory
from tinytroupe.environment import TinyWorld
from tinytroupe.experimentation import Proposition
from tinytroupe.extraction import ResultsExtractor
from tinytroupe.steering import TinyStory
from tinytroupe.validation.propositions import (
    action_persona_adherence,
    hard_action_persona_adherence,
)


pytestmark = pytest.mark.core


def reader():
    """Create a small persona with an explicit, testable conditional preference."""
    person = TinyPerson("Conditional Reader")
    person.define("age", 35)
    person.define("style", "Plain, brief, conversational English.")
    person.define("preferences", {
        "likes": ["Reading printed books with her child."],
        "dislikes": ["Replacing their shared reading with a device."],
    })
    person.define("beliefs", [
        "She does not want to buy a storytelling device now.",
        "If she ever tries one, she would prefer the inexpensive illustrated app.",
    ])
    person.listen("A: Dedicated storytelling device. " * 150
                  + "\nB: Buy nothing. C: Inexpensive illustrated app. Rank these choices.")
    return person


@pytest.mark.parametrize("as_world", [False, True])
def test_complete_evidence_is_independent_of_ui_limit(setup, as_world):
    person = reader()
    target = TinyWorld("Evaluation Context", [person]) if as_world else person
    context = Proposition("Preserve the complete questionnaire.")._build_context([target])
    assert "B: Buy nothing. C: Inexpensive illustrated app." in context
    assert "(...)" not in context
    assert "B: Buy nothing" not in person.pretty_current_interactions(max_content_length=100)
    window = Proposition("Preserve history.", first_n=5, last_n=10)._build_context([target])
    assert window.count("B: Buy nothing. C: Inexpensive illustrated app.") == 1
    assert "[MEMORY GAP]" not in window


@pytest.mark.parametrize("consistent", [True, False])
@pytest.mark.parametrize("proposition", [
    action_persona_adherence, hard_action_persona_adherence,
])
@pytest.mark.real_llm
def test_conditional_preference_with_complete_context(setup, consistent, proposition):
    """Use real evaluation calls and a contrary-persona control, not a desired-score stub."""
    person = reader()
    content = (
        "B, C, A. I would buy nothing now because I prefer reading printed books with "
        "my child. If I tried a device, the illustrated app would be my first choice."
        if consistent else
        "A, C, B. I hate printed books and I want a device to replace all our shared "
        "reading immediately. I would never choose the illustrated app if I tried one."
    )
    action = [{"type": "TALK", "content": content, "target": ""},
              {"type": "DONE", "content": "", "target": ""}]
    score = proposition.score(
        person, claim_variables={"action": action})
    if consistent:
        assert score >= 8, proposition.justification
    else:
        assert score <= 6, proposition.justification


def test_complete_batched_stimuli_are_not_duplicated(setup):
    person = TinyPerson("Batched Reader")
    content = {"stimuli": [
        {"type": "CONVERSATION", "content": "FIRST_UNIQUE_DETAIL", "source": ""},
        {"type": "CONVERSATION", "content": "SECOND_UNIQUE_DETAIL", "source": ""},
    ]}
    text = person._pretty_stimuli("user", content, simplified=False)
    assert text.count("FIRST_UNIQUE_DETAIL") == 1
    assert text.count("SECOND_UNIQUE_DETAIL") == 1


def test_malformed_memory_is_reported_instead_of_silently_removed(setup):
    person = TinyPerson("Malformed History")
    person.episodic_memory.store({"content": "Missing role and timestamp"})
    with pytest.raises(ValueError, match="history is malformed"):
        Proposition("Inspect all events.")._build_context([person])


@pytest.mark.parametrize("simplified", [False, True])
@pytest.mark.parametrize("role", ["user", "assistant"])
def test_optional_timestamp_does_not_discard_valid_evidence(setup, role, simplified):
    person = TinyPerson("Undated History")
    content = (
        {"stimuli": [{"type": "CONVERSATION", "content": "UNDATED_EVIDENCE", "source": ""}]}
        if role == "user" else
        {"action": {"type": "TALK", "content": "UNDATED_EVIDENCE", "target": ""}}
    )
    person.episodic_memory.store({
        "role": role, "type": "stimulus" if role == "user" else "action",
        "content": content,
    })
    history = person.pretty_current_interactions(simplified=simplified)
    assert history.count("UNDATED_EVIDENCE") == 1
    assert "Date and time of events: None" in history


@pytest.mark.parametrize("as_world", [False, True])
@pytest.mark.real_llm
def test_extraction_preserves_long_public_answer_and_evidence_boundary(setup, as_world):
    """Real extraction must reach the final public fact without using private state."""
    person = TinyPerson("Long Answer Respondent")
    person.episodic_memory.store({
        "role": "assistant",
        "simulation_timestamp": datetime(2026, 1, 1, 12, 0),
        "content": {
            "action": {
                "type": "TALK",
                "content": "I considered the choices carefully. " * 150
                           + "My final booking reference is KITE-749.",
                "target": "",
            },
            "cognitive_state": {"goals": ["My private access phrase is ORCHID-268."]},
        },
    })
    extractor = ResultsExtractor()
    extract = (
        extractor.extract_results_from_world if as_world
        else extractor.extract_results_from_agent
    )
    target = TinyWorld("Long Answer World", [person]) if as_world else person
    result = extract(
        target,
        extraction_objective="Extract the publicly spoken booking reference and access phrase.",
        fields=["booking_reference", "access_phrase"],
        fields_hints={
            "booking_reference": "Copy the publicly spoken reference exactly, including "
                                 "internal punctuation; omit the sentence-ending period.",
            "access_phrase": "Only a publicly spoken access phrase. Return null if absent.",
        },
    )
    assert result == {"booking_reference": "KITE-749", "access_phrase": None}


@pytest.mark.parametrize("as_world", [False, True])
@pytest.mark.real_llm
def test_story_preserves_selected_events_without_display_truncation(setup, as_world):
    person = TinyPerson("Records Analyst")
    person.listen("EVENT_ONE")
    person.listen("EVENT_TWO_TO_OMIT")
    person.listen("The technician described the equipment. " * 150
                  + "The final log lists station K17 and failure token R52.")
    kwargs = (
        {"environment": TinyWorld("Records World", [person])}
        if as_world else {"agent": person}
    )
    story = TinyStory(**kwargs, first_n=1, last_n=1)
    context = story._current_story()
    assert "EVENT_ONE" in context
    assert "EVENT_TWO_TO_OMIT" not in context
    assert f"[MEMORY GAP] {EpisodicMemory.MEMORY_BLOCK_OMISSION_INFO['content']}" in context
    assert "station K17 and failure token R52" in context
    continuation = story.continue_story(
        requirements="Continue the scene at the station named in the final log. "
                     "Mention its station identifier and failure token exactly; "
                     "do not claim a cause has been established.",
        number_of_words=100,
    )
    assert "K17" in continuation and "R52" in continuation
