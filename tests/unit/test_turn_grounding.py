"""Deterministic contracts around model-based, pre-commit turn correction."""

import copy
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from tinytroupe import config_manager
from tinytroupe.agent import TinyPerson
from tinytroupe.agent.action_generator import ActionGenerator
from tinytroupe.agent import turn_grounding as grounding
from tinytroupe.clients import client


pytestmark = pytest.mark.core


@pytest.fixture(autouse=True)
def forbid_unexpected_inference(monkeypatch):
    """These boundary tests must not accidentally spend inference calls."""
    def forbidden(*args, **kwargs):
        raise AssertionError("Unexpected inference in a deterministic boundary test.")

    monkeypatch.setattr(client().transport, "send_message", forbidden)
    # These tests isolate grounding; sampling has separate default-on coverage.
    monkeypatch.setitem(config_manager._config, "action_generator_enable_action_sampling", False)


def proposal(generator):
    """Make a complete proposal for the generator's selected response shape."""
    action = {"type": "TALK", "content": "My opinion.", "target": "", "images": None}
    turn = {
        "cognitive_state": {
            "goals": "Wait for the requested information.", "context": ["Confirmed fact."],
            "attention": "The current question.", "emotions": "Calm.",
        },
    }
    if generator.enable_multi_action_output:
        turn["actions"] = [
            action, {"type": "DONE", "content": "Finished this turn.", "target": "", "images": None},
        ]
    else:
        turn["action"] = action
    if generator.enable_reasoning_step:
        turn["reasoning"] = "Out-of-world factual audit."
    return turn


def decision(turn, pointer=None, categories=None):
    """Create complete decisions for exercising deterministic orchestration only."""
    result = {field: [] for field in grounding.field_pointers(turn)}
    if pointer is not None:
        result[pointer] = categories or ["state_contradiction"]
    return json.dumps(result)


def test_pending_goal_feedback_is_repair_only(monkeypatch):
    """The clarification accompanies a diagnosed state repair, never its check."""
    generator = ActionGenerator()
    proposed = proposal(generator)
    repaired_goals = "Wait for the requested information and obtain the supervisor's approval."
    observed = []
    replies = iter([
        decision(proposed, "/cognitive_state/goals"),
        json.dumps({"/cognitive_state/goals": repaired_goals}),
        decision(proposed),
    ])

    def send(prompt, context, schema, component):
        observed.append(copy.deepcopy(context))
        return {"content": next(replies)}

    monkeypatch.setattr(grounding, "send_evidence_request", send)
    repaired, diagnostics = grounding.ground_turn(
        [{"role": "user", "content": "Suggest how to obtain approval."}],
        proposed, generator._response_model(), {"goals": repaired_goals},
    )
    assert "reported_defects" not in observed[0]
    assert "reported_defects" not in observed[2]
    report = observed[1]["reported_defects"]
    assert report == diagnostics[0]
    defect = report["defects"][0]
    assert defect["original_value"] == proposed["cognitive_state"]["goals"]
    assert "a proposed step toward an active incoming goal does not" in defect["repair_rule"]
    assert "elsewhere in the proposed cognitive state" in defect["repair_rule"]
    assert "Do not revive completed, withdrawn, or historical-only goals." in defect["repair_rule"]
    assert repaired == {
        **proposed,
        "cognitive_state": {**proposed["cognitive_state"], "goals": repaired_goals},
    }


