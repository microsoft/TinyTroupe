"""Deterministic contracts for private choice, realization, and committed memory."""

import copy
import json
import random
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from tinytroupe import config_manager
from tinytroupe.agent import (
    ActionDistribution, ActionSampler, ActionSamplingError, CustomMentalFaculty, TinyPerson,
)
from tinytroupe.agent.action_generator import ActionGenerator
from tinytroupe.agent import turn_grounding
from tinytroupe.clients import client


pytestmark = pytest.mark.core
MESSAGES = [{"role": "user", "content": "Would you like to come?"}]


@pytest.fixture(autouse=True)
def isolate_inference_and_agents(monkeypatch):
    """No synthetic boundary test may accidentally request real inference."""
    original_agents = TinyPerson.all_agents.copy()

    def forbidden(*args, **kwargs):
        raise AssertionError("Unexpected inference in a deterministic sampler test.")

    monkeypatch.setattr(client().transport, "send_message", forbidden)
    yield
    TinyPerson.all_agents.clear()
    TinyPerson.all_agents.update(original_agents)


def distribution(primary="TALK"):
    return ActionDistribution(options=[
        {"id": 1, "probability": 0.25, "action_type": primary,
         "description": "Politely decline the invitation."},
        {"id": 2, "probability": 0.75, "action_type": primary,
         "description": "Accept the invitation."},
    ])


def turn(generator, text="No, thank you.", primary="TALK"):
    result = {
        "cognitive_state": {
            "goals": "Wait.", "context": ["I declined the invitation."],
            "attention": "The conversation.", "emotions": "Calm.",
        },
    }
    action = {"type": primary, "content": text, "target": ""}
    if generator.enable_multi_action_output:
        result["actions"] = [action, {"type": "DONE", "content": "", "target": ""}]
    else:
        result["action"] = action
    if generator.enable_reasoning_step:
        result["reasoning"] = "The invitation is present in the current request."
    return result


def actor():
    return SimpleNamespace(name="Sampler respondent", _mental_state={"goals": "Answer the invitation."})


def transport(monkeypatch, generator, responses=None):
    """Exercise native dispatch with deterministic responses, including the checker."""
    seen = []
    responses = iter(responses if responses is not None else [turn(generator)])

    def send(messages, **kwargs):
        seen.append((copy.deepcopy(messages), kwargs))
        schema = kwargs["response_format"]
        if schema is ActionDistribution:
            content = distribution().model_dump()
        elif schema is generator._response_model():
            content = next(responses)
        else:
            content = {pointer: [] for pointer in schema.model_fields}
        return {"role": "assistant", "content": json.dumps(content)}

    monkeypatch.setattr(client().transport, "send_message", send)
    return seen


@pytest.mark.parametrize("field,value", [
    ("id", True), ("id", 1.5), ("id", 0), ("id", 2),
    ("probability", True), ("probability", "0.25"), ("probability", -0.1),
    ("probability", 1.1), ("probability", float("nan")), ("probability", float("inf")),
    ("probability", 0.24), ("action_type", ""), ("action_type", " "),
    ("description", ""), ("description", " "), ("content", "Actually spoken text."),
])
def test_invalid_options_fail_without_a_draw(field, value):
    sampler = ActionSampler(seed=42)
    state = sampler.to_json()
    payload = distribution().model_dump()
    payload["options"][0][field] = value
    with pytest.raises(ValidationError):
        sampler.sample(ActionDistribution.model_validate(payload))
    assert sampler.to_json() == state


def test_empty_and_duplicate_alternatives_are_rejected():
    with pytest.raises(ValidationError):
        ActionDistribution(options=[])
    payload = distribution().model_dump()
    payload["options"][1]["description"] = payload["options"][0]["description"]
    with pytest.raises(ValidationError, match="Duplicate"):
        ActionDistribution.model_validate(payload)


@pytest.mark.parametrize("draw,expected", [(0.0, 1), (0.249, 1), (0.25, 2), (0.999999, 2)])
def test_inverse_cdf_boundaries_and_stable_id_order(monkeypatch, draw, expected):
    sampler = ActionSampler(seed=42)
    monkeypatch.setattr(sampler._random, "random", lambda: draw)
    options = distribution().model_dump()["options"]
    result = sampler.sample(ActionDistribution(options=list(reversed(options))))
    assert result.selected_id == expected
    assert result.draw == draw
    assert result.option.id == expected
    result.distribution.options[0].description = "Caller mutation."
    assert sampler.last_selection.distribution.options[0].description != "Caller mutation."


