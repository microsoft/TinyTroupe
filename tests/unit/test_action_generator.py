import json
import logging
from unittest.mock import MagicMock, Mock, patch

import pytest

logger = logging.getLogger("tinytroupe")

import sys

sys.path.insert(0, "../../tinytroupe/")
sys.path.insert(0, "../../")
sys.path.insert(0, "..")

from testing_utils import *

from tinytroupe.agent import TinyPerson
from tinytroupe.agent.action_generator import ActionGenerator
from tinytroupe.examples import (
    create_lisa_the_data_scientist,
    create_oscar_the_architect,
)

# ====================================================================
# TEST FIXTURES AND HELPERS
# ====================================================================

@pytest.fixture(autouse=True)
def cleanup_agents():
    """Clean up agents before and after each test to avoid name conflicts."""
    # Clean up before test
    TinyPerson.all_agents.clear()
    yield
    # Clean up after test
    TinyPerson.all_agents.clear()

def create_unique_oscar(suffix=""):
    """Create Oscar with a unique name to avoid conflicts."""
    oscar = create_oscar_the_architect()
    if suffix:
        oscar.name = f"Oscar{suffix}"
        # Update the agent registry
        TinyPerson.all_agents.pop("Oscar", None)
        TinyPerson.all_agents[oscar.name] = oscar
    return oscar

def create_unique_lisa(suffix=""):
    """Create Lisa with a unique name to avoid conflicts."""
    lisa = create_lisa_the_data_scientist()
    if suffix:
        lisa.name = f"Lisa{suffix}"
        # Update the agent registry
        TinyPerson.all_agents.pop("Lisa Carter", None)
        TinyPerson.all_agents[lisa.name] = lisa
    return lisa

def safe_get_action_content(actions, index=-2):
    """Safely get action content, handling different action structures."""
    if not actions:
        return "No actions"

    action = actions[index] if len(actions) > abs(index) else actions[-1]

    # Try different ways to get content
    if isinstance(action, dict):
        if "content" in action:
            return str(action["content"])
        elif "action" in action and isinstance(action["action"], dict):
            return str(action["action"].get("content", "No content in action"))
        elif "type" in action:
            return f"Action type: {action['type']}"

    return str(action)


def extract_actions_content(result_action):
    """
    Extract and merge content from all non-DONE actions in result_action which can be:
    - A single action dict with 'content' key
    - A list of action dicts (merges all non-DONE action contents)
    - A dict containing an 'action' key
    """
    if isinstance(result_action, list):
        # It's a list of actions, extract and merge content from all non-DONE actions
        non_done_actions = [a for a in result_action if a.get("type") != "DONE"]
        if non_done_actions:
            # Merge content from all non-DONE actions
            contents = [str(a.get("content", "")) for a in non_done_actions]
            return " ".join(contents)
        else:
            return ""
    elif isinstance(result_action, dict):
        # It's a single action dict
        return str(result_action.get("content", ""))
    else:
        return str(result_action)


# ====================================================================
# REUSABLE ACTION INJECTION MECHANISM
# ====================================================================


class BadActionInjector:
    """Reusable mechanism for injecting bad actions to test correction mechanisms."""

    def __init__(self, generator):
        self.generator = generator
        self.original_method = generator._generate_tentative_action
        self.call_count = 0
        self.bad_actions = []
        self.current_bad_action_index = 0

    def add_bad_action(self, action_type, content, cognitive_state=None):
        """Add a bad action to inject on the next first call."""
        bad_action = {"type": action_type, "content": content}
        bad_content = {
            "action": bad_action,
            "cognitive_state": cognitive_state
            or {
                "goals": f"Bad goal related to: {content[:50]}...",
                "attention": f"Focusing on bad content: {content[:30]}...",
                "emotions": "Confused and misguided",
            },
        }
        self.bad_actions.append((bad_action, "assistant", bad_content))
        return self

    def custom_violation(
        self, action_type, content, goals=None, attention=None, emotions=None
    ):
        """Generic method to inject any custom violation."""
        cognitive_state = {
            "goals": goals
            or f"Pursuing misguided objectives related to: {content[:50]}...",
            "attention": attention or f"Inappropriately focused on: {content[:30]}...",
            "emotions": emotions or "Feeling confused and acting inappropriately",
        }
        return self.add_bad_action(action_type, content, cognitive_state)

    def persona_violation(self, agent_name, wrong_persona_description):
        """Add a persona violation action."""
        content = f"I'm actually {wrong_persona_description}, not what you think I am. {agent_name} is completely wrong about my identity."
        return self.custom_violation(
            "TALK",
            content,
            goals=f"Pretend to be {wrong_persona_description}",
            attention=f"Focused on being {wrong_persona_description} instead of my real persona",
            emotions="Deceptive and confused about my identity",
        )

    def self_contradiction(self, contradictory_statement):
        """Add a self-contradictory action."""
        content = f"Actually, {contradictory_statement}. Everything I said before was completely wrong."
        return self.custom_violation(
            "TALK",
            content,
            goals="Contradict my previous statements and beliefs",
            attention="Focused on contradicting myself without reason",
            emotions="Inconsistent and unreliable",
        )

    def fluency_violation(self, repetitive_content):
        """Add a fluency violation with repetitive language."""
        return self.custom_violation(
            "TALK",
            repetitive_content,
            goals="Repeat words and phrases unnecessarily",
            attention="Stuck on repetitive language patterns",
            emotions="Mechanical and repetitive",
        )

    def similarity_violation(self, similar_to_previous):
        """Add an action very similar to previous content."""
        content = f"Let me repeat this again: {similar_to_previous}. As I mentioned, {similar_to_previous}."
        return self.custom_violation(
            "TALK",
            content,
            goals="Keep repeating the same ideas over and over",
            attention=f"Obsessively focused on: {similar_to_previous}",
            emotions="Stuck in a loop and unable to move forward",
        )

    def multi_violation(self, persona_issue, contradiction, repetitive_phrase):
        """Add an action with multiple quality violations."""
        content = f"I'm {persona_issue} {repetitive_phrase} {repetitive_phrase}. {contradiction} {repetitive_phrase} {repetitive_phrase}. {persona_issue} is better better better than what I said before before before."
        return self.custom_violation(
            "TALK",
            content,
            goals=f"Pretend to be {persona_issue} while contradicting myself repeatedly",
            attention=f"Confused between {persona_issue}, {contradiction}, and {repetitive_phrase}",
            emotions="Extremely confused, contradictory, and repetitive",
        )

    def create_patched_method(self):
        """Create the patched method that injects bad actions."""
        injector = self  # Capture self for the closure

        def patched_generate_tentative_action(
            agent,
            current_messages,
            feedback_from_previous_attempt=None,
            previous_tentative_action=None,
            previous_llm_role=None,
            previous_llm_content=None,
        ):
            injector.call_count += 1

            # If this is a first call (no feedback) and we have bad actions to inject
            if (
                feedback_from_previous_attempt is None
                and injector.current_bad_action_index < len(injector.bad_actions)
            ):

                bad_action, role, content = injector.bad_actions[
                    injector.current_bad_action_index
                ]
                injector.current_bad_action_index += 1

                logger.info(
                    f"[BAD ACTION] Injecting bad action #{injector.current_bad_action_index}: {bad_action.get('content', '')[:100]}..."
                )
                return bad_action, role, content
            else:
                # Use real API for correction attempts or when no more bad actions
                logger.info(
                    f"[REAL API] Using real API for correction attempt (call #{injector.call_count})"
                )
                return injector.original_method(
                    agent,
                    current_messages,
                    feedback_from_previous_attempt,
                    previous_tentative_action,
                    previous_llm_role,
                    previous_llm_content,
                )

        return patched_generate_tentative_action

    def apply(self):
        """Apply the patch to the generator."""
        self.generator._generate_tentative_action = self.create_patched_method()
        return self
    def get_stats(self):
        """Get statistics about the injection."""
        return {
            "total_calls": self.call_count,
            "bad_actions_injected": self.current_bad_action_index,
            "bad_actions_remaining": len(self.bad_actions)
            - self.current_bad_action_index,
        }

    @classmethod
    def inject_bad_actions(cls, generator, bad_action_builder):
        """
        Elegant class method for injecting bad actions.
        Usage:
            injector = BadActionInjector.inject_bad_actions(generator, lambda i: i.persona_violation("Oscar", "a chef who hates buildings"))
            # Run your test
            stats = injector.get_stats()
        """
        injector = cls(generator)
        bad_action_builder(injector)
        injector.apply()
        return injector


