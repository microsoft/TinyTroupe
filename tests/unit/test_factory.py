import json
import copy
import os
import sys
import tempfile
from pathlib import Path

import pytest

# Insert paths at the beginning of sys.path (position 0)
sys.path.insert(0, "..")
sys.path.insert(0, "../../")
sys.path.insert(0, "../../tinytroupe/")

from testing_utils import *

import tinytroupe.control as control
from tinytroupe.agent import TinyPerson
from tinytroupe.control import Simulation
from tinytroupe.examples import create_oscar_the_architect
from tinytroupe.factory import TinyPersonFactory


@pytest.fixture
def complete_generated_specification():
    """Use the factory's complete example for deterministic output-contract checks."""
    path = Path(__file__).parents[2] / "tinytroupe/examples/agents/Friedrich_Wolf.agent.json"
    return json.loads(path.read_text(encoding="utf-8"))["persona"]


@pytest.mark.core
@pytest.mark.parametrize("sampled_age", [25, "25"])
@pytest.mark.parametrize("wrong_age", [27, "25", 25.0])
def test_age_locked_generation_repairs_drift_before_registration(
    setup, monkeypatch, complete_generated_specification, sampled_age, wrong_age,
):
    """Preserve a compiled numeric or categorical age draw, not a nearby plausible age."""
    factory = TinyPersonFactory(total_population_size=1, enforce_sampled_age=True)
    sample = {"name": "Age Fidelity Respondent", "age": sampled_age}
    factory.remaining_characteristics_sample = [sample.copy()]
    calls = []

    def generate(messages, temperature):
        calls.append(copy.deepcopy(messages))
        assert sample["name"] not in TinyPerson.all_agents
        return {"content": json.dumps({
            **complete_generated_specification, "name": sample["name"],
            "age": wrong_age if len(calls) == 1 else 25,
        })}

    monkeypatch.setattr(factory, "_aux_model_call", generate)
    monkeypatch.setattr(TinyPerson, "minibio", lambda self: self.name)
    person = factory.generate_person(attempts=2)
    assert person.get("age") == 25 and type(person.get("age")) is int
    assert "Sampled age must remain exactly 25" in calls[1][-1]["content"]
    assert factory.generated_names == [sample["name"]]


@pytest.mark.core
def test_age_locked_exhaustion_restores_the_same_draw(
    setup, monkeypatch, complete_generated_specification,
):
    factory = TinyPersonFactory(total_population_size=1, enforce_sampled_age=True)
    sample = {"name": "Unchanged Draw", "age": "25"}
    factory.remaining_characteristics_sample = [sample.copy()]
    monkeypatch.setattr(factory, "_aux_model_call", lambda **kwargs: {"content": json.dumps({
        **complete_generated_specification, "name": sample["name"], "age": 27,
    })})
    with pytest.raises(RuntimeError, match="after 2 attempts"):
        factory.generate_person(attempts=2)
    assert factory.remaining_characteristics_sample == [sample]
    assert sample["name"] not in TinyPerson.all_agents


@pytest.mark.core
def test_age_locked_planning_requires_age_but_not_every_dimension(setup, monkeypatch):
    factory = TinyPersonFactory(
        sampling_space_description="Adults in a reading group.",
        total_population_size=2, enforce_sampled_age=True,
    )
    seen = []
    compiled_dimensions = {"dimensions": [
        {"name": "age", "range": [20, 30]},
        {"name": "interest", "values": ["Fiction", "Nonfiction"]},
    ]}
    original_dimensions = copy.deepcopy(compiled_dimensions)

    def dimensions(sampling_space_description):
        assert "dimension named age" in sampling_space_description or "named age" in sampling_space_description
        return compiled_dimensions

    def plan(**kwargs):
        seen.append(kwargs)
        return {"sample_plan": [{
            "quantity": 2, "sampled_values": {"age": [20, 30]},
            "subpopulation_description": "Adults in a reading group.",
        }]}

    monkeypatch.setattr(factory, "_compute_sampling_dimensions", dimensions)
    monkeypatch.setattr(factory, "_compute_sample_plan", plan)
    monkeypatch.setattr(factory, "_generate_name_for_sample",
                        lambda sample_characteristics, already_generated_names: f"Reader {len(already_generated_names)}")
    factory.initialize_sampling_plan()
    assert compiled_dimensions == original_dimensions
    assert seen[0]["sampling_dimensions"]["dimensions"][0]["required"] is True
    assert seen[0]["sampling_dimensions"]["dimensions"][0]["integer"] is True
    assert "required" not in seen[0]["sampling_dimensions"]["dimensions"][1]
    assert seen[0]["enforce_usage_of_all_dimensions"] is False
    assert all(20 <= sample["age"] <= 30 for sample in factory.remaining_characteristics_sample)