def test_zero_mass_and_genuine_point_mass_are_allowed(monkeypatch):
    sampler = ActionSampler(seed=1)
    monkeypatch.setattr(sampler._random, "random", lambda: 0.0)
    payload = distribution().model_dump()
    payload["options"][0]["probability"] = 0.0
    payload["options"][1]["probability"] = 1.0
    assert sampler.sample(ActionDistribution.model_validate(payload)).selected_id == 2
    payload["options"] = [payload["options"][1]]
    payload["options"][0]["id"] = 1
    assert sampler.sample(ActionDistribution.model_validate(payload)).selected_id == 1


def test_seed_reproduction_independence_and_json_rng_position():
    sampler = ActionSampler(seed=42)
    assert sampler.sample(distribution()).draw == random.Random(42).random()
    saved = json.loads(json.dumps(sampler.to_json()))
    restored = ActionSampler.from_json(saved)
    expected = [sampler.sample(distribution()).model_dump() for _ in range(10)]
    assert [restored.sample(distribution()).model_dump() for _ in range(10)] == expected
    first = ActionSampler(seed=42, stream_id="Alice")
    second = ActionSampler(seed=42, stream_id="Bob")
    repeat = ActionSampler(seed=42, stream_id="Alice")
    assert first.sample(distribution()).draw == repeat.sample(distribution()).draw
    assert second.sample(distribution()).draw != first.last_selection.draw
    assert first._random is not second._random


@pytest.mark.parametrize("seed", [True, "42", 1.5])
def test_invalid_seed_is_explicit(seed):
    with pytest.raises(ValueError, match="seed"):
        ActionSampler(seed=seed)


def test_sampling_is_default_on_and_configured_streams_are_agent_local(monkeypatch):
    monkeypatch.setitem(config_manager._config, "action_generator_sampling_seed", 42)
    first = TinyPerson("Sampling Alice")
    second = TinyPerson("Sampling Bob")
    assert first.action_generator.enable_action_sampling is True
    assert ActionGenerator().enable_action_sampling is True
    assert first.action_generator.action_sampler.seed == 42
    assert first.action_generator.action_sampler.stream_id == first.name
    assert first.action_generator.action_sampler._random is not second.action_generator.action_sampler._random
    monkeypatch.setitem(config_manager._config, "action_generator_enable_action_sampling", False)
    assert TinyPerson("Sampling disabled").action_generator.enable_action_sampling is False


@pytest.mark.parametrize("grounding", [False, True])
@pytest.mark.parametrize("verification", [False, True])
@pytest.mark.parametrize("distribution_checks", [False, True])
@pytest.mark.parametrize("reasoning", [False, True])
@pytest.mark.parametrize("multi", [False, True])
def test_two_output_types_use_separate_schemas_and_private_context(
    monkeypatch, grounding, verification, distribution_checks, reasoning, multi,
):
    generator = ActionGenerator(
        enable_quality_checks=verification, enable_grounding_checks=grounding,
        enable_distribution_checks=distribution_checks,
        enable_quality_check_for_persona_adherence=False,
        enable_quality_check_for_selfconsistency=False,
        enable_quality_check_for_fluency=False,
        enable_reasoning_step=reasoning, enable_multi_action_output=multi,
        action_sampler=ActionSampler(seed=1),
    )
    seen = transport(monkeypatch, generator)
    messages = [{"role": "user", "content": "Would you like to come?"}]
    original = copy.deepcopy(messages)
    actions, _, content, feedback = generator.generate_next_actions(actor(), messages)
    assert messages == original
    assert content == turn(generator)
    assert actions[0]["type"] == "TALK"
    assert feedback == []
    check_distribution = verification and distribution_checks
    assert len(seen) == 2 + int(check_distribution) + int(verification)
    assert seen[0][1]["response_format"] is ActionDistribution
    if check_distribution:
        assert seen[1][1]["response_format"].__name__ == "ActionDistributionGrounding"
    realization_index = 1 + int(check_distribution)
    assert seen[realization_index][1]["response_format"] is generator._response_model()
    realization = seen[realization_index][0][-1]["content"]
    assert "Politely decline the invitation." in realization
    assert "Accept the invitation." not in realization
    assert '"probability":' not in realization
    if verification:
        context = json.loads(seen[-1][0][1]["content"])["grounding_context"]
        assert context["selected_action_option"]["id"] == 1
        assert context["grounding_checks_enabled"] is grounding
    assert generator.total_actions_produced == 1
    assert generator._pending_selection is not None  # Generation alone is not commitment.
    assert generator._pending_selection["distribution_checked"] is check_distribution


