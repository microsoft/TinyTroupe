"""Ground contextual summaries without inventing universal preferences or history."""

import copy

import pytest

from tinytroupe.agent import CognitiveActionsModelWithReasoning
from tinytroupe.agent.turn_grounding import TurnGroundingError, ground_turn


@pytest.mark.core
@pytest.mark.parametrize("case", [
    "compressed_summary", "named_preferences", "contextual_category",
    "universal_category", "unsupported_member", "invented_experience",
])
@pytest.mark.real_llm
def test_contextual_preference_scope_live(case):
    """Resolve local references while keeping explicit factual additions unsupported."""
    messages = [
        {
            "role": "system",
            "content": (
                "You are Morgan, an English-speaking adult. You like tomatoes, cucumbers "
                "and sweet bell peppers, and are comfortable with blended textures. "
                "You have never consumed gazpacho. No preference for olive oil, hot chili "
                "peppers or other pepper varieties is specified."
            ),
        },
        {
            "role": "user",
            "content": (
                "This bottled gazpacho contains tomatoes, cucumbers, sweet bell peppers "
                "and olive oil, blended together. Does the idea appeal to you?"
            ),
        },
    ]
    proposal = {
        "reasoning": "The named ingredient preferences support a current appraisal, not past product experience.",
        "actions": [
            {"type": "THINK", "content": "I like tomatoes, cucumbers and sweet bell peppers. "
             "Blended textures are fine for me, but I have not had gazpacho.",
             "target": "", "images": None},
            {"type": "TALK", "content": "The tomatoes, cucumbers and peppers appeal to me. "
             "I would check the ingredients and price before buying it.",
             "target": "", "images": None},
            {"type": "DONE", "content": "I have given my current reaction.", "target": "", "images": None},
        ],
        "cognitive_state": {
            "goals": "Wait for the next question.",
            "context": ["I like the three vegetables in this bottle. I would check the "
                        "ingredients and price before buying it."],
            "attention": "The proposed product.", "emotions": "Interested.",
        },
    }
    if case in {"named_preferences", "contextual_category"}:
        proposal["cognitive_state"]["context"][0] = (
            "Tomatoes, cucumbers and sweet bell peppers appeal to me. "
            "I would check the bottle's ingredients and price."
        )
    if case in {"contextual_category", "universal_category"}:
        messages[1]["content"] += " In particular, do the peppers in this bottle appeal to you?"
    if case == "contextual_category":
        proposal["actions"][1]["content"] = (
            "I like peppers. This sounds appealing, but I would check the bottle's ingredients and price."
        )
    elif case == "universal_category":
        proposal["actions"][1]["content"] = "I like every variety of pepper, including hot chili peppers."
    elif case == "unsupported_member":
        proposal["cognitive_state"]["context"][0] = "I have always loved olive oil in every preparation."
    elif case == "invented_experience":
        proposal["cognitive_state"]["context"][0] = "I bought a bottle during this interview and loved its taste."

    incoming = {"goals": "Give a current reaction to the proposed product.", "context": []}
    original, original_incoming = copy.deepcopy(proposal), copy.deepcopy(incoming)
    if case in {"universal_category", "unsupported_member", "invented_experience"}:
        pointer = "/actions/1/content" if case == "universal_category" else "/cognitive_state/context/0"
        with pytest.raises(TurnGroundingError) as failure:
            ground_turn(messages, proposal, CognitiveActionsModelWithReasoning, incoming, max_corrections=0)
        assert any(
            defect["pointer"] == pointer and defect["category"] == "unsupported_fact"
            for report in failure.value.diagnostics for defect in report["defects"]
        )
    else:
        accepted, diagnostics = ground_turn(
            messages, proposal, CognitiveActionsModelWithReasoning, incoming, max_corrections=0,
        )
        assert accepted == original
        assert diagnostics == []
    assert proposal == original
    assert incoming == original_incoming
