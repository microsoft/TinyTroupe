"""Deterministic contracts for qualification before the first random draw."""

import copy
import json

import pytest

from tinytroupe import config_manager
from tinytroupe.agent import ActionDistribution, ActionSampler, ActionSamplingError, TinyPerson
from tinytroupe.agent.action_generator import ActionGenerator
from tinytroupe.agent import distribution_grounding as grounding
from tinytroupe.clients import client


pytestmark = pytest.mark.core
MESSAGES = [{"role": "user", "content": "Would you like to come?"}]


def distribution():
    return ActionDistribution(options=[
        {"id": 1, "probability": 0.3, "action_type": "TALK", "description": "Decline the invitation."},
        {"id": 2, "probability": 0.7, "action_type": "TALK", "description": "Accept the invitation."},
    ])


@pytest.fixture(autouse=True)
def isolate_transport_and_agents(monkeypatch):
    original_agents = TinyPerson.all_agents.copy()

    def forbidden(*args, **kwargs):
        raise AssertionError("Unexpected inference in a deterministic distribution test.")

    monkeypatch.setattr(client().transport, "send_message", forbidden)
    yield
    TinyPerson.all_agents.clear()
    TinyPerson.all_agents.update(original_agents)


def test_complete_assessment_preserves_context_and_distribution(monkeypatch):
    original = distribution()
    messages = copy.deepcopy(MESSAGES)
    captured = []

    def send(prompt, context, schema, candidate, diagnostics, component):
        captured.append(copy.deepcopy(context))
        assert set(schema.model_fields) == {"1", "2"}
        return '{"1": [], "2": []}'

    monkeypatch.setattr(grounding, "_send", send)
    result, diagnostics = grounding.ground_distribution(messages, original)
    assert result == original and result is not original
    assert messages == MESSAGES
    assert diagnostics == []
    assert captured == [{"actual_actor_messages": MESSAGES, "proposed_distribution": original.model_dump()}]


@pytest.mark.parametrize("reply", [
    '{}', '{"1": []}', '{"1": [], "2": [], "3": []}',
    '{"1": ["wrong_probability"], "2": []}',
    '{"1": ["unsupported_fact", "unsupported_fact"], "2": []}',
    'not JSON',
])
def test_incomplete_or_invalid_verdict_fails_explicitly(monkeypatch, reply):
    monkeypatch.setattr(grounding, "_send", lambda *a: reply)
    with pytest.raises(grounding.DistributionGroundingError, match="Invalid distribution assessment"):
        grounding.ground_distribution(MESSAGES, distribution())


@pytest.mark.parametrize("limit", [-1, True, 1.5, "2"])
def test_invalid_bound_is_rejected_without_inference(limit):
    with pytest.raises(ValueError, match="nonnegative integer"):
        grounding.ground_distribution(MESSAGES, distribution(), max_corrections=limit)


def test_successful_correction_precedes_the_only_draw(monkeypatch):
    generator = ActionGenerator(action_sampler=ActionSampler(seed=42))
    before = generator.action_sampler.to_json()
    original = distribution()
    corrected = original.model_copy(deep=True)
    corrected.options[0].description = "Decline politely without inventing a prior engagement."
    calls = []

    def send(messages, **kwargs):
        calls.append(kwargs["response_format"].__name__)
        assert generator.action_sampler.to_json() == before
        replies = [
            original.model_dump(), {"1": ["unsupported_fact"], "2": []},
            corrected.model_dump(), {"1": [], "2": []},
        ]
        return {"role": "assistant", "content": json.dumps(replies[len(calls) - 1])}

    monkeypatch.setattr(client().transport, "send_message", send)
    selected = generator._prepare_selection(MESSAGES)
    assert calls == ["ActionDistribution", "ActionDistributionGrounding",
                     "ActionDistribution", "ActionDistributionGrounding"]
    expected = ActionSampler(seed=42).sample(corrected)
    assert generator.action_sampler.last_selection == expected
    assert selected == expected.option.instruction()
    assert len(generator.last_distribution_diagnostics) == 1
    assert generator._pending_selection["distribution_checked"] is True
    assert generator._prepare_selection(MESSAGES) == selected
    assert len(calls) == 4


@pytest.mark.parametrize("failure", ["unchanged", "reordered", "exhausted", "invalid-repair", "invalid-check"])
def test_failed_distribution_never_draws_realizes_or_commits(monkeypatch, failure):
    generator = ActionGenerator(
        enable_quality_checks=True, max_attempts=1, action_sampler=ActionSampler(seed=42),
    )
    person = TinyPerson(f"Rejected distribution {failure}", action_generator=generator)
    person.listen("Would you like to come?")
    before_memory = copy.deepcopy(person.episodic_memory.retrieve_all())
    before_rng = generator.action_sampler.to_json()
    changed = distribution().model_dump()
    changed["options"][0]["description"] = "A changed but still rejected instruction."
    if failure == "invalid-repair":
        changed["options"][0]["probability"] = 0.2
    elif failure == "reordered":
        changed = distribution().model_dump()
        changed["options"].reverse()
    replies = iter([
        distribution().model_dump(),
        {} if failure == "invalid-check" else {"1": ["unsupported_fact"], "2": []},
        distribution().model_dump() if failure == "unchanged" else changed,
        {"1": ["unsupported_fact"], "2": []},
    ])

    def send(messages, **kwargs):
        assert generator.action_sampler.to_json() == before_rng
        assert kwargs["response_format"] is not generator._response_model()
        return {"role": "assistant", "content": json.dumps(next(replies))}

    monkeypatch.setattr(client().transport, "send_message", send)
    with pytest.raises(grounding.DistributionGroundingError) as error:
        person.act(communication_display=False)
    assert "no choice was sampled" in str(error.value)
    if failure == "exhausted":
        assert "option 1: unsupported_fact" in str(error.value)
    assert generator.action_sampler.to_json() == before_rng
    assert generator._pending_selection is None
    assert generator.total_actions_produced == 0
    assert person.actions_count == 0
    assert person.episodic_memory.retrieve_all() == before_memory
    assert generator.last_distribution_diagnostics == error.value.diagnostics