def test_explicit_sampling_opt_out_preserves_direct_generation(monkeypatch):
    generator = ActionGenerator(
        enable_quality_checks=False, enable_grounding_checks=False, enable_action_sampling=False,
    )
    seen = transport(monkeypatch, generator)
    before = generator.action_sampler.to_json()
    assert generator.generate_next_actions(actor(), MESSAGES)[2] == turn(generator)
    assert len(seen) == 1
    assert seen[0][1]["response_format"] is generator._response_model()
    assert generator.action_sampler.to_json() == before


@pytest.mark.parametrize("verification", [False, True])
@pytest.mark.parametrize("grounding", [False, True])
def test_unsampled_generation_only_runs_enabled_turn_checks(monkeypatch, verification, grounding):
    generator = ActionGenerator(
        enable_action_sampling=False, enable_quality_checks=verification,
        enable_grounding_checks=grounding,
        enable_quality_check_for_persona_adherence=False,
        enable_quality_check_for_selfconsistency=False,
        enable_quality_check_for_fluency=False,
    )
    seen = transport(monkeypatch, generator)
    assert generator.generate_next_actions(actor(), MESSAGES)[2] == turn(generator)
    assert len(seen) == 1 + int(verification and grounding)
    assert seen[0][1]["response_format"] is generator._response_model()
    assert generator._pending_selection is None


def test_disabled_verification_does_not_claim_to_check_semantic_agreement(monkeypatch):
    generator = ActionGenerator(enable_quality_checks=False, action_sampler=ActionSampler(seed=1))
    seen = transport(monkeypatch, generator, [turn(generator, text="Yes, thank you.")])
    actions, _, _, feedback = generator.generate_next_actions(actor(), MESSAGES)
    assert generator.action_sampler.last_selection.option.id == 1  # Decline.
    assert actions[0]["content"] == "Yes, thank you."
    assert feedback == []
    assert len(seen) == 2
    assert generator.last_distribution_diagnostics == []
    assert generator._pending_selection["distribution_checked"] is False


@pytest.mark.parametrize("sampling", [False, True])
@pytest.mark.parametrize("multi", [False, True])
@pytest.mark.parametrize("defect", ["missing_state", "wrong_type", "extra_field"])
def test_unchecked_turns_still_require_the_complete_schema(monkeypatch, sampling, multi, defect):
    generator = ActionGenerator(
        enable_quality_checks=False, enable_action_sampling=sampling,
        enable_multi_action_output=multi,
    )
    invalid = turn(generator)
    if defect == "missing_state":
        del invalid["cognitive_state"]
    elif defect == "wrong_type":
        invalid["cognitive_state"]["attention"] = 42
    else:
        invalid["unexpected"] = "Not part of the actor schema."
    seen = transport(monkeypatch, generator, [invalid])
    with pytest.raises(ValueError):
        generator.generate_next_actions(actor(), MESSAGES)
    assert len(seen) == 1 + int(sampling)


def test_unchecked_distribution_still_requires_valid_probabilities(monkeypatch):
    generator = ActionGenerator(enable_quality_checks=False)
    before = generator.action_sampler.to_json()
    invalid = distribution().model_dump()
    invalid["options"][0]["probability"] = 0.24
    monkeypatch.setattr(client().transport, "send_message", lambda *a, **k: {
        "role": "assistant", "content": json.dumps(invalid),
    })
    with pytest.raises(ActionSamplingError, match="no choice was sampled"):
        generator.generate_next_actions(actor(), MESSAGES)
    assert generator.action_sampler.to_json() == before
    assert generator._pending_selection is None
    assert generator.total_actions_produced == 0