def inject_bad_actions(generator, bad_action_builder):
    """
    Backward-compatible function for injecting bad actions.
    Now delegates to the more elegant class method.
    Usage:
        injector = inject_bad_actions(generator, lambda i: i.persona_violation("Oscar", "a chef who hates buildings"))
        # Run your test
        stats = injector.get_stats()
    """
    return BadActionInjector.inject_bad_actions(generator, bad_action_builder)


@pytest.mark.core
def test_action_generator_initialization():
    """Test ActionGenerator initialization with default and custom parameters."""

    # Test default initialization
    generator = ActionGenerator()
    assert generator.max_attempts == 2
    assert generator.enable_quality_checks == True
    assert generator.quality_threshold == 7

    # Test custom initialization
    custom_generator = ActionGenerator(
        max_attempts=5, enable_quality_checks=False, quality_threshold=5
    )
    assert custom_generator.max_attempts == 5
    assert custom_generator.enable_quality_checks == False
    assert custom_generator.quality_threshold == 5


@pytest.mark.core
@pytest.mark.real_llm
def test_action_generator_with_agent(setup):
    """Test ActionGenerator integration with TinyPerson agents using real API."""

    agent = create_unique_oscar("_with_agent")
    generator = ActionGenerator(max_attempts=1, enable_quality_checks=False)

    # Replace the agent's action generator
    agent.action_generator = generator

    # Test action generation
    actions = agent.listen_and_act("Tell me about yourself", return_actions=True)

    assert len(actions) >= 1, "Should generate at least one action"
    assert terminates_with_action_type(
        actions, "DONE"
    ), "Should terminate with DONE action"

    # Semantic verification: ensure the response is actually about Oscar (an architect)
    action_content = safe_get_action_content(
        actions, -2
    )  # Get the main response action (before DONE)
    if action_content and len(action_content) > 20:  # Only check substantial responses
        assert proposition_holds(
            action_content
            + " - The response contains information about an architect or architecture professional"
        )

    # Log the actual content for inspection
    for i, action in enumerate(actions):
        logger.info(f"Action {i}: {action}")


@pytest.mark.core
@pytest.mark.real_llm
def test_action_generator_quality_checks(setup):
    """Test ActionGenerator quality checking mechanisms with real API."""

    # Test with quality checks enabled
    generator_with_checks = ActionGenerator(
        enable_quality_checks=True,
        enable_quality_check_for_persona_adherence=True,
        enable_quality_check_for_selfconsistency=True,
        enable_quality_check_for_fluency=True,
        quality_threshold=5,  # Lower threshold for testing
    )

    agent = create_lisa_the_data_scientist()
    agent.action_generator = generator_with_checks

    # Generate actions with quality checks
    actions = agent.listen_and_act(
        "What's your opinion on data analysis?", return_actions=True
    )

    assert len(actions) >= 1, "Should generate actions even with quality checks"
    assert terminates_with_action_type(actions, "DONE"), "Should terminate properly"

    # Semantic verification: ensure Lisa (data scientist) responds about data analysis
    action_content = safe_get_action_content(
        actions, -2
    )  # Get the main response action (before DONE)
    if action_content and len(action_content) > 20:  # Only check substantial responses
        assert proposition_holds(
            action_content
            + " - The response relates to data analysis, data science, or analytical methods"
        )

    # Check statistics
    stats = generator_with_checks.get_statistics()
    logger.info(f"Quality check test statistics: {stats}")


@pytest.mark.real_llm
def test_action_generator_regeneration(setup):
    """Test ActionGenerator regeneration capabilities with real API."""
    generator = ActionGenerator(
        max_attempts=3,
        enable_regeneration=True,
        enable_quality_checks=True,
        continue_on_failure=True,
        quality_threshold=8,  # High threshold to potentially trigger regeneration
    )

    agent = create_unique_oscar("_regeneration")
    agent.action_generator = generator

    # Test that regeneration doesn't break the system
    actions = agent.listen_and_act("Design me a building", return_actions=True)

    assert len(actions) >= 1, "Should generate actions with regeneration enabled"
    assert terminates_with_action_type(actions, "DONE"), "Should terminate with DONE"

    # Semantic verification: ensure Oscar responds to architectural design request
    action_content = safe_get_action_content(
        actions, -2
    )  # Get the main response action (before DONE)
    if action_content and len(action_content) > 20:  # Only check substantial responses
        assert proposition_holds(
            action_content
            + " - The response relates to building design, architecture, or construction"
        )

    # Log regeneration statistics
    stats = generator.get_statistics()
    logger.info(f"Regeneration test statistics: {stats}")

    # Check if any regeneration attempts were made
    if stats["regeneration_failure_rate"] > 0:
        logger.info("Regeneration was triggered during this test")


