"""A model, not an implicit runtime fallback, decides when its turn ends."""

import copy
import json

import pytest

from tinytroupe.agent import TinyPerson
from tinytroupe.agent.action_generator import ActionGenerator
from tinytroupe.clients import client
from testing_utils import setup


pytestmark = pytest.mark.core


@pytest.mark.parametrize("actions", [
    None, {}, [], "DONE", [None], [{"type": "THINK", "content": "I should answer."}],
    [{"type": "DONE"}, {"type": "TALK", "content": "Too late."}],
    [{"type": "DONE"}, {"type": "DONE"}],
])
def test_incomplete_or_invalid_sequence_is_not_silently_finished(actions):
    """Malformed batches fail without mutating the model's original payload."""
    original = copy.deepcopy(actions)
    with pytest.raises(KeyError, match="exactly one final DONE"):
        ActionGenerator._validate_action_sequence(actions)
    assert actions == original


@pytest.mark.parametrize("actions", [
    [{"type": "DONE", "content": "", "target": ""}],
    [{"type": "THINK", "content": "I choose not to answer.", "target": ""},
     {"type": "DONE", "content": "", "target": ""}],
    [{"type": "TALK", "content": "Hello.", "target": ""},
     {"type": "DONE", "content": "", "target": ""}],
])
def test_explicit_completion_preserves_the_choice_not_to_speak(actions):
    """Completion validation does not require public speech or a survey score."""
    original = copy.deepcopy(actions)
    ActionGenerator._validate_action_sequence(actions)
    assert actions == original


def test_generator_boundary_does_not_append_done(monkeypatch):
    """Quality-correction paths cannot reintroduce a synthetic completion."""
    generator = ActionGenerator()
    actions = [{"type": "THINK", "content": "I still need to answer.", "target": ""}]
    content = {"actions": copy.deepcopy(actions)}
    monkeypatch.setattr(
        generator, "generate_next_action",
        lambda agent, messages: (actions, "assistant", content, []),
    )
    with pytest.raises(KeyError, match="exactly one final DONE"):
        generator.generate_next_actions(None, [])
    assert actions == content["actions"]
    assert len(actions) == 1


def test_single_action_mode_keeps_its_contract(monkeypatch):
    """Single-action mode may return a nonterminal action without inventing DONE."""
    generator = ActionGenerator(enable_multi_action_output=False)
    action = {"type": "THINK", "content": "I am thinking.", "target": ""}
    monkeypatch.setattr(
        generator, "generate_next_action",
        lambda agent, messages: (action, "assistant", {"action": action}, []),
    )
    assert generator.generate_next_actions(None, [])[0] == [action]


@pytest.mark.parametrize("enable_reasoning_step", [False, True])
def test_regeneration_requests_consistency_not_contradiction(monkeypatch, setup, enable_reasoning_step):
    """Inspect the actual retry request without fabricating a model response."""
    person = TinyPerson("Regeneration prompt reader")
    person.action_generator.enable_reasoning_step = enable_reasoning_step

    class CapturedInputs(BaseException):
        """Stop at the inference boundary after preserving its request."""

    def capture(messages, **kwargs):
        raise CapturedInputs(copy.deepcopy(messages))

    monkeypatch.setattr(client(component=person).transport, "send_message", capture)
    with pytest.raises(CapturedInputs) as captured:
        person.action_generator._generate_tentative_action(
            person, person.current_messages,
            feedback_from_previous_attempt="Keep previously confirmed facts consistent.",
            previous_tentative_action={"type": "TALK", "content": "A conflicting claim."},
        )

    feedback_messages = [
        message["content"] for message in captured.value.args[0]
        if message["role"] == "user"
        and message["content"].lstrip().startswith("WARNING! TENTATIVE ACTION GENERATION")
    ]
    assert len(feedback_messages) == 1
    feedback = feedback_messages[0]
    assert "it does not contradict the agent's previous actions." in feedback
    assert "it does contradict the agent's previous actions." not in feedback
    assert "Keep previously confirmed facts consistent." in feedback


def test_incomplete_cached_response_exhausts_retries_without_committing(monkeypatch, setup):
    """A persistently incomplete response fails visibly after the existing limit."""
    person = TinyPerson("Incomplete Cached Turn")
    person.action_generator.enable_quality_checks = False
    person.action_generator.enable_action_sampling = False
    response = {
        "role": "assistant",
        "content": json.dumps({
            "actions": [{"type": "THINK", "content": "I should answer.", "target": ""}],
            "cognitive_state": {"goals": "Answer.", "attention": "Question.",
                                "emotions": "Calm.", "context": []},
        }),
    }
    attempts = []
    invalidations = []

    def send(*args, **kwargs):
        attempts.append(True)
        return response

    monkeypatch.setattr(client(component=person).transport, "send_message", send)
    monkeypatch.setattr(client(), "invalidate_last_cache_entry", lambda: invalidations.append(True))
    person.listen("Please answer my question.")
    with pytest.raises(KeyError, match="exactly one final DONE"):
        person.act()
    assert len(attempts) == 5
    assert len(invalidations) == 5
    assert person.actions_count == 0
    assert person._actions_buffer == []
    assert len(json.loads(response["content"])["actions"]) == 1


