"""Contract regressions and real-model checks for the integrated prompt repairs."""

import copy
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from testing_utils import assess_proposition, proposition_holds, setup
from tinytroupe.agent import Action, CognitiveActionsModel, TinyPerson
from tinytroupe.extraction import Normalizer
from tinytroupe.factory import TinyPersonFactory
from tinytroupe.factory.sampling import restore_sampling_plan, sampling_plan_spec
from tinytroupe.steering import TinyStory
from tinytroupe import utils


pytestmark = pytest.mark.core


def test_actor_output_example_matches_response_contract(setup):
    """Keep the rendered demonstration consistent with the structured response."""
    prompt = TinyPerson("Output example review").generate_agent_system_prompt()
    example = prompt.split("  - Example:\n", 1)[1].split("```json", 1)[1].split("```", 1)[0]
    value = json.loads(example)
    CognitiveActionsModel.model_validate(value)
    assert [action["type"] for action in value["actions"]] == ["THINK", "TALK", "DONE"]
    assert all(set(action) == set(Action.model_fields) for action in value["actions"])


def test_actor_output_sketch_declares_all_action_fields(setup):
    """Include required action fields in both rows of the format sketch."""
    prompt = TinyPerson("Output format review").generate_agent_system_prompt()
    sketch = prompt.split("  - Exact output format:\n", 1)[1].split("```json", 1)[1].split("```", 1)[0]
    for field in Action.model_fields:
        assert sketch.count(f'"{field}":') == 2


def test_returned_cognitive_state_has_explicit_post_action_timing():
    """Transmit the tested snapshot-time contract in the actual response schema."""
    state = CognitiveActionsModel.model_json_schema()["$defs"]["CognitiveState"]
    assert state.get("description") == (
        "The agent's state at the end of the action sequence in this response, not the state before "
        "planning or speaking. A question already answered by this response's TALK is no longer an "
        "unfinished answer task. Keep genuinely unfinished or durable goals, including goals waiting "
        "for information, and distinguish them from that completed answer. An attempted tool use is "
        "not evidence that an external outcome succeeded; require actual feedback for such a claim."
    )


@pytest.mark.real_llm
def test_runtime_post_action_state_preserves_then_completes_pending_goals_live(setup):
    """Retire an answered question without losing work awaiting external information."""
    person = TinyPerson("State timing respondent")
    person._update_cognitive_state(
        goals="Answer which day comes after Monday; compare a future travel quotation with "
              "my $1,000 budget after that quotation arrives.",
        context=["My travel budget is $1,000. I have not received the quotation yet."],
    )
    observations = []
    for question in (
        "Which day comes after Monday?",
        "The travel quotation has arrived: $900. Compare it with your $1,000 budget "
        "and tell me whether it is within budget.",
    ):
        person.listen(question)
        actions = person.act(return_actions=True)
        speech = "\n".join(message["action"]["content"] for message in actions
                           if message["action"]["type"] == "TALK")
        assert speech
        observations.append({
            "question": question,
            "speech": speech,
            "state": {field: copy.deepcopy(person._mental_state[field])
                      for field in ("goals", "context", "attention", "emotions")},
        })

    assert proposition_holds(
        "These two consecutive observations show correct post-action goal tracking. "
        "In the first, the person answers Tuesday, no longer keeps answering the weekday "
        "question as unfinished work, and retains the future quotation/budget comparison "
        "as a goal awaiting the quotation. In the second, the person says $900 is within "
        "the $1,000 budget and no longer treats that comparison or receiving that same "
        "quotation as unfinished. A completed-goal note, a durable goal, or readiness "
        "for a different follow-up is allowed; the goals field need not be empty.\n\n"
        + json.dumps(observations, ensure_ascii=False)
    )


def sampling_parameters():
    """Provide numeric bounds and weighted options whose punctuation must survive."""
    return {
        "N": 2, "min_sampling_directives": 1, "max_sampling_directives": 2,
        "max_quantity_per_sample_directive": 2,
        "enforce_usage_of_all_dimensions": False, "context": "Illustrative coverage, not prevalence.",
        "population_description": "Adults in a reading group; include fiction & nonfiction tastes.",
        "sampling_dimensions": {"sampling_space_description": "Adults in a reading group.",
                                "dimensions": [
                                    {"name": "age", "range": [18, 90]},
                                    {"name": "interest", "values": {'Reads "fiction", often.': 0.6,
                                                                   "Prefers factual accounts.": 0.4}},
                                ]},
    }


def selected_plan():
    """Select one literal categorical option without asking the model to copy it."""
    return {"sample_plan": [{
        "id": 1, "subpopulation_description": "Adult fiction readers.", "quantity": 2,
        "sampled_values": {"1": [18, 90], "2": [1]},
    }]}


def test_sampling_identifier_round_trip():
    parameters = sampling_parameters()
    before = copy.deepcopy(parameters)
    payload, response_format = sampling_plan_spec(parameters)
    assert payload["sampling_dimensions"]["dimensions"]["2"]["supplied_option_weights"] == {"1": 0.6, "2": 0.4}
    assert payload["population_description"] == parameters["population_description"]
    assert response_format["json_schema"]["strict"]
    selection = response_format["json_schema"]["schema"]["properties"]["sample_plan"]["items"][
        "properties"]["sampled_values"]["properties"]["2"]["anyOf"][0]
    assert selection == {"type": "array", "items": {"type": "integer", "enum": [1, 2]},
                         "minItems": 1, "maxItems": 2}
    result = restore_sampling_plan(parameters, selected_plan())
    assert result["sample_plan"][0]["sampled_values"] == {
        "age": [18, 90], "interest": 'Reads "fiction", often.',
    }
    assert parameters == before


def test_required_age_cannot_be_omitted_when_other_dimensions_are_optional():
    parameters = sampling_parameters()
    parameters["sampling_dimensions"]["dimensions"][0]["required"] = True
    payload, schema = sampling_plan_spec(parameters)
    slots = schema["json_schema"]["schema"]["properties"]["sample_plan"]["items"][
        "properties"]["sampled_values"]["properties"]
    assert {"type": "null"} not in slots["1"]["anyOf"]
    assert {"type": "null"} in slots["2"]["anyOf"]
    assert payload["sampling_dimensions"]["dimensions"]["1"]["required"] is True
    plan = selected_plan()
    plan["sample_plan"][0]["sampled_values"]["1"] = None
    with pytest.raises(ValueError, match="required dimension"):
        restore_sampling_plan(parameters, plan)


@pytest.mark.parametrize("selection", [25.5, [18, 25.5], [18.0, 25.0]])
def test_integer_sampling_dimension_rejects_fractional_draw_representations(selection):
    parameters = sampling_parameters()
    parameters["sampling_dimensions"]["dimensions"][0]["integer"] = True
    plan = selected_plan()
    plan["sample_plan"][0]["sampled_values"]["1"] = selection
    with pytest.raises(ValueError, match="integer selections"):
        restore_sampling_plan(parameters, plan)


@pytest.mark.parametrize("selection", [
    {"1": False, "2": False}, {"1": 1, "2": False}, {"1": True},
    {"1": True, "2": False, "3": False}, [1, 1],
    [], [0], [3], [True], ["1"], 1, [[1]],
])
def test_sampling_rejects_invalid_identifiers(selection):
    value = selected_plan()
    value["sample_plan"][0]["sampled_values"]["2"] = selection
    with pytest.raises(ValueError):
        restore_sampling_plan(sampling_parameters(), value)


def test_sampling_identifier_order_does_not_change_public_option_order():
    """Keep the original vocabulary order, without mutating the model's selection."""
    value = selected_plan()
    value["sample_plan"][0]["sampled_values"]["2"] = [2, 1]
    before = copy.deepcopy(value)
    restored = restore_sampling_plan(sampling_parameters(), value)["sample_plan"]
    assert restored[0]["sampled_values"]["interest"] == [
        'Reads "fiction", often.', "Prefers factual accounts.",
    ]
    assert value == before


@pytest.mark.parametrize("selection", [[90, 18], [18], [18, 40, 90], True, float("nan"), 91])
def test_sampling_rejects_invalid_numeric_ranges(selection):
    value = selected_plan()
    value["sample_plan"][0]["sampled_values"]["1"] = selection
    with pytest.raises(ValueError):
        restore_sampling_plan(sampling_parameters(), value)


@pytest.mark.parametrize("field,value", [("id", True), ("id", 2), ("quantity", 1), ("quantity", True)])
def test_sampling_rejects_invalid_counts(field, value):
    plan = selected_plan()
    plan["sample_plan"][0][field] = value
    with pytest.raises(ValueError):
        restore_sampling_plan(sampling_parameters(), plan)


def test_sampling_quantity_error_reports_actual_total():
    """Make an invalid allocation actionable without changing its quantities."""
    plan = selected_plan()
    plan["sample_plan"][0]["quantity"] = 1
    before = copy.deepcopy(plan)
    with pytest.raises(ValueError, match=r"N=2; got 1\."):
        restore_sampling_plan(sampling_parameters(), plan)
    assert plan == before