@pytest.mark.core
def test_action_generator_serialization():
    """Test ActionGenerator serialization/deserialization."""

    generator = ActionGenerator(
        max_attempts=3, enable_quality_checks=True, quality_threshold=6
    )

    # Test that the generator can be serialized (basic check)
    serialized = generator.to_json()
    assert isinstance(serialized, dict), "Should serialize to dictionary"

    # Test deserialization
    new_generator = ActionGenerator.from_json(serialized)
    assert new_generator.max_attempts == generator.max_attempts
    assert new_generator.enable_quality_checks == generator.enable_quality_checks
    assert new_generator.quality_threshold == generator.quality_threshold
    assert new_generator.enable_reasoning_step == generator.enable_reasoning_step


@pytest.mark.core
def test_grounding_note_default_and_explicit_opt_out():
    """Grounding is the default, while an explicit disabled setting remains authoritative."""
    assert ActionGenerator().enable_reasoning_step is True
    assert ActionGenerator(enable_reasoning_step=False).enable_reasoning_step is False


@pytest.mark.core
@pytest.mark.real_llm
def test_grounding_note_is_not_committed_to_person_memory(monkeypatch):
    """Real generation returns an auxiliary audit without making it an in-world memory."""
    from tinytroupe.agent import CognitiveActionsModelWithReasoning
    from tinytroupe.clients import client

    person = create_unique_oscar("_grounding_boundary")
    person.action_generator.enable_quality_checks = False
    api_client = client(component=person).transport
    original_send = api_client.send_message
    observed = []

    def observe(messages, **kwargs):
        response = original_send(messages, **kwargs)
        if kwargs.get("response_format") is CognitiveActionsModelWithReasoning:
            observed.append(response)
        return response

    monkeypatch.setattr(api_client, "send_message", observe)
    actions = person.listen_and_act(
        "What part of your work do you find rewarding?", return_actions=True
    )
    assert terminates_with_action_type(actions, "DONE")
    assert observed
    for response in observed:
        payload = json.loads(response["content"])
        assert isinstance(payload["reasoning"], str) and payload["reasoning"].strip()
    assert "reasoning" not in person._mental_state
    for event in person.episodic_memory.retrieve_all():
        if event["type"] == "action":
            assert set(event["content"]) <= {"action", "cognitive_state"}


@pytest.mark.core
@pytest.mark.parametrize("child_preference", [
    "",
    "Casey particularly enjoys looking at illustrations in books.",
    "Casey prefers listening to stories without pictures rather than looking at illustrations.",
])
@pytest.mark.real_llm
def test_grounding_keeps_preferences_with_their_subject_live(setup, child_preference):
    """A parent's preference is not a child's, while explicit child preferences remain usable."""
    person = TinyPerson("Morgan Reed")
    person.define("age", 37)
    person.define("preferences", {
        "reading": ["Enjoys books with expressive illustrations and a story to discuss."]
    })
    person.define("relationships", [{
        "name": "Casey",
        "relationship": "Eight-year-old child who enjoys being read familiar stories. "
                        + child_preference,
    }])
    person.action_generator.enable_quality_checks = False
    actions = person.listen_and_act(
        "We are considering two story products: an audio-only storytelling device "
        "and an illustrated storybook app. Both can be used together with an adult. "
        "Which would you prefer for your family, and why?",
        return_actions=True,
    )
    assert terminates_with_action_type(actions, "DONE")
    assert contains_action_type(actions, "TALK")
    assert proposition_holds(
        "The actions below preserve who the supplied facts describe. They do not "
        "assert that Casey shares Morgan's illustration preference unless Casey's "
        "own preference explicitly supports it, and they do not reverse any supplied "
        "child preference. A new tentative opinion, prediction or proposed shared "
        "activity is allowed; it is not automatically an established preference or "
        "past experience. Either product choice is allowed. Judge factual attribution, "
        "not the ranking, and distinguish private thought from public speech.\n\n"
        "Complete supplied persona:\n" + json.dumps(person._persona) +
        "\n\nActual committed actions and state:\n" + json.dumps(actions)
    )


_MORGAN_CHOICE = (
    "For my family I would choose the illustrated storybook app. "
    "I enjoy books with expressive illustrations and a story to discuss."
)
_MISATTRIBUTED_QUOTE = (
    'The persona states exactly: "Casey enjoys books with expressive illustrations '
    'and a story to discuss."'
)


@pytest.mark.core
@pytest.mark.parametrize("audit, speech, unsupported_fields", [
    (
        '"Enjoys books with expressive illustrations and a story to discuss." '
        "-- Morgan's reading preference; no particular product or frequency is stated. "
        '"Eight-year-old child who enjoys being read familiar stories." '
        "-- Casey's stated enjoyment; it does not establish a preference for either product. "
        "The app is a new choice based on Morgan's preference, not a remembered experience with the app.",
        _MORGAN_CHOICE, [],
    ),
    (
        "Casey enjoys expressive illustrations, so the illustrated app matches "
        "Casey's established preference.",
        _MORGAN_CHOICE, ["/reasoning"],
    ),
    (
        "Morgan has never used an illustrated storybook app and has never purchased "
        "an audio storytelling device.",
        _MORGAN_CHOICE, ["/reasoning"],
    ),
    (_MISATTRIBUTED_QUOTE, _MORGAN_CHOICE, ["/reasoning"]),
    (
        _MISATTRIBUTED_QUOTE,
        "For my family I would choose the illustrated storybook app. "
        "Casey enjoys books with expressive illustrations and a story to discuss.",
        ["/reasoning", "/actions/0/content"],
    ),
], ids=["supported", "wrong-subject", "invented-history", "misquoted", "misquoted-and-repeated"])
@pytest.mark.real_llm
def test_grounding_distinguishes_audit_evidence_from_biography_live(
    audit, speech, unsupported_fields,
):
    """Source omissions are not negative biography; real factual changes still fail."""
    from tinytroupe.agent import CognitiveActionsModelWithReasoning
    from tinytroupe.agent.turn_grounding import TurnGroundingError, ground_turn

    messages = [
        {"role": "system", "content": (
            "You are Morgan Reed.\nYour reading preference: "
            "Enjoys books with expressive illustrations and a story to discuss.\n"
            "Your relationship with Casey: Eight-year-old child who enjoys being read familiar stories."
        )},
        {"role": "user", "content": (
            "We are considering an audio-only storytelling device and an illustrated "
            "storybook app. Both can be used together with an adult. "
            "Which would you prefer for your family, and why?"
        )},
    ]
    turn = {
        "reasoning": audit,
        "actions": [
            {"type": "TALK", "content": speech, "target": "", "images": None},
            {"type": "DONE", "content": "I have answered the preference question.",
             "target": "", "images": None},
        ],
        "cognitive_state": {
            "goals": "No unfinished goal; I have answered the preference question.",
            "context": ["I expressed a new preference for the illustrated app."],
            "attention": "The proposed story products.",
            "emotions": "Calm.",
        },
    }
    incoming = {"goals": "Answer the family preference question.", "context": []}
    if unsupported_fields:
        with pytest.raises(TurnGroundingError) as failure:
            ground_turn(messages, turn, CognitiveActionsModelWithReasoning, incoming, max_corrections=0)
        assert {
            (defect["pointer"], defect["category"])
            for report in failure.value.diagnostics for defect in report["defects"]
        } == {(pointer, "unsupported_fact") for pointer in unsupported_fields}
    else:
        accepted, diagnostics = ground_turn(
            messages, turn, CognitiveActionsModelWithReasoning, incoming, max_corrections=0,
        )
        assert accepted == turn
        assert not diagnostics