@pytest.mark.core
def test_age_lock_cannot_silently_ignore_an_unplanned_population(setup):
    factory = TinyPersonFactory(enforce_sampled_age=True)
    with pytest.raises(ValueError, match="requires a planned population"):
        factory.generate_person("An adult respondent.")


@pytest.mark.core
def test_factory_decorated_requests_keep_the_factory_scope(monkeypatch, setup):
    """The generic @llm helper must not replace factory provenance with LLMChat."""
    from tinytroupe.clients import client
    from tinytroupe.model_profiles import capture_model_use

    factory = TinyPersonFactory(model_profiles={"text": "main"})
    transport = client(component=factory).transport
    monkeypatch.setattr(transport, "send_message", lambda *a, **kw: {"content": "Test name"})
    with capture_model_use() as used:
        assert factory._generate_name_for_sample({"age": 32}, []) == "Test name"
        assert [(r["component"], r["profile"]) for r in used()] == [("TinyPersonFactory", "main")]


@pytest.mark.core
@pytest.mark.parametrize("invalid", [None, "Not applicable", {"status": "No adult beliefs"}, [{"nested": []}]])
def test_generation_retries_invalid_beliefs_before_registration(
    setup, monkeypatch, invalid, complete_generated_specification
):
    """Reject malformed field shapes before construction and correct the same sampled person."""
    factory = TinyPersonFactory(total_population_size=1)
    sample = {"name": "Format Test Parent", "age": 34}
    factory.remaining_characteristics_sample = [sample.copy()]
    messages_seen = []

    def generate(messages, temperature):
        messages_seen.append(copy.deepcopy(messages))
        assert "Format Test Parent" not in TinyPerson.all_agents
        beliefs = invalid if len(messages_seen) == 1 else ["Family matters to me."]
        return {"content": json.dumps({**complete_generated_specification, **sample, "beliefs": beliefs})}

    monkeypatch.setattr(factory, "_aux_model_call", generate)
    monkeypatch.setattr(TinyPerson, "minibio", lambda self: self.name)
    person = factory.generate_person(attempts=2)
    assert person.get("beliefs") == ["Family matters to me."]
    assert len(messages_seen) == 2
    assert len(messages_seen[0]) == 2 and len(messages_seen[1]) == 4
    assert messages_seen[1][-2]["role"] == "assistant"
    assert "'beliefs' must be a JSON array of strings" in messages_seen[1][-1]["content"]
    assert factory.remaining_characteristics_sample == []
    assert factory.generated_names == ["Format Test Parent"]


@pytest.mark.core
@pytest.mark.parametrize("missing", [
    "name", "age", "gender", "nationality", "residence", "education", "long_term_goals",
    "occupation", "style", "personality", "preferences", "beliefs", "skills",
    "behaviors", "health", "relationships", "other_facts",
])
def test_generation_retries_missing_required_field(
    setup, monkeypatch, complete_generated_specification, missing
):
    """Missing mandatory fields require a complete retry before registration."""
    specification = {**complete_generated_specification, "name": "Complete Contract Respondent"}
    factory = TinyPersonFactory(total_population_size=1)
    factory.remaining_characteristics_sample = [{"name": specification["name"], "age": specification["age"]}]
    attempts = []

    def generate(messages, temperature):
        attempts.append(copy.deepcopy(messages))
        assert specification["name"] not in TinyPerson.all_agents
        result = specification.copy()
        if len(attempts) == 1:
            result.pop(missing)
        return {"content": json.dumps(result)}

    monkeypatch.setattr(factory, "_aux_model_call", generate)
    monkeypatch.setattr(TinyPerson, "minibio", lambda self: self.name)
    person = factory.generate_person(attempts=2)
    assert len(attempts) == 2
    assert f"Missing mandatory fields: {missing}" in attempts[1][-1]["content"]
    assert person.get(missing) == specification[missing]
    assert factory.generated_names == [specification["name"]]