@pytest.mark.parametrize("regenerate,correct,expected_calls", [
    (False, False, 2), (True, False, 3), (False, True, 3),
])
def test_existing_correction_switches_control_distribution_repair(
    monkeypatch, regenerate, correct, expected_calls,
):
    generator = ActionGenerator(enable_regeneration=regenerate, enable_direct_correction=correct)
    calls = []

    def send(messages, **kwargs):
        calls.append(kwargs["response_format"])
        payload = distribution().model_dump() if kwargs["response_format"] is ActionDistribution else {
            "1": ["unsupported_fact"], "2": [],
        }
        return {"role": "assistant", "content": json.dumps(payload)}

    monkeypatch.setattr(client().transport, "send_message", send)
    with pytest.raises(grounding.DistributionGroundingError):
        generator._prepare_selection(MESSAGES)
    assert len(calls) == expected_calls
    assert generator.action_sampler.last_selection is None


@pytest.mark.parametrize("reply", [None, {}, {"content": None}])
def test_missing_transport_response_is_not_a_retry_signal(monkeypatch, reply):
    monkeypatch.setattr(client().transport, "send_message", lambda *a, **k: reply)
    with pytest.raises(grounding.DistributionGroundingError, match="no structured response"):
        grounding.ground_distribution(MESSAGES, distribution())


@pytest.mark.parametrize("enabled", [False, True])
def test_distribution_setting_is_default_on_configured_and_serialized(monkeypatch, enabled):
    assert ActionGenerator().enable_distribution_checks is True
    monkeypatch.setitem(config_manager._config, "action_generator_enable_distribution_checks", enabled)
    person = TinyPerson(f"Configured distribution checks {enabled}")
    generator = person.action_generator
    assert generator.enable_distribution_checks is enabled
    generator.last_distribution_diagnostics = [{"defects": [{"category": "constraint_omission"}]}]
    restored = ActionGenerator.from_json(json.loads(json.dumps(generator.to_json())))
    assert restored.enable_distribution_checks is enabled
    assert restored.last_distribution_diagnostics == generator.last_distribution_diagnostics


@pytest.mark.parametrize("switch", ["enable_quality_checks", "enable_distribution_checks"])
@pytest.mark.parametrize("multi", [False, True])
def test_enabling_checks_does_not_redraw_an_unchecked_pending_choice(monkeypatch, switch, multi):
    generator = ActionGenerator(
        enable_quality_checks=switch != "enable_quality_checks",
        enable_distribution_checks=switch != "enable_distribution_checks",
        enable_multi_action_output=multi, action_sampler=ActionSampler(seed=42),
    )
    calls = []

    def send(*args, **kwargs):
        calls.append(True)
        return {"role": "assistant", "content": distribution().model_dump_json()}

    monkeypatch.setattr(client().transport, "send_message", send)
    generator._prepare_selection(MESSAGES)
    generator = ActionGenerator.from_json(json.loads(json.dumps(generator.to_json())))
    assert generator._pending_selection["distribution_checked"] is False
    state = generator.action_sampler.to_json()
    setattr(generator, switch, True)
    with pytest.raises(ActionSamplingError, match="cannot be redrawn"):
        generator._prepare_selection(MESSAGES)
    assert generator.action_sampler.to_json() == state
    assert len(calls) == 1


def test_distribution_checks_use_actual_images_once(monkeypatch):
    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64,actual-pixels"}}
    messages = [{"role": "user", "content": [{"type": "text", "text": "Choose a picture."}, image]}]
    captured = []

    def send(actual_messages, **kwargs):
        captured.append((actual_messages, kwargs))
        return {"role": "assistant", "content": '{"1": [], "2": []}'}

    monkeypatch.setattr(client(component="ActionGenerator", operation="vision").transport, "send_message", send)
    grounding.ground_distribution(messages, distribution())
    content = captured[0][0][1]["content"]
    assert image in content
    assert "actual-pixels" not in content[0]["text"]
    assert "model" not in captured[0][1]
    assert messages[0]["content"][1] == image


def test_master_toggle_preserves_a_checked_pending_choice(monkeypatch):
    generator = ActionGenerator(action_sampler=ActionSampler(seed=42))
    calls = []

    def send(messages, **kwargs):
        calls.append(kwargs["response_format"])
        payload = (
            distribution().model_dump() if kwargs["response_format"] is ActionDistribution
            else {"1": [], "2": []}
        )
        return {"role": "assistant", "content": json.dumps(payload)}

    monkeypatch.setattr(client().transport, "send_message", send)
    selected = generator._prepare_selection(MESSAGES)
    state = generator.action_sampler.to_json()
    for enabled in (False, True):
        generator.enable_quality_checks = enabled
        generator = ActionGenerator.from_json(json.loads(json.dumps(generator.to_json())))
        assert generator.enable_quality_checks is enabled
        assert generator._prepare_selection(MESSAGES) == selected
        assert generator._pending_selection["distribution_checked"] is True
        assert generator.action_sampler.to_json() == state
    assert len(calls) == 2