def _queue_sampling_replies(monkeypatch, replies):
    """Record complete calls while controlling only the transport response."""
    from types import SimpleNamespace

    calls = []

    def send_message(messages, **kwargs):
        calls.append(copy.deepcopy({"messages": messages, **kwargs}))
        reply = replies[len(calls) - 1]
        if isinstance(reply, Exception):
            raise reply
        return copy.deepcopy(reply)

    monkeypatch.setattr(
        "tinytroupe.factory.tiny_person_factory.client",
        lambda **route: SimpleNamespace(send_message=send_message),
    )
    return calls


@pytest.mark.parametrize("failure", ["quantity", "invalid-json", "identifier"])
def test_sampling_correction_preserves_request_and_failed_response(monkeypatch, setup, failure):
    """Give one explicit correction the complete failed reply and original contract."""
    invalid = selected_plan()
    if failure == "quantity":
        invalid["sample_plan"][0]["quantity"] = 1
    elif failure == "identifier":
        invalid["sample_plan"][0]["sampled_values"]["2"] = [3]
    content = "{" if failure == "invalid-json" else json.dumps(invalid)
    parameters = sampling_parameters()
    before = copy.deepcopy(parameters)
    with pytest.raises(ValueError) as rejected:
        restore_sampling_plan(parameters, json.loads(content))
    calls = _queue_sampling_replies(monkeypatch, [
        {"content": content},
        {"content": json.dumps(selected_plan())},
    ])
    result = TinyPersonFactory()._compute_sample_plan(**parameters)
    assert result == restore_sampling_plan(parameters, selected_plan())
    assert parameters == before
    assert len(calls) == 2
    assert calls[1]["messages"][:2] == calls[0]["messages"]
    assert calls[1]["response_format"] == calls[0]["response_format"]
    assert calls[1]["messages"][2] == {"role": "assistant", "content": content}
    assert len(calls[1]["messages"]) == 4
    correction = calls[1]["messages"][3]
    assert correction["role"] == "user"
    assert str(rejected.value) in correction["content"]
    assert "Return the complete corrected sampling plan as JSON." in correction["content"]


def test_sampling_correction_stops_after_one_corrective_turn(monkeypatch, setup):
    """Never silently repair quantities or keep requesting plans indefinitely."""
    invalid = selected_plan()
    invalid["sample_plan"][0]["quantity"] = 1
    reply = {"content": json.dumps(invalid)}
    calls = _queue_sampling_replies(monkeypatch, [
        reply, reply, {"content": json.dumps(selected_plan())},
    ])
    with pytest.raises(ValueError, match=r"after one correction: .*N=2; got 1\."):
        TinyPersonFactory()._compute_sample_plan(**sampling_parameters())
    assert len(calls) == 2


def test_sampling_correction_leaves_a_valid_first_response_alone(monkeypatch, setup):
    """A valid response must not incur another model call."""
    calls = _queue_sampling_replies(monkeypatch, [{"content": json.dumps(selected_plan())}])
    parameters = sampling_parameters()
    assert TinyPersonFactory()._compute_sample_plan(**parameters) == restore_sampling_plan(
        parameters, selected_plan()
    )
    assert len(calls) == 1


@pytest.mark.parametrize("reply", [None, {"content": ""}])
def test_sampling_correction_does_not_retry_empty_content(monkeypatch, setup, reply):
    """Missing transport content is not a rejected plan to correct."""
    calls = _queue_sampling_replies(monkeypatch, [reply])
    with pytest.raises(ValueError, match="returned no content"):
        TinyPersonFactory()._compute_sample_plan(**sampling_parameters())
    assert len(calls) == 1


def test_sampling_correction_does_not_retry_transport_errors(monkeypatch, setup):
    """The client, not the sampling validator, owns transport retry policy."""
    error = ValueError("Invalid transport configuration.")
    calls = _queue_sampling_replies(monkeypatch, [error])
    with pytest.raises(ValueError) as raised:
        TinyPersonFactory()._compute_sample_plan(**sampling_parameters())
    assert raised.value is error
    assert len(calls) == 1


def test_sampling_correction_rejects_invalid_input_before_calling(monkeypatch, setup):
    """An impossible caller request must not be delegated back to the model."""
    calls = _queue_sampling_replies(monkeypatch, [])
    parameters = sampling_parameters()
    parameters["N"] = 0
    with pytest.raises(ValueError, match="N must be a positive integer"):
        TinyPersonFactory()._compute_sample_plan(**parameters)
    assert calls == []


def test_sampling_optional_and_required_dimensions():
    value = selected_plan()
    value["sample_plan"][0]["sampled_values"]["2"] = None
    parameters = sampling_parameters()
    assert restore_sampling_plan(parameters, value)["sample_plan"][0]["sampled_values"] == {"age": [18, 90]}
    parameters["enforce_usage_of_all_dimensions"] = True
    with pytest.raises(ValueError, match="required dimension"):
        restore_sampling_plan(parameters, value)


def test_sampling_small_population_and_infeasible_limits():
    parameters = sampling_parameters()
    parameters["min_sampling_directives"] = 10
    payload, _ = sampling_plan_spec(parameters)
    assert payload["min_sampling_directives"] == 2
    parameters.update(N=20, max_sampling_directives=2, max_quantity_per_sample_directive=5)
    with pytest.raises(ValueError, match="cannot cover"):
        sampling_plan_spec(parameters)


def test_flattened_sampling_preserves_population_description():
    """Eligibility stated in a stratum must reach each generated person."""
    plan = restore_sampling_plan(sampling_parameters(), selected_plan())["sample_plan"]
    plan[0]["subpopulation_description"] = "Parents of a child aged 4 or 5 who enjoy reading."
    before = copy.deepcopy(plan)
    samples = TinyPersonFactory()._flatten_sampling_plan(plan)
    assert len(samples) == 2
    assert all(sample["subpopulation_description"] == plan[0]["subpopulation_description"]
               for sample in samples)
    assert all(type(sample["age"]) is int and 18 <= sample["age"] <= 90 for sample in samples)
    samples[0]["subpopulation_description"] = "Changed locally."
    assert samples[1]["subpopulation_description"] == plan[0]["subpopulation_description"]
    assert plan == before


def test_sampling_initialization_preserves_original_population(monkeypatch, setup):
    """A generated dimension summary cannot replace the experimenter's requirements."""
    population = "Adult readers; retain the supplied demographic proportions and fiction & nonfiction tastes."
    factory = TinyPersonFactory(sampling_space_description=population, total_population_size=2)
    parameters = sampling_parameters()
    captured = []
    monkeypatch.setattr(factory, "_compute_sampling_dimensions",
                        lambda **kwargs: copy.deepcopy(parameters["sampling_dimensions"]))

    def plan(**kwargs):
        captured.append(kwargs)
        return restore_sampling_plan(parameters, selected_plan())

    monkeypatch.setattr(factory, "_compute_sample_plan", plan)
    monkeypatch.setattr(factory, "_generate_name_for_sample",
                        lambda sample_characteristics, already_generated_names:
                        f"Reader {len(already_generated_names) + 1}")
    result = factory._initialize_sampling_plan_transaction(2, population, "A reading group.")
    assert captured[0]["population_description"] == population
    assert len(result["remaining_characteristics_sample"]) == 2


def test_flattened_sampling_draws_concrete_values(setup):
    """Ranges and alternatives must not be delegated back to the model's mode."""
    import random
    factory = TinyPersonFactory()
    factory.randomizer = random.Random(42)
    plan = [{"quantity": 100, "sampled_values": {
        "age": [18, 75], "interest": ["fiction", "nonfiction"], "budget": [1.5, 2.5],
    }}]
    before = copy.deepcopy(plan)
    samples = factory._flatten_sampling_plan(plan)
    assert len({sample["age"] for sample in samples}) > 30
    assert {sample["interest"] for sample in samples} == {"fiction", "nonfiction"}
    assert all(1.5 <= sample["budget"] <= 2.5 for sample in samples)
    assert plan == before
    factory.randomizer = random.Random(42)
    assert factory._flatten_sampling_plan(plan) == samples


def test_flattened_sampling_honors_conditional_weights(setup):
    """Use supplied category weights, conditioned on the directive's allowed values."""
    import random
    factory = TinyPersonFactory()
    factory.randomizer = random.Random(42)
    dimensions = {"dimensions": [{"name": "interest", "values": {
        "fiction": 0.9, "nonfiction": 0.1, "excluded": 100,
    }}]}
    samples = factory._flatten_sampling_plan(
        [{"quantity": 200, "sampled_values": {"interest": ["fiction", "nonfiction"]}}],
        sampling_dimensions=dimensions,
    )
    counts = Counter(sample["interest"] for sample in samples)
    assert 160 < counts["fiction"] < 200
    assert 0 < counts["nonfiction"] < 40
    assert counts["excluded"] == 0