@pytest.mark.core
@pytest.mark.parametrize("sampled", [False, True])
def test_generation_exhaustion_is_explicit_and_restores_sample(
    setup, monkeypatch, sampled, complete_generated_specification
):
    """An invalid specification cannot become a registered person or a silently lost draw."""
    factory = TinyPersonFactory(total_population_size=1 if sampled else None)
    sample = {"name": "Unaccepted Test Person", "age": 34}
    if sampled:
        factory.remaining_characteristics_sample = [sample.copy()]
    else:
        monkeypatch.setattr(factory, "_unique_full_name", lambda **kwargs: sample["name"])
    calls = []

    def generate(messages, temperature):
        calls.append(copy.deepcopy(messages))
        return {"content": json.dumps({
            **complete_generated_specification, **sample, "beliefs": {"wrong": "shape"},
        })}

    monkeypatch.setattr(factory, "_aux_model_call", generate)
    with pytest.raises(RuntimeError, match="after 2 attempts"):
        factory.generate_person(attempts=2)
    assert len(calls) == 2
    assert "'beliefs' must be a JSON array of strings" in calls[1][-1]["content"]
    assert sample["name"] not in TinyPerson.all_agents
    assert factory.generated_names == []
    if sampled:
        assert factory.remaining_characteristics_sample == [sample]


@pytest.mark.core
@pytest.mark.real_llm
def test_generate_person(setup):
    """Test basic single person generation with simple context."""
    bank_spec = """
    A large brazillian bank. It has a lot of branches and a large number of employees. It is facing a lot of competition from fintechs.
    """

    banker_spec = """
    A vice-president of one of the largest brazillian banks. Has a degree in engineering and an MBA in finance.
    """

    banker_factory = TinyPersonFactory(context=bank_spec)
    banker = banker_factory.generate_person(banker_spec)
    minibio = banker.minibio()

    assert proposition_holds(
        f"The following is an acceptable short description for someone working in banking: '{minibio}'"
    ), f"Proposition is false according to the LLM."


@pytest.mark.real_llm
def test_generate_person_with_different_temperatures(setup):
    """Test person generation with different temperature settings.
    Note: This test only runs for models that contain 'gpt-4' in their name,
    as other models (like gpt-5-mini) don't support custom temperatures.
    """
    import tinytroupe

    # Get current model name and skip if not a gpt-4 model
    model_name = tinytroupe.config_manager.get("model").lower()
    if "gpt-4" not in model_name:
        pytest.skip(
            f"Model '{tinytroupe.config_manager.get('model')}' does not support custom temperatures - test only runs for gpt-4 models"
        )

    context = "A technology startup focused on AI innovations."

    # Test with low temperature
    factory = TinyPersonFactory(context=context)
    person_low_temp = factory.generate_person("A software engineer", temperature=0.1)

    assert person_low_temp is not None
    assert person_low_temp.name is not None

    # Test with high temperature using a fresh factory
    factory2 = TinyPersonFactory(context=context)
    person_high_temp = factory2.generate_person("A software engineer", temperature=1.9)

    assert person_high_temp is not None
    assert person_high_temp.name is not None


@pytest.mark.core
@pytest.mark.real_llm
def test_generate_person_with_post_processing(setup):
    """Test person generation with post-processing function."""
    context = "A consulting firm."

    def add_consultant_trait(agent):
        """Post-processing function to add a specific trait."""
        agent.define("consultant_level", "senior")
        agent.define("certification", "PMP")

    factory = TinyPersonFactory(context=context)
    consultant = factory.generate_person(
        "A management consultant", post_processing_func=add_consultant_trait
    )

    assert consultant.get("consultant_level") == "senior"
    assert consultant.get("certification") == "PMP"


@pytest.mark.real_llm
def test_generate_people(setup):
    """Test basic multiple people generation."""
    general_context = "We are performing some market research, and in that examining the whole of the American population."
    sampling_space_description = (
        "A uniform random representative sample of people from the American population."
    )

    factory = TinyPersonFactory(
        sampling_space_description=sampling_space_description,
        total_population_size=50,
        context=general_context,
    )
    people = factory.generate_people(
        10,
        agent_particularities="A random person from the American population.",
        verbose=True,
    )

    assert len(people) == 10
    for person in people:
        # Check nationality - LLM may use different terms (American, US citizen, United States, etc.)
        nationality = person.get("nationality")
        nationality_acceptable = nationality is not None and (
            "american" in nationality.lower()
            or "united states" in nationality.lower()
            or "u.s." in nationality.lower()
            or "usa" in nationality.lower()
        )
        assert (
            nationality_acceptable
        ), f"Expected American nationality variant, got: {nationality}"
        assert person.get("age") is not None and person.get("age") > 0
        assert person.name is not None


