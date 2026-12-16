"""Bounded semantic checks of all alternatives, before consuming a random draw."""

import copy
import logging
from pathlib import Path
from typing import Literal

from pydantic import ConfigDict, ValidationError, create_model

from tinytroupe.agent.action_sampler import ActionDistribution, ActionSamplingError
from tinytroupe.agent.evidence import grounding_boundary_prompt, send_evidence_request


logger = logging.getLogger("tinytroupe")
PROMPTS = Path(__file__).parent / "prompts"
Category = Literal[
    "unsupported_fact", "persona_conflict", "constraint_omission",
    "unsupported_action", "task_substitution", "incoherent_option",
]
RULES = {
    "unsupported_fact": "Remove or qualify the unsupported premise without inventing biography or product attributes.",
    "persona_conflict": "Keep the behavior compatible with the authoritative persona and unchanged commitments.",
    "constraint_omission": "Explicitly retain independent decision-changing conditions, including their timing.",
    "unsupported_action": "Use an available action within the person's actual capabilities.",
    "task_substitution": "Preserve the actual decision or task without inventing a blocker; retain genuine limitations and refusals.",
    "incoherent_option": "Make the decision, scale anchor, ranking and explanation mutually consistent.",
}


class DistributionGroundingError(ActionSamplingError):
    """Retain the unselected distribution and diagnostics when qualification fails."""

    def __init__(self, message, distribution, diagnostics):
        super().__init__(message)
        self.distribution = distribution.model_copy(deep=True)
        self.diagnostics = copy.deepcopy(diagnostics)


def response_model(distribution):
    """Require one typed verdict for every option, including low-probability ones."""
    return create_model(
        "ActionDistributionGrounding", __config__=ConfigDict(extra="forbid"),
        **{str(option.id): (list[Category], ...) for option in distribution.options},
    )


def _send(prompt_name, context, schema, distribution, diagnostics, component):
    """Keep transport failures explicit and outside malformed-action retries."""
    prompt = (PROMPTS / prompt_name).read_text(encoding="utf-8", errors="replace")
    prompt += grounding_boundary_prompt(for_correction=prompt_name == "distribution_repair.mustache")
    response = send_evidence_request(prompt, context, schema, component)
    if not isinstance(response, dict) or not isinstance(response.get("content"), str):
        raise DistributionGroundingError(
            "The distribution check returned no structured response; no choice was sampled.",
            distribution, diagnostics,
        )
    return response["content"]


def ground_distribution(messages, distribution, max_corrections=2, *, component="ActionGenerator"):
    """Check all options and repair the full distribution within a fixed bound.

    No sampler is consulted here. Corrections can change support and probabilities
    before the one eventual draw; they cannot reroll an already selected outcome.
    """
    if type(max_corrections) is not int or max_corrections < 0:
        raise ValueError("max_corrections must be a nonnegative integer.")
    candidate = distribution.model_copy(deep=True)
    diagnostics = []
    for attempt in range(max_corrections + 1):
        context = {
            "actual_actor_messages": copy.deepcopy(messages),
            "proposed_distribution": candidate.model_dump(),
        }
        schema = response_model(candidate)
        content = _send("distribution_grounding.mustache", context, schema, candidate, diagnostics, component)
        try:
            decisions = schema.model_validate_json(content).model_dump()
            if any(len(categories) != len(set(categories)) for categories in decisions.values()):
                raise ValueError("Duplicate distribution defect category.")
        except (ValidationError, ValueError) as error:
            raise DistributionGroundingError(
                f"Invalid distribution assessment; no choice was sampled: {error}",
                candidate, diagnostics,
            ) from error
        if not any(decisions.values()):
            return candidate, diagnostics
        report = {
            "distribution": candidate.model_dump(),
            "defects": [
                {"option_id": option.id, "category": category, "repair_rule": RULES[category]}
                for option in candidate.options for category in decisions[str(option.id)]
            ],
        }
        diagnostics.append(report)
        logger.warning("Distribution grounding rejected %s option diagnoses.", len(report["defects"]))
        if attempt == max_corrections:
            reasons = "; ".join(f"option {d['option_id']}: {d['category']}" for d in report["defects"])
            raise DistributionGroundingError(
                f"Distribution grounding failed after {max_corrections} corrections; "
                f"no choice was sampled. Rejected: {reasons}.",
                candidate, diagnostics,
            )
        content = _send(
            "distribution_repair.mustache", {**context, "reported_defects": report},
            ActionDistribution, candidate, diagnostics, component,
        )
        try:
            revised = ActionDistribution.model_validate_json(content)
        except ValidationError as error:
            raise DistributionGroundingError(
                f"Invalid repaired distribution; no choice was sampled: {error}",
                candidate, diagnostics,
            ) from error
        if sorted(revised.options, key=lambda option: option.id) == sorted(
            candidate.options, key=lambda option: option.id,
        ):
            raise DistributionGroundingError(
                "Distribution repair made no change; no choice was sampled.",
                candidate, diagnostics,
            )
        candidate = revised
