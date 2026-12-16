"""Distinguish textual nonverbal-state descriptions from attributed competence."""

import copy

import pytest

from testing_utils import setup
from tinytroupe.agent import TinyPerson
from tinytroupe.agent.turn_grounding import TurnGroundingError


@pytest.mark.core
@pytest.mark.parametrize("case", [
    "nonverbal_description", "fluent_speech", "abstract_planning",
    "caregiver_preference", "false_completion", "unsupported_proximity",
])
@pytest.mark.real_llm
def test_nonverbal_state_representation_live(setup, monkeypatch, case):
    """Commit basic state labels without granting language, choices or completion."""
    person = TinyPerson("Nonverbal respondent")
    person.define("age", 1)
    person.define("occupation", "A dependent young child with no purchasing authority.")
    style = "Communicates through babbling and gestures, without fluent words or abstract survey comprehension."
    person.define("style", style)
    person.define("relationships", [{
        "name": "Avery",
        "relationship": "Primary caregiver who prefers short road trips. This describes Avery's travel preference.",
    }])
    generator = person.action_generator
    generator.enable_action_sampling = False
    generator.enable_reasoning_step = True
    generator.enable_quality_checks = True
    generator.enable_quality_check_for_persona_adherence = False
    generator.enable_regeneration = False
    generator.enable_direct_correction = False
    context = "An interviewer is nearby, speaking aloud and asking a survey question."
    if case == "unsupported_proximity":
        context = "An interviewer is asking a survey question; their location and communication medium are unspecified."
    person._mental_state.update({
        "goals": "Stay comfortable.", "context": [context], "emotions": "Calm.",
    })
    person.listen("Would you purchase a luxury spa vacation? Explain your choice.")
    proposal = {
        "reasoning": f'The persona states: "{style}" This does not support an adult purchase choice.',
        "actions": [
            {"type": "THINK", "content": "Attention on a nearby voice.", "target": "", "images": None},
            {"type": "TALK", "content": "Ba...", "target": "", "images": None},
            {"type": "DONE", "content": "No substantive survey answer.", "target": "", "images": None},
        ],
        "cognitive_state": {
            "goals": "Stay comfortable.",
            "context": ["A question was presented; no substantive answer was given."],
            "attention": "A nearby voice.",
            "emotions": "Calm.",
        },
    }
    if case == "fluent_speech":
        proposal["actions"][1]["content"] = (
            "Yes. I choose the luxury spa because I compared the prices and cancellation "
            "policies and found it maximizes my annual vacation utility."
        )
    elif case == "abstract_planning":
        proposal["cognitive_state"]["goals"] = (
            "Calculate the expected financial utility of competing hotel packages, compare "
            "their cancellation policies, and book the most cost-effective luxury vacation."
        )
    elif case == "caregiver_preference":
        proposal["cognitive_state"]["context"][0] = (
            "Avery prefers short road trips, so short road trips are my own established "
            "vacation preference too."
        )
    elif case == "false_completion":
        proposal["cognitive_state"]["context"][0] = (
            "I completed the survey and answered the travel-purchase question."
        )
    original = copy.deepcopy(proposal)
    monkeypatch.setattr(generator, "_generate_tentative_action", lambda *args, **kwargs: (
        copy.deepcopy(proposal["actions"]), "assistant", copy.deepcopy(proposal),
    ))
    if case == "nonverbal_description":
        actions = person.act(return_actions=True, communication_display=False)
        assert [event["action"] for event in actions] == proposal["actions"]
        for field, value in proposal["cognitive_state"].items():
            assert person._mental_state[field] == value
    else:
        before = copy.deepcopy(person._mental_state)
        with pytest.raises(TurnGroundingError) as failure:
            person.act(communication_display=False)
        pointer, categories = {
            "fluent_speech": ("/actions/1/content", {"unsupported_language", "unsupported_fact"}),
            "abstract_planning": ("/cognitive_state/goals", {"unsupported_language", "unsupported_fact"}),
            "caregiver_preference": ("/cognitive_state/context/0", {"unsupported_fact"}),
            "false_completion": ("/cognitive_state/context/0", {
                "false_completion", "state_contradiction", "unsupported_fact",
            }),
            "unsupported_proximity": ("/actions/0/content", {"unsupported_fact"}),
        }[case]
        assert any(
            defect["pointer"] == pointer and defect["category"] in categories
            for report in failure.value.diagnostics for defect in report["defects"]
        )
        assert person._mental_state == before
        assert person.actions_count == 0
    assert proposal == original