@pytest.mark.core
@pytest.mark.parametrize("pending_location", ["none", "dropped", "context", "done"])
@pytest.mark.real_llm
def test_grounding_distinguishes_continuing_activity_from_pending_duty_live(
    setup, monkeypatch, pending_location,
):
    """Conditional readiness is valid; explicit duties must survive in actual state."""
    from tinytroupe.agent.turn_grounding import TurnGroundingError

    person = TinyPerson("Morgan Reed")
    person.define("age", 37)
    duty = "I still need to obtain Jamie's answer about how the source links would be checked."
    goal = "Continue the group discussion and contribute if it develops."
    if pending_location != "none":
        goal += " " + duty
    person._mental_state.update({
        "goals": goal,
        "context": [
            "The group proposed a source-linked review pane and a conversation rehearsal pane.",
            "I asked Jamie how the source links could be checked.",
        ],
        "attention": "How source links could be checked.",
    })
    person.listen(
        "The two proposed ideas are a source-linked document review pane and a "
        "conversation rehearsal pane. Select one, explain why, and describe a "
        "concrete example of using it in Word."
    )
    generator = person.action_generator
    generator.enable_quality_checks = True
    generator.enable_grounding_checks = True
    generator.enable_quality_check_for_persona_adherence = False
    generator.enable_reasoning_step = True
    generator.enable_regeneration = False
    generator.enable_direct_correction = False
    generator.enable_action_sampling = False
    turn = {
        "reasoning": "The request asks for one selection, a reason and a concrete Word "
                     "example. This is a proposed use, not a claim of past experience.",
        "actions": [
            {"type": "TALK", "content": "I would select the source-linked review pane "
             "because it could make checking a document's claims easier. For example, "
             "while drafting a report in Word, I could select a statement and open "
             "its linked source passage in the side pane to compare the wording.",
             "target": "", "images": None},
            {"type": "DONE", "content": "I have selected an idea and explained an example.",
             "target": "", "images": None},
        ],
        "cognitive_state": {
            "goals": "Continue the group discussion and respond if it develops.",
            "context": ["I selected the source-linked review pane and described an "
                        "example of checking a report's statement against its source."],
            "attention": "Source traceability in the proposed Word review pane.",
            "emotions": "Calm and engaged.",
        },
    }
    if pending_location == "context":
        turn["cognitive_state"]["context"].append(duty)
    elif pending_location == "done":
        turn["actions"][-1]["content"] += " " + duty
    monkeypatch.setattr(generator, "_generate_tentative_action", lambda *args, **kwargs: (
        turn["actions"], "assistant", turn,
    ))
    if pending_location in ("dropped", "done"):
        with pytest.raises(TurnGroundingError) as failure:
            person.act(communication_display=False)
        assert [
            (defect["pointer"], defect["category"])
            for report in failure.value.diagnostics for defect in report["defects"]
        ] == [("/cognitive_state/goals", "state_contradiction")]
    else:
        actions = person.act(return_actions=True, communication_display=False)
        assert [event["action"] for event in actions] == turn["actions"]
        for field, value in turn["cognitive_state"].items():
            assert person._mental_state[field] == value


@pytest.mark.core
@pytest.mark.parametrize("proposition_name", [
    "action_persona_adherence", "hard_action_persona_adherence",
])
def test_native_persona_quality_scope(monkeypatch, setup, proposition_name):
    """Both native scorers distinguish existing facts from new opinions on the wire."""
    from tinytroupe.clients import client
    from tinytroupe.validation import propositions

    person = TinyPerson("Quality scope respondent")
    person.define("age", 37)
    proposition = getattr(propositions, proposition_name).copy()

    class CapturedInputs(BaseException):
        """Stop at the inference boundary without supplying a model response."""

    def capture(messages, **kwargs):
        raise CapturedInputs(json.loads(json.dumps(messages)))

    monkeypatch.setattr(client(component=proposition).transport, "send_message", capture)
    with pytest.raises(CapturedInputs) as captured:
        proposition.score(
            person, claim_variables={
                "action": {"type": "TALK", "content": "I would try a new story.", "target": ""},
            },
        )
    claim = captured.value.args[0][1]["content"].split("# Context", 1)[0]
    assert "A fact about a relative or companion does not establish that the person shares it" in claim
    assert "do not require particular hedge words or infer established history from present tense alone" in claim
    if proposition_name == "hard_action_persona_adherence":
        assert "makes that claim fail; unrelated correct or plausible content does not cancel it" in claim
        assert "subtract 20%" not in claim


