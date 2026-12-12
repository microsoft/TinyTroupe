"""Regression coverage for public-only travel-survey evidence."""

import json
from pathlib import Path

import pytest
import pandas as pd


@pytest.mark.core
def test_travel_product_extraction_requires_public_justifications():
    """Bare decisions must not become invented explanations from private thoughts."""
    path = (
        Path(__file__).resolve().parents[2] / "examples"
        / "Travel Product Market Research.ipynb"
    )
    notebook = json.loads(path.read_text(encoding="utf-8"))
    source = next(
        "".join(cell["source"]) for cell in notebook["cells"]
        if cell["cell_type"] == "code"
        and "results_extractor = ResultsExtractor(" in "".join(cell["source"])
    )
    calls = []

    def record_extractor(**kwargs):
        calls.append(kwargs)

    exec(source, {"ResultsExtractor": record_extractor})
    assert len(calls) == 1
    settings = calls[0]
    assert settings["fields"] == ["response", "justification"]
    hint = settings["fields_hints"]["justification"]
    assert "public TALK actions" in hint
    assert "Do not infer reasons from private THINK actions" in hint
    assert "No public justification provided." in hint


@pytest.mark.core
@pytest.mark.parametrize("responses,expected", [
    (["Yes"] * 20 + ["No"] * 10, True),
    (["Yes"] * 9 + ["No"] * 41, False),
])
def test_travel_thresholds_do_not_claim_market_viability(responses, expected, capsys):
    path = Path(__file__).resolve().parents[2] / "examples/Travel Product Market Research.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    source = next(
        "".join(c["source"]) for c in notebook["cells"]
        if "def meets_illustrative_market_thresholds(" in "".join(c["source"])
    )
    namespace = {}
    exec(source, namespace)
    result = namespace["meets_illustrative_market_thresholds"](pd.DataFrame({"response": responses}))
    assert bool(result) is expected
    output = capsys.readouterr().out
    assert "illustrative only; not evidence of market viability" in output
    assert "There is a good market" not in output
    assert "There is not a good market" not in output
    with pytest.raises(ValueError, match="without responses"):
        namespace["meets_illustrative_market_thresholds"](pd.DataFrame({"response": []}))
