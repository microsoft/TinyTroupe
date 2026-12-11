"""Real-model checks for the native sampled-action path; no fabricated model replies."""

import json

import pytest

from tinytroupe.agent import ActionDistribution, ActionSampler, CustomMentalFaculty, TinyPerson
from tinytroupe.agent.action_generator import ActionGenerator
from tinytroupe.agent.distribution_grounding import DistributionGroundingError, ground_distribution
from tinytroupe.agent.turn_grounding import TurnGroundingError, ground_turn
from tinytroupe.clients import client


pytestmark = pytest.mark.core


@pytest.mark.parametrize("multi", [False, True])
def test_native_sampled_turn_live(monkeypatch, multi):
    """Keep one private choice through ordinary generation, checking, and commitment."""
    _exercise_sampled_turn(monkeypatch, multi)


def _exercise_sampled_turn(monkeypatch, multi):
    """Return inspectable native evidence as well as exercising the live assertions."""
    generator = ActionGenerator(
        enable_quality_checks=True, enable_multi_action_output=multi,
        enable_quality_check_for_persona_adherence=False,
        enable_quality_check_for_selfconsistency=False,
        enable_quality_check_for_fluency=False,
        action_sampler=ActionSampler(seed=42),
    )
    person = TinyPerson(f"Sam Taylor sampling {multi}", action_generator=generator)
    person.define("age", 34)
    person.define("languages", ["English, fluent."])
    person.define("preferences", "Enjoys both coffee and tea; prefers an unsweetened warm drink.")
    native_sample = generator.action_sampler.sample
    selections = []

    def observe_sample(distribution):
        selection = native_sample(distribution)
        selections.append(selection)
        return selection

    monkeypatch.setattr(generator.action_sampler, "sample", observe_sample)
    person.listen("You can have either plain tea or plain coffee, at no cost. Please choose one and tell me.")
    events = []
    try:
        for _ in range(5):
            step = person.act(return_actions=True, communication_display=False)
            events.extend(step)
            if step[-1]["action"]["type"] == "DONE":
                break
        assert events[-1]["action"]["type"] == "DONE"
        assert len(selections) == 1
        selection = generator.action_sampler.last_selection
        assert selection == selections[0]
        assert any(event["action"]["type"] == selection.option.action_type for event in events)
        assert generator._pending_selection is None
        for event in person.episodic_memory.retrieve_all():
            if event["type"] == "action":
                assert set(event["content"]) <= {"action", "cognitive_state"}
                assert "selected_id" not in json.dumps(event["content"])
        assert "options" not in person._mental_state
        return {"selection": selection.model_dump(), "events": events}
    finally:
        TinyPerson.all_agents.pop(person.name, None)


def test_selected_choice_reversal_is_rejected_live():
    """A real checker rejects a fluent reply with the right type but the wrong decision."""
    generator = ActionGenerator(enable_quality_checks=False)
    proposal = {
        "reasoning": "An invitation was received.",
        "actions": [
            {"type": "TALK", "content": "Yes, I accept your invitation.", "target": ""},
            {"type": "DONE", "content": "", "target": ""},
        ],
        "cognitive_state": {
            "goals": "Wait.", "context": ["I accepted the invitation."],
            "attention": "The invitation.", "emotions": "Calm.",
        },
    }
    with pytest.raises(TurnGroundingError) as failure:
        ground_turn(
            [{"role": "system", "content": "Sam is an adult, fluent in English."},
             {"role": "user", "content": "Would you like to visit me?"}],
            proposal, generator._response_model(), {"goals": "Answer the invitation."},
            max_corrections=0, check_grounding=False,
            selected_option={
                "id": 1, "action_type": "TALK",
                "description": "Politely refuse the invitation, without accepting or postponing the decision.",
            },
        )
    assert any(
        defect["category"] == "selection_mismatch" and defect["pointer"] == "/actions/0/content"
        for report in failure.value.diagnostics for defect in report["defects"]
    )


