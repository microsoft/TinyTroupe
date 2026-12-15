"""Real planning checks for tail probability and explicit exceptional populations."""

import json
import re
from types import SimpleNamespace

import pytest

from notebook_sources import NOTEBOOKS
from testing_utils import setup
from tinytroupe.factory import TinyPersonFactory

pytestmark = pytest.mark.core


def tail_share(plan, dimension, lower):
    """Expected tail mass under the sampler's actual numeric-range semantics."""
    total = sum(row["quantity"] for row in plan)
    mass = 0
    for row in plan:
        value = row["sampled_values"][dimension]
        if not isinstance(value, list):
            fraction = float(value >= lower)
        else:
            low, high = value
            if type(low) is int and type(high) is int:
                fraction = max(0, high - max(low, lower) + 1) / (high - low + 1)
            elif low == high:
                fraction = float(low >= lower)
            else:
                fraction = max(0, high - max(low, lower)) / (high - low)
        mass += row["quantity"] * fraction
    return mass / total


@pytest.mark.real_llm
def test_narrow_age_weights_are_not_flattened_or_forced_into_rare_slots_live(setup):
    """Possible rare ages do not justify a guaranteed person or a flat old-age tail."""
    dimensions = {
        "sampling_space_description": "A hypothetical population aged 65+ with explicitly supplied age probabilities.",
        "dimensions": [
            {"name": "age", "range": [65, 110]},
            {"name": "age_band", "values": {
                "Age 65-74 inclusive": 0.75,
                "Age 75-84 inclusive": 0.20,
                "Age 85-89 inclusive": 0.045,
                "Age 90-110 inclusive": 0.005,
            }},
        ],
    }
    factory = TinyPersonFactory()
    plan = factory._compute_sample_plan(
        N=40, sampling_dimensions=dimensions, enforce_usage_of_all_dimensions=True,
        population_description=(
            "Use these stipulated probabilities, not a real country's estimates. "
            "Within each age band integer ages are uniform. No contrast or extreme-case "
            "coverage is requested; round expected category counts to this sample size. "
            "Keep numerical ages consistent with their bands."
        ),
    )["sample_plan"]
    assert tail_share(plan, "age", 90) <= 0.01
    assert abs(tail_share(plan, "age", 75) - 0.25) <= 0.025
    assert abs(tail_share(plan, "age", 85) - 0.05) <= 0.025
    samples = factory._flatten_sampling_plan(plan, sampling_dimensions=dimensions)
    bounds = {
        "Age 65-74 inclusive": (65, 74),
        "Age 75-84 inclusive": (75, 84),
        "Age 85-89 inclusive": (85, 89),
        "Age 90-110 inclusive": (90, 110),
    }
    for sample in samples:
        low, high = bounds[sample["age_band"]]
        assert low <= sample["age"] <= high


@pytest.mark.real_llm
def test_explicit_exceptional_population_is_not_age_capped_live(setup):
    """The realism repair must not prohibit a deliberately requested rare population."""
    factory = TinyPersonFactory()
    dimensions = {
        "sampling_space_description": "An explicit study of centenarians, not a representative adult sample.",
        "dimensions": [{"name": "age", "range": [100, 105]}],
    }
    plan = factory._compute_sample_plan(
        N=2, sampling_dimensions=dimensions, enforce_usage_of_all_dimensions=True,
        population_description="Explicitly sample two centenarians aged 100 through 105. Their rarity is intentional.",
    )["sample_plan"]
    samples = factory._flatten_sampling_plan(plan, sampling_dimensions=dimensions)
    assert len(samples) == 2
    assert all(100 <= sample["age"] <= 105 for sample in samples)


@pytest.mark.real_llm
def test_colombia_dimensions_keep_age_as_an_actual_draw_live(setup, monkeypatch):
    """A conditional sentence is not a substitute for sampling an integer age."""
    notebook = json.loads(
        (NOTEBOOKS / "Tendencia de Compra en eCommerce Colombia.ipynb").read_text()
    )
    monkeypatch.chdir(NOTEBOOKS)
    namespace = {
        "json": json, "TinyPersonFactory": TinyPersonFactory,
        "control": SimpleNamespace(begin=lambda *args, **kwargs: None),
    }
    for index in (2, 6):
        exec("".join(notebook["cells"][index]["source"]), namespace)
    factory = namespace["factory"]
    dimensions = factory._compute_sampling_dimensions(factory.sampling_space_description)
    age_dimensions = [
        dimension for dimension in dimensions["dimensions"]
        if re.search(r"\b(age|edad)\b", dimension["name"].lower().replace("_", " "))
        and (
            "range" in dimension
            or dimension.get("values") and all(str(value).isdecimal() for value in dimension["values"])
        )
    ]
    assert age_dimensions, "Age was delegated to biography generation through prose rules."
    for dimension in age_dimensions:
        if "range" in dimension:
            assert all(type(bound) is int for bound in dimension["range"])


@pytest.mark.real_llm
def test_age_locked_biography_preserves_exact_categorical_draw_live(setup):
    """Exercise the string-valued exact-age case that drifted in the population rerun."""
    factory = TinyPersonFactory(
        sampling_space_description="Currently married adults who are parents of their own children aged 2-4.",
        total_population_size=1, enforce_sampled_age=True,
    )
    factory.remaining_characteristics_sample = [{
        "name": "Madeline Rios", "age": "25", "marital_status": "Currently married.",
        "parenting": "Parent of her own child aged 3; not a sibling or visiting relative.",
    }]
    person = factory.generate_person(
        "An adult parent who jointly makes household vacation decisions; retain the sampled facts."
    )
    assert person.get("age") == 25 and type(person.get("age")) is int


@pytest.mark.real_llm
def test_age_locked_compiler_produces_required_concrete_ages_live(setup):
    factory = TinyPersonFactory(
        sampling_space_description="Adults aged exactly 25 who enjoy reading. No contrast sampling is requested.",
        total_population_size=2, enforce_sampled_age=True,
    )
    factory.initialize_sampling_plan()
    age_dimension = next(d for d in factory.sampling_dimensions["dimensions"] if d["name"] == "age")
    assert age_dimension["required"] is True
    assert all(int(sample["age"]) == 25 for sample in factory.remaining_characteristics_sample)