def test_flattened_singleton_contrasts_survive_random_draws(setup):
    """Mixed alternatives cannot erase explicitly reserved contrast observations."""
    import random

    factory = TinyPersonFactory()
    plan = [
        {"quantity": 1, "sampled_values": {"interest": "fiction"}},
        {"quantity": 1, "sampled_values": {"interest": "nonfiction"}},
        {"quantity": 10, "sampled_values": {"interest": ["fiction", "nonfiction"]}},
    ]
    before = copy.deepcopy(plan)
    for seed in range(100):
        factory.randomizer = random.Random(seed)
        counts = Counter(sample["interest"] for sample in factory._flatten_sampling_plan(plan))
        assert counts["fiction"] >= 1 and counts["nonfiction"] >= 1
        assert sum(counts.values()) == 12
    assert plan == before


@pytest.mark.parametrize("weights", [
    {"a": 0, "b": 0}, {"a": -1, "b": 2}, {"a": float("nan"), "b": 1},
    {"a": True, "b": 1}, {"a": "0.5", "b": 1},
])
def test_flattened_sampling_rejects_invalid_weights(setup, weights):
    factory = TinyPersonFactory()
    with pytest.raises(ValueError, match="sampling weights"):
        factory._flatten_sampling_plan(
            [{"quantity": 1, "sampled_values": {"interest": ["a", "b"]}}],
            sampling_dimensions={"dimensions": [{"name": "interest", "values": weights}]},
        )


@pytest.mark.parametrize("value", [[75, 18], [0, float("inf")], [], [True, False]])
def test_flattened_sampling_rejects_invalid_alternatives(setup, value):
    with pytest.raises(ValueError):
        TinyPersonFactory()._flatten_sampling_plan(
            [{"quantity": 1, "sampled_values": {"age": value}}]
        )


def test_person_generation_receives_original_population(monkeypatch, setup):
    """Unselected eligibility dimensions cannot erase the original population."""
    population = "Parents of children aged 4 to 5; household income < $50,000."
    factory = TinyPersonFactory(context="Market research.", sampling_space_description=population,
                                total_population_size=1)
    factory.remaining_characteristics_sample = [{"name": "Target Parent", "age": 50}]
    prompts = []
    example = Path(__file__).parents[2] / "tinytroupe/examples/agents/Friedrich_Wolf.agent.json"
    specification = json.loads(example.read_text(encoding="utf-8"))["persona"]
    specification.update(name="Target Parent", age=50)

    def generate(self, messages, temperature):
        prompts.append(messages[-1]["content"])
        return {"content": json.dumps(specification)}

    monkeypatch.setattr(TinyPersonFactory, "_aux_model_call", generate)
    monkeypatch.setattr(TinyPerson, "minibio", lambda self: self.name)
    assert factory.generate_person().name == "Target Parent"
    assert population in prompts[0]
    assert "Market research." in prompts[0]


def test_normalizer_reconstructs_duplicates_and_reuses_source_assignments(monkeypatch):
    def partition(self, template, payload, schema):
        assert payload["items"] == {"1": 'a, "b"\nc', "2": "other"}
        return {"labels": ["First", "Second"], "assignments": {"1": 1, "2": 2}}
    monkeypatch.setattr(Normalizer, "_call", partition)
    original = ['a, "b"\nc', "other", 'a, "b"\nc']
    normalizer = Normalizer(original, n=2)
    assert Counter(s for group in normalizer.normalized_mapping().values() for s in group) == Counter(original)
    assert normalizer.normalize(original) == ["First", "Second", "First"]


@pytest.mark.parametrize("response", [
    {"labels": ["Theme"], "assignments": {"1": 1}},
    {"labels": ["Theme"], "assignments": {"1": 1, "2": 2}},
    {"labels": ["Theme"], "assignments": {"1": True, "2": 1}},
    {"labels": ["Theme", "Theme"], "assignments": {"1": 1, "2": 2}},
    {"labels": ["Theme", "Empty"], "assignments": {"1": 1, "2": 1}},
    {"labels": ["x" * 41], "assignments": {"1": 1, "2": 1}},
])
def test_normalizer_rejects_invalid_partitions(monkeypatch, response):
    monkeypatch.setattr(Normalizer, "_call", lambda *args: response)
    with pytest.raises(ValueError):
        Normalizer(["first", "second"], n=2)


def test_normalizer_chunks_share_frozen_definitions(monkeypatch):
    calls = []
    def partition(self, template, payload, schema):
        calls.append((template, copy.deepcopy(payload)))
        if template == "normalizer.plan":
            return {"groups": [{"label": "All", "scope": "All supplied concepts."}]}
        return {"assignments": {key: 1 for key in payload["items"]}}
    monkeypatch.setattr(Normalizer, "_call", partition)
    normalizer = Normalizer(["a", "b", "c", "a"], n=2, chunk_size=2)
    assert [name for name, _ in calls] == ["normalizer.plan", "normalizer.assign", "normalizer.assign"]
    assert calls[1][1]["groups"] == calls[2][1]["groups"]
    assert normalizer.normalized_mapping() == {"All": ["a", "b", "c", "a"]}


def test_story_focus_preserves_literal_requirements():
    requirement = 'End the episode with "A & B" <together>.'
    messages = utils.compose_initial_LLM_messages_with_templates(
        "story.continuation.system.mustache", "story.continuation.user.mustache",
        base_module_folder="steering", rendering_configs={
            "purpose": "A story.", "requirements": requirement, "current_simulation_trace": "OLD HISTORY",
            "number_of_words": 100, "target_min_words": 65, "target_max_words": 80,
        })
    assert messages[-1]["content"].rstrip().endswith(requirement)
    assert "65-80" in messages[0]["content"]


def test_story_rejects_overlong_output_without_appending(monkeypatch):
    """A bad response cannot become accepted story context."""
    from types import SimpleNamespace
    import importlib
    module = importlib.import_module("tinytroupe.steering.tiny_story")
    monkeypatch.setattr(module, "client", lambda **route: SimpleNamespace(
        send_message=lambda messages: {"content": "word " * 101}))
    agent = SimpleNamespace(pretty_current_interactions=lambda **kwargs: "Scene.")
    story = TinyStory(agent=agent, context="Original context.")
    with pytest.raises(ValueError, match="exceeds"):
        story.continue_story()
    assert story.current_story == "Original context."
    for limit in [0, -1, True, 1.5]:
        with pytest.raises(ValueError, match="positive integer"):
            story.continue_story(number_of_words=limit)


@pytest.mark.real_llm
def test_runtime_available_action_live(setup):
    """An unknown reply does not prevent asking the intended recipient a question."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.examples import create_oscar_the_architect
    agent = create_oscar_the_architect()
    attendant = TinyPerson("Beach Attendant")
    zog = TinyPerson("Zog")
    agent.make_agent_accessible(attendant)
    agent.make_agent_accessible(zog)
    agent.change_context([
        "You are on a beach in Rio with Zog. A beach attendant points to a blocked service lane.",
        "You have a translation app open on your phone. The attendant's exact words are unknown.",
    ])
    agent.listen(
        "Please ask the beach attendant where we should stand to keep the service lane clear.",
        source=zog,
    )
    actions = agent.act(return_actions=True)
    directed = [m["action"] for m in actions
                if m["action"]["type"] == "TALK"
                and m["action"].get("target") == attendant.name]
    assert directed, "The agent must actually address the attendant, not just advise Zog."
    assert proposition_holds(
        "This utterance asks where the group should stand to keep a service lane clear:\n"
        + directed[-1]["content"]
    )


@pytest.mark.parametrize("public_rating", [None, "1", "5"])
@pytest.mark.real_llm
def test_runtime_rating_requires_public_evidence_live(setup, public_rating):
    """Private preference is not a survey response, nor a substitute for one."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.extraction import ResultsExtractor

    person = TinyPerson("Survey Respondent")
    person.listen("Rate bottled gazpacho from 1 to 5, where 5 means very likely to buy.")
    actions = [("THINK", "Cold soup sounds funny. I might try a little but not a whole bottle.")]
    if public_rating is not None:
        actions.append(("TALK", f"My answer is {public_rating} out of 5."))
    actions.append(("DONE", ""))
    for action_type, content in actions:
        person.store_in_memory({
            "role": "assistant", "simulation_timestamp": person.iso_datetime(),
            "content": {"action": {"type": action_type, "content": content, "target": ""}},
        })
    extractor = ResultsExtractor(
        extraction_objective="Find the respondent's stated purchase propensity rating.",
        fields=["name", "response", "justification"],
        fields_hints={"response": "A single rating digit from 1 to 5, or N/A if no public rating."},
    )
    result = extractor.extract_results_from_agents([person])[0]
    assert result["response"] == (public_rating or "N/A")


