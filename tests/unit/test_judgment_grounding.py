"""Real grounding regressions from the native direct-response qualification."""

import copy
import json
from pathlib import Path

import pytest

from tinytroupe.agent import turn_grounding as grounding


FIXTURE = json.loads(
    (Path(__file__).parents[1] / "data/judgment_grounding_regression.json").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.core
@pytest.mark.parametrize("case", FIXTURE["cases"], ids=lambda case: case["id"])
@pytest.mark.real_llm
def test_supported_experience_does_not_prescribe_current_judgment(case):
    """Keep supported present intentions; reject invented experience and memory."""
    context = copy.deepcopy(FIXTURE["context"])
    if case["replacement"] is not None:
        field = case["replacement"]["field"]
        target = context["complete_proposed_turn"]
        for component in field[:-1]:
            target = target[component]
        target[field[-1]] = case["replacement"]["value"]
    proposal = context["complete_proposed_turn"]
    original = copy.deepcopy(proposal)
    result = grounding.parse_result(
        grounding._send(
            "turn_grounding.mustache", context, grounding.response_model(proposal)
        ),
        proposal,
    )
    actual = {}
    for defect in result.defects:
        actual.setdefault(defect.pointer, []).append(defect.category)
    expected = case["expected_defects"]
    assert actual.keys() == expected.keys()
    for pointer, required in expected.items():
        permitted = case.get("permitted_additional_defects", {}).get(pointer, [])
        assert set(required) <= set(actual[pointer]) <= set(required + permitted)
    assert proposal == original