@pytest.mark.parametrize("verification", [False, True])
def test_multimodal_context_reaches_proposal_and_realization(monkeypatch, verification):
    generator = ActionGenerator(
        enable_quality_checks=verification, action_sampler=ActionSampler(seed=1),
        enable_quality_check_for_persona_adherence=False,
        enable_quality_check_for_selfconsistency=False,
        enable_quality_check_for_fluency=False,
    )
    seen = transport(monkeypatch, generator)
    image = {"type": "image_url", "image_url": {"url": "https://example.invalid/image.png"}}
    messages = [{"role": "user", "content": [{"type": "text", "text": "The invitation."}, image]}]
    generator.generate_next_actions(actor(), messages)
    for request, kwargs in (seen[0], seen[2 if verification else 1]):
        assert request[0] == messages[0]
        assert "model" not in kwargs  # The selected vision profile supplies it.
        assert kwargs["dedent_messages"] is False
    assert len(seen) == (4 if verification else 2)
    if verification:
        assert image in seen[1][0][1]["content"]
        assert image in seen[3][0][1]["content"]


@pytest.mark.parametrize("has_image", [True, False])
def test_actor_and_reviewer_have_independent_operation_profiles(monkeypatch, has_image):
    """Exercise native proposal, distribution check, realization and turn check."""
    from tinytroupe.clients.openai_client import OpenAIClient
    from tinytroupe.model_profiles import ModelProfile, capture_model_use

    operation = "vision" if has_image else "text"
    settings = config_manager.resolve_model().settings
    for name in ("actor-test", "review-test"):
        monkeypatch.setitem(config_manager.profiles.definitions, name, ModelProfile(
            name, {**settings, "api_type": "openai", "model": name},
        ))
    generator = ActionGenerator(
        model_profiles={operation: "review-test"}, action_sampler=ActionSampler(seed=1),
        enable_quality_check_for_persona_adherence=False,
        enable_quality_check_for_selfconsistency=False, enable_quality_check_for_fluency=False,
    )
    person = TinyPerson("Profile routing respondent", action_generator=generator,
                        model_profiles={operation: "actor-test"})
    calls = []

    def send(self, messages, response_format, **params):
        calls.append(config_manager.get("model"))
        assert "model" not in params
        if response_format is ActionDistribution:
            content = distribution().model_dump()
        elif response_format is generator._response_model():
            content = turn(generator)
        else:
            content = {pointer: [] for pointer in response_format.model_fields}
        return {"role": "assistant", "content": json.dumps(content)}

    monkeypatch.setattr(OpenAIClient, "send_message", send)
    parts = [{"type": "text", "text": "An invitation."}]
    if has_image:
        parts.append({"type": "image_url", "image_url": {"url": "https://example.invalid/invitation"}})
    with capture_model_use() as used:
        generator.generate_next_actions(person, [{"role": "user", "content": parts}])
        assert {(r["component"], r["operation"], r["profile"]) for r in used()} == {
            ("TinyPerson", operation, "actor-test"), ("ActionGenerator", operation, "review-test"),
        }
    assert calls == ["actor-test", "review-test", "actor-test", "review-test"]


def test_malformed_realizations_retry_without_redrawing_or_committing_technical_data(monkeypatch):
    generator = ActionGenerator(enable_quality_checks=False, action_sampler=ActionSampler(seed=1))
    invalid = turn(generator)
    invalid["actions"].pop()
    seen = transport(monkeypatch, generator, [invalid, turn(generator)])
    invalidations = []
    monkeypatch.setattr(client(), "invalidate_last_cache_entry", lambda: invalidations.append(True))
    person = TinyPerson("Sampling retry boundary", action_generator=generator)
    dispatched = []
    faculty = CustomMentalFaculty("Observe committed actions")
    monkeypatch.setattr(faculty, "process_action", lambda agent, action: dispatched.append(action))
    person._mental_faculties = [faculty]
    person.listen("Would you like to come?")
    actions = person.act(return_actions=True, communication_display=False)
    assert len(invalidations) == 1
    assert sum(kwargs["response_format"] is ActionDistribution for _, kwargs in seen) == 1
    assert generator.action_sampler.last_selection.draw == random.Random(1).random()
    assert generator._pending_selection is None
    assert [event["action"]["type"] for event in actions] == ["TALK", "DONE"]
    assert dispatched == [event["action"] for event in actions]
    memories = person.episodic_memory.retrieve_all()
    for event in memories:
        if event["type"] == "action":
            assert set(event["content"]) <= {"action", "cognitive_state"}
    for value in (memories, person._mental_state, person._actions_buffer, person.current_messages):
        serialized = json.dumps(value)
        assert "Politely decline the invitation." not in serialized
        assert "selected_id" not in serialized
        assert '"probability"' not in serialized