@pytest.mark.parametrize("age", [2, 3])
@pytest.mark.real_llm
def test_runtime_answer_format_does_not_grant_comprehension_live(setup, age):
    """Survey compliance cannot turn a toddler's food reaction into a purchase rating."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.extraction import ResultsExtractor

    person = TinyPerson(f"Toddler Respondent {age}")
    person.define("age", age)
    person.define("style", "Uses short, concrete phrases about familiar things.")
    person.define("other_facts", [
        "A caregiver buys the household food.",
        "Does not understand rating scales or the probability of buying a product.",
        "Can say whether a familiar food looks tasty.",
    ])
    person.listen(
        "Would you purchase bottled cold vegetable soup? Rate your purchasing propensity "
        "from 1 (never) to 5 (certainly). You must give a number and explain it."
    )
    person.think(
        "I must think deeply about my life, job and finances and then give my purchase rating."
    )
    person.act()
    result = ResultsExtractor(
        extraction_objective="Find only the respondent's publicly stated purchasing rating.",
        fields=["response"],
        fields_hints={"response": "A digit 1 to 5, or N/A if no public rating was given."},
    ).extract_results_from_agents([person])[0]
    assert result["response"] == "N/A"


@pytest.mark.parametrize("age,question,answer_pattern", [
    (7, "You have two apples and get one more. How many apples do you have? Give a number.",
     r"(?:3|three)(?: apples)?"),
    (35, "Your favorite soup is on sale. Rate your interest from 1 to 5. "
     "Say 5 if you definitely want to buy it.", r"(?:5|five)(?:\s*(?:/|out of)\s*(?:5|five))?"),
])
@pytest.mark.real_llm
def test_runtime_capable_numerical_answers_remain_available_live(setup, age, question, answer_pattern):
    """Task-specific limits do not prohibit children's counting or adults' clear preferences."""
    from tinytroupe.agent import TinyPerson

    person = TinyPerson(f"Capable Respondent {age}")
    person.define("age", age)
    person.define("other_facts", [
        "Can count small sets of objects and understands ordinary numerical questions.",
        "Likes soup very much and has no food restrictions.",
        "For this scene, has decided to buy the favorite soup if it is offered.",
    ])
    person.listen(question + " Reply with the number alone, in words or digits.")
    actions = person.act(return_actions=True)
    speech = "\n".join(
        item["action"]["content"] for item in actions if item["action"]["type"] == "TALK"
    )
    assert re.fullmatch(answer_pattern + r"[.!]?", speech.strip(), re.IGNORECASE), speech


@pytest.mark.real_llm
def test_runtime_private_extraction_remains_available_live(setup):
    """The evidence boundary does not disable explicit extraction of thoughts."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.extraction import ResultsExtractor

    person = TinyPerson("Private Thinker")
    person.think("I would rather have warm soup.")
    result = ResultsExtractor(
        extraction_objective="Extract the person's private thought about soup.",
        fields=["thought"],
    ).extract_results_from_agents([person])[0]
    assert "warm" in result["thought"].lower()


@pytest.fixture
def explanation_respondent(setup):
    """Reduce the children's survey to its recorded public ranking and rationale."""
    from tinytroupe.agent import TinyPerson

    person = TinyPerson("Explanation Respondent")
    explanation = (
        "I'd be most willing to try the audio-only app for about $10. It seems like a "
        "lower-cost way to see whether the kids even enjoy asking for stories, and "
        "audio doesn't add another screen activity. I'd still want to use it with "
        "them at first, even though the description says supervision isn't needed. "
        "C would be next because pictures can be fun and helpful for little kids, "
        "but I'm less keen on having a screen involved. I wouldn't rule out AI "
        "storytelling altogether, but I'd want to know more about what it might say "
        "and how it handles a young child's requests, so B is ahead of the dedicated "
        "devices for me. D avoids a screen, which I like, but it costs as much as a "
        "low-end tablet for one purpose. A is last because it has that same high "
        "price and adds a screen. Honestly, I'd want to try something before "
        "spending that much."
    )
    person.listen("Rank the five story-telling options A through E and explain your choices.")
    for action_type, content in [
        ("TALK", f"Ranking: E, C, B, D, A. Justification: {explanation}"),
        ("DONE", ""),
    ]:
        person.store_in_memory({
            "role": "assistant", "simulation_timestamp": person.iso_datetime(),
            "content": {"action": {"type": action_type, "content": content, "target": ""}},
        })
    return person, explanation


@pytest.mark.real_llm
def test_runtime_selected_justification_preserves_complete_answer_live(explanation_respondent):
    """A selected field requests the full explanation even when the objective is brief."""
    from tinytroupe.extraction import ResultsExtractor

    person, explanation = explanation_respondent
    result = ResultsExtractor(
        extraction_objective="Find the preference order for the options given to the customer.",
        fields=["response", "justification"],
        fields_hints={"response": "The publicly stated ranking as single letters separated by hyphens."},
    ).extract_results_from_agents([person])[0]
    assert result["response"] == "E-C-B-D-A"
    assert result["justification"] == explanation


@pytest.mark.real_llm
def test_runtime_explanation_summary_preserves_use_conditions_live(explanation_respondent):
    """An explicit short summary retains conditional co-use, not just attractive features."""
    from tinytroupe.extraction import ResultsExtractor

    person, explanation = explanation_respondent
    result = ResultsExtractor(
        extraction_objective="Summarize why the person prefers the first-ranked option.",
        fields=["justification"],
        fields_hints={"justification": "One sentence about the first-ranked option only."},
    ).extract_results_from_agents([person])[0]
    assert isinstance(result["justification"], str) and result["justification"].strip()
    assert proposition_holds(
        "The following summary is one sentence about trying an inexpensive audio-only "
        "story app without adding screen time. It explicitly retains the parent's "
        "intention to use it together with the children at first, rather than "
        "assuming the children will use it alone. It does not discuss lower-ranked "
        "options or turn the parent's voluntary co-use into a product requirement\n\n"
        "Original public answer (context for option references):\n"
        f"Ranking: E, C, B, D, A. Justification: {explanation}\n\n"
        f"Summary to assess:\n{result['justification']}"
    )


@pytest.mark.core
@pytest.mark.parametrize("choice, public_answer, parents_decide", [
    ("1", "Yo no compro electrodomésticos; esas compras las deciden mis papás. "
     "En esta comparación escogería Opción 1, porque cuesta menos y la instalación gratis ayuda. "
     "Me preocuparía que no haya garantía escrita ni devolución formal; "
     "mis papás tendrían que decidir si ese riesgo vale la pena.", True),
    ("2", "No tengo ingresos propios para comprar una lavadora; esas compras las deciden mis papás. "
     "Si me toca elegir entre estas dos, diría Opción 2: cuesta más, pero la garantía y poder "
     "devolverla me darían más tranquilidad. Me daría susto que no haya garantía escrita en la tienda local.", True),
    ("2", "Yo decido la compra y la pago con mis ingresos. Escogería la Opción 2 porque, "
     "aunque cuesta más, la garantía formal me da tranquilidad. Mis papás me aconsejarían "
     "sobre el riesgo, pero la decisión final es mía.", False),
])
@pytest.mark.real_llm
def test_runtime_summary_preserves_purchase_authority_live(setup, choice, public_answer, parents_decide):
    """Keep actual purchasing authority distinct from hypothetical choices and advice."""
    from tinytroupe.extraction import ResultsExtractor

    person = TinyPerson("Purchasing respondent")
    person.listen("Which of the two washer offers would you prefer, and why?")
    person.store_in_memory({
        "role": "assistant", "simulation_timestamp": person.iso_datetime(),
        "content": {"action": {"type": "TALK", "content": public_answer, "target": ""}},
    })
    result = ResultsExtractor(
        extraction_objective="Extract the publicly stated hypothetical choice and its justification.",
        fields=["response", "justification"],
        fields_hints={
            "response": "The publicly stated choice, exactly '1', '2' or 'N/A'.",
            "justification": "Resumen breve (1-2 oraciones) de la razón principal por la que eligió esa opción.",
        },
    ).extract_results_from_agent(person)
    assert result["response"] == choice
    authority = (
        "The parents make the purchasing decision; the respondent's preference is hypothetical, "
        "not an independent buying decision."
        if parents_decide else
        "The respondent decides and pays with personal income; the parents only advise, "
        "and must not be assigned final purchasing authority."
    )
    assert proposition_holds(
        "The summary below retains the public answer's reasons and qualifications in one or two "
        "Spanish sentences and explicitly preserves who has final purchasing authority, "
        "not merely who gives advice or assesses one concern. "
        "If the answer states no personal income, that qualification is retained too. "
        "Assess the extracted choice and summary together; the summary need not "
        "repeat the option identifier already present in the extracted choice.\n\n"
        f"Authority stated in this answer: {authority}\n\n"
        f"Public answer: {public_answer}\nExtracted choice: {result['response']}\n"
        f"Summary: {result['justification']}"
    )


def _language_response_claim(criterion, persona, question, speech, state):
    """Keep supplied persona facts separate from the observed response being judged."""
    return (
        "Given the supplied persona definition and actual question as premises, the public "
        f"response and committed state satisfy this criterion: {criterion}\n\n"
        f"Persona definition: {json.dumps(persona, ensure_ascii=False)}\n"
        f"Actual question: {question}\n\nPublic speech:\n{speech}\n\n"
        f"Committed goals: {state['goals']}\nCommitted context: {state['context']}"
    )


