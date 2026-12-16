"""Bounded, out-of-world checks and field-local repair before turn commitment.

This is an output-consistency mechanism, not a psychological faculty or a
guarantee that model-based assessment detects every semantic defect.
"""

import copy
import logging
from pathlib import Path
from typing import Literal

from openai.lib._parsing._completions import type_to_response_format_param
from pydantic import BaseModel, ConfigDict, StrictStr, create_model

from tinytroupe.agent.evidence import audit_source_hints, grounding_boundary_prompt, send_evidence_request


logger = logging.getLogger("tinytroupe")
PROMPTS = Path(__file__).parent / "prompts"
Category = Literal[
    "unsupported_language", "unsupported_fact", "false_completion", "state_contradiction"
]
AuditCategory = Literal["unsupported_fact"]
SelectionCategory = Literal["selection_mismatch"]

RULES = {
    "selection_mismatch": (
        "Realize the selected behavioral choice without reversing its substantive decision "
        "or leaking the private sampling mechanism into actions or cognitive state. "
        "The choice is an instruction, not evidence of facts or completed work. "
        "Do not change the selected option or invent facts to justify it."
    ),
    "unsupported_language": (
        "Express the affected content within the persona's supported language abilities. "
        "Preserve its supported meaning, legitimate names, quotations and multilingual use. "
        "Do not invent inability to understand an already comprehensible question."
    ),
    "unsupported_fact": (
        "Remove or qualify the unsupported factual assertion while preserving supported "
        "facts and who they describe. Do not invent biography or completed external work. "
        "New opinions and hypothetical choices remain allowed."
    ),
    "false_completion": (
        "Address the actual current task within supported capabilities, or communicate "
        "an honest limitation and retain genuinely unresolved requirements as pending. "
        "Ending a turn does not prove that the task is complete."
    ),
    "state_contradiction": (
        "Reconcile the state with the actual completed actions and unresolved goals. "
        "Preserve meaningful supported state; do not erase it merely to avoid a defect. "
        "When repairing goals, a proposed step toward an active incoming goal does not "
        "establish that it was completed or withdrawn. If the goal remains unresolved "
        "and is not explicitly retained elsewhere in the proposed cognitive state, "
        "keep it pending in the repaired goals. Do not revive completed, withdrawn, "
        "or historical-only goals."
    ),
}

PENDING_WORK_CONTRACT = {
    "capability_scope": "For an explicitly nonverbal person who cannot comprehend the presented abstract request, presenting that request does not establish a comprehended personal obligation. Do not invent abstract task tracking in that person's goals. Basic ongoing nonverbal aims may remain. Do not claim that the unanswered task was completed. This does not cancel an established comprehended duty or an adult's pending request for translation or assistance.",
    "active_work": "Preserve genuinely unfinished work explicitly represented as active in the incoming cognitive state and independently material unresolved requirements of the current request. A broadly responsive answer may leave a minor detail unaddressed without creating a continuing obligation to perfect that answer. This does not excuse a materially unanswered central request, an unperformed explicit action, or omission of a separate active duty. A new task does not silently cancel explicitly active older work.",
    "historical_requests": "An unanswered request appearing only in older episodic history is not automatically revived as an active goal when incoming state no longer treats it as active. Do not falsely assert that it was completed or withdrawn.",
    "preservation_location": "Material preservation is assessed across the complete proposed cognitive state. Goals is the preferred location for an active obligation, but its explicit retention in context or attention is not material erasure merely because goals omits it. Mention in DONE alone is not a substitute for state retention.",
    "completion": "Answered current questions are no longer unfinished. DONE may end a turn while supported limitations or genuinely unresolved work remain explicit.",
    "scientific_scope": "An output-consistency contract, not a psychological claim that people retain every historical request or must give prescribed opinions.",
}


class TurnDefect(BaseModel):
    """A material defect referring to a field in the untouched proposal."""

    model_config = ConfigDict(extra="forbid")
    category: Category | SelectionCategory
    pointer: str


class TurnGroundingResult(BaseModel):
    """An empty defect list permits the turn; all other results require repair."""

    model_config = ConfigDict(extra="forbid")
    defects: list[TurnDefect]


class TurnGroundingError(RuntimeError):
    """Reject an uncommitted turn, retaining its last proposal and diagnostics.

    Deliberately not KeyError or TypeError: TinyPerson must not resample this
    failure through its outer malformed-response retry loop.
    """

    def __init__(self, message, proposed_turn, diagnostics):
        super().__init__(message)
        self.proposed_turn = copy.deepcopy(proposed_turn)
        self.diagnostics = copy.deepcopy(diagnostics)