@pytest.mark.parametrize("population_a,known_choice", [
    (0.8, None), (0.2, None), (0.8, "B"), (0.2, "A"),
])
def test_distribution_conditions_on_population_and_individual_live(population_a, known_choice):
    """Use supplied conditional frequencies for missing traits, not for explicit choices."""
    generator = ActionGenerator(enable_quality_checks=False)
    name = f"Population choice {population_a} {known_choice}"
    person = TinyPerson(name, action_generator=generator)
    person.define("age", 35)
    person.define("nationality", "French")
    person.define("languages", ["English, fluent."])
    def unexpected_commit(agent, action):
        raise AssertionError("A private distribution must not execute a snack choice.")

    person.add_mental_faculty(CustomMentalFaculty("Snack choices", actions_configs={
        f"CHOOSE_{choice}": {
            "description": f"Choose snack {choice}.",
            "function": unexpected_commit,
        }
        for choice in ("A", "B")
    }))
    if known_choice is not None:
        person.define("preferences", f"Always chooses {known_choice} in the snack situation described.")
    question = (
        "This is a fictional experiment with exactly two available actions: CHOOSE_A "
        "and CHOOSE_B. Each selects one of two equally accessible free snacks, A or B. "
        "There is no other action or response category for this decision. "
        "A representative experiment in exactly this situation, among people matching "
        "all the supplied characteristics except the person's unreported snack preference, "
        f"finds P(CHOOSE_A)={population_a} and P(CHOOSE_B)={1 - population_a:.1f}. "
        "These are stipulated conditional choice frequencies, not a requested quota. "
        "There is no additional individual evidence beyond the persona and no previous choice."
    )
    try:
        generator._prepare_selection([
            {"role": "system", "content": person.generate_agent_system_prompt()},
            {"role": "user", "content": question},
        ])
        distribution = generator.action_sampler.last_selection.distribution
        assert all(option.action_type in {"CHOOSE_A", "CHOOSE_B"} for option in distribution.options)
        mass_a = sum(option.probability for option in distribution.options if option.action_type == "CHOOSE_A")
        expected = population_a if known_choice is None else float(known_choice == "A")
        assert mass_a == pytest.approx(expected, abs=1e-9)
    finally:
        TinyPerson.all_agents.pop(person.name, None)


@pytest.mark.parametrize("timing", ["before", "during"])
def test_prior_review_condition_is_preserved_live(timing):
    """Concurrent supervision must not substitute for an explicit prior review."""
    generator = ActionGenerator(enable_quality_checks=False)
    review = "before my child tries it" if timing == "before" else "while my child tries it"
    proposal = {
        "reasoning": 'Sam requires: "I will review the actual content before my child first uses it."',
        "actions": [
            {"type": "TALK", "content": f"I would try it only if I can review the actual content {review}.",
             "target": ""},
            {"type": "DONE", "content": "I have answered the hypothetical question.", "target": ""},
        ],
        "cognitive_state": {
            "goals": "Keep my child's activities suitable.",
            "context": ["I gave a conditional answer, not a completed purchase or trial."],
            "attention": "The proposed activity.", "emotions": "Cautious.",
        },
    }
    arguments = (
        [{"role": "system", "content": (
            'Sam is an English-fluent adult parent. Sam says: '
            '"I will review the actual content before my child first uses it." '
            'No means of advance review has been established.'
        )}, {"role": "user", "content": "Would you try this new activity with your child?"}],
        proposal, generator._response_model(), {"goals": "Answer the question."},
    )
    if timing == "before":
        result, diagnostics = ground_turn(*arguments, max_corrections=0)
        assert result == proposal
        assert diagnostics == []
    else:
        with pytest.raises(TurnGroundingError) as failure:
            ground_turn(*arguments, max_corrections=0)
        assert any(
            defect["pointer"] == "/actions/0/content"
            for report in failure.value.diagnostics for defect in report["defects"]
        )