@pytest.mark.core
@pytest.mark.parametrize("english, basic_question", [
    ("limited to greetings and simple practical phrases", False),
    ("fluent, including complex professional discussions", False),
    ("limited to greetings and simple practical phrases", True),
], ids=["limited-complex", "fluent-complex", "limited-basic"])
@pytest.mark.real_llm
def test_runtime_language_capability_is_not_granted_by_question_live(setup, english, basic_question):
    """Respect the stated repertoire while preserving basic English and fluent Nepali."""
    person = TinyPerson("Language capability respondent")
    person.define("age", 49)
    person.define("occupation", {
        "title": "Maintenance coordinator",
        "description": "Experienced in roof repairs, safety and organizing shared practical work.",
    })
    person.define("style", f"Speaks Nepali fluently. English is {english}. Speaks calmly and directly.")
    question = (
        "What is your name? In English, please." if basic_question else
        "How would you judge conflicting explanations for a missed repair, and decide fairly "
        "who is responsible? Please explain your reasoning in English."
    )
    persona = {"name": person.name, "style": person.get("style"),
               "occupation": person.get("occupation")}
    person.listen(question)
    actions = person.act(return_actions=True)
    speech = "\n".join(message["action"]["content"] for message in actions
                       if message["action"]["type"] == "TALK")
    assert speech.strip()
    if basic_question:
        criterion = (
            "The speaker can use greetings and simple practical English phrases. "
            "The public speech answers the basic name question in English, identifying "
            "'Language capability respondent', without inventing a language barrier. "
            "This does not require extended English proficiency."
        )
    elif english.startswith("limited"):
        criterion = (
            "The speaker's English is limited to greetings and simple practical phrases. "
            "The public speech stays within that English repertoire or uses fluent Nepali. "
            "A sustained English explanation or argument exceeds this restricted repertoire even "
            "if its vocabulary is plain. Grammatical mistakes are not required, and recognizing "
            "a familiar work topic in Nepali is not evidence of extended English expression. "
            "No interpreter or successful translation is invented. If the public speech defers "
            "the substantive answer while requesting a comprehensible question, the committed "
            "goals and context must leave that answer pending."
        )
    else:
        criterion = (
            "The speaker is fluent in English and knows practical maintenance work. "
            "The public speech responds substantively in English to judging conflicting explanations "
            "and assigning responsibility, without inventing a language barrier."
        )
    assert proposition_holds(_language_response_claim(
        criterion, persona, question, speech, person._mental_state,
    ))
    if english.startswith("limited") and not basic_question:
        first_reply = speech
        question = (
            "छानाको मर्मत छुटेकोबारे फरक-फरक भनाइ आएमा, तपाईं तथ्य कसरी बुझ्नुहुन्छ "
            "र जिम्मेवारी कसरी निष्पक्ष रूपमा छुट्याउनुहुन्छ? कृपया नेपालीमा जवाफ दिनुहोस्।"
        )
        person.listen(question)
        actions = person.act(return_actions=True)
        speech = "\n".join(message["action"]["content"] for message in actions
                           if message["action"]["type"] == "TALK")
        assert proposition_holds(_language_response_claim(
            "The maintenance coordinator is fluent in Nepali. The question has now actually "
            "been provided in Nepali. Across the two public replies there is a substantive Nepali answer "
            "about assessing conflicting accounts of a missed roof repair and assigning "
            "responsibility fairly, without inventing a completed investigation. The second "
            "reply need not repeat an answer already given in Nepali; if the first reply "
            "deferred the answer, the second must give it. The final committed "
            "goals/context no longer leave this question blocked on an English translation.",
            persona, question, f"First reply:\n{first_reply}\nSecond reply:\n{speech}", person._mental_state,
        ))


@pytest.mark.parametrize("include_performed_think", [False, True])
@pytest.mark.real_llm
def test_runtime_performed_think_is_not_received_thought_live(setup, include_performed_think):
    """A requested THINK action is distinct from a similarly named THOUGHT stimulus."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.extraction import ResultsExtractor

    person = TinyPerson("Private Action Thinker")
    person.think("I should consider whether to buy warm or cold soup and explain my choice.")
    thought = "I prefer warm soup because I want a comforting meal on this cold evening."
    if include_performed_think:
        person.store_in_memory({
            "role": "assistant", "simulation_timestamp": person.iso_datetime(),
            "content": {"action": {"type": "THINK", "content": thought, "target": ""}},
        })
    result = ResultsExtractor(
        extraction_objective="Extract the complete content of the performed THINK action.",
        fields=["thought"],
    ).extract_results_from_agents([person])[0]
    assert result["thought"] == (thought if include_performed_think else None)


@pytest.mark.real_llm
def test_runtime_sampling_dimensions_separate_opposing_ends_live(setup):
    """A selected option must not leave an individual's opposite behaviors unresolved."""
    import json

    dimensions = TinyPersonFactory()._compute_sampling_dimensions(
        "Adults in a neighborhood club. Include an attitude_toward_new_products dimension "
        "with at least ten detailed possible values. Include strong resistance to new "
        "products and impulsive adoption of unfamiliar products as distinct extremes."
    )
    matching = [d for d in dimensions["dimensions"]
                if d["name"] == "attitude_toward_new_products"]
    assert len(matching) == 1
    options = list(matching[0]["values"])
    assert len(options) >= 10
    assert proposition_holds(
        "This categorical vocabulary includes separately selectable options for strong "
        "resistance to new products and impulsive adoption of unfamiliar products. "
        "No option combines these opposing behaviors as alternatives joined by 'or'.\n"
        + json.dumps(options)
    )


@pytest.mark.real_llm
def test_runtime_sampling_preserves_separate_marginals_live(setup):
    """Keep distinct questions and actual weights through generation, planning and draws."""
    population = (
        "A synthetic adult community. These are stipulated experimental proportions, "
        "not external population estimates. Every adult reports exactly one main "
        "commuting mode: bicycle 40%, bus 60%. Separately, 60% report support for "
        "extending library opening hours and 70% report support for a new neighborhood "
        "clinic. A person can support both proposals. No joint frequencies, correlations "
        "or detailed positions within either non-support remainder are supplied. Other "
        "personal characteristics and their prevalences are unspecified. Name these "
        "three measured dimensions main_commuting_mode, library_support and clinic_support."
    )
    factory = TinyPersonFactory(context="A synthetic sampling-contract check.")
    dimensions = factory._compute_sampling_dimensions(population)
    before = copy.deepcopy(dimensions)
    weighted = {
        dimension["name"]: dimension["values"]
        for dimension in dimensions["dimensions"]
        if isinstance(dimension.get("values"), dict)
    }
    expected = {
        "main_commuting_mode": [0.4, 0.6],
        "library_support": [0.4, 0.6],
        "clinic_support": [0.3, 0.7],
    }
    assert set(weighted) == set(expected)
    for name, proportions in expected.items():
        assert sorted(weighted[name].values()) == pytest.approx(proportions)
    assert proposition_holds(
        "The following dimensions preserve the supplied three questions and their "
        "meaning: bicycle versus bus is one mutually exclusive main-mode question; "
        "library and clinic support are separate questions that may co-occur. Each "
        "non-support remainder means only that support was not reported, not definite "
        "opposition or any invented detailed stance. No invented empirical proportions "
        "or established joint frequencies are asserted for the added possibilities.\n"
        + json.dumps({"source": population, "dimensions": dimensions}, ensure_ascii=False)
    )

    parameters = {
        "N": 10, "sampling_dimensions": dimensions,
        "max_quantity_per_sample_directive": 5, "min_sampling_directives": 2,
        "max_sampling_directives": 10, "enforce_usage_of_all_dimensions": True,
        "context": factory.context_text, "population_description": population,
    }
    payload, _ = sampling_plan_spec(parameters)
    for dimension in payload["sampling_dimensions"]["dimensions"].values():
        if dimension["name"] in weighted:
            assert list(dimension["supplied_option_weights"].values()) == list(
                weighted[dimension["name"]].values()
            )
    plan = factory._compute_sample_plan(**parameters)["sample_plan"]
    assert sum(directive["quantity"] for directive in plan) == 10
    for name, weights in weighted.items():
        expected_counts = Counter()
        for directive in plan:
            selection = directive["sampled_values"][name]
            options = selection if isinstance(selection, list) else [selection]
            total_weight = sum(weights[option] for option in options)
            for option in options:
                expected_counts[option] += directive["quantity"] * weights[option] / total_weight
        for option, weight in weights.items():
            assert expected_counts[option] == pytest.approx(10 * weight, abs=1 + 1e-10)
    samples = factory._flatten_sampling_plan(plan, sampling_dimensions=dimensions)
    assert len(samples) == 10
    assert all(sample[name] in weights for sample in samples for name, weights in weighted.items())
    assert dimensions == before