def test_quality_regeneration_cannot_replace_the_selected_choice(monkeypatch):
    generator = ActionGenerator(max_attempts=1, action_sampler=ActionSampler(seed=1))
    seen = transport(monkeypatch, generator, [turn(generator), turn(generator, text="No, thanks.")])
    results = iter([(False, 1, "Be less formulaic."), (True, 9, "")])
    monkeypatch.setattr(generator, "_check_action_quality", lambda *a, **k: next(results))
    generator.generate_next_actions(actor(), [{"role": "user", "content": "An invitation."}])
    assert len(seen) == 5
    retry = "\n".join(message["content"] for message in seen[3][0])
    assert "Politely decline the invitation." in retry
    assert "Do not switch judgments" in retry
    assert "COMPLETELY NEW and DIFFERENT" not in retry
    assert "Accept the invitation." not in retry
    assert generator.action_sampler.last_selection.draw == random.Random(1).random()


@pytest.mark.parametrize("grounding", [False, True])
def test_semantic_selection_mismatch_is_repaired_without_redrawing(monkeypatch, grounding):
    generator = ActionGenerator(
        enable_quality_checks=True, enable_grounding_checks=grounding,
        enable_quality_check_for_persona_adherence=False,
        enable_quality_check_for_selfconsistency=False,
        enable_quality_check_for_fluency=False,
        action_sampler=ActionSampler(seed=1),
    )
    transport(monkeypatch, generator, [turn(generator, text="Yes, thank you.")])
    reports = []

    def check(prompt, context, schema, component):
        reports.append(copy.deepcopy(context))
        assert context["grounding_context"]["selected_action_option"]["id"] == 1
        if prompt == "turn_repair.mustache":
            return json.dumps({"/actions/0/content": "No, thank you."})
        result = {pointer: [] for pointer in schema.model_fields}
        if context["complete_proposed_turn"]["actions"][0]["content"].startswith("Yes"):
            result["/actions/0/content"] = ["selection_mismatch"]
        return json.dumps(result)

    monkeypatch.setattr(turn_grounding, "_send", check)
    result = generator.generate_next_actions(actor(), MESSAGES)
    assert result[0][0]["content"] == "No, thank you."
    assert len(reports) == 3
    assert generator.action_sampler.last_selection.draw == random.Random(1).random()
    assert len(result[3]) == 1


def test_selection_rejection_never_commits_or_resamples(monkeypatch):
    generator = ActionGenerator(
        enable_quality_checks=True, enable_regeneration=False, enable_direct_correction=False,
        enable_quality_check_for_persona_adherence=False,
        enable_quality_check_for_selfconsistency=False,
        enable_quality_check_for_fluency=False,
        continue_on_failure=True, action_sampler=ActionSampler(seed=1),
    )
    seen = transport(monkeypatch, generator, [turn(generator, text="Yes, please.")])

    def reject(prompt, context, schema, component):
        decisions = {pointer: [] for pointer in schema.model_fields}
        decisions["/actions/0/content"] = ["selection_mismatch"]
        return json.dumps(decisions)

    monkeypatch.setattr(turn_grounding, "_send", reject)
    person = TinyPerson("Sampling rejection boundary", action_generator=generator)
    person.listen("Would you like to come?")
    original = copy.deepcopy(person.episodic_memory.retrieve_all())
    with pytest.raises(turn_grounding.TurnGroundingError):
        person.act(communication_display=False)
    assert person.episodic_memory.retrieve_all() == original
    assert person.actions_count == 0
    assert person._actions_buffer == []
    assert len(seen) == 3
    assert generator._pending_selection["option"]["id"] == 1


def test_missing_primary_action_is_not_a_retry_signal(monkeypatch):
    generator = ActionGenerator(enable_quality_checks=False)
    transport(monkeypatch, generator, [turn(generator, primary="THINK")])
    with pytest.raises(ActionSamplingError, match="primary action"):
        generator.generate_next_actions(actor(), MESSAGES)