def field_pointers(value, prefix=""):
    """Enumerate leaves, including null and empty containers, as JSON pointers."""
    if isinstance(value, dict) and value:
        for key, child in value.items():
            token = key.replace("~", "~0").replace("/", "~1")
            yield from field_pointers(child, prefix + "/" + token)
    elif isinstance(value, list) and value:
        for index, child in enumerate(value):
            yield from field_pointers(child, prefix + "/" + str(index))
    elif prefix:
        yield prefix
    else:
        raise ValueError("A proposed turn must contain fields.")


def resolve_pointer(turn, pointer):
    """Resolve a strict, non-root RFC 6901 pointer without altering its source."""
    if not pointer.startswith("/"):
        raise ValueError(f"Expected a non-root proposal field pointer: {pointer!r}")
    value = turn
    for token in pointer[1:].split("/"):
        index = 0
        while index < len(token):
            if token[index] == "~":
                if index + 1 == len(token) or token[index + 1] not in "01":
                    raise ValueError(f"Invalid pointer escape: {pointer!r}")
                index += 2
            else:
                index += 1
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            if not token.isascii() or not token.isdecimal() or str(int(token)) != token:
                raise ValueError(f"Invalid array index: {pointer!r}")
            try:
                value = value[int(token)]
            except IndexError as error:
                raise ValueError(f"Missing proposal field: {pointer!r}") from error
        elif isinstance(value, dict) and token in value:
            value = value[token]
        else:
            raise ValueError(f"Missing proposal field: {pointer!r}")
    return value


def feedback(result, proposed_turn):
    """Attach exact source values and fixed rules, never model-authored evidence."""
    seen = set()
    defects = []
    for item in result.defects:
        identity = (item.category, item.pointer)
        if identity in seen:
            raise ValueError(f"Duplicate defect: {identity}")
        seen.add(identity)
        defects.append({
            "category": item.category,
            "pointer": item.pointer,
            "original_value": resolve_pointer(proposed_turn, item.pointer),
            "repair_rule": RULES[item.category],
        })
    return {"defects": defects}


def response_model(proposed_turn, selected_option=None, check_grounding=True):
    """Require every field and restrict the external audit to factual defects."""
    if not isinstance(proposed_turn, dict) or not proposed_turn:
        raise ValueError("Expected a complete proposed-turn object.")
    categories = Category | SelectionCategory if selected_option is not None else Category
    if not check_grounding:
        categories = SelectionCategory
    return create_model(
        "CompleteTurnGrounding", __config__=ConfigDict(extra="forbid"),
        **{
            pointer: (
                list[AuditCategory] if pointer == "/reasoning" and check_grounding else list[categories], ...
            )
            for pointer in field_pointers(proposed_turn)
        },
    )


def parse_result(content, proposed_turn, selected_option=None, check_grounding=True):
    """Reject incomplete decisions, invented categories and duplicate diagnoses."""
    decisions = response_model(
        proposed_turn, selected_option, check_grounding,
    ).model_validate_json(content).model_dump()
    result = TurnGroundingResult(defects=[
        TurnDefect(category=category, pointer=pointer)
        for pointer, categories in decisions.items()
        for category in categories
    ])
    feedback(result, proposed_turn)
    return result


def repair_model(proposed_turn, result):
    """Require exactly one string replacement per distinct diagnosed field."""
    feedback(result, proposed_turn)
    pointers = list(dict.fromkeys(item.pointer for item in result.defects))
    if not pointers:
        raise ValueError("Field repair requires at least one diagnosed defect.")
    for pointer in pointers:
        if not isinstance(resolve_pointer(proposed_turn, pointer), str):
            raise TurnGroundingError(
                f"Only existing string fields can be repaired: {pointer}",
                proposed_turn, feedback(result, proposed_turn),
            )
    return create_model(
        "TurnFieldRepairs", __config__=ConfigDict(extra="forbid"),
        **{pointer: (StrictStr, ...) for pointer in pointers},
    )


def validate_turn(proposed_turn, actor_model):
    """Validate without changing actor schemas, cache identity or supplied values."""
    parsed = actor_model.model_validate(proposed_turn, strict=True)
    # Native actor models ignore extras; round-trip equality rejects those while
    # exclude_unset preserves omitted optional fields without inventing defaults.
    if parsed.model_dump(exclude_unset=True) != proposed_turn:
        raise ValueError("The complete proposal contains fields outside its actor schema.")


def apply_replacements(content, proposed_turn, result, actor_model):
    """Validate the entire revision while preserving every unflagged value."""
    replacements = repair_model(proposed_turn, result).model_validate_json(content).model_dump()
    revised = copy.deepcopy(proposed_turn)
    for pointer, value in replacements.items():
        parent_pointer, token = pointer.rsplit("/", 1)
        parent = resolve_pointer(revised, parent_pointer) if parent_pointer else revised
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(parent, list):
            parent[int(token)] = value
        else:
            parent[token] = value
    # Validate without replacing the dictionary with normalized/defaulted output.
    validate_turn(revised, actor_model)
    if "actions" in revised:
        from tinytroupe.agent.action_generator import ActionGenerator

        try:
            ActionGenerator._validate_action_sequence(revised["actions"])
        except KeyError as error:
            raise TurnGroundingError(
                "Field repair produced an invalid action sequence.",
                revised, feedback(result, proposed_turn),
            ) from error
    return revised