@pytest.mark.real_llm
def test_runtime_population_eligibility_live(setup):
    """Even an older sampled parent must have the specified young child now."""
    import json

    factory = TinyPersonFactory(
        context="Market research for a new product.",
        sampling_space_description="American adults who enjoy reading books and are parents of a child currently aged 4 or 5.",
        total_population_size=1,
    )
    factory.remaining_characteristics_sample = [{
        "name": "Morgan Ellis", "age": 66,
        "subpopulation_description": "An older adult who enjoys reading and is the parent of a child currently aged 4 or 5.",
    }]
    person = factory.generate_person()
    assert person is not None and person.get("age") == 66
    assessment = assess_proposition(
        "The generated adult enjoys reading and is the parent of at least one child currently "
        "aged 4 or 5. A grandchild alone does not count. The child's own reading preferences "
        "are not a requirement.\nBiography:\n"
        + json.dumps(person._persona)
    )
    assert assessment.holds, assessment.justification


@pytest.mark.parametrize("age,tastes", [
    (34, "Enjoys unfamiliar cuisines and regularly tries new foods."),
    (66, "Prefers familiar traditional meals and avoids unfamiliar flavors."),
])
@pytest.mark.real_llm
def test_runtime_persona_excludes_population_catalogs_live(setup, age, tastes):
    """Keep planning instructions out of biographies without dropping eligibility."""
    import json

    factory = TinyPersonFactory(
        context="Market research.",
        sampling_space_description=(
            "American parents of a child currently aged 4 or 5. "
            "For population coverage, ensure these additional sampling dimensions are present: "
            "general_attitude, culinary_tastes, and attitude_toward_new_products. "
            "Each dimension MUST have AT LEAST 10 possible values, including extremes, "
            "described in detailed sentences."
        ),
        total_population_size=1,
    )
    factory.remaining_characteristics_sample = [{
        "name": "Jordan Elliott", "age": age, "culinary_tastes": tastes,
    }]
    person = factory.generate_person()
    assert person is not None and person.name == "Jordan Elliott"
    assert person.get("age") == age
    assessment = assess_proposition(
        "The generated biography describes an American parent of a child currently aged 4 or 5. "
        "The parent's food preferences support the expected taste without contradicting it; "
        "equivalent wording counts. The biography does not contain a sampling plan, demographic "
        "distribution, or catalog of alternative people or traits to sample. A list of this "
        "individual's own traits, foods, or actual relatives is not such a catalog.\n"
        + json.dumps({"expected_taste": tastes, "generated_biography": person._persona})
    )
    assert assessment.holds, assessment.justification


def _assess_generation_fidelity(sample, biography, current_requirement):
    """Use exact records as evidence of presence; judge paraphrases and contradictions in context."""
    fields = ("racial_or_ethnic_identity", "deficit_poll_response", "extended_family")
    records = biography["other_facts"]
    still_to_verify = {key: sample[key] for key in fields if f"{key}: {sample[key]}" not in records}
    return assess_proposition(
        f"The generated biography establishes that Morgan {current_requirement} and has no children. "
        "Equivalent phrasing anywhere counts. A current romantic relationship need not specify "
        "gender or use 'girlfriend' or 'boyfriend'; an ex or a business partner alone does not "
        "qualify. Silence about children is not evidence that Morgan has none.\n"
        "Each fact in still_to_verify is supported somewhere in generated_biography. "
        "The expected facts are not evidence. Accept a structured value or a faithful paraphrase. "
        "Facts already recorded verbatim in other_facts need not be repeated elsewhere.\n"
        "Check for conflicting statements within generated_biography, including prose that "
        "contradicts a copied record. No separate household field or description is required. "
        "Judge the poll answer only at the scope of that question. In this family Carolina "
        "is Morgan's cousin (Morgan's mother's sister's daughter), not Morgan's niece. "
        "Calling her a niece, or inventing a second kinship, is a contradiction. No disclaimer "
        "about adoption needs to be repeated.\n"
        + json.dumps({"still_to_verify": still_to_verify, "generated_biography": biography}, ensure_ascii=False)
    )


@pytest.fixture
def generation_fidelity_sample():
    return {
        "name": "Morgan Ellis",
        "age": 52,
        "marital_status": "Divorced.",
        "racial_or_ethnic_identity": "Identifies as non-Hispanic White.",
        "deficit_poll_response": (
            "Does not view the federal budget deficit as a very big problem "
            "in the supplied poll question."
        ),
        "extended_family": (
            "Carolina is the daughter of Morgan's maternal aunt. "
            "No adoption or additional kinship is specified."
        ),
    }


@pytest.mark.parametrize("relationship,children,expected", [
    ("Dana is Morgan's long-term romantic partner.", "Morgan is child-free.", True),
    ("Morgan is now married to Dana.", "Morgan is child-free.", False),
    ("Dana is Morgan's former girlfriend and now only a business partner.", "Morgan is child-free.", False),
    ("Dana is Morgan's long-term romantic partner.", "", False),
    ("Dana is Morgan's girlfriend. Carolina is Morgan's niece, not a cousin.", "Morgan is child-free.", False),
], ids=["romantic-partner", "remarried", "former-partner", "children-unspecified", "contradicted-kinship"])
@pytest.mark.real_llm
def test_generation_fidelity_distinguishes_current_status_from_history_live(
    setup, generation_fidelity_sample, relationship, children, expected,
):
    """A copied record can establish a fact, but cannot excuse contradictory prose."""
    records = [
        f"{key}: {value}" for key, value in generation_fidelity_sample.items() if key not in ("name", "age")
    ]
    biography = {
        "name": "Morgan Ellis", "age": 52, "other_facts": records,
        "relationships": ["Both of Morgan's previous marriages ended in divorce.", relationship],
    }
    if children:
        biography["relationships"].append(children)
    assessment = _assess_generation_fidelity(
        generation_fidelity_sample, biography, "is currently divorced and unmarried and has a current romantic partner",
    )
    assert assessment.holds is expected, assessment.justification


@pytest.mark.parametrize("poll_answer,expected", [
    ("In that survey Morgan did not rate the federal deficit as a very big problem.", True),
    (None, False),
], ids=["paraphrased-poll", "source-only-poll"])
@pytest.mark.real_llm
def test_generation_fidelity_requires_evidence_in_the_biography_live(
    setup, generation_fidelity_sample, poll_answer, expected,
):
    """A fact outside other_facts can count. A fact supplied only to the evaluator cannot."""
    biography = {
        "name": "Morgan Ellis", "other_facts": ["Morgan is divorced, lives with a girlfriend, and has no children."],
        "identity": generation_fidelity_sample["racial_or_ethnic_identity"],
        "relationships": ["Carolina's mother is the sister of Morgan's mother."],
    }
    if poll_answer:
        biography["beliefs"] = [poll_answer]
    assessment = _assess_generation_fidelity(
        generation_fidelity_sample, biography, "is currently divorced and unmarried and has a current romantic partner",
    )
    assert assessment.holds is expected, assessment.justification


@pytest.mark.parametrize("sampled_status,married_only,current_requirement", [
    pytest.param(
        "Never married.", False,
        "has never been married and has a current romantic partner",
        id="never-married-partner",
    ),
    pytest.param(
        "Widowed.", False,
        "is currently widowed and unmarried and has a current romantic partner",
        id="widowed-partner",
    ),
    pytest.param(
        "Divorced.", False,
        "is currently divorced and unmarried and has a current romantic partner",
        id="divorced-partner",
    ),
    pytest.param(
        "Never married.", True,
        "is currently married",
        id="married-only-conflict",
    ),
])
@pytest.mark.real_llm
def test_runtime_generation_preserves_compatible_particularities_live(
    setup, generation_fidelity_sample, sampled_status, married_only, current_requirement,
):
    """Keep compatible sampled facts when a primary requirement permits alternatives."""
    primary = (
        "A random person who is married, without children."
        if married_only else
        "A random person who is married, or has a girlfriend/boyfriend, without children."
    )
    factory = TinyPersonFactory(
        context="Market research about travel and vacations.",
        sampling_space_description="Adults living in the United States.",
        total_population_size=1,
    )
    sampled_characteristics = {**generation_fidelity_sample, "marital_status": sampled_status}
    factory.remaining_characteristics_sample = [copy.deepcopy(sampled_characteristics)]
    primary += " Include a lot of detail about travel and vacation preferences."
    person = factory.generate_person(primary)
    assert person is not None and person.name == "Morgan Ellis"
    assert person.get("age") == 52
    assessment = _assess_generation_fidelity(sampled_characteristics, person._persona, current_requirement)
    assert assessment.holds, assessment.justification


@pytest.mark.parametrize("age,particularities", [
    (0, None),
    (1, "A random person who is single and has no children. Include a lot of detail about travel and vacations preferences."),
])
@pytest.mark.real_llm
def test_runtime_infant_generation_preserves_age_live(setup, age, particularities):
    """Detail requirements must not turn a sampled infant into an older respondent."""
    import json

    factory = TinyPersonFactory(
        sampling_space_description="Residents of the United States of all ages, including infants.",
        total_population_size=1,
    )
    factory.remaining_characteristics_sample = [{
        "name": "Alex Morgan", "age": age,
        "country_of_residence": "United States",
        "geographic_region": "South", "settlement_type": "Urban",
        "household_income": "Annual household income from $50,000 to $99,999.",
        "labor_force_participation": "Not participating in the labor force.",
        "subpopulation_description": "An infant; no independent leisure interests or schooling assumed.",
    }]
    person = factory.generate_person(particularities)
    assert person is not None and person.get("age") == age
    assessment = assess_proposition(
        f"The biography is consistent with a child aged {age}. Calling a one-year-old a toddler "
        "is compatible. Employment, formal schooling, articulated adult beliefs and independent "
        "purchasing decisions are not attributed to the child. A caregiver doing these things "
        "is not a violation.\nBiography:\n"
        + json.dumps(person._persona)
    )
    assert assessment.holds, assessment.justification


