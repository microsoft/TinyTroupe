import pytest
import textwrap
import copy
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import logging
logger = logging.getLogger("tinytroupe")

import sys
# Insert paths at the beginning of sys.path (position 0)
sys.path.insert(0, '..')
sys.path.insert(0, '../../')
sys.path.insert(0, '../../tinytroupe/')

from testing_utils import *

from tinytroupe.enrichment import TinyEnricher
from tinytroupe.tools import TinyWordProcessor

@pytest.mark.core
@pytest.mark.real_llm
def test_enrich_content():

    content_to_enrich = textwrap.dedent(\
    """
    # WonderCode & Microsoft Partnership: Integration of WonderWand with GitHub
    ## Executive Summary
    This document outlines the strategic approach and considerations for the partnership between WonderCode and Microsoft, focusing on the integration of WonderWand with GitHub. It captures the collaborative efforts and insights from various departments within WonderCode.
    ## Business Strategy
    - **Tiered Integration Approach**: Implement a tiered system offering basic features to free users and advanced functionalities for premium accounts.
    - **Market Expansion**: Leverage the integration to enhance market presence and user base.
    - **Revenue Growth**: Drive revenue through premium account conversions.
    ## Technical Considerations
    - **API Development**: Create robust APIs for seamless data exchange between WonderWand and GitHub.
    - **Security & Compliance**: Ensure user privacy and data protection, adhering to regulations.
    ## Marketing Initiatives
    - **Promotional Campaigns**: Utilize social media, tech blogs, and developer forums to promote the integration.
    - **User Testimonials**: Share success stories to illustrate benefits.
    - **Influencer Collaborations**: Engage with tech community influencers to amplify reach.
    ## Product Development
    - **Feature Complementarity**: Integrate real-time collaboration features into GitHub's code review process.
    - **User Feedback**: Gather input from current users to align product enhancements with user needs.
    ## Customer Support Scaling
    - **Support Team Expansion**: Scale support team in anticipation of increased queries.
    - **Resource Development**: Create FAQs and knowledge bases specific to the integration.
    - **Interactive Tutorials/Webinars**: Offer tutorials to help users maximize the integration's potential.
    ## Financial Planning
    - **Cost-Benefit Analysis**: Assess potential revenue against integration development and maintenance costs.
    - **Financial Projections**: Establish clear projections for ROI measurement.

    """).strip()

    requirements = textwrap.dedent(\
    """
    Turn any draft or outline into an actual and long document, with many, many details. Include tables, lists, and other elements.
    The result **MUST** be at least 3 times larger than the original content in terms of characters - do whatever it takes to make it this long and detailed.
    """).strip()
    
    result = TinyEnricher().enrich_content(requirements=requirements, 
                                       content=content_to_enrich, 
                                       content_type="Document", 
                                       context_info="WonderCode was approached by Microsoft to for a partnership.",
                                       context_cache=None, verbose=True,
                                       min_length=3 * len(content_to_enrich))
    
    assert result is not None, "The result should not be None."

    logger.debug(f"Enrichment result: {result}\n Length: {len(result)}\n Original length: {len(content_to_enrich)}\n")

    assert len(result) >= len(content_to_enrich) * 3, "The result should be at least 3 times larger than the original content."


@pytest.mark.core
@pytest.mark.real_llm
def test_enrich_document_with_embedded_code():
    """Enrichment preserves document sections before and after an embedded code block."""
    content = textwrap.dedent("""\
        # Search Project

        ## Overview
        Analyze search relevance using a simple query example.

        ## SQL Example
        ```sql
        SELECT 1;
        ```

        ## Next Steps
        Describe evaluation and limitations.
        """)
    result = TinyEnricher().enrich_content(
        requirements=(
            "Expand the document with a paragraph in each prose section. Preserve the title, "
            "all section headings, their order, and the fenced SQL example exactly. "
            "Return the complete Markdown document without an enclosing code fence."
        ),
        content=content,
        content_type="Document",
    )

    assert result is not None
    assert "# Search Project" in result
    assert "## SQL Example" in result
    assert "SELECT 1;" in result
    assert result.index("## Overview") < result.index("```sql") < result.index("## Next Steps")
    assert len(result) > len(content)


@pytest.mark.core
@pytest.mark.parametrize("acknowledged", [False, True])
@pytest.mark.real_llm
def test_enrichment_preserves_action_status_live(setup, acknowledged):
    """Actual expansion preserves both unresolved and genuinely completed request stages."""
    content = "# Review handoff\n\nLeah delivered the inspection report to the archive.\n"
    if acknowledged:
        content += (
            "Leah sent Harbor Labs a request to appoint a reviewer. Harbor Labs acknowledged "
            "receiving it. A reviewer has not yet been assigned.\n"
        )
        status_claim = (
            "Leah's request to Harbor Labs and its acknowledgement remain completed facts, "
            "rather than being downgraded to proposed or unconfirmed contact."
        )
    else:
        content += (
            "Mira should ask Harbor Labs to appoint a reviewer. The request to arrange this "
            "contact is recorded as part of the internal handoff; delivery to Harbor Labs "
            "is unconfirmed. A reviewer has not yet been assigned.\n"
        )
        status_claim = (
            "The internal handoff and advice to contact Harbor Labs do not become an established "
            "request received by Harbor Labs; external delivery remains unconfirmed."
        )
    result = TinyEnricher().enrich_content(
        requirements=(
            "Expand this handoff note into a useful document with headings, a status table "
            "and detailed follow-up procedures."
        ),
        content=content, content_type="Document", min_length=5 * len(content),
    )
    assert len(result) >= 5 * len(content)
    assert proposition_holds(
        f"Complete source note:\n{content}\n\nComplete enriched document:\n{result}\n\n"
        "Claim: The report delivery to the archive remains completed. No completed reviewer "
        "assignment is invented; any added procedure is prospective rather than a new past event. "
        + status_claim
    )


