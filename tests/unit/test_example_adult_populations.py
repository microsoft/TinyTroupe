"""Eligibility propagation and rejection controls for the two purchaser surveys."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.core
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
NOTEBOOKS = {
    "travel": "Travel Product Market Research.ipynb",
    "colombia": "Tendencia de Compra en eComerce Colombia (Spanish).ipynb",
}


@pytest.fixture(params=["travel", "colombia"])
def population_setup(request, monkeypatch):
    """Execute actual briefing cells, without constructing factories or calling models."""
    slug = request.param
    notebook = json.loads((EXAMPLES / NOTEBOOKS[slug]).read_text(encoding="utf-8"))
    cells = ["".join(cell["source"]) for cell in notebook["cells"]]
    cache_paths = []
    namespace = {
        "json": json, "control": SimpleNamespace(begin=cache_paths.append),
        "population_size": 3, "total_population_size": 3,
    }
    reference = EXAMPLES / "information/populations" / ("usa.json" if slug == "travel" else "colombia.json")
    original = reference.read_bytes()
    monkeypatch.chdir(EXAMPLES)
    if slug == "travel":
        exec(cells[3], namespace)
        exec(cells[8], namespace)
        exec(cells[17], namespace)
    else:
        exec(cells[2], namespace)
    assert reference.read_bytes() == original
    return slug, cells, namespace, cache_paths


def test_planning_receives_adult_scope_without_child_age_bands(population_setup):
    slug, cells, namespace, cache_paths = population_setup
    calls = []

    class RecordingFactory:
        def __init__(self, **kwargs):
            calls.append(kwargs)

        @staticmethod
        def create_factory_from_demography(reference, **kwargs):
            calls.append({"reference": reference, **kwargs})

    namespace["TinyPersonFactory"] = RecordingFactory
    exec(cells[14] if slug == "travel" else cells[6], namespace)
    reference = namespace["population_reference"]["content"]["Demographics"]
    age_weights = reference["Age Distribution"]
    assert "65+" not in age_weights
    assert {"18-19", "65-69", "85-89", "90-94", "95-99", "100+"} <= set(age_weights)
    assert sum(age_weights.values()) == pytest.approx(1)
    assert 0 < age_weights["100+"] < 0.001
    old_age_share = sum(age_weights[band] for band in ("90-94", "95-99", "100+"))
    assert old_age_share < (0.011 if slug == "travel" else 0.0051)
    assert reference["Age Distribution Source"].startswith("https://")
    assert "Median Age" not in reference
    assert ">= 18" in reference["Respondent Age Eligibility"]
    brief = namespace["adult_respondent_requirements"]
    if slug == "travel":
        assert len(calls) == 3
        assert all(call["enforce_sampled_age"] is True for call in calls)
        assert all(brief in call["sampling_space_description"] for call in calls)
        requirements = [namespace[key] for key in (
            "singles_requirements", "families_requirements", "couples_requirements",
        )]
        assert len({call["sampling_space_description"] for call in calls}) == 3
        for call, requirement in zip(calls, requirements):
            assert requirement in call["sampling_space_description"]
        assert "parents" in calls[1]["sampling_space_description"]
        assert "travel_product_market_research_cohorts_strict_age2025.cache.json" in cache_paths[0]
    else:
        assert brief in calls[0]["additional_demographic_specification"]
        assert calls[0]["enforce_sampled_age"] is True
        assert "Pirámide etaria:" not in calls[0]["additional_demographic_specification"]
        assert calls[0]["reference"]["content"]["Demographics"]["Age Distribution"] == age_weights
        assert "tendencia-compra-ecomerce-adultos-estrictos-edad2025.cache.json" in cache_paths[0]


def test_individual_generation_receives_brief_and_guard(population_setup):
    slug, cells, namespace, _ = population_setup
    calls = []

    def generate_people(size, **kwargs):
        calls.append(kwargs)
        return []

    factory = SimpleNamespace(generate_people=generate_people)
    if slug == "travel":
        namespace.update(singles_factory=factory, families_factory=factory, couples_factory=factory)
        for i in (23, 24, 25):
            exec(cells[i], namespace)
        assert "adult romantic relationship" in calls[-1]["agent_particularities"]
    else:
        namespace["factory"] = factory
        exec(cells[8], namespace)
    for call in calls:
        assert namespace["adult_respondent_requirements"] in call["agent_particularities"]
        child = SimpleNamespace(name="Underage respondent", get=lambda key: 17)
        with pytest.raises(ValueError):
            call["post_processing_func"](child)


@pytest.mark.parametrize("age", [0, 17, None, "18", True])
def test_age_guard_rejects_ineligible_values_without_changing_them(population_setup, age):
    slug, _, namespace, _ = population_setup
    person = SimpleNamespace(name="Invalid age", get=lambda key: age)
    guard = namespace["post_process_agent" if slug == "travel" else "validate_adult_respondent"]
    with pytest.raises(ValueError):
        guard(person)
    assert person.get("age") is age


@pytest.mark.parametrize("age", [18, 65])
def test_age_guard_accepts_eligible_adults(population_setup, age):
    slug, _, namespace, _ = population_setup
    person = SimpleNamespace(name="Adult respondent", get=lambda key: age)
    namespace["post_process_agent" if slug == "travel" else "validate_adult_respondent"](person)