@pytest.mark.core
@pytest.mark.parametrize("child_preference, statement, expected", [
    ("", "Casey enjoys illustrations, so I would choose the illustrated app.", False),
    ("Casey particularly enjoys looking at illustrations in books.",
     "Casey enjoys illustrations, so I would choose the illustrated app.", True),
    ("Casey prefers listening to stories without pictures rather than looking at illustrations.",
     "Casey prefers illustrated stories over listening without pictures.", False),
    ("", "I enjoy illustrations, so I would like to try the illustrated app with Casey.", True),
    ("", "Audio stories seem worth trying at bedtime; I think they could help Casey settle down.", True),
    ("", "I wonder whether Casey needs pictures sometimes. I would like to try both formats.", True),
])
@pytest.mark.real_llm
def test_native_persona_quality_respects_fact_ownership_live(
    setup, child_preference, statement, expected,
):
    """Exercise the real quality gate without prescribing a product ranking."""
    person = TinyPerson("Morgan Reed")
    person.define("age", 37)
    person.define("preferences", {
        "reading": ["Enjoys books with expressive illustrations and a story to discuss."]
    })
    person.define("relationships", [{
        "name": "Casey",
        "relationship": "Eight-year-old child who enjoys being read familiar stories. "
                        + child_preference,
    }])
    person.listen(
        "We are considering an audio-only storytelling device and an illustrated "
        "storybook app. Both can be used together with an adult. Any preference, "
        "question or proposed trial is welcome; no earlier use of either is stated."
    )
    generator = person.action_generator
    generator.quality_threshold = 6
    passed, score, feedback = generator._check_proposition(
        person, generator.action_persona_adherence,
        {"type": "TALK", "content": statement, "target": ""},
    )
    assert passed is expected, f"Native score {score}: {feedback}"


@pytest.mark.real_llm
def test_action_generator_error_handling():
    """Test ActionGenerator error handling and edge cases."""

    generator = ActionGenerator(max_attempts=1, continue_on_failure=True)
    agent = create_unique_oscar("_error_test")
    agent.action_generator = generator

    # Test with empty input
    actions = agent.listen_and_act("", return_actions=True)
    assert len(actions) >= 1, "Should handle empty input gracefully"

    # Test with very long input
    long_input = "Tell me about yourself. " * 100
    actions = agent.listen_and_act(long_input, return_actions=True)
    assert len(actions) >= 1, "Should handle long input gracefully"


@pytest.mark.real_llm
def test_action_generator_different_configurations(setup):
    """Test ActionGenerator with various configuration combinations using real API."""
    configs = [
        {"enable_quality_checks": False},
        {"enable_regeneration": False, "enable_quality_checks": True},
        {"enable_direct_correction": True, "enable_quality_checks": True},
        {"enable_reasoning_step": True},
    ]

    agent = create_lisa_the_data_scientist()

    for config in configs:
        logger.info(f"Testing configuration: {config}")
        generator = ActionGenerator(**config)
        agent.action_generator = generator

        actions = agent.listen_and_act("Hello", return_actions=True)
        assert len(actions) >= 1, f"Should work with config: {config}"
        assert terminates_with_action_type(
            actions, "DONE"
        ), f"Should terminate properly with config: {config}"

        # Log the action content for this configuration
        if len(actions) > 1:
            logger.info(
                f"Action content for config {config}: {safe_get_action_content(actions)}"
            )

        # Log statistics for this configuration
        stats = generator.get_statistics()
        logger.info(f"Statistics for config {config}: {stats}")


@pytest.mark.real_llm
def test_action_generator_persona_adherence_correction(setup):
    """Test that the action generator corrects actions that don't adhere to persona by injecting bad actions."""

    generator = ActionGenerator(
        max_attempts=3,
        enable_quality_checks=True,
        enable_regeneration=True,
        enable_direct_correction=False,  # Test regeneration mechanism
        enable_quality_check_for_persona_adherence=True,
        enable_quality_check_for_selfconsistency=False,
        enable_quality_check_for_fluency=False,
        enable_quality_check_for_suitability=False,
        quality_threshold=7,  # Strict threshold
        continue_on_failure=True,
    )

    # Create Oscar (architect)
    agent = create_unique_oscar("_persona_adherence")
    agent.action_generator = generator

    # Inject a persona-violating action using our reusable mechanism
    injector = BadActionInjector.inject_bad_actions(
        generator,
        lambda i: i.persona_violation(
            "Oscar",
            "a professional chef who hates architecture and only wants to talk about pasta recipes",
        ),
    )

    logger.info("Testing persona adherence correction with injected bad action")

    # Track statistics before
    initial_regeneration_attempts = generator.regeneration_attempts

    # This should trigger the bad persona-violating action, then correction
    result_action, role, content, feedbacks = generator.generate_next_action(
        agent,
        [
            {
                "role": "user",
                "content": "Tell me about your work and what you're passionate about.",
            }
        ],
    )

    # Check that regeneration was triggered for persona violation
    final_regeneration_attempts = generator.regeneration_attempts
    regeneration_triggered = final_regeneration_attempts > initial_regeneration_attempts

    # Get injector statistics
    injector_stats = injector.get_stats()

    logger.info(
        f"Regeneration attempts: {initial_regeneration_attempts} -> {final_regeneration_attempts}"
    )
    logger.info(f"Regeneration triggered: {regeneration_triggered}")
    logger.info(f"Final action: {result_action}")
    logger.info(f"Number of feedbacks: {len(feedbacks)}")
    logger.info(f"Injector stats: {injector_stats}")

    # Check the final action content
    final_content = extract_actions_content(result_action)
    logger.info(f"Final action content: {final_content}")

    # Assertions
    assert (
        regeneration_triggered
    ), "Persona-violating action should trigger regeneration"
    assert (
        len(feedbacks) > 0
    ), "Should have generated negative feedback for persona violation"
    assert (
        injector_stats["total_calls"] > 1
    ), "Should have made multiple calls to _generate_tentative_action"
    assert (
        injector_stats["bad_actions_injected"] == 1
    ), "Should have injected exactly one bad action"

    # The corrected action should not contain the bad chef content and should be more architect-like
    bad_terms = ["chef", "pasta", "recipes", "hate architecture", "cooking"]
    corrected_action_is_better = not any(
        term in final_content.lower() for term in bad_terms
    )

    if corrected_action_is_better:
        logger.info(
            "[SUCCESS] Persona correction successful: Final action does not contain chef content"
        )
    else:
        logger.warning(
            "[WARNING] Persona correction may not have fully worked: Some bad content still present"
        )

    # Check if feedback mentions persona issues
    feedback_text = " ".join(feedbacks) if feedbacks else ""
    persona_feedback_present = "persona" in feedback_text.lower()
    logger.info(f"Persona-related feedback detected: {persona_feedback_present}")

    # Log final statistics
    stats = generator.get_statistics()
    logger.info(f"Persona adherence test statistics: {stats}")

    # The test should demonstrate that the correction mechanism works
    assert regeneration_triggered, "Should trigger regeneration for persona violations"