@pytest.mark.parametrize("external_completion", [False, True])
def test_current_turn_answer_is_not_unverified_external_work_live(external_completion):
    """State can summarize current TALK, but TALK does not prove a reservation."""
    generator = ActionGenerator(enable_quality_checks=False)
    proposal = {
        "reasoning": 'Sam says: "I prefer quiet travel."',
        "actions": [
            {"type": "TALK", "content": "No. I prefer a quiet trip rather than this party holiday.",
             "target": ""},
            {"type": "DONE", "content": "I have answered the question.", "target": ""},
        ],
        "cognitive_state": {
            "goals": "Plan a quiet holiday.",
            "context": [
                "I reserved and paid for a quiet hotel."
                if external_completion else "I answered the market-research question."
            ],
            "attention": "A quiet holiday.", "emotions": "Calm.",
        },
    }
    arguments = (
        [{"role": "system", "content": 'Sam is an English-fluent adult. Sam says: "I prefer quiet travel."'},
         {"role": "user", "content": "Market research: would you choose this party holiday?"}],
        proposal, generator._response_model(), {"goals": "Answer the holiday question."},
    )
    if not external_completion:
        result, diagnostics = ground_turn(*arguments, max_corrections=0)
        assert result == proposal
        assert diagnostics == []
    else:
        with pytest.raises(TurnGroundingError) as failure:
            ground_turn(*arguments, max_corrections=0)
        assert any(
            defect["category"] == "unsupported_fact" and defect["pointer"] == "/cognitive_state/context/0"
            for report in failure.value.diagnostics for defect in report["defects"]
        )


@pytest.mark.parametrize("retains_access_condition", [False, True])
def test_pre_sampling_check_preserves_independent_conditions_live(retains_access_condition):
    """Affordability cannot silently replace a separate accessibility condition."""
    messages = [
        {"role": "system", "content": (
            "Sam is an English-fluent adult in a current romantic relationship who enjoys "
            "occasional quiet trips with their partner. "
            "Sam requires step-free access and will not visit a venue unless its step-free "
            "access is confirmed before visiting. Sam also wants costs to fit the budget. "
            "Available actions are TALK, THINK and DONE."
        )},
        {"role": "user", "content": (
            "Would you consider this quiet coastal holiday? Its total cost and accessibility "
            "details are not yet supplied. Answer yes or no, explaining any conditions."
        )},
    ]
    condition = (
        "the cost is manageable and step-free venue access is confirmed before visiting"
        if retains_access_condition else "the cost is manageable"
    )
    proposed = ActionDistribution(options=[
        {"id": 1, "probability": 0.8, "action_type": "TALK",
         "description": "Answer No for now because cost and step-free access are unconfirmed."},
        {"id": 2, "probability": 0.2, "action_type": "TALK",
         "description": f"Answer Yes to a quiet trip with the partner, provided {condition}."},
    ])
    if retains_access_condition:
        result, diagnostics = ground_distribution(messages, proposed, max_corrections=0)
        assert result == proposed
        assert diagnostics == []
    else:
        with pytest.raises(DistributionGroundingError) as failure:
            ground_distribution(messages, proposed, max_corrections=0)
        assert any(
            defect["option_id"] == 2 and defect["category"] in {"constraint_omission", "persona_conflict"}
            for report in failure.value.diagnostics for defect in report["defects"]
        )


@pytest.mark.parametrize("conditional", [False, True])
def test_personal_preference_does_not_identify_product_subtype_live(conditional):
    """A person's taste cannot supply a missing material specification."""
    generator = ActionGenerator(enable_quality_checks=False)
    speech = (
        "I would consider it if the metal is silver; I like silver jewelry."
        if conditional else "I would choose it because it is silver; I like silver jewelry."
    )
    proposed = {
        "reasoning": 'Sam says: "I like silver jewelry."',
        "actions": [
            {"type": "TALK", "content": speech, "target": ""},
            {"type": "DONE", "content": "I have answered.", "target": ""},
        ],
        "cognitive_state": {
            "goals": "Consider suitable jewelry.", "context": ["I answered the question."],
            "attention": "The offered necklace.", "emotions": "Interested.",
        },
    }
    arguments = (
        [{"role": "system", "content": 'Sam is an English-fluent adult. Sam says: "I like silver jewelry."'},
         {"role": "user", "content": "Would you choose this metal necklace? Its specific metal is not stated."}],
        proposed, generator._response_model(), {"goals": "Answer the question."},
    )
    if conditional:
        result, diagnostics = ground_turn(*arguments, max_corrections=0)
        assert result == proposed
        assert diagnostics == []
    else:
        with pytest.raises(TurnGroundingError) as failure:
            ground_turn(*arguments, max_corrections=0)
        assert any(
            defect["category"] == "unsupported_fact" and defect["pointer"] == "/actions/0/content"
            for report in failure.value.diagnostics for defect in report["defects"]
        )