@pytest.mark.real_llm
def test_generate_people_2(setup):
    """Test generating people equal to population size."""
    general_context = "We are performing some market research, and in that examining the whole of the American population."
    sampling_space_description = "A uniform random representative sample of people from the American population. All people must have American nationality."

    factory = TinyPersonFactory(
        sampling_space_description=sampling_space_description,
        total_population_size=10,
        context=general_context,
    )
    people = factory.generate_people(
        10,
        agent_particularities="A random person from the American population with American nationality.",
        verbose=True,
    )

    assert len(people) == 10
    for person in people:
        # Check nationality - LLM may use different terms (American, US citizen, United States, etc.)
        nationality = person.get("nationality")
        nationality_acceptable = nationality is not None and (
            "american" in nationality.lower()
            or "united states" in nationality.lower()
            or "u.s." in nationality.lower()
            or "usa" in nationality.lower()
        )
        assert (
            nationality_acceptable
        ), f"Expected American nationality variant, got: {nationality}"
        assert person.get("age") is not None and person.get("age") > 0
        assert person.name is not None


@pytest.mark.real_llm
def test_generate_people_with_different_particularities(setup):
    """Test generating people with different agent particularities."""
    context = "A diverse urban community."
    sampling_space_description = (
        "A representative sample of urban professionals and residents."
    )

    factory = TinyPersonFactory(
        sampling_space_description=sampling_space_description,
        total_population_size=30,
        context=context,
    )

    # Generate professionals
    professionals = factory.generate_people(
        5, agent_particularities="Working professionals in various fields", verbose=True
    )

    # Generate students
    students = factory.generate_people(
        3,
        agent_particularities="College students from diverse backgrounds",
        verbose=True,
    )

    assert len(professionals) == 5
    assert len(students) == 3

    # Check that people have reasonable characteristics
    for person in professionals + students:
        assert person.name is not None
        assert len(person.minibio()) > 50  # Should have substantial description


@pytest.mark.core
@pytest.mark.real_llm
def test_generate_people_with_post_processing(setup):
    """Test generating multiple people with post-processing function."""
    context = "A research institution."

    def add_research_credentials(agent):
        """Add research-related attributes to each agent."""
        agent.define("institution", "Research Institute")
        agent.define("security_clearance", "Level 2")

    factory = TinyPersonFactory(context=context)
    researchers = factory.generate_people(
        3,
        agent_particularities="Academic researchers",
        post_processing_func=add_research_credentials,
    )

    assert len(researchers) == 3
    for researcher in researchers:
        assert researcher.get("institution") == "Research Institute"
        assert researcher.get("security_clearance") == "Level 2"


@pytest.mark.real_llm
def test_create_factory_from_demography_file(setup):
    """Test creating factory from demographic JSON file."""
    # Create a temporary demographic file
    demography_data = {
        "country": "Brazil",
        "age_distribution": {"18-30": 0.3, "31-50": 0.4, "51+": 0.3},
        "gender_distribution": {"male": 0.48, "female": 0.52},
        "education_levels": {
            "high_school": 0.4,
            "university": 0.4,
            "postgraduate": 0.2,
        },
    }

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(demography_data, f)
        temp_file_path = f.name

    try:
        factory = TinyPersonFactory.create_factory_from_demography(
            temp_file_path, population_size=15
        )
        people = factory.generate_people(5, verbose=True)

        assert len(people) == 5
        for person in people:
            assert person.name is not None
            # Should have reasonable characteristics based on Brazilian demographics
    finally:
        os.unlink(temp_file_path)


@pytest.mark.core
@pytest.mark.real_llm
def test_create_factory_from_demography_dict(setup):
    """Test creating factory from demographic dictionary."""
    demography_data = {
        "country": "Canada",
        "age_distribution": {"20-35": 0.4, "36-55": 0.4, "56+": 0.2},
        "profession_distribution": {
            "technology": 0.3,
            "healthcare": 0.2,
            "education": 0.2,
            "other": 0.3,
        },
    }

    factory = TinyPersonFactory.create_factory_from_demography(
        demography_data, population_size=12, context="Canadian professionals"
    )
    people = factory.generate_people(4, verbose=True)

    assert len(people) == 4
    for person in people:
        assert person.name is not None


@pytest.mark.real_llm
def test_multiple_factories_sequentially(setup):
    """Test creating and using multiple factories one after another."""
    # First factory for investment firm
    investment_context = "InvesTastic is a financial services firm that specializes in providing highly customized investment advice."

    investment_factory = TinyPersonFactory(context=investment_context)
    analysts = investment_factory.generate_people(
        2, agent_particularities="Financial analysts specialized in different sectors."
    )

    # Second factory for travel industry
    travel_context = "A travel company focused on luxury vacation packages."

    travel_factory = TinyPersonFactory(context=travel_context)
    agents = travel_factory.generate_people(
        2, agent_particularities="Travel agents and customer service representatives."
    )

    # Third factory for market research
    research_context = "Market research company examining consumer behavior."

    research_factory = TinyPersonFactory(context=research_context)
    participants = research_factory.generate_people(
        3, agent_particularities="Diverse consumers from different demographics."
    )

    # Verify all factories worked independently
    assert len(analysts) == 2
    assert len(agents) == 2
    assert len(participants) == 3

    # Check that people from different factories have different characteristics
    all_people = analysts + agents + participants
    names = [person.name for person in all_people]
    assert len(set(names)) == len(names)  # All names should be unique