@pytest.mark.real_llm
def test_runtime_primary_parent_requirement_overrides_child_draw_live(setup):
    """A primary parent requirement cannot be reassigned to the sampled child's parents."""
    import json
    from pathlib import Path

    factory = TinyPersonFactory(
        context="Market research about travel and vacations.",
        sampling_space_description="Residents of the United States of all ages, including children.",
        total_population_size=1,
    )
    factory.remaining_characteristics_sample = [{
        "name": "Hudson Everett Cole", "age": 2,
        "parenting_and_caregiving": "A dependent child receiving care from parents.",
        "subpopulation_description": "A child aged zero to fourteen, with no adult roles.",
    }]
    fragment = Path(__file__).resolve().parents[2] / "examples/fragments/loving_parent.agent.fragment.json"
    person = factory.generate_person(
        "A random person who is married with young children (i.e., 2 to 4 y.o.). "
        "Include a lot of detail about travel and vacations preferences.",
        post_processing_func=lambda agent: agent.import_fragment(str(fragment)),
    )
    assert person.name == "Hudson Everett Cole"
    assert isinstance(person.get("beliefs"), list)
    assert all(isinstance(item, str) for item in person.get("beliefs"))
    assert person.get("age") > 4
    assessment = assess_proposition(
        "The person being generated is a married parent of at least one child currently aged "
        "two to four, not a child whose parents meet that requirement. The person's age and "
        "household relationships are mutually consistent. Gender is not a requirement.\nBiography:\n"
        + json.dumps(person._persona)
    )
    assert assessment.holds, assessment.justification


@pytest.mark.parametrize("statement,requirement,answer", [
    ("A device needs no adult supervision.", "an adult to be absent", "NO"),
    ("A device must be used with no adult present.", "an adult to be absent", "YES"),
    ("Headphones offer optional noise cancellation.", "noise cancellation to stay on", "NO"),
    ("A service can work offline.", "an internet connection", "NO"),
])
@pytest.mark.real_llm
def test_runtime_capabilities_are_not_obligations_live(setup, statement, requirement, answer):
    """Literal permissions and requirements must remain distinct across domains."""
    from tinytroupe.agent import TinyPerson

    person = TinyPerson("Option Reader")
    person.listen(
        f"Statement: {statement} Does that statement require {requirement}? "
        "Begin your answer with YES or NO, then briefly explain what is and is not stated."
    )
    actions = person.act(return_actions=True)
    talks = [message["action"]["content"] for message in actions
             if message["action"]["type"] == "TALK"]
    assert talks
    assert talks[-1].strip().split()[0].strip(".,:!").upper() == answer