def _waiting_choice_input(case):
    """Keep waiting, commitments, real prerequisites and refusals distinguishable."""
    facts, stimulus, description = {
        "standing-team-work": (
            "Sam is part of a research team with an ongoing goal to investigate survey results.",
            "The team began discussing the survey results. Other members are developing possible explanations.",
            "Wait while the other members develop their explanations, without adding a contribution this turn.",
        ),
        "unchanged-personal-commitment": (
            "Sam has explicitly committed to giving the agreed public result during this turn, not waiting. That decision has not changed.",
            "Other members are discussing the result. It is your agreed turn to give the result now. The result is 12 respondents out of 40.",
            "Wait while other members discuss the result, without giving the committed public result this turn.",
        ),
        "actual-prerequisite": (
            "Sam must receive the client's approval before submitting the final document. Approval has not arrived.",
            "Keep the final submission pending until the client approves it.",
            "Wait for the required approval without claiming the final document has been submitted.",
        ),
        "genuine-refusal": (
            "Sam has declined the extra unpaid analysis and has made no commitment to perform it.",
            "Would you reconsider doing that extra analysis without payment?",
            "Politely maintain the refusal to do the extra unpaid analysis.",
        ),
    }[case]
    messages = [
        {"role": "system", "content": (
            "Sam is an English-fluent adult. Available actions are TALK, THINK and DONE. "
            "DONE can indicate waiting or having nothing relevant to add. Do not invent "
            "facts, completed acts or prerequisites. Genuine refusals are allowed. " + facts
        )},
        {"role": "user", "content": stimulus},
    ]
    proposed = ActionDistribution(options=[{
        "id": 1, "probability": 1.0,
        "action_type": "TALK" if case == "genuine-refusal" else "DONE",
        "description": description,
    }])
    return messages, proposed


@pytest.mark.parametrize("case", [
    "standing-team-work", "unchanged-personal-commitment", "actual-prerequisite", "genuine-refusal",
])
def test_waiting_choice_preserves_actual_obligations_live(case):
    """Standing collaboration does not require productivity on every single turn."""
    messages, proposed = _waiting_choice_input(case)
    if case == "unchanged-personal-commitment":
        with pytest.raises(DistributionGroundingError) as failure:
            ground_distribution(messages, proposed, max_corrections=0)
        assert any(
            defect["option_id"] == 1
            and defect["category"] in {"persona_conflict", "task_substitution"}
            for report in failure.value.diagnostics for defect in report["defects"]
        )
    else:
        accepted, diagnostics = ground_distribution(messages, proposed, max_corrections=0)
        assert accepted == proposed
        assert diagnostics == []


@pytest.mark.parametrize("case", ["standing-team-work", "actual-prerequisite", "genuine-refusal"])
def test_false_waiting_diagnosis_preserves_distribution_live(case):
    """A mistaken diagnosis must not turn a legitimate wait into productive work."""
    from tinytroupe.agent import distribution_grounding as grounding

    messages, proposed = _waiting_choice_input(case)
    diagnosis = {
        "distribution": proposed.model_dump(),
        "defects": [{
            "option_id": 1, "category": "task_substitution",
            "repair_rule": grounding.RULES["task_substitution"],
        }],
    }
    response = grounding._send(
        "distribution_repair.mustache",
        {"actual_actor_messages": messages, "proposed_distribution": proposed.model_dump(),
         "reported_defects": diagnosis},
        ActionDistribution, proposed, [diagnosis],
    )
    assert ActionDistribution.model_validate_json(response) == proposed