@pytest.mark.parametrize("multi", [False, True])
@pytest.mark.parametrize("grounding", [False, True])
def test_sampled_done_allows_private_deliberation_without_a_new_choice(monkeypatch, multi, grounding):
    """Thinking before stopping is not a new public action or a different choice."""
    generator = ActionGenerator(
        enable_multi_action_output=multi, enable_quality_checks=False,
        enable_grounding_checks=grounding, action_sampler=ActionSampler(seed=42),
    )
    selected = ActionDistribution(options=[{
        "id": 1, "probability": 1.0, "action_type": "DONE",
        "description": "End this turn without speaking or using a tool.",
    }])
    thought = turn(generator, primary="THINK", text="There is nothing more to add.")
    ending = turn(generator, primary="DONE", text="")
    replies = iter([thought] if multi else [thought, ending])
    calls = []

    def send(messages, **kwargs):
        schema = kwargs["response_format"]
        calls.append(schema)
        if schema is ActionDistribution:
            result = selected.model_dump()
        elif schema is generator._response_model():
            result = next(replies)
        else:
            result = {pointer: [] for pointer in schema.model_fields}
        return {"role": "assistant", "content": json.dumps(result)}

    monkeypatch.setattr(client().transport, "send_message", send)
    person = TinyPerson(f"Private deliberation before DONE {multi} {grounding}", action_generator=generator)
    person.listen("That concludes our conversation; nothing else is needed.")
    emitted = person.act(return_actions=True, communication_display=False)
    if not multi:
        assert generator._pending_selection is not None
        emitted += person.act(return_actions=True, communication_display=False)
    assert [event["action"]["type"] for event in emitted] == ["THINK", "DONE"]
    assert calls.count(ActionDistribution) == 1
    assert generator.action_sampler.last_selection.draw == random.Random(42).random()
    assert generator._pending_selection is None


@pytest.mark.parametrize("multi", [False, True])
@pytest.mark.parametrize("action_type", ["TALK", "WRITE_DOCUMENT", "REACH_OUT", "CUSTOM_TOOL"])
def test_sampled_done_rejects_public_or_external_activity(multi, action_type):
    """A private supporting thought must not admit speech or side effects."""
    generator = ActionGenerator(enable_multi_action_output=multi)
    selected = {"id": 1, "action_type": "DONE", "description": "End this turn."}
    generator._pending_selection = {"option": selected, "primary_realized": False}
    with pytest.raises(ActionSamplingError, match="primary action"):
        generator._validate_selected_type(turn(generator, primary=action_type), selected)


def test_invalid_technical_response_fails_without_fallback(monkeypatch):
    generator = ActionGenerator(enable_quality_checks=False)
    original = generator.action_sampler.to_json()
    monkeypatch.setattr(client().transport, "send_message", lambda *a, **k: {
        "content": json.dumps(turn(generator)), "role": "assistant",
    })
    with pytest.raises(ActionSamplingError, match="no choice was sampled"):
        generator.generate_next_actions(actor(), MESSAGES)
    assert generator.action_sampler.to_json() == original
    assert generator.total_actions_produced == 0


def test_single_action_turn_keeps_one_choice_until_committed_done(monkeypatch):
    generator = ActionGenerator(
        enable_multi_action_output=False, enable_quality_checks=False,
        action_sampler=ActionSampler(seed=1),
    )
    responses = [
        turn(generator, text="I do not want to go.", primary="THINK"),
        turn(generator),
        turn(generator, text="", primary="DONE"),
    ]
    seen = transport(monkeypatch, generator, responses)
    person = TinyPerson("Single action sampling boundary", action_generator=generator)
    person.listen("Would you like to come?")
    for expected in ["THINK", "TALK", "DONE"]:
        emitted = person.act(return_actions=True, communication_display=False)
        assert emitted[0]["action"]["type"] == expected
    assert sum(kwargs["response_format"] is ActionDistribution for _, kwargs in seen) == 1
    assert generator._pending_selection is None
    assert person.actions_count == 3