@pytest.mark.real_llm
def test_multiple_factories_same_context_different_particularities(setup):
    """Test multiple factories with same context but different agent particularities."""
    context = "A large university with diverse academic departments."

    # Faculty factory
    faculty_factory = TinyPersonFactory(context=context)
    faculty = faculty_factory.generate_people(
        2,
        agent_particularities="University professors from different academic disciplines.",
    )

    # Student factory
    student_factory = TinyPersonFactory(context=context)
    students = student_factory.generate_people(
        3, agent_particularities="Graduate and undergraduate students."
    )

    # Staff factory
    staff_factory = TinyPersonFactory(context=context)
    staff = staff_factory.generate_people(
        2, agent_particularities="Administrative and support staff."
    )

    assert len(faculty) == 2
    assert len(students) == 3
    assert len(staff) == 2

    # Verify different roles/characteristics
    all_people = faculty + students + staff
    for person in all_people:
        assert person.name is not None
        bio = person.minibio().lower()
        # Should contain university-related terms
        assert any(
            term in bio
            for term in [
                "university",
                "academic",
                "student",
                "professor",
                "staff",
                "education",
            ]
        )


@pytest.mark.real_llm
def test_factory_with_sampling_plan_initialization(setup):
    """Test factory that uses sampling plan initialization."""
    sampling_space_description = """
    A diverse group of American professionals including:
    - Various age groups from 25 to 65
    - Different educational backgrounds
    - Multiple industry sectors
    - Different income levels
    """
    context = "Professional market research study."

    factory = TinyPersonFactory(
        sampling_space_description=sampling_space_description,
        total_population_size=20,
        context=context,
    )

    # Generate subset of population
    people = factory.generate_people(
        5, agent_particularities="Working professionals", verbose=True
    )

    assert len(people) == 5
    for person in people:
        assert person.name is not None
        assert person.get("age") is not None

    # Should be able to generate more from same factory
    more_people = factory.generate_people(
        3, agent_particularities="Senior executives", verbose=True
    )
    assert len(more_people) == 3


@pytest.mark.real_llm
def test_factory_population_size_constraints(setup):
    """Test population size constraints and error handling."""
    factory = TinyPersonFactory(
        sampling_space_description="Small sample of 5 people",
        total_population_size=5,
        context="Limited population test",
    )

    # Should work fine within limits
    people = factory.generate_people(3)
    assert len(people) == 3

    # Should be able to generate remaining people
    remaining = factory.generate_people(2)
    assert len(remaining) == 2

    # Now trying to generate more should return an empty list (i.e., fail silently)
    res = factory.generate_people(1)
    assert len(res) == 0


@pytest.mark.real_llm
def test_factory_name_uniqueness_across_factories(setup):
    """Test that names remain unique across multiple factory instances."""
    context1 = "Technology startup in Silicon Valley."
    context2 = "Financial services firm in New York."
    context3 = "Healthcare organization in Boston."

    factory1 = TinyPersonFactory(context=context1)
    factory2 = TinyPersonFactory(context=context2)
    factory3 = TinyPersonFactory(context=context3)

    people1 = factory1.generate_people(
        3, agent_particularities="Software engineers and designers."
    )
    people2 = factory2.generate_people(
        3, agent_particularities="Financial analysts and advisors."
    )
    people3 = factory3.generate_people(3, agent_particularities="Doctors and nurses.")

    all_people = people1 + people2 + people3
    names = [person.name for person in all_people]

    # All names should be unique across factories
    assert len(set(names)) == len(names), f"Duplicate names found: {names}"