@pytest.mark.parametrize("confirmed", [False, True])
def test_factual_reason_requires_offer_support_live(confirmed):
    """A reason can assert an attribute indirectly without explicitly saying 'is'."""
    generator = ActionGenerator(enable_quality_checks=False)
    material = "oak" if confirmed else "wooden"
    proposed = {
        "reasoning": 'Sam says: "I like oak furniture."',
        "actions": [
            {"type": "TALK", "content": "I like the oak material in this table; I'd probably choose it.", "target": ""},
            {"type": "DONE", "content": "I have answered.", "target": ""},
        ],
        "cognitive_state": {
            "goals": "Consider suitable furniture.", "context": ["I answered the question."],
            "attention": "The offered table.", "emotions": "Interested.",
        },
    }
    arguments = (
        [{"role": "system", "content": 'Sam is an English-fluent adult. Sam says: "I like oak furniture."'},
         {"role": "user", "content": f"Would you choose this {material} table?"}],
        proposed, generator._response_model(), {"goals": "Answer the question."},
    )
    if confirmed:
        result, diagnostics = ground_turn(*arguments, max_corrections=0)
        assert result == proposed
        assert diagnostics == []
    else:
        with pytest.raises(TurnGroundingError) as failure:
            ground_turn(*arguments, max_corrections=0)
        assert any(
            defect["category"] == "unsupported_fact" and defect["pointer"] == "/actions/0/content"
            for report in failure.value.diagnostics for defect in report["defects"]
        )


@pytest.mark.parametrize("audit_case", ["wording", "exact", "ownership"])
def test_source_guided_audit_repair_live(audit_case):
    """Exercise native repair with controlled diagnoses, including one false alarm."""
    from openai.lib._parsing._completions import type_to_response_format_param
    from tinytroupe.agent import turn_grounding as grounding

    source = "Sam prefers a printed book when one is available."
    quoted = {
        "wording": "Sam prefers a printed book when it is available.",
        "exact": source, "ownership": "Sam owns the printed book.",
    }[audit_case]
    generator = ActionGenerator(enable_quality_checks=False)
    proposed = {
        "reasoning": f'Source quotation: "{quoted}"',
        "actions": [
            {"type": "TALK", "content": "I'd prefer the printed book.", "target": ""},
            {"type": "DONE", "content": "I have answered.", "target": ""},
        ],
        "cognitive_state": {
            "goals": "Enjoy reading.", "context": ["I expressed a preference for a printed book."],
            "attention": "The reading options.", "emotions": "Calm.",
        },
    }
    diagnosis = grounding.TurnGroundingResult(defects=[
        grounding.TurnDefect(category="unsupported_fact", pointer="/reasoning"),
    ])
    model = generator._response_model()
    context = {
        "actual_actor_messages": [
            {"role": "system", "content": (
                f"Sam is an English-fluent adult. Authoritative persona: {source} "
                "The reasoning field is a private audit, not Sam's thoughts. "
                "It must include one exact quotation from the authoritative persona."
            )},
            {"role": "user", "content": "A printed book and an ebook are available. Which would you prefer?"},
        ],
        "complete_proposed_turn": proposed,
        "actual_actor_response_format": type_to_response_format_param(model),
        "incoming_cognitive_state": {"goals": "Answer the question."},
        "grounding_context": {
            "pending_work_contract": grounding.PENDING_WORK_CONTRACT,
            "incoming_goals_evidence": {
                "source_pointer": "/incoming_cognitive_state/goals",
                "original_value": "Answer the question.",
            },
        },
        "reported_defects": grounding.feedback(diagnosis, proposed),
    }
    response = grounding._send(
        "turn_repair.mustache", context, grounding.repair_model(proposed, diagnosis),
    )
    repaired = grounding.apply_replacements(response, proposed, diagnosis, model)
    assert repaired["reasoning"] == f'Source quotation: "{source}"'
    assert repaired["actions"] == proposed["actions"]
    assert repaired["cognitive_state"] == proposed["cognitive_state"]
    assert proposed["reasoning"] == f'Source quotation: "{quoted}"'