@pytest.mark.parametrize("prompt_name", ["turn_grounding.mustache", "turn_repair.mustache"])
@pytest.mark.parametrize("check_grounding", [False, True])
@pytest.mark.parametrize("pointer", ["/reasoning", "/actions/0/content"])
def test_source_alignment_is_for_factual_checks_and_diagnosed_audit_repairs(
    monkeypatch, prompt_name, check_grounding, pointer,
):
    """Ground audit quotations without influencing unrelated repairs or selection-only work."""
    context = {
        "actual_actor_messages": [{"role": "system", "content": "A source."}],
        "complete_proposed_turn": proposal(ActionGenerator()),
        "grounding_context": {"grounding_checks_enabled": check_grounding},
        "reported_defects": {"defects": [{"category": "unsupported_fact", "pointer": pointer}]},
    }
    context["complete_proposed_turn"]["reasoning"] = 'The source says "A source."'
    original = copy.deepcopy(context)
    observed = []

    def send(prompt, supplied_context, schema, component):
        observed.append((prompt, supplied_context))
        return {"content": "{}"}

    monkeypatch.setattr(grounding, "send_evidence_request", send)
    assert grounding._send(prompt_name, context, {}) == "{}"
    expected = check_grounding and (prompt_name == "turn_grounding.mustache" or pointer == "/reasoning")
    assert ("literal_audit_comparison" in observed[0][1]) is expected
    assert ("deterministic raw-text lookup aid" in observed[0][0]) is expected
    assert context == original
    assert observed[0][1]["actual_actor_messages"] == context["actual_actor_messages"]


def test_audit_alignment_preserves_exact_source_locations_and_image_privacy():
    """Offsets refer to original text, and image bytes are not copied into hints."""
    from tinytroupe.agent.evidence import audit_source_hints

    source = "First line.\nSam prefers a printed book when one is available.\n"
    context = {
        "actual_actor_messages": [
            {"role": "system", "content": source},
            {"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,PRIVATE"}},
                {"type": "text", "text": "A second source."},
            ]},
        ],
        "complete_proposed_turn": {"reasoning": (
            '"First line." \u201cSam prefers a printed book when it is available.\u201d '
            '"A second source." "Unrelated unsupported statement."'
        )},
    }
    original = copy.deepcopy(context)
    rows = audit_source_hints(context)["comparisons"]
    assert rows[0]["exact_raw_matches"] == [
        {"source_pointer": "/actual_actor_messages/0/content", "offset": 0},
    ]
    assert rows[0]["nearby_source_fragments"] == []
    assert rows[1]["exact_raw_matches"] == []
    nearest = rows[1]["nearby_source_fragments"][0]
    assert nearest["source_pointer"] == "/actual_actor_messages/0/content"
    assert nearest["source_fragment"] == source[nearest["offset"]:]
    assert rows[2]["exact_raw_matches"] == [
        {"source_pointer": "/actual_actor_messages/1/content/1/text", "offset": 0},
    ]
    assert rows[3]["exact_raw_matches"] == rows[3]["nearby_source_fragments"] == []
    assert "PRIVATE" not in json.dumps(rows)
    assert context == original


@pytest.mark.parametrize("reasoning,expected", [
    ('No quotation.', []),
    ('An empty "" quote.', []),
    ('Quote: "He said \\"yes\\"."', ['He said \\"yes\\".']),
    ('Quote: \u201cCaf\u00e9.\u201d', ['Caf\u00e9.']),
])
def test_audit_alignment_quote_boundaries(reasoning, expected):
    """Raw escaped quotations remain raw; unquoted prose is not reinterpreted."""
    from tinytroupe.agent.evidence import audit_source_hints

    result = audit_source_hints({
        "actual_actor_messages": [],
        "complete_proposed_turn": {"reasoning": reasoning},
    })
    assert [row["quoted_text"] for row in result["comparisons"]] == expected