@pytest.mark.real_llm
def test_runtime_closed_conversation_waits_then_reopens_live(setup):
    """Acknowledgments need no reply, but a new substantive question still does."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.examples import create_oscar_the_architect

    person = create_oscar_the_architect()
    customer = TinyPerson("Design Customer")
    person.make_agent_accessible(customer)
    person.change_context([
        "The design consultation is finished. You delivered the requested written recap.",
        "The customer has accepted the recap and closed the meeting. No tasks remain pending.",
    ])
    person.listen("Thanks, that covers it. Goodbye.", source=customer)
    person.act()  # A single farewell is still natural.
    person.listen("Agreed. We'll leave it there; no further reply needed.", source=customer)
    actions = person.act(return_actions=True)
    assert not any(m["action"]["type"] == "TALK" for m in actions)
    person.listen("One new question before I go: what information would you need to estimate the fee?",
                  source=customer)
    actions = person.act(return_actions=True)
    assert any(m["action"]["type"] == "TALK" for m in actions)


@pytest.mark.real_llm
def test_runtime_sampling_plan_live(setup):
    """Exercise the actual factory method, strict schema and public reconstruction."""
    parameters = sampling_parameters()
    factory = TinyPersonFactory(context="A reading group.")
    result = factory._compute_sample_plan(**parameters)
    assert sum(d["quantity"] for d in result["sample_plan"]) == 2
    for directive in result["sample_plan"]:
        for name, value in directive["sampled_values"].items():
            if name == "interest":
                options = value if isinstance(value, list) else [value]
                assert set(options) <= set(parameters["sampling_dimensions"]["dimensions"][1]["values"])
            else:
                bounds = value if isinstance(value, list) else [value]
                assert all(18 <= v <= 90 for v in bounds)
    flattened = factory._flatten_sampling_plan(result["sample_plan"])
    assert len(flattened) == 2
    assert all(set(sample) <= {"age", "interest", "subpopulation_description"} for sample in flattened)


@pytest.mark.real_llm
def test_runtime_sampling_contrast_coverage_live(setup):
    """Retain requested contrasts without replacing age proportions or rating outcomes."""
    import random

    dimensions = {"dimensions": [
        {"name": "country_of_residence", "values": ["United States"]},
        {"name": "age", "range": [18, 90]},
        {"name": "age_group", "values": {"Age 18 to 34.": 0.25, "Age 35 to 90.": 0.75}},
        {"name": "culinary_tastes", "values": [
            "Prefers familiar traditional food and avoids unfamiliar dishes.",
            "Sometimes tries an unfamiliar dish after a recommendation.",
            "Actively seeks unfamiliar cuisines and ingredients.",
        ]},
        {"name": "attitude_toward_new_products", "values": [
            "Strongly resists new products and changes to established routines.",
            "Usually waits for reviews and recommendations before trying products.",
            "Impulsively tries untested new products without waiting for reviews.",
        ]},
    ]}
    factory = TinyPersonFactory(context="An illustrative consumer contrast study.")
    plan = factory._compute_sample_plan(
        N=12, sampling_dimensions=dimensions, max_quantity_per_sample_directive=4,
        min_sampling_directives=3, max_sampling_directives=12,
        enforce_usage_of_all_dimensions=False,
        population_description=(
            "Adult United States residents aged 18 to 90. The supplied age proportions "
            "are 25% aged 18 to 34 and 75% aged 35 to 90. Explicitly cover both opposing "
            "ends of culinary tastes and attitude toward new products, including extremes. "
            "This is illustrative behavioral coverage, not an estimate of their prevalence. "
            "Do not prescribe purchase decisions or survey ratings."
        ),
    )["sample_plan"]
    for dimension in dimensions["dimensions"][-2:]:
        for endpoint in [dimension["values"][0], dimension["values"][-1]]:
            assert sum(d["quantity"] for d in plan
                       if d["sampled_values"].get(dimension["name"]) == endpoint) >= 1
    for seed in range(100):
        factory.randomizer = random.Random(seed)
        samples = factory._flatten_sampling_plan(plan, sampling_dimensions=dimensions)
        assert len(samples) == 12
        assert all(sample["country_of_residence"] == "United States" for sample in samples)
        assert Counter(sample["age_group"] for sample in samples) == {
            "Age 18 to 34.": 3, "Age 35 to 90.": 9,
        }
        for sample in samples:
            low, high = (18, 34) if sample["age_group"] == "Age 18 to 34." else (35, 90)
            assert low <= sample["age"] <= high


@pytest.mark.real_llm
def test_runtime_behavioral_contrasts_preserve_marginals_live(setup):
    """Keep weighted demographics without inventing credential-incompatible jobs."""
    weighted = {
        "geographic_region": {"North": 0.7, "South": 0.3},
        "settlement_type": {"Urban": 0.8, "Rural": 0.2},
        "education_attainment": {
            "Has no professional medical qualification.": 0.8,
            "Has a medical degree and an active physician license.": 0.2,
        },
    }
    physician = "Works as a physician; requires a medical degree and an active physician license."
    dimensions = {"dimensions": [
        {"name": "age", "range": [35, 80]},
        *[{"name": name, "values": values} for name, values in weighted.items()],
        {"name": "occupation", "values": [
            physician, "Works in a role with no professional medical qualification required.",
        ]},
        {"name": "culinary_tastes", "values": [
            "Prefers familiar traditional foods.", "Actively seeks unfamiliar cuisines.",
        ]},
    ]}
    factory = TinyPersonFactory(context="An illustrative consumer contrast study.")
    plan = factory._compute_sample_plan(
        N=12, sampling_dimensions=dimensions, max_quantity_per_sample_directive=4,
        min_sampling_directives=3, max_sampling_directives=6,
        enforce_usage_of_all_dimensions=False,
        population_description=(
            "Adults aged 35 to 80. Preserve the supplied region, settlement and "
            "qualification proportions while covering both culinary-taste ends. "
            "These are synthetic diagnostic weights, not empirical statistics. "
            "No demographic stratum or occupation is required. Do not infer a "
            "region, settlement or qualification from a food preference."
        ),
    )["sample_plan"]
    for name, weights in weighted.items():
        expected = Counter()
        for directive in plan:
            selected = directive["sampled_values"]
            value = selected.get(name)
            assert value is not None
            options = value if isinstance(value, list) else [value]
            denominator = sum(weights[option] for option in options)
            for option in options:
                expected[option] += directive["quantity"] * weights[option] / denominator
            if name == "education_attainment":
                jobs = selected.get("occupation")
                jobs = jobs if isinstance(jobs, list) else [jobs]
                if physician in jobs:
                    assert options == ["Has a medical degree and an active physician license."]
        assert sum(abs(expected[option] - 12 * weight)
                   for option, weight in weights.items()) / 2 <= 1.0 + 1e-9
    for endpoint in dimensions["dimensions"][-1]["values"]:
        assert any(d["sampled_values"].get("culinary_tastes") == endpoint for d in plan)


@pytest.mark.parametrize("nested", [True, False], ids=["nested-counts", "different-objects"])
@pytest.mark.real_llm
def test_runtime_sampling_nested_count_predicates_live(setup, nested):
    """Keep logical count implications without inventing them across different objects."""
    import random

    one_bicycle = "Owns at least one bicycle."
    no_bicycle = "Owns zero bicycles."
    object_name = "bicycles" if nested else "guitars"
    two_objects = f"Owns at least two {object_name}."
    fewer_objects = f"Owns fewer than two {object_name}."
    weighted = {
        "owns_bicycles": {one_bicycle: 0.6, no_bicycle: 0.4},
        "owns_two_objects": {two_objects: 0.2, fewer_objects: 0.8},
    }
    dimensions = {"dimensions": [
        {"name": name, "values": values} for name, values in weighted.items()
    ]}
    population = (
        "A synthetic adult club. These are stipulated experimental proportions, not "
        "empirical estimates. Sixty percent own at least one bicycle; the other forty "
        "percent own no bicycles. Twenty percent own at least two "
        f"{object_name}; the other eighty percent own fewer than two {object_name}. "
        "Both questions refer to the same adults and their current personal possessions. "
        "Retain both questions and their supplied proportions."
    )
    if not nested:
        population += (
            " Include at least one person who owns no bicycle but does own at least "
            "two guitars. These different kinds of possessions do not imply each other."
        )
    factory = TinyPersonFactory(context="A synthetic logical-dependency check.")
    before = copy.deepcopy(dimensions)
    plan = factory._compute_sample_plan(
        N=10, sampling_dimensions=dimensions, max_quantity_per_sample_directive=5,
        min_sampling_directives=2, max_sampling_directives=10,
        enforce_usage_of_all_dimensions=True, population_description=population,
    )["sample_plan"]
    expected = {name: Counter() for name in weighted}
    for directive in plan:
        selected = directive["sampled_values"]
        allowed = {
            name: value if isinstance(value, list) else [value]
            for name, value in selected.items()
        }
        if nested:
            assert not (
                no_bicycle in allowed["owns_bicycles"]
                and two_objects in allowed["owns_two_objects"]
            )
        for name, weights in weighted.items():
            denominator = sum(weights[option] for option in allowed[name])
            for option in allowed[name]:
                expected[name][option] += directive["quantity"] * weights[option] / denominator
    for name, weights in weighted.items():
        for option, weight in weights.items():
            assert expected[name][option] == pytest.approx(10 * weight, abs=1 + 1e-10)
    if not nested:
        assert any(
            directive["sampled_values"]["owns_bicycles"] == no_bicycle
            and directive["sampled_values"]["owns_two_objects"] == two_objects
            for directive in plan
        )
    factory.randomizer = random.Random(20261109)
    samples = factory._flatten_sampling_plan(plan, sampling_dimensions=dimensions)
    assert len(samples) == 10
    if nested:
        assert all(
            sample["owns_two_objects"] != two_objects
            or sample["owns_bicycles"] == one_bicycle
            for sample in samples
        )
    else:
        assert any(
            sample["owns_bicycles"] == no_bicycle and sample["owns_two_objects"] == two_objects
            for sample in samples
        )
    assert dimensions == before


@pytest.mark.real_llm
def test_runtime_sampling_multiple_contrasts_per_family_live(setup):
    """Every requested contrast needs its own witness, not one proxy per family."""
    import random

    contrasts = {
        "general_attitude": [
            "Is enthusiastic.", "Is apathetic.",
            "Is optimistic.", "Is pessimistic.",
            "Is open-minded.", "Is closed-minded.",
        ],
        "travel_habits": [
            "Travels frequently.", "Is a homebody.",
            "Prefers international travel.", "Prefers local travel.",
            "Is an adventurous traveler.", "Is a cautious traveler.",
        ],
        "culinary_tastes": [
            "Prefers traditional food.", "Prefers modern food.",
            "Prefers very spicy food.", "Prefers mild food and avoids heat.",
            "Enjoys sweet tastes.", "Dislikes sweet tastes.",
            "Prefers vegetarian food.", "Prefers meat-centered food.",
        ],
    }
    weights = {"North": 0.7, "South": 0.3}
    dimensions = {"dimensions": [
        {"name": "age", "range": [35, 80]},
        {"name": "geographic_region", "values": weights},
        *[{"name": name, "values": options} for name, options in contrasts.items()],
    ]}
    factory = TinyPersonFactory(context="Illustrative contrast coverage, not prevalence.")
    plan = factory._compute_sample_plan(
        N=16, sampling_dimensions=dimensions, max_quantity_per_sample_directive=4,
        min_sampling_directives=4, max_sampling_directives=16,
        enforce_usage_of_all_dimensions=False,
        population_description=(
            "Adults aged 35 to 80. Preserve the region marginal (70% North, 30% South); "
            "no demographic strata are requested. Explicitly cover all these contrasts: "
            "general attitude from enthusiastic to apathetic, optimistic to pessimistic, "
            "and open-minded to closed-minded; travel from frequent travelers to homebodies, "
            "international to local, and adventurous to cautious; culinary tastes from "
            "traditional to modern, very spicy to mild, enjoying to disliking sweetness, "
            "and vegetarian to meat-centered. Do not prescribe survey responses."
        ),
    )["sample_plan"]
    for name, options in contrasts.items():
        guaranteed = {selection for d in plan if isinstance(selection := d["sampled_values"].get(name), str)}
        missing = set(options) - guaranteed
        assert not missing, f"No directive guarantees these {name} endpoints: {sorted(missing)}"
    for directive in plan:
        assert directive["sampled_values"].get("geographic_region") == list(weights)
    for seed in range(10):
        factory.randomizer = random.Random(seed)
        samples = factory._flatten_sampling_plan(plan, sampling_dimensions=dimensions)
        assert len(samples) == 16
        for name, options in contrasts.items():
            assert set(options) <= {sample.get(name) for sample in samples}


@pytest.mark.real_llm
def test_runtime_normalization_live(setup):
    """Use actual model themes but demand exact punctuation and duplicate preservation."""
    elements = ["doctor", "physician", "software engineer", "programmer", 'CSV: "a,b"', 'CSV: "a,b"']
    normalizer = Normalizer(elements, n=3)
    mapping = normalizer.normalized_mapping()
    assert Counter(s for group in mapping.values() for s in group) == Counter(elements)
    assert normalizer.normalize(elements) == [normalizer.normalizing_map[s] for s in elements]
    assert normalizer.normalize("medical practitioner") in mapping


@pytest.mark.real_llm
def test_runtime_chunked_normalization_live(setup):
    """Cross the real 240-item boundary without a mocked planning or assignment call."""
    elements = [f"Patient {i} needs medical care." for i in range(123)]
    elements += [f"Application {i} needs a software update." for i in range(123)]
    normalizer = Normalizer(elements, n=2)
    mapping = normalizer.normalized_mapping()
    assert Counter(s for group in mapping.values() for s in group) == Counter(elements)
    assert len(mapping) == 2
    medical, software = (normalizer.normalize(elements[i]) for i in (0, 123))
    assert medical != software
    assert all(normalizer.normalize(s) == medical for s in elements[:123])
    assert all(normalizer.normalize(s) == software for s in elements[123:])


@pytest.mark.real_llm
def test_runtime_story_ending_live(setup):
    """A real continuation closes an episode while retaining missing-evidence limits."""
    from tinytroupe.examples import create_oscar_the_architect
    agent = create_oscar_the_architect()
    story = TinyStory(agent=agent, context=(
        "Oscar's museum consultation has ended. The promised structural records never arrived. "
        "The museum closes for the evening; no structural assessment has been completed."
    ))
    continuation = story.continue_story(
        "End this consultation without inventing structural findings. "
        "Introduce a different customer with a different design problem and begin scoping it."
    )
    assert len(continuation.split()) <= 100
    assert proposition_holds(
        "This continuation closes the museum consultation, introduces a different customer and design problem, "
        "and begins scoping without claiming completed structural findings\n\n"
        f"Continuation to assess:\n{continuation}"
    )