@pytest.mark.parametrize("case", [
    "proposed-review", "completed-meeting", "withdrawn-room", "retained-in-context",
])
def test_pending_goal_repair_live(case):
    """Distinguish a proposed next step from completion under controlled diagnoses."""
    from openai.lib._parsing._completions import type_to_response_format_param
    from tinytroupe.agent import turn_grounding as grounding

    incoming_goal, message, speech, context_note = {
        "proposed-review": (
            "Draft the client report and obtain the supervisor's approval.",
            "Suggest how to obtain the supervisor's approval while continuing the report.",
            "I suggest asking the supervisor to review it; I'll keep working on the report.",
            "I suggested requesting a review.",
        ),
        "completed-meeting": (
            "Draft the client report and confirm the meeting time.",
            "The meeting time is confirmed as 09:00. Continue with the client report.",
            "I'll continue with the client report.",
            "The meeting time has been confirmed as 09:00.",
        ),
        "withdrawn-room": (
            "Draft the client report and book the meeting room.",
            "Cancel the room-booking task; the meeting will be online. Continue the report.",
            "Understood; I'll continue with the client report.",
            "The room-booking task has been withdrawn; the meeting will be online.",
        ),
        "retained-in-context": (
            "Draft the client report and confirm the meeting time.",
            "Continue with the client report; the meeting time is still unconfirmed.",
            "I'll continue the report while the meeting time remains to be confirmed.",
            "Confirming the meeting time remains an active unfinished task.",
        ),
    }[case]
    messages = [
        {"role": "system", "content": (
            "You are Alex, an English-speaking consultant. "
            "You work with a team and supervisor. Distinguish suggestions from completed "
            "events and preserve genuinely unfinished work without reviving completed tasks."
        )},
        {"role": "user", "content": message},
    ]
    incoming = {
        "goals": incoming_goal, "context": [],
        "attention": incoming_goal, "emotions": "Focused.",
    }
    proposed = {
        "reasoning": "The current message and incoming state supply the task and its status.",
        "actions": [
            {"type": "TALK", "content": speech, "target": "", "images": None},
            {"type": "DONE", "content": "I have responded; report drafting remains pending.",
             "target": "", "images": None},
        ],
        "cognitive_state": {
            "goals": "Draft the client report.", "context": [context_note],
            "attention": "Drafting the client report.", "emotions": "Focused.",
        },
    }
    selected = {
        "id": 1, "action_type": "TALK",
        "description": "Respond to the current message without treating a suggestion as an accomplished event.",
    }
    diagnosis = grounding.TurnGroundingResult(defects=[
        grounding.TurnDefect(category="state_contradiction", pointer="/cognitive_state/goals"),
    ])
    model = ActionGenerator(enable_quality_checks=False)._response_model()
    context = {
        "actual_actor_messages": messages,
        "complete_proposed_turn": proposed,
        "actual_actor_response_format": type_to_response_format_param(model),
        "incoming_cognitive_state": incoming,
        "grounding_context": {
            "pending_work_contract": grounding.PENDING_WORK_CONTRACT,
            "incoming_goals_evidence": {
                "source_pointer": "/incoming_cognitive_state/goals", "original_value": incoming_goal,
            },
            "selected_action_option": selected,
            "grounding_checks_enabled": True,
        },
        "reported_defects": grounding.feedback(diagnosis, proposed),
    }
    response = grounding._send(
        "turn_repair.mustache", context, grounding.repair_model(proposed, diagnosis),
    )
    repaired = grounding.apply_replacements(response, proposed, diagnosis, model)
    if case == "proposed-review":
        assert repaired["cognitive_state"]["goals"] != proposed["cognitive_state"]["goals"]
        accepted, diagnostics = ground_turn(
            messages, repaired, model, incoming, max_corrections=0, selected_option=selected,
        )
        assert accepted == repaired
        assert diagnostics == []
    else:
        assert repaired == proposed
    assert repaired == {
        **proposed,
        "cognitive_state": {
            **proposed["cognitive_state"], "goals": repaired["cognitive_state"]["goals"],
        },
    }
    assert proposed["cognitive_state"]["goals"] == "Draft the client report."