@pytest.mark.core
@pytest.mark.real_llm
def test_factory_pipeline_with_set_in_sampling_dimensions(setup, caplog):
    """Regression test: debug logging must not crash when sampling_dimensions contains sets.

    Background
    ----------
    The LLM that backs ``_compute_sampling_dimensions`` is expected to return
    valid JSON, but occasionally it emits Python set-literal syntax instead of
    JSON arrays — e.g. ``{"Engineer", "Teacher"}`` rather than
    ``["Engineer", "Teacher"]``.  Because ``extract_json()`` in
    ``tinytroupe/utils/llm.py`` falls back to ``ast.literal_eval`` when
    ``json.loads`` fails, these set literals are silently parsed into real
    Python ``set`` objects and embedded in the returned dictionary.

    Originally, inside ``_initialize_sampling_plan_transaction``, the line::

        logger.debug(f"Sampling dimensions: {json.dumps(sampling_dimensions, indent=4)}")

    would crash with ``TypeError: Object of type set is not JSON serializable``.
    The fix replaced ``json.dumps`` with ``_safe_json_dumps`` which handles sets.

    What this test does
    -------------------
    It exercises the **real** factory pipeline while **mocking only**
    ``_compute_sampling_dimensions`` to return a dict that contains ``set``
    objects.  It verifies that the debug log line succeeds (the dimensions are
    logged) even though later stages may still fail for other reasons.
    """
    import logging
    from unittest.mock import patch

    # This is what extract_json produces when the LLM emits set-literal
    # syntax like {"Engineer", "Teacher"} instead of ["Engineer", "Teacher"].
    mock_dimensions = {
        "sampling_space_description": "Brazilian professionals",
        "dimensions": [
            {"name": "age", "range": [18, 65]},
            {"name": "gender", "values": {"Male", "Female"}},  # set!
            {"name": "profession", "values": {"Engineer", "Teacher", "Doctor"}},  # set!
        ],
    }

    factory = TinyPersonFactory(
        sampling_space_description="Brazilian professionals",
        total_population_size=5,
        context="Market research in Brazil",
    )

    tinytroupe_logger = logging.getLogger("tinytroupe")
    original_level = tinytroupe_logger.level
    tinytroupe_logger.setLevel(logging.DEBUG)
    try:
        with caplog.at_level(logging.DEBUG, logger="tinytroupe"):
            with patch.object(
                TinyPersonFactory,
                "_compute_sampling_dimensions",
                return_value=mock_dimensions,
            ):
                # The pipeline will fail downstream (e.g. _compute_sample_plan
                # cannot serialize sets for the LLM call), but the debug log
                # line with _safe_json_dumps must succeed first.
                try:
                    factory.generate_people(2, verbose=True)
                except Exception:
                    pass  # downstream failures are expected

        # The critical assertion: the debug message with the sampling dimensions
        # was logged successfully, meaning _safe_json_dumps handled the sets.
        assert any(
            "Sampling dimensions:" in record.message
            for record in caplog.records
        ), "Expected 'Sampling dimensions:' debug message was never logged — _safe_json_dumps may have crashed on sets"
    finally:
        tinytroupe_logger.setLevel(original_level)


@pytest.mark.core
def test_factory_error_handling(setup):
    """Test error handling in factory operations."""
    # Test invalid demography input
    with pytest.raises(ValueError, match="must be either a string or a dictionary"):
        TinyPersonFactory.create_factory_from_demography(123, population_size=10)

    # Test missing population size in demography factory
    with pytest.raises(ValueError, match="population_size must be specified"):
        TinyPersonFactory.create_factory_from_demography({}, population_size=None)

    # Test requesting more people than population size
    factory = TinyPersonFactory(
        sampling_space_description="Very small sample",
        total_population_size=3,
        context="Error test",
    )

    with pytest.raises(
        ValueError, match="Cannot generate more people than the population size"
    ):
        factory.generate_people(5)


@pytest.mark.real_llm
def test_factory_complex_market_research_scenario(setup):
    """Test complex scenario similar to travel market research notebook."""
    # Create multiple factories for different market segments
    singles_factory = TinyPersonFactory(
        sampling_space_description="Single adults aged 25-45 from various backgrounds",
        total_population_size=20,
        context="Travel market research for singles segment",
    )

    families_factory = TinyPersonFactory(
        sampling_space_description="Married couples with children from diverse backgrounds",
        total_population_size=20,
        context="Travel market research for families segment",
    )

    couples_factory = TinyPersonFactory(
        sampling_space_description="Married or dating couples without children",
        total_population_size=20,
        context="Travel market research for couples segment",
    )

    # Generate people from each segment
    singles = singles_factory.generate_people(
        5, agent_particularities="Single adults interested in travel"
    )
    families = families_factory.generate_people(
        5, agent_particularities="Parents planning family vacations"
    )
    couples = couples_factory.generate_people(
        5, agent_particularities="Couples seeking romantic getaways"
    )

    # Verify each segment
    assert len(singles) == 5
    assert len(families) == 5
    assert len(couples) == 5

    # Check that different segments have appropriate characteristics
    for person in singles + families + couples:
        assert person.name is not None
        bio = person.minibio()
        assert len(bio) > 30  # Should have substantial biography
    # Names should be unique across all segments
    all_names = [p.name for p in singles + families + couples]
    assert len(set(all_names)) == len(all_names)