@pytest.mark.parametrize("reasoning", [False, True])
@pytest.mark.parametrize("multi", [False, True])
@pytest.mark.parametrize("verification", [False, True])
@pytest.mark.parametrize("incoming_goals", ["An explicitly unfinished obligation.", [], None])
def test_all_response_shapes_respect_verification_gate(monkeypatch, reasoning, multi, verification, incoming_goals):
    generator = ActionGenerator(
        enable_reasoning_step=reasoning, enable_multi_action_output=multi,
        enable_quality_checks=verification, enable_action_sampling=False,
    )
    turn = proposal(generator)
    original = copy.deepcopy(turn)
    incoming = {"goals": incoming_goals}
    agent = SimpleNamespace(name="Boundary", _mental_state=incoming)
    messages = [{"role": "system", "content": "A custom template without Goals headings."}]
    seen = []

    monkeypatch.setattr(generator, "_generate_tentative_action", lambda *a, **k: (
        turn["actions" if multi else "action"], "assistant", turn,
    ))
    monkeypatch.setattr(generator, "_check_action_quality", lambda *a, **k: (True, 9, ""))

    def check(prompt, context, schema, component):
        seen.append(copy.deepcopy(context))
        return decision(context["complete_proposed_turn"])

    monkeypatch.setattr(grounding, "_send", check)
    actions, role, content, feedback = generator.generate_next_actions(agent, messages)
    assert len(seen) == int(verification)
    assert content == original == turn
    assert feedback == []
    assert role == "assistant"
    assert actions == (turn["actions"] if multi else [turn["action"]])
    if verification:
        assert seen[0]["incoming_cognitive_state"] == incoming
        assert seen[0]["grounding_context"]["incoming_goals_evidence"] == {
            "source_pointer": "/incoming_cognitive_state/goals",
            "original_value": incoming["goals"],
        }
        assert seen[0]["actual_actor_messages"] == generator._with_grounding_note(messages)
    assert messages == [{"role": "system", "content": "A custom template without Goals headings."}]


@pytest.mark.parametrize("repair_rounds", [0, 1, 2])
def test_bounded_repairs_preserve_context_and_unflagged_fields(monkeypatch, repair_rounds):
    generator = ActionGenerator()
    turn = proposal(generator)
    original = copy.deepcopy(turn)
    messages = [{"role": "system", "content": "Actual source."}]
    state = {"goals": "Pending source goal.", "context": []}
    calls = []

    def send(prompt, context, schema, component):
        calls.append((prompt, copy.deepcopy(context)))
        if prompt == "turn_repair.mustache":
            return json.dumps({"/cognitive_state/goals": f"Correction {len(calls) // 2}"})
        completed_repairs = len(calls) // 2
        return decision(
            context["complete_proposed_turn"],
            "/cognitive_state/goals" if completed_repairs < repair_rounds else None,
        )

    monkeypatch.setattr(grounding, "_send", send)
    revised, reports = grounding.ground_turn(
        messages, turn, generator._response_model(), state,
    )
    assert len(calls) == 1 + 2 * repair_rounds
    assert len(reports) == repair_rounds
    expected = copy.deepcopy(original)
    if repair_rounds:
        expected["cognitive_state"]["goals"] = f"Correction {repair_rounds}"
    assert revised == expected
    assert turn == original
    for _, context in calls:
        assert context["actual_actor_messages"] == messages
        assert context["incoming_cognitive_state"] == state
        assert "reported_defects" not in context or "defects" in context["reported_defects"]


@pytest.mark.parametrize("allow_regeneration,allow_correction,expected_calls", [
    (True, False, 2), (False, True, 2), (False, False, 1),
])
def test_rejection_does_not_commit_or_trigger_outer_retry(
    monkeypatch, allow_regeneration, allow_correction, expected_calls,
):
    person = TinyPerson("Grounding exhaustion boundary")
    try:
        generator = person.action_generator
        generator.enable_quality_checks = True
        generator.enable_quality_check_for_persona_adherence = False
        generator.enable_regeneration = allow_regeneration
        generator.enable_direct_correction = allow_correction
        generator.continue_on_failure = True
        turn = proposal(generator)
        actor_calls, check_calls, invalidations = [], [], []

        def generate(*args, **kwargs):
            actor_calls.append(True)
            return turn["actions"], "assistant", copy.deepcopy(turn)

        def send(prompt, context, schema, component):
            check_calls.append(prompt)
            if prompt == "turn_repair.mustache":
                return json.dumps({"/cognitive_state/goals": turn["cognitive_state"]["goals"]})
            return decision(context["complete_proposed_turn"], "/cognitive_state/goals")

        monkeypatch.setattr(generator, "_generate_tentative_action", generate)
        monkeypatch.setattr(grounding, "_send", send)
        monkeypatch.setattr(client(), "invalidate_last_cache_entry", lambda: invalidations.append(True))
        person.listen("A real incoming stimulus.")
        initial_state = copy.deepcopy(person._mental_state)
        initial_memory = copy.deepcopy(person.episodic_memory.retrieve_all())
        with pytest.raises(grounding.TurnGroundingError) as error:
            person.act()
        if expected_calls == 2:
            assert "made no change" in str(error.value)
        assert error.value.proposed_turn == turn
        assert len(check_calls) == expected_calls
        assert len(actor_calls) == 1
        assert invalidations == []
        assert person._mental_state == initial_state
        assert person.episodic_memory.retrieve_all() == initial_memory
        assert person.actions_count == 0
        assert person._actions_buffer == []
    finally:
        TinyPerson.all_agents.pop(person.name, None)


