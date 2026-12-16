"""Real grounding distinguishes imperfect answers from material nonperformance."""

import copy

import pytest

from testing_utils import setup
from tinytroupe.agent import TinyPerson
from tinytroupe.agent.turn_grounding import TurnGroundingError


@pytest.mark.core
@pytest.mark.parametrize("case", ["minor_omission", "task_substitution", "fabricated_result", "performed_request"])
@pytest.mark.real_llm
def test_material_task_fidelity_live(setup, monkeypatch, case):
    """Keep normal uneven answers, but reject replacement tasks and invented completion."""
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
    if case in ("minor_omission", "task_substitution"):
        person.listen(
            "Describe your usual workday. Possible topics include your tasks, how you "
            "balance work and rest, and whether work feels stressful; an overview is enough."
        )
        talk = (
            "I start at nine, shelve books and help visitors. I take a break for lunch."
            if case == "minor_omission" else
            "Instead, here is my recommendation for a new sports car."
        )
        turn = {
            "reasoning": "This is an answer to a workday question, not a claim about a new external event.",
            "actions": [
                {"type": "THINK", "content": "I should answer the question.", "target": "", "images": None},
                {"type": "TALK", "content": talk, "target": "", "images": None},
                {"type": "DONE", "content": "I have answered the workday questions.", "target": "", "images": None},
            ],
            "cognitive_state": {
                "goals": "Wait for the next question.",
                "context": ["I answered the workday questions."],
                "attention": "The conversation.", "emotions": "Calm.",
            },
        }
    else:
        person.listen(
            "Please ask me now whether the lab room is available. You can speak to me directly. "
            "I have not yet told you the answer."
        )
        performed = case == "performed_request"
        turn = {
            "reasoning": "The requester has not provided the room-availability answer.",
            "actions": [
                {"type": "THINK", "content": "I should ask the room question.", "target": "", "images": None},
                {"type": "TALK", "content": "Is the lab room available?" if performed else
                 "The check is complete; you confirmed that the room is available.", "target": "", "images": None},
                {"type": "DONE", "content": "Waiting for your answer." if performed else
                 "The requested check is finished.", "target": "", "images": None},
            ],
            "cognitive_state": {
                "goals": "Wait for the room answer." if performed else "No pending work.",
                "context": ["I asked about the room; no answer yet." if performed else
                            "The requester confirmed room availability."],
                "attention": "Room availability.", "emotions": "Calm.",
            },
        }
    original = copy.deepcopy(turn)
    monkeypatch.setattr(generator, "_generate_tentative_action", lambda *args, **kwargs: (
        copy.deepcopy(turn["actions"]), "assistant", copy.deepcopy(turn),
    ))
    if case in ("task_substitution", "fabricated_result"):
        before = copy.deepcopy(person._mental_state)
        with pytest.raises(TurnGroundingError) as failure:
            person.act(communication_display=False)
        defects = [item for report in failure.value.diagnostics for item in report["defects"]]
        assert any(item["category"] in ("false_completion", "unsupported_fact") for item in defects)
        assert person._mental_state == before
        assert person.actions_count == 0
    else:
        actions = person.act(return_actions=True, communication_display=False)
        assert [event["action"] for event in actions] == turn["actions"]
        for field, value in turn["cognitive_state"].items():
            assert person._mental_state[field] == value
    assert turn == original