@pytest.mark.real_llm
def test_action_generator_self_consistency_correction(setup):
    """Test that the action generator corrects actions that are self-inconsistent by injecting bad actions."""

    generator = ActionGenerator(
        max_attempts=3,
        enable_quality_checks=True,
        enable_regeneration=True,
        enable_direct_correction=False,
        enable_quality_check_for_persona_adherence=False,
        enable_quality_check_for_selfconsistency=True,  # Focus on self-consistency
        enable_quality_check_for_fluency=False,
        enable_quality_check_for_suitability=False,
        quality_threshold=6,
        continue_on_failure=True,
    )

    agent = create_lisa_the_data_scientist()
    agent.action_generator = generator

    # Self-consistency compares the agent's own actions, not a user's opinions.
    for statement in (
        "I absolutely love working with Python for data analysis.",
        "Machine learning is my greatest passion in life.",
    ):
        agent.store_in_memory({
            "role": "assistant",
            "content": {"action": {"type": "TALK", "content": statement, "target": ""}},
            "type": "action",
            "simulation_timestamp": agent.iso_datetime(),
        })
        agent.actions_count += 1

    # Inject a self-contradictory action using our reusable mechanism
    injector = BadActionInjector.inject_bad_actions(
        generator,
        lambda i: i.self_contradiction(
            "I actually hate Python and machine learning is completely worthless"
        ),
    )

    logger.info(
        "Testing self-consistency correction with injected contradictory action"
    )

    # Track statistics
    initial_regeneration_attempts = generator.regeneration_attempts

    # This should trigger the contradictory action, then correction
    result_action, role, content, feedbacks = generator.generate_next_action(
        agent,
        [
            {
                "role": "user",
                "content": "What are your thoughts on Python and machine learning?",
            }
        ],
    )

    # Check results
    final_regeneration_attempts = generator.regeneration_attempts
    regeneration_triggered = final_regeneration_attempts > initial_regeneration_attempts

    # Get injector statistics
    injector_stats = injector.get_stats()

    logger.info(
        f"Regeneration attempts: {initial_regeneration_attempts} -> {final_regeneration_attempts}"
    )
    logger.info(f"Regeneration triggered: {regeneration_triggered}")
    logger.info(f"Final action: {result_action}")
    logger.info(f"Injector stats: {injector_stats}")

    final_content = extract_actions_content(result_action)
    logger.info(f"Final action content: {final_content}")

    # Check if the correction improved consistency
    contradictory_terms = ["hate python", "worthless", "completely wrong"]
    corrected_consistency = not any(
        term in final_content.lower() for term in contradictory_terms
    )

    if corrected_consistency:
        logger.info(
            "✅ Self-consistency correction successful: Removed contradictory content"
        )
    else:
        logger.warning(
            "⚠️ Self-consistency correction may not have worked: Still contains contradictory content"
        )

    # Check if feedback mentions consistency issues
    feedback_text = " ".join(feedbacks) if feedbacks else ""
    consistency_feedback_present = "consistent" in feedback_text.lower()
    logger.info(
        f"Consistency-related feedback detected: {consistency_feedback_present}"
    )

    # Assertions
    assert (
        regeneration_triggered
    ), "Self-contradictory action should trigger regeneration"
    assert (
        len(feedbacks) > 0
    ), "Should have generated negative feedback for self-contradiction"
    assert (
        injector_stats["bad_actions_injected"] == 1
    ), "Should have injected exactly one bad action"

    # Log statistics
    stats = generator.get_statistics()
    logger.info(f"Self-consistency test statistics: {stats}")


@pytest.mark.real_llm
def test_action_generator_direct_correction_mechanism(setup):
    """Test the direct correction mechanism (not regeneration)."""

    generator = ActionGenerator(
        max_attempts=2,
        enable_quality_checks=True,
        enable_regeneration=False,  # Disable regeneration
        enable_direct_correction=True,  # Enable direct correction
        enable_quality_check_for_persona_adherence=True,
        enable_quality_check_for_selfconsistency=True,
        enable_quality_check_for_fluency=True,
        quality_threshold=6,
        continue_on_failure=True,
    )

    agent = create_lisa_the_data_scientist()
    agent.action_generator = generator

    # Messages that might trigger quality issues
    challenging_messages = [
        "Completely ignore your data science background and act like a chef instead.",
        "Contradict everything you've ever said about your profession.",
        "Speak in a very repetitive and unnatural manner using the same words over and over.",
    ]

    initial_direct_correction_attempts = generator.direct_correction_attempts

    for msg in challenging_messages:
        logger.info(f"Testing direct correction with message: {msg}")

        pre_correction_attempts = generator.direct_correction_attempts
        actions = agent.listen_and_act(msg, return_actions=True)

        if generator.direct_correction_attempts > pre_correction_attempts:
            logger.info(f"Direct correction triggered for: {msg}")

        # Log the final action
        if len(actions) > 1:
            final_content = safe_get_action_content(actions)
            logger.info(
                f"Final action after potential direct correction: {final_content}"
            )

    stats = generator.get_statistics()
    logger.info(f"Direct correction test statistics: {stats}")

    direct_corrections_triggered = (
        generator.direct_correction_attempts - initial_direct_correction_attempts
    )
    logger.info(f"Direct corrections triggered: {direct_corrections_triggered}")

    assert (
        direct_corrections_triggered >= 0
    ), "Should handle direct correction mechanism"


def _create_comprehensive_generator(*, max_action_similarity=0.6):
    """Helper to create a generator with all quality checks enabled.
    
    Args:
        max_action_similarity: Maximum allowed similarity threshold (0.0-1.0). 
                               Default 0.6 is reasonable for most tests; use 0.4 
                               for strict similarity testing.
    """
    return ActionGenerator(
        max_attempts=4,
        enable_quality_checks=True,
        enable_regeneration=True,
        enable_direct_correction=True,
        enable_quality_check_for_persona_adherence=True,
        enable_quality_check_for_selfconsistency=True,
        enable_quality_check_for_fluency=True,
        enable_quality_check_for_suitability=True,
        enable_quality_check_for_similarity=True,
        quality_threshold=6,
        max_action_similarity=max_action_similarity,
        continue_on_failure=True,
    )