@pytest.mark.real_llm
def test_incomplete_turn_retries_before_committing_live(monkeypatch, setup):
    """A captured THINK-only failure must not silently end a person's reply."""
    person = TinyPerson("Incomplete Turn Respondent")
    person.define("age", 35)
    person.action_generator.enable_quality_checks = False
    original = person.action_generator._generate_tentative_action
    attempts = []

    def generate(*args, **kwargs):
        attempts.append(True)
        if len(attempts) == 1:
            action = {"type": "THINK", "content": "I should answer their question.", "target": ""}
            return [action], "assistant", {
                "actions": [action],
                "cognitive_state": {"goals": "Answer.", "attention": "Question.",
                                    "emotions": "Calm.", "context": []},
            }
        return original(*args, **kwargs)

    monkeypatch.setattr(person.action_generator, "_generate_tentative_action", generate)
    person.listen("Please say hello to me, then finish your turn.")
    actions = person.act(return_actions=True)
    assert len(attempts) >= 2
    assert actions[-1]["action"]["type"] == "DONE"
    assert any(action["action"]["type"] == "TALK" for action in actions)
    assert all(
        action["action"]["content"] != "I should answer their question."
        for action in actions
    )


@pytest.mark.real_llm
def test_completed_stimulus_is_not_delivered_as_new_again_live(monkeypatch, setup):
    """Observe real action generation without fabricating replies or replayed events."""
    person = TinyPerson("Completed Conversation Respondent")
    person.define("age", 35)
    person.define("style", "Brief, plain English.")
    person.action_generator.enable_quality_checks = False
    generate = person.action_generator.generate_next_actions
    requests = []

    def observe(agent, messages):
        requests.append(copy.deepcopy(messages))
        return generate(agent, messages)

    monkeypatch.setattr(person.action_generator, "generate_next_actions", observe)
    first_question = "Please say hello, then finish your turn."
    person.listen(first_question)
    first = person.act(return_actions=True)
    quiet = person.act(return_actions=True)
    next_question = "Now say goodbye, then finish your turn."
    person.listen(next_question)
    last = person.act(return_actions=True)

    def stimuli(messages):
        return [stimulus["content"] for message in messages
                if message["role"] == "user" and isinstance(message["content"], dict)
                for stimulus in message["content"].get("stimuli", [])]

    assert len(requests) == 3
    assert "Receiving a stimulus does not mean you have answered or acted on it." in requests[2][0]["content"]
    assert stimuli(requests[0]) == [first_question]
    assert stimuli(requests[1]) == []
    assert stimuli(requests[2]) == [next_question]
    assert all(events[-1]["action"]["type"] == "DONE" for events in (first, quiet, last))
    assert any("hello" in event["action"]["content"].lower()
               for event in first if event["action"]["type"] == "TALK")
    assert not any(event["action"]["type"] == "TALK" for event in quiet)
    assert any("goodbye" in event["action"]["content"].lower()
               for event in last if event["action"]["type"] == "TALK")


@pytest.mark.parametrize("new_question", [False, True])
def test_visual_recall_survives_completed_stimulus_filter(monkeypatch, setup, new_question):
    """Inspect input assembly before transport; no synthetic model reply is supplied."""
    person = TinyPerson("Visual Recall Boundary")
    image = {"stimuli": [{
        "type": "VISUAL", "source": "", "content": "A previously seen picture.",
        "images": ["previous-image"],
    }]}
    person.episodic_memory.store({
        "role": "user", "type": "stimulus", "simulation_timestamp": None,
        "content": image,
    })
    person.episodic_memory.store({
        "role": "assistant", "type": "action", "simulation_timestamp": None,
        "content": {"action": {"type": "DONE", "content": "", "target": ""}},
    })
    if new_question:
        person.listen("Please look at that picture again.")

    class CapturedInputs(BaseException):
        """Stop before inference after retaining the assembled input."""

    def capture(agent, messages):
        raise CapturedInputs(copy.deepcopy(messages))

    monkeypatch.setattr(person.action_generator, "generate_next_actions", capture)
    with pytest.raises(CapturedInputs) as captured:
        person.act()
    payloads = [message["content"] for message in captured.value.args[0]
                if message["role"] == "user" and isinstance(message["content"], dict)]
    assert payloads[0] == image
    assert len(payloads) == (2 if new_question else 1)
    if new_question:
        assert payloads[1]["stimuli"][0]["content"] == "Please look at that picture again."
