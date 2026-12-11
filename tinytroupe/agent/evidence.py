"""Shared evidence transport and semantic boundaries for private checks and repairs."""

import copy
import difflib
import json
import re

from tinytroupe import config_manager
from tinytroupe.clients import client
from tinytroupe.utils.llm import compose_initial_LLM_messages_with_templates


def grounding_boundary_prompt(*, for_correction: bool) -> str:
    """Keep factual criteria shared while preserving each stage's output contract."""
    contract = (
        "Return only the corrections required by the supplied response schema."
        if for_correction else "Return the original typed verdict, with no free-form reasoning."
    )
    return compose_initial_LLM_messages_with_templates(
        "grounding_boundaries.mustache", base_module_folder="agent",
        rendering_configs={"output_contract": contract},
    )[0]["content"]


def audit_source_hints(context: dict) -> dict:
    """Locate audit quotations in raw actor text without judging their meaning.

    An exact substring does not establish attribution, and a missing substring
    can reflect escaping rather than an unsupported claim. Nearby lines are
    retrieval hints only. Offsets count Unicode characters in the referenced
    original text; complete source evidence remains available to the checker.
    """
    sources = []
    for index, message in enumerate(context["actual_actor_messages"]):
        content = message["content"]
        if isinstance(content, str):
            sources.append((f"/actual_actor_messages/{index}/content", content))
        elif isinstance(content, list):
            for part_index, part in enumerate(content):
                if part.get("type") == "text":
                    sources.append((f"/actual_actor_messages/{index}/content/{part_index}/text",
                                    part["text"]))
    comparisons = []
    reasoning = context["complete_proposed_turn"].get("reasoning", "")
    for match in re.finditer(r'\u201c([^\u201d]+)\u201d|"((?:\\.|[^"\\])+)"', reasoning):
        quote = next(value for value in match.groups() if value is not None)
        exact = [{"source_pointer": pointer, "offset": text.index(quote)}
                 for pointer, text in sources if quote in text]
        nearby = []
        if not exact:
            for pointer, text in sources:
                offset = 0
                for line in text.splitlines(keepends=True):
                    score = difflib.SequenceMatcher(None, quote, line.strip()).ratio()
                    if score >= 0.72:
                        nearby.append({"source_pointer": pointer, "offset": offset,
                                       "source_fragment": line, "similarity": score})
                    offset += len(line)
            nearby.sort(key=lambda item: item["similarity"], reverse=True)
        comparisons.append({"quoted_text": quote, "exact_raw_matches": exact,
                            "nearby_source_fragments": nearby[:2]})
    return {"scope": "Literal lookup only; full evidence remains authoritative.",
            "comparisons": comparisons}


def send_evidence_request(prompt, context, schema):
    """Keep actual images available without duplicating inline bytes as text."""
    delivery_context = copy.deepcopy(context)
    images = []
    for message_index, message in enumerate(context["actual_actor_messages"]):
        if isinstance(message["content"], list):
            for part_index, part in enumerate(message["content"]):
                if part["type"] == "image_url":
                    pointer = f"/actual_actor_messages/{message_index}/content/{part_index}"
                    images.extend([
                        {"type": "text", "text": f"Source image at {pointer}"},
                        copy.deepcopy(part),
                    ])
                    url = part["image_url"]["url"]
                    if isinstance(url, str) and url.startswith("data:"):
                        delivery_context["actual_actor_messages"][message_index]["content"][part_index][
                            "image_url"
                        ]["url"] = f"[Image supplied separately at {pointer}]"
    content = json.dumps(delivery_context, ensure_ascii=False)
    kwargs = {"response_format": schema}
    if images:
        content = [{"type": "text", "text": content}, *images]
        kwargs["model"] = config_manager.get_with_fallback("vision_model", "model")
        kwargs["dedent_messages"] = False
    return client().send_message(
        [{"role": "system", "content": prompt}, {"role": "user", "content": content}],
        **kwargs,
    )