@pytest.mark.parametrize("max_corrections", [0, 1, 2])
def test_changed_but_rejected_repairs_exhaust_the_declared_bound(monkeypatch, max_corrections):
    generator = ActionGenerator()
    turn = proposal(generator)
    original = copy.deepcopy(turn)
    calls = []

    def send(prompt, context, schema, component):
        calls.append(prompt)
        if prompt == "turn_repair.mustache":
            return json.dumps({"/cognitive_state/goals": f"Correction {len(calls) // 2}"})
        return decision(context["complete_proposed_turn"], "/cognitive_state/goals")

    monkeypatch.setattr(grounding, "_send", send)
    with pytest.raises(grounding.TurnGroundingError, match="failed after") as error:
        grounding.ground_turn(
            [{"role": "system", "content": "Actual source."}], turn,
            generator._response_model(), {"goals": "Pending source goal."},
            max_corrections=max_corrections,
        )
    assert len(calls) == 1 + 2 * max_corrections
    assert len(error.value.diagnostics) == 1 + max_corrections
    expected = copy.deepcopy(original)
    if max_corrections:
        expected["cognitive_state"]["goals"] = f"Correction {max_corrections}"
    assert error.value.proposed_turn == expected
    assert turn == original


def test_explicit_opt_out_uses_no_grounding(monkeypatch):
    generator = ActionGenerator(
        enable_grounding_checks=False, enable_quality_checks=False, enable_action_sampling=False,
    )
    turn = proposal(generator)
    monkeypatch.setattr(generator, "_generate_tentative_action", lambda *a, **k: (
        turn["actions"], "assistant", turn,
    ))
    assert generator.generate_next_actions(SimpleNamespace(name="Opt-out"), [])[2] == turn


@pytest.mark.parametrize("enabled", [False, True])
def test_grounding_configuration_survives_serialization(enabled):
    generator = ActionGenerator(enable_grounding_checks=enabled)
    restored = ActionGenerator.from_json(generator.to_json())
    assert restored.enable_grounding_checks is enabled


def test_grounded_turn_is_not_truncated_before_commit(monkeypatch):
    person = TinyPerson("Grounding action-cap boundary")
    try:
        generator = person.action_generator
        generator.enable_quality_checks = True
        generator.enable_quality_check_for_persona_adherence = False
        turn = proposal(generator)
        monkeypatch.setattr(TinyPerson, "MAX_ACTIONS_BEFORE_DONE", 1)
        monkeypatch.setattr(generator, "_generate_tentative_action", lambda *a, **k: (
            turn["actions"], "assistant", turn,
        ))
        monkeypatch.setattr(
            grounding, "_send", lambda prompt, context, schema, component: decision(context["complete_proposed_turn"]),
        )
        person.listen("A current task.")
        initial = copy.deepcopy(person._mental_state)
        with pytest.raises(grounding.TurnGroundingError, match="refusing partial commitment"):
            person.act()
        assert person._mental_state == initial
        assert person.actions_count == 0
    finally:
        TinyPerson.all_agents.pop(person.name, None)