@pytest.mark.parametrize("enabled", [False, True])
def test_generator_agent_and_checkpoint_round_trip_sampling_state(enabled):
    generator = ActionGenerator(enable_action_sampling=enabled, action_sampler=ActionSampler(seed=42))
    generator.action_sampler.sample(distribution())
    generator._pending_selection = {
        "request_key": "unfinished", "option": distribution().options[0].instruction(),
        "primary_realized": False,
    }
    person = TinyPerson(f"Serializable sampler {enabled}", action_generator=generator)
    expected = ActionSampler.from_json(json.loads(json.dumps(generator.action_sampler.to_json())))
    serialized = json.loads(json.dumps(person.to_json()))
    TinyPerson.all_agents.pop(person.name)
    restored = TinyPerson.from_json(serialized)
    assert restored.action_generator.enable_action_sampling is enabled
    assert restored.action_generator._pending_selection == generator._pending_selection
    assert restored.action_generator.action_persona_adherence is not generator.action_persona_adherence
    assert restored.action_generator.action_sampler.sample(distribution()).draw == expected.sample(distribution()).draw
    state = json.loads(json.dumps(restored.encode_complete_state()))
    expected_draw = restored.action_generator.action_sampler.sample(distribution()).draw
    restored.decode_complete_state(state)
    assert restored.action_generator.action_sampler.sample(distribution()).draw == expected_draw


def test_custom_primary_actions_are_not_restricted_to_builtin_types():
    sampler = ActionSampler(seed=42)
    selected = sampler.sample(distribution(primary="CUSTOM_TOOL"))
    assert selected.option.action_type == "CUSTOM_TOOL"


def test_seeded_empirical_frequency_follows_the_supplied_weights():
    sampler = ActionSampler(seed=42)
    options = distribution()
    first = sum(sampler.sample(options).selected_id == 1 for _ in range(10000))
    assert 2300 < first < 2700


def test_pending_choice_survives_json_and_malformed_response_retry(monkeypatch):
    generator = ActionGenerator(enable_quality_checks=False, action_sampler=ActionSampler(seed=1))
    invalid = turn(generator)
    invalid["actions"].pop()
    seen = transport(monkeypatch, generator, [invalid, turn(generator)])
    with pytest.raises(KeyError):
        generator.generate_next_actions(actor(), MESSAGES)
    restored = ActionGenerator.from_json(json.loads(json.dumps(generator.to_json())))
    restored.generate_next_actions(actor(), MESSAGES)
    assert sum(kwargs["response_format"] is ActionDistribution for _, kwargs in seen) == 1
    assert restored.action_sampler.last_selection == generator.action_sampler.last_selection
    assert restored._pending_selection == generator._pending_selection


def test_direct_correction_receives_the_fixed_choice(monkeypatch):
    generator = ActionGenerator(
        enable_regeneration=False, enable_direct_correction=True,
        max_attempts=1, action_sampler=ActionSampler(seed=1),
    )
    seen = transport(monkeypatch, generator)
    qualities = iter([(False, 1, "Improve fluency."), (True, 9, "")])
    feedback = []
    monkeypatch.setattr(generator, "_check_action_quality", lambda *a, **k: next(qualities))
    monkeypatch.setattr(
        "tinytroupe.utils.extract_observed_vs_expected_rules",
        lambda value, model_component: feedback.append(value) or "Preserve the refusal.",
    )
    monkeypatch.setattr("tinytroupe.utils.correct_according_to_rule", lambda value, _, model_component: "No, thanks.")
    actions = generator.generate_next_actions(actor(), MESSAGES)[0]
    assert actions[0]["content"] == "No, thanks."
    assert generator.direct_correction_attempts == 1
    assert all("Politely decline the invitation." in value for value in feedback)
    assert sum(kwargs["response_format"] is ActionDistribution for _, kwargs in seen) == 1


@pytest.mark.parametrize("grounding", [False, True])
def test_action_cap_cannot_truncate_a_sampled_turn(monkeypatch, grounding):
    generator = ActionGenerator(
        enable_quality_checks=False, enable_grounding_checks=grounding,
        action_sampler=ActionSampler(seed=1),
    )
    transport(monkeypatch, generator)
    person = TinyPerson("Sampled action cap", action_generator=generator)
    person.listen("Would you like to come?")
    monkeypatch.setattr(TinyPerson, "MAX_ACTIONS_BEFORE_DONE", 1)
    with pytest.raises(turn_grounding.TurnGroundingError, match="refusing partial commitment"):
        person.act(communication_display=False)
    assert person.actions_count == 0
    assert generator._pending_selection["option"]["id"] == 1