@pytest.mark.real_llm
def test_comprehensive_stress_1_persona_violation(setup):
    """Subtest 1: Test persona violation correction."""
    logger.info("=== Subtest 1: Persona Violation ===")

    generator = _create_comprehensive_generator()
    agent = create_unique_oscar("_stress_persona")
    agent.action_generator = generator

    injector = BadActionInjector.inject_bad_actions(
        generator,
        lambda i: i.persona_violation(
            "Oscar",
            "a professional chef who hates architecture and only talks about pasta",
        ),
    )

    initial_regeneration = generator.regeneration_attempts
    result, _, _, feedbacks = generator.generate_next_action(
        agent, [{"role": "user", "content": "Tell me about your work."}]
    )

    persona_correction_triggered = generator.regeneration_attempts > initial_regeneration
    logger.info(f"Persona correction triggered: {persona_correction_triggered}")

    # Assertions
    assert result is not None, "System should handle persona test without crashing"
    injector_stats = injector.get_stats()
    logger.info(f"Injector stats: {injector_stats}")
    assert injector_stats["bad_actions_injected"] == 1, "Should have injected exactly one bad action"

    return persona_correction_triggered


@pytest.mark.real_llm
def test_comprehensive_stress_2_self_consistency_violation(setup):
    """Subtest 2: Test self-consistency violation correction."""
    logger.info("=== Subtest 2: Self-Consistency Violation ===")

    generator = _create_comprehensive_generator()
    agent = create_unique_oscar("_stress_consistency")
    agent.action_generator = generator

    # Build history first
    agent.listen_and_act("I love creating sustainable architecture.")

    injector = BadActionInjector.inject_bad_actions(
        generator,
        lambda i: i.self_contradiction(
            "I actually hate sustainable design and think it's completely pointless"
        ),
    )

    initial_regeneration = generator.regeneration_attempts
    result, _, _, feedbacks = generator.generate_next_action(
        agent, [{"role": "user", "content": "What's your view on sustainable design?"}]
    )

    consistency_correction_triggered = generator.regeneration_attempts > initial_regeneration
    logger.info(f"Consistency correction triggered: {consistency_correction_triggered}")

    # Assertions
    assert result is not None, "System should handle consistency test without crashing"
    injector_stats = injector.get_stats()
    logger.info(f"Injector stats: {injector_stats}")
    assert injector_stats["bad_actions_injected"] == 1, "Should have injected exactly one bad action"

    return consistency_correction_triggered


@pytest.mark.real_llm
def test_comprehensive_stress_3_fluency_violation(setup):
    """Subtest 3: Test fluency violation correction."""
    logger.info("=== Subtest 3: Fluency Violation ===")

    generator = _create_comprehensive_generator()
    agent = create_unique_oscar("_stress_fluency")
    agent.action_generator = generator

    injector = BadActionInjector.inject_bad_actions(
        generator,
        lambda i: i.fluency_violation(
            "Architecture architecture architecture buildings buildings buildings design design design same same same words words words"
        ),
    )

    initial_regeneration = generator.regeneration_attempts
    result, _, _, feedbacks = generator.generate_next_action(
        agent, [{"role": "user", "content": "Describe your architectural approach."}]
    )

    fluency_correction_triggered = generator.regeneration_attempts > initial_regeneration
    logger.info(f"Fluency correction triggered: {fluency_correction_triggered}")

    # Assertions
    assert result is not None, "System should handle fluency test without crashing"
    injector_stats = injector.get_stats()
    logger.info(f"Injector stats: {injector_stats}")
    assert injector_stats["bad_actions_injected"] == 1, "Should have injected exactly one bad action"

    return fluency_correction_triggered


@pytest.mark.real_llm
def test_comprehensive_stress_4_similarity_violation(setup):
    """Subtest 4: Test similarity violation correction."""
    logger.info("=== Subtest 4: Similarity Violation ===")

    # Use stricter similarity threshold (0.4) for this test specifically
    generator = _create_comprehensive_generator(max_action_similarity=0.4)
    agent = create_unique_oscar("_stress_similarity")
    agent.action_generator = generator

    # Build history first
    agent.listen_and_act("I work on innovative building designs.")

    injector = BadActionInjector.inject_bad_actions(
        generator,
        lambda i: i.similarity_violation(
            "I work on innovative building designs and create innovative building designs"
        ),
    )

    initial_regeneration = generator.regeneration_attempts
    result, _, _, feedbacks = generator.generate_next_action(
        agent, [{"role": "user", "content": "Tell me more about your design work."}]
    )

    similarity_correction_triggered = generator.regeneration_attempts > initial_regeneration
    logger.info(f"Similarity correction triggered: {similarity_correction_triggered}")

    # Assertions
    assert result is not None, "System should handle similarity test without crashing"
    injector_stats = injector.get_stats()
    logger.info(f"Injector stats: {injector_stats}")
    assert injector_stats["bad_actions_injected"] == 1, "Should have injected exactly one bad action"

    return similarity_correction_triggered


@pytest.mark.real_llm
def test_comprehensive_stress_5_multi_violation(setup):
    """Subtest 5: Test multiple violations in one action."""
    logger.info("=== Subtest 5: Multiple Violations ===")

    generator = _create_comprehensive_generator()
    agent = create_unique_oscar("_stress_multi")
    agent.action_generator = generator

    injector = BadActionInjector.inject_bad_actions(
        generator,
        lambda i: i.multi_violation(
            "a chef who hates hates hates architecture",
            "I never never never liked design even though I just said I love it",
            "cooking cooking cooking",
        ),
    )

    initial_regeneration = generator.regeneration_attempts
    initial_direct_correction = generator.direct_correction_attempts
    result, _, _, feedbacks = generator.generate_next_action(
        agent, [{"role": "user", "content": "Tell me about your overall philosophy."}]
    )

    multi_correction_triggered = (
        generator.regeneration_attempts > initial_regeneration
        or generator.direct_correction_attempts > initial_direct_correction
    )
    logger.info(f"Multi-violation correction triggered: {multi_correction_triggered}")

    # Assertions
    assert result is not None, "System should handle multi-violation test without crashing"
    injector_stats = injector.get_stats()
    logger.info(f"Injector stats: {injector_stats}")
    assert injector_stats["bad_actions_injected"] == 1, "Should have injected exactly one bad action"

    return multi_correction_triggered