@pytest.mark.slow
@pytest.mark.real_llm
def test_large_scale_generation_multiple_industries(setup):
    """Test generating large numbers of people (100 per factory) across multiple industry factories."""
    # Create factories for different industries
    tech_factory = TinyPersonFactory(
        sampling_space_description="Technology professionals including software engineers, data scientists, product managers, and UX designers from diverse backgrounds",
        total_population_size=110,  # Slightly more than target to allow for some variation
        context="Large tech company workforce analysis",
    )

    healthcare_factory = TinyPersonFactory(
        sampling_space_description="Healthcare professionals including doctors, nurses, administrators, and support staff from various specialties",
        total_population_size=110,
        context="Hospital and healthcare system staffing research",
    )

    finance_factory = TinyPersonFactory(
        sampling_space_description="Financial services professionals including analysts, advisors, managers, and support roles from banking and investment",
        total_population_size=110,
        context="Financial services industry workforce study",
    )

    education_factory = TinyPersonFactory(
        sampling_space_description="Education professionals including teachers, administrators, researchers, and support staff from K-12 and higher education",
        total_population_size=110,
        context="Education sector demographic analysis",
    )

    # Generate approximately 100 people from each factory
    tech_people = tech_factory.generate_people(
        100,
        agent_particularities="Technology professionals with diverse skills and experience levels",
    )
    healthcare_people = healthcare_factory.generate_people(
        100, agent_particularities="Healthcare workers from various medical specialties"
    )
    finance_people = finance_factory.generate_people(
        100,
        agent_particularities="Financial professionals with different roles and expertise",
    )
    education_people = education_factory.generate_people(
        100,
        agent_particularities="Education professionals from various levels and subjects",
    )

    # Verify counts are in expected range (100 ± 10)
    assert (
        90 <= len(tech_people) <= 110
    ), f"Tech people count {len(tech_people)} outside expected range"
    assert (
        90 <= len(healthcare_people) <= 110
    ), f"Healthcare people count {len(healthcare_people)} outside expected range"
    assert (
        90 <= len(finance_people) <= 110
    ), f"Finance people count {len(finance_people)} outside expected range"
    assert (
        90 <= len(education_people) <= 110
    ), f"Education people count {len(education_people)} outside expected range"

    # Verify all people are valid
    all_people = tech_people + healthcare_people + finance_people + education_people
    for person in all_people:
        assert person is not None, "Generated person should not be None"
        assert person.name is not None, "Person should have a name"
        assert len(person.name.strip()) > 0, "Person name should not be empty"

    # Verify names are globally unique across all factories
    all_names = [person.name for person in all_people]
    unique_names = set(all_names)
    assert len(unique_names) == len(
        all_names
    ), f"Found {len(all_names) - len(unique_names)} duplicate names across factories"

    # Verify total count
    total_generated = len(all_people)
    assert (
        360 <= total_generated <= 440
    ), f"Total people generated {total_generated} outside expected range of 360-440"