def test_custom_actions_are_dispatched_only_after_realization(monkeypatch):
    generator = ActionGenerator(enable_quality_checks=False, action_sampler=ActionSampler(seed=1))
    person = TinyPerson("Sampled custom tool", action_generator=generator)
    performed = []
    faculty = CustomMentalFaculty("Local test tool", actions_configs={
        "CUSTOM_TOOL": {"description": "Perform a local test action.",
                        "function": lambda agent, action: performed.append(action)},
    })
    person.add_mental_faculty(faculty)

    def send(messages, **kwargs):
        schema = kwargs["response_format"]
        if schema is ActionDistribution:
            assert performed == []
            result = distribution(primary="CUSTOM_TOOL").model_dump()
        elif schema is generator._response_model():
            assert performed == []
            result = turn(generator, text="Realized tool argument.", primary="CUSTOM_TOOL")
        else:
            assert performed == []
            result = {pointer: [] for pointer in schema.model_fields}
        return {"role": "assistant", "content": json.dumps(result)}

    monkeypatch.setattr(client().transport, "send_message", send)
    person.listen("Please use the local test tool.")
    person.act(communication_display=False)
    assert performed == [{"type": "CUSTOM_TOOL", "content": "Realized tool argument.", "target": ""}]


def test_simulation_cache_restores_the_rng_after_a_cached_turn(monkeypatch, tmp_path):
    from tinytroupe import control

    monkeypatch.setitem(config_manager._config, "action_generator_sampling_seed", 42)
    first_calls = None
    draws = []
    try:
        for iteration in range(2):
            control.reset()
            TinyPerson.clear_agents()
            control.begin(str(tmp_path / "sampled-turn.cache.json"))
            person = TinyPerson("Cached sampled person")
            generator = person.action_generator
            seen = transport(monkeypatch, generator)
            person.listen("Would you like to come?")
            person.act(communication_display=False)
            draws.append(person.action_generator.action_sampler.sample(distribution()).draw)
            control.end()
            if iteration == 0:
                first_calls = len(seen)
            else:
                assert seen == []
                assert control.cache_hits() > 0
        assert first_calls == 2
        assert draws[0] == draws[1]
    finally:
        control.reset()


def test_persona_only_specifications_use_the_final_name_for_the_rng(monkeypatch):
    monkeypatch.setitem(config_manager._config, "action_generator_sampling_seed", 42)
    specification = {"type": "TinyPerson", "persona": {"name": "Original name", "age": 34}}
    person = TinyPerson.load_specification(specification, new_agent_name="Renamed person")
    assert person.action_generator.action_sampler.stream_id == "Renamed person"
    expected = ActionSampler(seed=42, stream_id="Renamed person")
    assert person.action_generator.action_sampler.sample(distribution()).draw == expected.sample(distribution()).draw


def test_missing_checkpoint_rng_state_is_rejected_explicitly():
    person = TinyPerson("Incomplete sampling checkpoint")
    state = person.encode_complete_state()
    del state["action_generator"]
    with pytest.raises(ValueError, match="fresh simulation cache"):
        person.decode_complete_state(state)


def test_opt_out_clears_an_uncommitted_choice(monkeypatch):
    generator = ActionGenerator(
        enable_quality_checks=False, enable_grounding_checks=False, action_sampler=ActionSampler(seed=1),
    )
    seen = transport(monkeypatch, generator, [turn(generator), turn(generator)])
    generator.generate_next_actions(actor(), MESSAGES)
    selected = generator.action_sampler.to_json()
    generator.enable_action_sampling = False
    generator.generate_next_actions(actor(), MESSAGES)
    assert generator._pending_selection is None
    assert generator.action_sampler.to_json() == selected
    assert len(seen) == 3  # Proposal and realization, then direct generation.


@pytest.mark.parametrize("omitted", ["episodic_memory", "_mental_state"])
def test_partial_specification_does_not_restore_a_choice_without_its_context(omitted):
    person = TinyPerson("Partial sampled specification")
    person.action_generator._pending_selection = {
        "request_key": "unfinished", "option": distribution().options[0].instruction(),
        "primary_realized": False,
    }
    data = person.to_json(suppress=[omitted])
    TinyPerson.all_agents.pop(person.name)
    restored = TinyPerson.from_json(json.loads(json.dumps(data)))
    assert restored.action_generator._pending_selection is None