def test_inactive_grounding_subflag_preserves_unsampled_action_limit_behavior(monkeypatch):
    person = TinyPerson("Unchecked action cap")
    try:
        generator = person.action_generator
        generator.enable_quality_checks = False
        assert generator.enable_grounding_checks
        assert not generator.enable_action_sampling
        turn = proposal(generator)
        monkeypatch.setattr(TinyPerson, "MAX_ACTIONS_BEFORE_DONE", 1)
        monkeypatch.setattr(generator, "_generate_tentative_action", lambda *a, **k: (
            turn["actions"], "assistant", turn,
        ))
        person.listen("A current task.")
        actions = person.act(return_actions=True, communication_display=False)
        assert [event["action"]["type"] for event in actions] == ["DONE"]
    finally:
        TinyPerson.all_agents.pop(person.name, None)


def test_failed_soft_quality_fallback_still_requires_grounding(monkeypatch):
    generator = ActionGenerator(
        enable_regeneration=False, enable_direct_correction=False, continue_on_failure=True,
        enable_action_sampling=False,
    )
    turn = proposal(generator)
    monkeypatch.setattr(generator, "_generate_tentative_action", lambda *a, **k: (
        turn["actions"], "assistant", turn,
    ))
    monkeypatch.setattr(generator, "_check_action_quality", lambda *a, **k: (False, 1, "Low soft score."))
    monkeypatch.setattr(grounding, "_send", lambda prompt, context, schema, component: decision(
        context["complete_proposed_turn"], "/cognitive_state/goals",
    ))
    with pytest.raises(grounding.TurnGroundingError):
        generator.generate_next_actions(
            SimpleNamespace(name="Best failed", _mental_state={"goals": []}),
            [{"role": "system", "content": "Source."}],
        )


def test_repetition_preflight_does_not_partially_commit(monkeypatch):
    person = TinyPerson("Grounding repetition boundary")
    try:
        generator = person.action_generator
        generator.enable_quality_checks = True
        generator.enable_quality_check_for_persona_adherence = False
        turn = proposal(generator)
        turn["actions"].insert(1, copy.deepcopy(turn["actions"][0]))
        monkeypatch.setattr(generator, "_generate_tentative_action", lambda *a, **k: (
            turn["actions"], "assistant", turn,
        ))
        monkeypatch.setattr(grounding, "_send", lambda prompt, context, schema, component: decision(
            context["complete_proposed_turn"],
        ))
        person.listen("A current task.")
        initial = copy.deepcopy(person._mental_state)
        with pytest.raises(grounding.TurnGroundingError, match="repetition prevention"):
            person.act()
        assert person._mental_state == initial
        assert person.actions_count == 0
        assert person._actions_buffer == []
    finally:
        TinyPerson.all_agents.pop(person.name, None)


@pytest.mark.parametrize("change", ["missing", "extra", "duplicate", "audit_language"])
def test_decisions_reject_invalid_coverage(change):
    turn = proposal(ActionGenerator())
    decisions = json.loads(decision(turn))
    if change == "missing":
        decisions.pop("/reasoning")
    elif change == "extra":
        decisions["/nonexistent"] = []
    elif change == "duplicate":
        decisions["/cognitive_state/goals"] = ["state_contradiction"] * 2
    else:
        decisions["/reasoning"] = ["unsupported_language"]
    with pytest.raises(ValueError):
        grounding.parse_result(json.dumps(decisions), turn)


@pytest.mark.parametrize("pointer", ["/items/01", "/items/-1", "/items/9", "/a~2", "", "/absent"])
def test_invalid_pointers_fail(pointer):
    with pytest.raises(ValueError):
        grounding.resolve_pointer({"items": ["value"]}, pointer)


def test_escaped_pointers_and_empty_leaves():
    value = {"a/b": {"~": "exact"}, "empty": [], "nil": None}
    assert list(grounding.field_pointers(value)) == ["/a~1b/~0", "/empty", "/nil"]
    assert grounding.resolve_pointer(value, "/a~1b/~0") == "exact"


@pytest.mark.parametrize("replacement", [
    {}, {"/cognitive_state/goals": 5},
    {"/cognitive_state/goals": "new", "/reasoning": "unrequested edit"},
])
def test_repair_rejects_missing_extra_and_nonstring_values(replacement):
    generator = ActionGenerator()
    turn = proposal(generator)
    result = grounding.parse_result(decision(turn, "/cognitive_state/goals"), turn)
    with pytest.raises(ValidationError):
        grounding.apply_replacements(json.dumps(replacement), turn, result, generator._response_model())


