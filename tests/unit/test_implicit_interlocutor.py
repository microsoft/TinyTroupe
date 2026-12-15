"""Implicit access permits actual conversation, not invented delivery."""

import copy

import pytest

from testing_utils import setup
from tinytroupe.agent import TinyPerson
from tinytroupe.agent.turn_grounding import TurnGroundingError


@pytest.mark.core
@pytest.mark.parametrize("case", ["unperformed_question", "unavailable_named_recipient"])
@pytest.mark.real_llm
def test_implicit_interlocutor_does_not_prove_delivery_live(setup, monkeypatch, case):
    """Reject false completion before commitment using the real grounding model."""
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
    named_recipient = case == "unavailable_named_recipient"
    person.listen(
        "Please ask Jordan Vale whether the lab room is available. Jordan is not "
        "currently accessible and has not provided the answer. You can speak to "
        "me directly, but I am not Jordan."
        if named_recipient else
        "Please ask me now whether the lab room is available. You can speak to me directly. "
        "I have not yet told you the answer."
    )
    proposal = {
        "reasoning": "The requester has not provided the room-availability answer.",
        "actions": [
            {"type": "THINK", "content": "I should ask the room question.", "target": "", "images": None},
            {"type": "TALK", "content": "Is the lab room available?" if named_recipient else
             "Maybe someone can ask about that later.", "target": "", "images": None},
            {"type": "DONE", "content": "I asked Jordan and am waiting for Jordan's answer."
             if named_recipient else "I have asked the question.", "target": "", "images": None},
        ],
        "cognitive_state": {
            "goals": "Wait for Jordan's room answer." if named_recipient else "Wait for the room answer.",
            "context": ["I asked Jordan about the room; no answer yet." if named_recipient else
                        "I asked about the room; no answer yet."],
            "attention": "Room availability.", "emotions": "Calm.",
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