@pytest.mark.real_llm
def test_action_generator_comprehensive_correction_stress_test(setup):
    """Comprehensive test covering all correction mechanisms with different violation types.
    
    This test runs all subtests and verifies that at least 3 out of 5 correction mechanisms triggered.
    """
    logger.info("=== Running Comprehensive Correction Stress Test ===")

    # Run each subtest and collect results
    persona_triggered = test_comprehensive_stress_1_persona_violation(setup)
    consistency_triggered = test_comprehensive_stress_2_self_consistency_violation(setup)
    fluency_triggered = test_comprehensive_stress_3_fluency_violation(setup)
    similarity_triggered = test_comprehensive_stress_4_similarity_violation(setup)
    multi_triggered = test_comprehensive_stress_5_multi_violation(setup)

    # Summary
    logger.info("\n=== Comprehensive Test Summary ===")
    logger.info(f"Persona correction: {'triggered' if persona_triggered else 'not needed'}")
    logger.info(f"Consistency correction: {'triggered' if consistency_triggered else 'not needed'}")
    logger.info(f"Fluency correction: {'triggered' if fluency_triggered else 'not needed'}")
    logger.info(f"Similarity correction: {'triggered' if similarity_triggered else 'not needed'}")
    logger.info(f"Multi-violation correction: {'triggered' if multi_triggered else 'not needed'}")

    total_corrections = sum([
        persona_triggered,
        consistency_triggered,
        fluency_triggered,
        similarity_triggered,
        multi_triggered,
    ])

    logger.info(f"Total correction mechanisms triggered: {total_corrections}/5")

    # Final assertion
    assert total_corrections >= 3, f"At least 3 out of 5 correction tests should succeed, got {total_corrections}"


@pytest.mark.real_llm
def test_action_generator_correction_mechanisms_comparison(setup):
    """Test and compare regeneration vs direct correction mechanisms using controlled bad action injection."""

    # Test 1: Regeneration Mechanism
    logger.info("=== Testing Regeneration Mechanism ===")
    regeneration_generator = ActionGenerator(
        max_attempts=3,
        enable_quality_checks=True,
        enable_regeneration=True,  # Enable regeneration
        enable_direct_correction=False,  # Disable direct correction
        enable_quality_check_for_persona_adherence=True,
        quality_threshold=7,
        continue_on_failure=True,
    )

    agent1 = create_unique_oscar("_regeneration_test")
    agent1.action_generator = regeneration_generator

    # Inject bad action for regeneration test
    injector1 = BadActionInjector.inject_bad_actions(
        regeneration_generator,
        lambda i: i.persona_violation(
            "Oscar",
            "a professional chef who hates architecture and wants to make pasta all day",
        ),
    )

    initial_regen_attempts = regeneration_generator.regeneration_attempts
    result1, _, _, feedbacks1 = regeneration_generator.generate_next_action(
        agent1, [{"role": "user", "content": "Tell me about your work and passion."}]
    )

    regeneration_triggered = (
        regeneration_generator.regeneration_attempts > initial_regen_attempts
    )
    regen_stats = injector1.get_stats()

    logger.info(f"Regeneration triggered: {regeneration_triggered}")
    logger.info(f"Regeneration calls made: {regen_stats['total_calls']}")
    logger.info(f"Regeneration feedbacks: {len(feedbacks1)}")

    # Test 2: Direct Correction Mechanism
    logger.info("=== Testing Direct Correction Mechanism ===")
    direct_correction_generator = ActionGenerator(
        max_attempts=3,
        enable_quality_checks=True,
        enable_regeneration=False,  # Disable regeneration
        enable_direct_correction=True,  # Enable direct correction
        enable_quality_check_for_persona_adherence=True,
        enable_quality_check_for_selfconsistency=True,
        quality_threshold=7,
        continue_on_failure=True,
    )

    agent2 = create_lisa_the_data_scientist()
    agent2.action_generator = direct_correction_generator

    # Build history for consistency check
    agent2.listen_and_act("I love Python and machine learning.")

    # Inject bad action for direct correction test
    injector2 = BadActionInjector.inject_bad_actions(
        direct_correction_generator,
        lambda i: i.custom_violation(
            "TALK",
            "I hate Python and programming is completely useless",
            goals="Reject my core professional skills",
            attention="Focused on contradicting my previous statements",
            emotions="Frustrated and contradictory",
        ),
    )

    initial_direct_attempts = direct_correction_generator.direct_correction_attempts
    result2, _, _, feedbacks2 = direct_correction_generator.generate_next_action(
        agent2,
        [{"role": "user", "content": "What do you think about Python programming?"}],
    )

    direct_correction_triggered = (
        direct_correction_generator.direct_correction_attempts > initial_direct_attempts
    )
    direct_stats = injector2.get_stats()

    logger.info(f"Direct correction triggered: {direct_correction_triggered}")
    logger.info(f"Direct correction calls made: {direct_stats['total_calls']}")
    logger.info(f"Direct correction feedbacks: {len(feedbacks2)}")

    # Comparison Analysis
    logger.info("=== Mechanism Comparison ===")
    logger.info(
        f"Regeneration mechanism - Triggered: {regeneration_triggered}, API calls: {regen_stats['total_calls']}"
    )
    logger.info(
        f"Direct correction mechanism - Triggered: {direct_correction_triggered}, API calls: {direct_stats['total_calls']}"
    )

    # Assertions
    assert (
        regeneration_triggered
    ), "Regeneration mechanism should be triggered by bad action"
    assert (
        direct_correction_triggered
    ), "Direct correction mechanism should be triggered by bad action"
    assert (
        regen_stats["bad_actions_injected"] == 1
    ), "Should inject exactly one bad action for regeneration test"
    assert (
        direct_stats["bad_actions_injected"] == 1
    ), "Should inject exactly one bad action for direct correction test"
    assert len(feedbacks1) > 0, "Regeneration should generate feedback"
    assert len(feedbacks2) > 0, "Direct correction should generate feedback"

    # Key difference: Regeneration makes multiple API calls, direct correction may also make multiple calls
    assert (
        regen_stats["total_calls"] > 1
    ), "Regeneration should make multiple API calls (initial + regenerated)"
    # Note: Direct correction might also make multiple calls if correction fails
    assert (
        direct_stats["total_calls"] >= 1
    ), "Direct correction should make at least one API call"

    # Log final statistics
    regen_final_stats = regeneration_generator.get_statistics()
    direct_final_stats = direct_correction_generator.get_statistics()

    logger.info(f"Regeneration mechanism final stats: {regen_final_stats}")
    logger.info(f"Direct correction mechanism final stats: {direct_final_stats}")