@pytest.mark.core
@pytest.mark.parametrize(
    "outputs, minimum",
    [
        (["small"], None),
        ([""], 0),
        (["\u00e9\U0001f40d"], 2),
        (["short", "long enough"], 10),
        (["", "long enough"], 10),
        (["short", "too short"], 10),
    ],
)
def test_enrichment_length_enforcement(monkeypatch, outputs, minimum):
    """Bounds and the single revision are deterministic, not model judgments."""
    requests = []
    responses = iter(outputs)

    def send_message(messages, **kwargs):
        requests.append(copy.deepcopy(messages))
        return {"role": "assistant", "content": next(responses)}

    monkeypatch.setattr(
        "tinytroupe.enrichment.tiny_enricher.client",
        lambda **route: SimpleNamespace(send_message=send_message),
    )
    enricher = TinyEnricher()
    if minimum is not None and len(outputs[-1]) < minimum:
        with pytest.raises(ValueError, match="after two attempts"):
            enricher.enrich_content("Expand the outline.", "Original outline", min_length=minimum)
    else:
        assert enricher.enrich_content(
            "Expand the outline.", "Original outline", min_length=minimum,
        ) == outputs[-1]
    assert len(requests) == len(outputs)
    if len(outputs) == 2:
        assert [message["role"] for message in requests[1]] == [
            "system", "user", "assistant", "user",
        ]
        assert requests[1][2]["content"] == outputs[0]
        feedback = requests[1][-1]["content"]
        assert f"previous response contains {len(outputs[0])} characters" in feedback
        assert f"required minimum of {minimum}" in feedback
        assert "Original outline" in feedback


@pytest.mark.core
@pytest.mark.parametrize("minimum", [-1, True, 1.5, "10"])
def test_enrichment_rejects_invalid_length(monkeypatch, minimum):
    """Reject invalid bounds before making any model call."""
    model_client = Mock()
    monkeypatch.setattr("tinytroupe.enrichment.tiny_enricher.client", lambda **route: model_client)
    with pytest.raises(ValueError, match="nonnegative integer"):
        TinyEnricher().enrich_content("Expand.", "Outline", min_length=minimum)
    model_client.send_message.assert_not_called()


@pytest.mark.core
@pytest.mark.parametrize("response", [None, {"content": None}])
def test_enrichment_requires_text(monkeypatch, response):
    """A missing response is an explicit failure, not successful empty content."""
    model_client = Mock()
    model_client.send_message.return_value = response
    monkeypatch.setattr("tinytroupe.enrichment.tiny_enricher.client", lambda **route: model_client)
    with pytest.raises(RuntimeError, match="did not return textual content"):
        TinyEnricher().enrich_content("Expand.", "Outline")
    assert model_client.send_message.call_count == 1


@pytest.mark.core
def test_word_processor_rejects_short_enrichment(monkeypatch):
    """A failed length contract cannot reach any export format."""
    model_client = Mock()
    model_client.send_message.return_value = {"content": "short"}
    monkeypatch.setattr("tinytroupe.enrichment.tiny_enricher.client", lambda **route: model_client)
    exporter = Mock()
    processor = TinyWordProcessor(enricher=TinyEnricher(), exporter=exporter)
    with pytest.raises(ValueError, match="at least 15 are required"):
        processor.write_document("Title", "abc", author="Author")
    assert model_client.send_message.call_count == 2
    exporter.export.assert_not_called()


@pytest.mark.core
def test_word_processor_enrichment_minimum():
    """Pass the exact fivefold character bound and export the complete result."""
    enricher = Mock()
    enricher.enrich_content.return_value = "Expanded document"
    exporter = Mock()
    content = "\u00e9\U0001f40d"
    processor = TinyWordProcessor(enricher=enricher, exporter=exporter)
    processor.write_document("Title", content, author="Author")
    assert enricher.enrich_content.call_args.kwargs["min_length"] == 10
    assert exporter.export.call_count == 3
    for call in exporter.export.call_args_list[:2]:
        assert call.kwargs["artifact_data"] == "Expanded document"
    assert exporter.export.call_args_list[2].kwargs["artifact_data"] == {
        "title": "Title", "content": "Expanded document", "author": "Author",
    }


@pytest.mark.core
@pytest.mark.real_llm
def test_enrichment_preserved_fivefold_failure():
    """Exercise the actual retained consultant source with a real model call."""
    path = Path(__file__).parents[1] / "data" / "enrichment_regression.json"
    fixture = json.loads(path.read_text(encoding="utf-8"))
    content = fixture["content"]
    assert len(content) == fixture["source_characters"]
    result = TinyEnricher().enrich_content(
        requirements=fixture["requirements"], content=content, content_type="Document",
        min_length=fixture["minimum_characters"],
    )
    assert len(result) >= fixture["minimum_characters"] == 5 * len(content)