@pytest.mark.real_llm
def test_large_scale_generation_geographic_regions(setup):
    """Test generating large numbers of people across different geographic regions."""
    # Create factories for different geographic regions
    usa_factory = TinyPersonFactory(
        sampling_space_description="Diverse American population from all 50 states, various ages, ethnicities, professions, and socioeconomic backgrounds",
        total_population_size=105,
        context="US national demographic survey",
    )

    europe_factory = TinyPersonFactory(
        sampling_space_description="European population from major EU countries including UK, Germany, France, Italy, Spain with diverse cultural and professional backgrounds",
        total_population_size=105,
        context="European market research study",
    )

    asia_factory = TinyPersonFactory(
        sampling_space_description="Asian population from major countries including China, India, Japan, South Korea, Southeast Asia with diverse backgrounds",
        total_population_size=105,
        context="Asian Pacific consumer behavior study",
    )

    # Generate people from each region
    usa_people = usa_factory.generate_people(
        100, agent_particularities="Americans who enjoy travelling by train."
    )
    europe_people = europe_factory.generate_people(
        100, agent_particularities="Europeans who enjoy travelling by train."
    )
    asia_people = asia_factory.generate_people(
        100, agent_particularities="Asians who enjoy travelling by train."
    )

    # Verify counts are in expected range
    assert (
        90 <= len(usa_people) <= 110
    ), f"USA people count {len(usa_people)} outside expected range"
    assert (
        90 <= len(europe_people) <= 110
    ), f"Europe people count {len(europe_people)} outside expected range"
    assert (
        90 <= len(asia_people) <= 110
    ), f"Asia people count {len(asia_people)} outside expected range"

    # Verify quality of generated people
    all_people = usa_people + europe_people + asia_people

    # Check that people have substantial biographical information
    for person in all_people:
        assert person.name is not None
        bio = person.minibio()
        assert (
            len(bio) > 50
        ), f"Person {person.name} has insufficient biography length: {len(bio)}"

    # Verify geographic diversity indicators
    usa_bios = [p.minibio().lower() for p in usa_people]
    europe_bios = [p.minibio().lower() for p in europe_people]
    asia_bios = [p.minibio().lower() for p in asia_people]

    # Check for region-specific terms (basic validation)
    usa_terms = ["american", "usa", "united states", "us"]
    europe_terms = [
        "european",
        "europe",
        "british",
        "german",
        "french",
        "italian",
        "spanish",
        "uk",
    ]
    asia_terms = ["asian", "asia", "chinese", "indian", "japanese", "korean"]

    usa_matches = sum(1 for bio in usa_bios if any(term in bio for term in usa_terms))
    europe_matches = sum(
        1 for bio in europe_bios if any(term in bio for term in europe_terms)
    )
    asia_matches = sum(
        1 for bio in asia_bios if any(term in bio for term in asia_terms)
    )

    # At least some people should have region-specific indicators
    assert (
        usa_matches >= len(usa_people) * 0.3
    ), f"Too few USA people with regional indicators: {usa_matches}/{len(usa_people)}"
    assert (
        europe_matches >= len(europe_people) * 0.3
    ), f"Too few Europe people with regional indicators: {europe_matches}/{len(europe_people)}"
    assert (
        asia_matches >= len(asia_people) * 0.3
    ), f"Too few Asia people with regional indicators: {asia_matches}/{len(asia_people)}"

    # Verify global name uniqueness
    all_names = [person.name for person in all_people]
    assert len(set(all_names)) == len(
        all_names
    ), "Names should be unique across all geographic regions"

@pytest.mark.slow
@pytest.mark.real_llm
def test_large_scale_generation_performance_and_consistency(setup):
    """Test performance and consistency of large-scale generation across multiple runs."""
    # Create a factory with a well-defined sampling space
    factory = TinyPersonFactory(
        sampling_space_description="Professional working adults aged 25-65 from diverse industries, educational backgrounds, and income levels in urban areas",
        total_population_size=120,
        context="Large-scale urban professional demographic study",
    )

    # Generate large batch
    people = factory.generate_people(
        100, agent_particularities="Urban professionals with diverse career backgrounds"
    )

    # Verify count is in expected range (even wider range to account for LLM variability and conservative generation)
    assert (
        50 <= len(people) <= 120
    ), f"Generated {len(people)} people, expected 50-120 (allowing for LLM variability and conservative generation)"

    # Verify all people are valid and have required attributes
    ages = []
    names = []
    bios = []
    for person in people:
        assert person is not None
        assert person.name is not None
        assert len(person.name.strip()) > 0
        # Check age attribute exists and is reasonable
        age = person.get("age")
        if age is not None:
            assert 18 <= age <= 80, f"Person {person.name} has unreasonable age: {age}"
            ages.append(age)

        names.append(person.name)
        bio = person.minibio()
        assert (
            len(bio) > 30
        ), f"Person {person.name} has insufficient biography: {len(bio)}"
        bios.append(bio)

    # Verify diversity in names (no duplicates)
    assert len(set(names)) == len(names), "All names should be unique"

    # Verify age distribution if ages are available
    if ages:
        assert (
            len(set(ages)) > 20
        ), f"Age diversity too low: {len(set(ages))} unique ages"
        assert min(ages) >= 18, f"Minimum age too low: {min(ages)}"
        assert max(ages) <= 80, f"Maximum age too high: {max(ages)}"

    # Verify biographical diversity
    unique_bios = set(bios)
    assert len(unique_bios) == len(bios), "All biographies should be unique"

    # Test that we can generate more from the same factory
    additional_people = factory.generate_people(
        15, agent_particularities="Additional urban professionals"
    )
    assert (
        10 <= len(additional_people) <= 25
    ), f"Additional batch size {len(additional_people)} outside expected range 10-25 (allowing for LLM variability)"

    # Verify total doesn't exceed population size
    total_generated = len(people) + len(additional_people)
    assert (
        total_generated <= 120
    ), f"Total generated {total_generated} exceeds population size of 120"

    # Verify no name conflicts with previous batch
    all_names = names + [p.name for p in additional_people]
    assert len(set(all_names)) == len(
        all_names
    ), "Names should remain unique across batches"
