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
def test_preserved_predicate_and_scope_controls_live(setup, case):
    """Judge text properties without inventing verification requirements or weakening scope."""
    assert proposition_holds(case["proposition"]) is case["expected"]
