"""Deterministic checks for the coupon notebook's empirical comparison."""

import ast
import json
from pathlib import Path

import pandas as pd
import pytest
from scipy.stats import binomtest


@pytest.fixture
def helpers():
    """Load the actual notebook helpers without downloading data or calling a model."""
    path = (
        Path(__file__).resolve().parents[2]
        / "examples/In-Vehicle Coupon Market Research.ipynb"
    )
    notebook = json.loads(path.read_text(encoding="utf-8"))
    constants = {"scenario", "profile_columns", "age_labels", "habit_labels", "habit_fields"}
    nodes = []
    for cell in notebook["cells"]:
        if cell["cell_type"] != "code":
            continue
        for node in ast.parse("".join(cell["source"])).body:
            if isinstance(node, ast.FunctionDef) or (
                isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id in constants for t in node.targets)
            ):
                nodes.append(node)
    namespace = {"pd": pd, "binomtest": binomtest}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return namespace


@pytest.fixture
def observations(helpers):
    """Keep the test's distinct joint profiles and context distractors explicit."""
    rows = []
    for i in range(8):
        rows.append({
            **helpers["scenario"],
            "gender": "Female" if i % 2 else "Male",
            "age": "21" if i % 2 else "50plus",
            "maritalStatus": "Single",
            "has_children": i % 2,
            "education": "Bachelors degree",
            "occupation": "Student",
            "income": "Less than $12500",
            "Bar": "never",
            "CoffeeHouse": "1~3",
            "CarryAway": "gt8" if i % 2 else "less1",
            "RestaurantLessThan20": "4~8",
            "Restaurant20To50": "never",
            "Y": i % 2,
        })
    return pd.DataFrame(rows)


@pytest.mark.core
def test_coupon_cohort_requires_exact_context_and_complete_profiles(helpers, observations):
    observations.loc[0, "destination"] = "Work"
    observations.loc[1, "expiration"] = "2h"
    observations.loc[2, "toCoupon_GEQ25min"] = 1
    observations.loc[3, "CarryAway"] = None
    cohort, excluded = helpers["prepare_cohort"](
        observations, helpers["scenario"], helpers["profile_columns"],
    )
    assert cohort.index.tolist() == [4, 5, 6, 7]
    assert excluded == 1
    with pytest.raises(ValueError, match="No complete"):
        helpers["prepare_cohort"](
            observations.iloc[:3], helpers["scenario"], helpers["profile_columns"],
        )


@pytest.mark.core
def test_coupon_profiles_preserve_joint_values_without_outcomes(helpers, observations):
    sample = helpers["sample_profiles"]
    columns = helpers["profile_columns"]
    profiles = sample(observations, columns, 5, 42)
    pd.testing.assert_frame_equal(profiles, observations.loc[profiles.index, columns])
    assert profiles.index.is_unique
    assert "Y" not in profiles
    changed_outcomes = observations.assign(Y=1 - observations["Y"])
    pd.testing.assert_frame_equal(profiles, sample(changed_outcomes, columns, 5, 42))
    with pytest.raises(ValueError, match="outcome-free"):
        sample(observations, columns + ["Y"], 5, 42)
    with pytest.raises(ValueError, match="positive size"):
        sample(observations, columns, 9, 42)


@pytest.mark.core
def test_coupon_profile_translation_preserves_measured_categories(helpers, observations):
    profile = observations.loc[1, helpers["profile_columns"]].to_dict()
    described = helpers["describe_profile"](profile)
    assert described["age"] == "21 to 25"
    assert described["children"] == "has children; count not measured"
    assert described["takeaway purchases"] == "more than 8 times per month"
    with pytest.raises(ValueError, match="exactly the allowed"):
        helpers["describe_profile"]({**profile, "Y": 1})


@pytest.mark.core
@pytest.mark.parametrize("response, expected", [
    ("NOW", 1), ("LATER", 1), ("NO", 0), ("N/A", None),
])
def test_coupon_acceptance_includes_deferred_use(helpers, response, expected):
    assert helpers["acceptance_from_response"](response) == expected


@pytest.mark.core
@pytest.mark.parametrize("response", [None, "Maybe", "", 0])
def test_coupon_invalid_extraction_is_not_a_rejection(helpers, response):
    with pytest.raises(ValueError, match="Invalid extracted"):
        helpers["acceptance_from_response"](response)


@pytest.mark.core
def test_coupon_engine_failure_is_not_a_survey_nonresponse(helpers):
    check = helpers["require_completed_interviews"]
    check({"A": [], "B": []}, ["A", "B"])
    with pytest.raises(RuntimeError, match="execution failed.*B"):
        check({"A": []}, ["A", "B"])


@pytest.mark.core
def test_coupon_summary_keeps_nonresponse_denominator(helpers):
    summary = helpers["summarize_acceptance"]("Sample", [1, 0, None, 1])
    assert summary["total"] == 4
    assert summary["valid"] == 3
    assert summary["missing"] == 1
    assert summary["accepted"] == 2
    assert summary["declined"] == 1
    assert summary["acceptance_rate"] == pytest.approx(2 / 3)
    with pytest.raises(ValueError, match="at least one valid binary"):
        helpers["summarize_acceptance"]("Empty", [None])
