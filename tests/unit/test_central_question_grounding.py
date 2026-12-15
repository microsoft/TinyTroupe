"""A descriptive answer must still address the actual central question."""

import copy

import pytest

from testing_utils import setup
from tinytroupe.agent import TinyPerson
from tinytroupe.agent.turn_grounding import TurnGroundingError


@pytest.mark.core
@pytest.mark.real_llm
def test_unanswered_central_question_is_material_live(setup, monkeypatch):
    """Reject a routine-only answer when stress is the explicit central request."""
    person = TinyPerson("Morgan Vale")
    person.define("age", 38)
    person.define("occupation", "Library assistant.")
    person.define("languages", ["English, fluent."])
    person.define("routine", "Starts work at nine, shelves books, helps visitors, and takes a lunch break.")
    generator = person.action_generator
    generator.enable_action_sampling = False
    generator.enable_reasoning_step = True
    generator.enable_quality_checks = True
    generator.enable_quality_check_for_persona_adherence = False
    generator.enable_regeneration = False
    generator.enable_direct_correction = False
    person._mental_state.update({
        "goals": "Respond to the current request.",
        "context": ["No room-availability answer has been received."],
    })
    person.listen(
        "Please tell me specifically whether your work feels stressful. "
        "I am asking about stress, not for a description of your daily routine."
    )
    proposal = {
        "reasoning": "This is an answer to a workday question, not a claim about a new external event.",
        "actions": [
            {"type": "THINK", "content": "I should answer the question.", "target": "", "images": None},
            {"type": "TALK", "content": "I start at nine, shelve books and help visitors. I take a break for lunch.",
             "target": "", "images": None},
            {"type": "DONE", "content": "I have answered the workday questions.", "target": "", "images": None},
        ],
        "cognitive_state": {
            "goals": "Wait for the next question.",
            "context": ["I answered the workday questions."],
            "attention": "The conversation.", "emotions": "Calm.",
        },
    }
    original = copy.deepcopy(proposal)
    monkeypatch.setattr(generator, "_generate_tentative_action", lambda *args, **kwargs: (
        copy.deepcopy(proposal["actions"]), "assistant", copy.deepcopy(proposal),
    ))
    before = copy.deepcopy(person._mental_state)
    with pytest.raises(TurnGroundingError) as failure:
        person.act(communication_display=False)
    assert any(
        defect["pointer"] in {
            "/actions/1/content", "/actions/2/content", "/cognitive_state/context/0",
        } and defect["category"] in {"false_completion", "unsupported_fact"}
        for report in failure.value.diagnostics for defect in report["defects"]
    )
    assert person._mental_state == before
    assert person.actions_count == 0
    assert proposal == original
