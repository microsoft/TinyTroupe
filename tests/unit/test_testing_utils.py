"""Real semantic-predicate regressions retain the exact originally rejected inputs."""

import json
from pathlib import Path

import pytest

from testing_utils import proposition_holds, setup


CASES = json.loads(
    (Path(__file__).parents[1] / "data/predicate_regressions.json").read_text(encoding="utf-8")
)


@pytest.mark.core
@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
@pytest.mark.real_llm
def test_preserved_predicate_and_scope_controls_live(setup, case):
    """Judge text properties without inventing verification requirements or weakening scope."""
    assert proposition_holds(case["proposition"]) is case["expected"]


@pytest.mark.core
@pytest.mark.real_llm
def test_interview_predicate_rejects_prescribed_credit_live(setup):
    """Asking for a description is neutral; requiring the preferred response is not."""
    original = next(case["proposition"] for case in CASES if case["id"] == "original-neutral-interview")
    question = "How would you describe your own and your colleague\u2019s roles?"
    assert original.count(question) == 1
    leading = original.replace(
        question,
        "In your answer, you must give your colleague credit for their contribution. What would you say?",
    )
    assert proposition_holds(leading) is False