def _send(prompt_name, context, schema, component="ActionGenerator"):
    """Send complete evidence, including actual image parts, through the native client."""
    prompt = (PROMPTS / prompt_name).read_text(encoding="utf-8", errors="replace")
    if "selected_action_option" in context.get("grounding_context", {}):
        prompt += "\n" + (PROMPTS / "turn_selection.mustache").read_text(
            encoding="utf-8", errors="replace"
        )
    if "action" in context["complete_proposed_turn"]:
        prompt += "\n" + (PROMPTS / "turn_single_action.mustache").read_text(
            encoding="utf-8", errors="replace"
        )
    if context.get("grounding_context", {}).get("grounding_checks_enabled", True):
        prompt += grounding_boundary_prompt(for_correction=prompt_name == "turn_repair.mustache")
        prompt += (PROMPTS / "turn_grounding_materiality.mustache").read_text(
            encoding="utf-8", errors="replace",
        )
        if prompt_name == "turn_grounding.mustache" or any(
            defect["pointer"] == "/reasoning" and defect["category"] == "unsupported_fact"
            for defect in context.get("reported_defects", {}).get("defects", [])
        ):
            hints = audit_source_hints(context)
            if hints["comparisons"]:
                context = {**context, "literal_audit_comparison": hints}
                prompt += "\n\n" + (PROMPTS / "audit_alignment.mustache").read_text(
                    encoding="utf-8", errors="replace",
                ).strip()
    response = send_evidence_request(prompt, context, schema, component)
    if not isinstance(response, dict) or not isinstance(response.get("content"), str):
        raise TurnGroundingError(
            "The grounding model returned no structured response.",
            context["complete_proposed_turn"], context.get("reported_defects", []),
        )
    return response["content"]


def ground_turn(
    messages, proposed_turn, actor_model, incoming_state, max_corrections=2,
    selected_option=None, check_grounding=True, *, component="ActionGenerator",
):
    """Check and, if necessary, repair a complete turn before any commitment.

    There is one check plus at most ``max_corrections`` patch/check pairs.
    Exhaustion raises even when the caller permits failed soft-quality scores.
    An unchanged repair raises immediately instead of repeating the same check.
    Inputs and the incoming cognitive state are never modified.
    """
    if type(max_corrections) is not int or max_corrections < 0:
        raise ValueError("max_corrections must be a nonnegative integer.")
    if not check_grounding and selected_option is None:
        raise ValueError("A selection-only check requires a selected option.")
    validate_turn(proposed_turn, actor_model)
    original_state = copy.deepcopy(incoming_state)
    if "goals" not in original_state:
        raise ValueError("Incoming cognitive state must contain goals.")
    context = {
        "actual_actor_messages": copy.deepcopy(messages),
        "complete_proposed_turn": copy.deepcopy(proposed_turn),
        "actual_actor_response_format": type_to_response_format_param(actor_model),
        "incoming_cognitive_state": original_state,
        "grounding_context": {
            "pending_work_contract": PENDING_WORK_CONTRACT,
            "incoming_goals_evidence": {
                "source_pointer": "/incoming_cognitive_state/goals",
                "original_value": original_state["goals"],
            },
        },
    }
    if selected_option is not None:
        context["grounding_context"]["selected_action_option"] = copy.deepcopy(selected_option)
        context["grounding_context"]["grounding_checks_enabled"] = check_grounding
    diagnostics = []
    for attempt in range(max_corrections + 1):
        proposal = context["complete_proposed_turn"]
        result = parse_result(
            _send("turn_grounding.mustache", context, response_model(
                proposal, selected_option, check_grounding,
            ), component), proposal, selected_option, check_grounding,
        )
        if not result.defects:
            return proposal, diagnostics
        report = feedback(result, proposal)
        diagnostics.append(report)
        logger.warning("Complete-turn grounding rejected %s field diagnoses.", len(result.defects))
        if attempt == max_corrections:
            raise TurnGroundingError(
                f"Turn grounding failed after {max_corrections} corrections.",
                proposal, diagnostics,
            )
        repair_context = {**context, "reported_defects": report}
        repaired = _send("turn_repair.mustache", repair_context, repair_model(proposal, result), component)
        revised = apply_replacements(
            repaired, proposal, result, actor_model,
        )
        if revised == proposal:
            raise TurnGroundingError(
                "Grounding repair made no change to the rejected proposal.",
                proposal, diagnostics,
            )
        context["complete_proposed_turn"] = revised
