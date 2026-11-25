"""Regression coverage for ad sampling, vote extraction, and canonical metadata."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest


@pytest.fixture
def tv_ad_cells():
    path = Path(__file__).resolve().parents[2] / "examples" / "Advertisement for TV.ipynb"
    return [
        "".join(cell["source"])
        for cell in json.loads(path.read_text(encoding="utf-8"))["cells"]
        if cell["cell_type"] == "code"
    ]


class RecordedAdExtractor:
    def extract_results_from_agent(self, person, **kwargs):
        return person.extraction


@pytest.mark.core
def test_tv_demo_displays_no_choice_for_null_extraction(tv_ad_cells):
    namespace = {
        "ResultsExtractor": RecordedAdExtractor,
        "situation": "Shopping for a replacement TV.",
        "lisa": SimpleNamespace(name="Lisa", extraction={"ad_number": None}),
    }
    exec(next(cell for cell in tv_ad_cells if "ad_titles = {" in cell), namespace)
    exec(next(cell for cell in tv_ad_cells if cell.endswith("\nres")), namespace)
    display = next(cell for cell in tv_ad_cells if "res['ad_title']" in cell)
    assert eval(display, namespace) == "No valid ad choice."


@pytest.mark.core
@pytest.mark.parametrize("has_votes", [True, False], ids=["mixed", "no-valid-votes"])
def test_tv_ad_tally_counts_only_valid_choices(tv_ad_cells, has_votes, capsys):
    extractions = [
        {"ad_number": None, "justification": None},
        None,
        {},
        {"ad_number": "2"},
        {"ad_number": True},
        {"ad_number": 2.0},
        {"ad_number": 99},
    ]
    if has_votes:
        extractions.extend([
            {"ad_number": 1, "justification": "Gaming features."},
            {"ad_number": 2, "justification": "Family viewing."},
            {"ad_number": 2, "justification": None},
        ])
    namespace = {
        "ResultsExtractor": RecordedAdExtractor,
        "situation": "Shopping for a replacement TV.",
        "lisa": SimpleNamespace(name="Lisa", extraction={"ad_number": 2}),
        "people": [
            SimpleNamespace(name=f"Respondent {i}", extraction=result)
            for i, result in enumerate(extractions, start=1)
        ],
    }
    for marker in (
        "ad_titles = {", "for person in people:", "votes = {}", "winner =",
    ):
        exec(next(cell for cell in tv_ad_cells if marker in cell), namespace)

    assert namespace["votes"] == ({1: 1, 2: 2} if has_votes else {})
    assert namespace["winner"] == (2 if has_votes else None)
    output = capsys.readouterr().out
    assert f"Valid votes: {3 if has_votes else 0}/{len(extractions)}" in output
    assert "Respondent 1: no public ad choice extracted." in output
    assert "Respondent 4: invalid extracted ad number '2'." in output
    if has_votes:
        assert namespace["choices"][1] == {
            "ad_number": 2,
            "ad_title": "The Perfect Family TV - Samsung 4K & 8K TVs",
            "justification": "Family viewing.",
        }
    else:
        assert "No winner: no valid votes." in output


@pytest.mark.core
@pytest.mark.parametrize("ad_id,expected", [
    (1, "Tailor-Made Tours Of Europe - Nat'l Geographic Award Winner"),
    (2, "Europe all-inclusive Packages - Europe Vacation Packages"),
    (3, "Travel Packages - Great Vacation Deals"),
    (4, "Europe Luxury Private Tours"),
])
def test_travel_ad_headlines_come_from_supplied_copy(ad_id, expected):
    """Both extraction surfaces resolve exact headlines without changing votes."""
    path = (
        Path(__file__).resolve().parents[2] / "examples"
        / "Online Advertisement for Travel.ipynb"
    )
    notebook = json.loads(path.read_text(encoding="utf-8"))
    sources = [
        "".join(cell["source"]) for cell in notebook["cells"]
        if cell["cell_type"] == "code"
    ]
    namespace = {}
    exec(next(source for source in sources if "ad_titles = {" in source), namespace)
    extraction_sources = [
        source for source in sources
        if "extractor.extract_results_from_agent(" in source
    ]
    assert len(extraction_sources) == 2

    class Extractor:
        def extract_results_from_agent(self, person, **kwargs):
            return {"ad_id": ad_id, "justification": "Original rationale"}

    for source in extraction_sources:
        namespace.update({
            "people": [object()],
            "extractor": Extractor(),
            "ResultsExtractor": Extractor,
            "extraction_objective": "Extract the selected ad.",
            "situation": "Planning travel.",
            "choices": [],
        })
        exec(source, namespace)
        assert namespace["choices"] == [{
            "ad_id": ad_id,
            "ad_title": expected,
            "justification": "Original rationale",
        }]


@pytest.mark.core
def test_travel_ad_sampling_receives_the_declared_audience():
    """The sampling plan receives the same seven criteria as persona generation."""
    path = (
        Path(__file__).resolve().parents[2] / "examples"
        / "Online Advertisement for Travel.ipynb"
    )
    notebook = json.loads(path.read_text(encoding="utf-8"))
    source = next(
        "".join(cell["source"]) for cell in notebook["cells"]
        if cell["cell_type"] == "code"
        and "factory = TinyPersonFactory(" in "".join(cell["source"])
    )
    calls = []

    def record_factory(**kwargs):
        calls.append(kwargs)

    exec(source, {"TinyPersonFactory": record_factory})
    assert len(calls) == 1
    settings = calls[0]
    assert settings["total_population_size"] == 100
    assert settings["sampling_space_description"] == settings["context"]
    description = settings["sampling_space_description"]
    assert "Americans" in description and "Europe" in description
    for dimension in (
        "partner status", "financial situation", "luxury preferences",
        "security concerns", "hotel amenities", "travel planning",
        "social confirmation",
    ):
        assert dimension in description