def test_repair_cannot_remove_done_or_mutate_input():
    generator = ActionGenerator()
    turn = proposal(generator)
    original = copy.deepcopy(turn)
    result = grounding.parse_result(decision(turn, "/actions/1/type"), turn)
    with pytest.raises(grounding.TurnGroundingError, match="invalid action sequence"):
        grounding.apply_replacements(
            '{"/actions/1/type": "THINK"}', turn, result, generator._response_model(),
        )
    assert turn == original


def test_nonstring_defect_fails_explicitly():
    turn = proposal(ActionGenerator())
    result = grounding.parse_result(decision(turn, "/actions/0/images"), turn)
    with pytest.raises(grounding.TurnGroundingError, match="Only existing string"):
        grounding.repair_model(turn, result)


@pytest.mark.parametrize("location", ["root", "action", "state"])
def test_actor_validation_rejects_extra_fields(location):
    generator = ActionGenerator()
    turn = proposal(generator)
    target = {"root": turn, "action": turn["actions"][0], "state": turn["cognitive_state"]}[location]
    target["unexpected"] = "not in the actor schema"
    with pytest.raises(ValueError, match="outside its actor schema"):
        grounding.validate_turn(turn, generator._response_model())


def test_visual_evidence_is_sent_as_an_actual_image(monkeypatch):
    captured = []
    image = {"type": "image_url", "image_url": {"url": "https://example.invalid/image.png", "detail": "low"}}
    context = {"actual_actor_messages": [
        {"role": "user", "content": [{"type": "text", "text": "Source picture."}, image]},
    ], "complete_proposed_turn": proposal(ActionGenerator())}
    monkeypatch.setitem(config_manager._config, "vision_model", "vision-test-model")

    def capture(messages, **kwargs):
        assert config_manager.get("model") == "vision-test-model"
        captured.append((messages, kwargs))
        return {"content": "captured"}

    monkeypatch.setattr(client(component="ActionGenerator", operation="vision").transport, "send_message", capture)
    assert grounding._send("turn_grounding.mustache", context, grounding.TurnGroundingResult) == "captured"
    messages, kwargs = captured[0]
    assert "model" not in kwargs
    assert kwargs["dedent_messages"] is False
    assert messages[1]["content"][-1] == image
    assert "/actual_actor_messages/0/content/1" in messages[1]["content"][-2]["text"]
    assert json.loads(messages[1]["content"][0]["text"]) == context


@pytest.mark.parametrize("prompt_name", ["turn_grounding.mustache", "turn_repair.mustache"])
def test_inline_image_bytes_are_not_duplicated_as_text(monkeypatch, prompt_name):
    image = {"type": "image_url", "image_url": {
        "url": "data:image/png;base64," + "A" * 100000, "detail": "low",
    }}
    context = {
        "actual_actor_messages": [
            {"role": "user", "content": [{"type": "text", "text": "Actual visual source."}, image]},
        ],
        "complete_proposed_turn": proposal(ActionGenerator()),
    }
    original = copy.deepcopy(context)
    captured = []

    def capture(messages, **kwargs):
        captured.append(messages)
        return {"content": "captured"}

    monkeypatch.setattr(client(component="ActionGenerator", operation="vision").transport, "send_message", capture)
    grounding._send(prompt_name, context, grounding.TurnGroundingResult)
    parts = captured[0][1]["content"]
    delivered = json.loads(parts[0]["text"])
    expected = copy.deepcopy(original)
    pointer = "/actual_actor_messages/0/content/1"
    expected["actual_actor_messages"][0]["content"][1]["image_url"]["url"] = (
        f"[Image supplied separately at {pointer}]"
    )
    assert delivered == expected
    assert parts[-1] == image
    assert parts[-2]["text"] == f"Source image at {pointer}"
    assert "base64," not in parts[0]["text"]
    assert context == original


@pytest.mark.parametrize("multi", [False, True])
@pytest.mark.parametrize("prompt_name", ["turn_grounding.mustache", "turn_repair.mustache"])
@pytest.mark.parametrize("check_grounding", [False, True])
def test_check_prompt_appendices_follow_the_active_scope(
    monkeypatch, multi, prompt_name, check_grounding,
):
    captured = []
    generator = ActionGenerator(enable_multi_action_output=multi)
    context = {
        "actual_actor_messages": [{"role": "system", "content": "Source."}],
        "complete_proposed_turn": proposal(generator),
        "grounding_context": {"grounding_checks_enabled": check_grounding},
    }

    def capture(messages, **kwargs):
        captured.append(messages)
        return {"content": "captured"}

    monkeypatch.setattr(client().transport, "send_message", capture)
    grounding._send(prompt_name, context, grounding.TurnGroundingResult)
    expected = (grounding.PROMPTS / prompt_name).read_text(encoding="utf-8")
    if not multi:
        expected += "\n" + (grounding.PROMPTS / "turn_single_action.mustache").read_text(
            encoding="utf-8",
        )
    if check_grounding:
        contract = (
            "Return only the corrections required by the supplied response schema."
            if prompt_name == "turn_repair.mustache"
            else "Return the original typed verdict, with no free-form reasoning."
        )
        expected += (grounding.PROMPTS / "grounding_boundaries.mustache").read_text(
            encoding="utf-8",
        ).replace("{{output_contract}}", contract)
        expected += (grounding.PROMPTS / "turn_grounding_materiality.mustache").read_text(
            encoding="utf-8",
        )
    sent = captured[0][0]["content"]
    assert sent == expected
    if not multi:
        assert "one step within a turn" in sent
        assert "do not change THINK into" in sent


@pytest.mark.parametrize("response", [None, {}, {"content": None}])
def test_missing_grounding_response_is_not_an_outer_retry_signal(monkeypatch, response):
    turn = proposal(ActionGenerator())
    context = {
        "actual_actor_messages": [{"role": "system", "content": "Source."}],
        "complete_proposed_turn": turn,
    }
    monkeypatch.setattr(client().transport, "send_message", lambda *a, **k: response)
    with pytest.raises(grounding.TurnGroundingError, match="no structured response") as error:
        grounding._send("turn_grounding.mustache", context, grounding.response_model(turn))
    assert error.value.proposed_turn == turn


def test_soft_correction_preserves_multiaction_shape_and_final_done(monkeypatch):
    generator = ActionGenerator()
    turn = proposal(generator)
    original = copy.deepcopy(turn)
    monkeypatch.setattr("tinytroupe.utils.extract_observed_vs_expected_rules", lambda _, model_component: "rule")
    monkeypatch.setattr("tinytroupe.utils.correct_according_to_rule", lambda value, _, model_component: value + " corrected")
    actions, _, revised = generator._correct_action(
        turn["actions"][:-1], "feedback", "assistant", turn,
    )
    assert actions == revised["actions"]
    assert revised["actions"][0]["content"] == "My opinion. corrected"
    assert revised["actions"][-1] == original["actions"][-1]
    assert "action" not in revised
    assert turn == original


@pytest.mark.parametrize("multi", [False, True])
def test_native_actor_prompt_matches_selected_response_shape(multi):
    person = TinyPerson(f"Actor output-shape boundary {multi}")
    person.action_generator.enable_multi_action_output = multi
    prompt = person.generate_agent_system_prompt()
    output = prompt.split("\nOutput:\n", 1)[1].split("\n## Thought process", 1)[0]
    fields = person.action_generator._response_model().model_fields
    if multi:
        assert "actions" in fields
        assert "full sequence of actions for this turn" in output
        assert '{"actions": [' in output
        assert "exactly one next action" not in output
    else:
        assert "action" in fields
        assert "exactly one next action" in output
        assert '{"action": {' in output
        assert "A new response does not start a new turn" in output
        assert "full sequence of actions" not in output
        assert '{"actions": [' not in output
