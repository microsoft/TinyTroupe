"""Verify the corrected gazpacho edition against saved outputs, never by running notebook cells."""

import ast
from collections import Counter
import csv
import hashlib
from html import unescape
import io
import json
from pathlib import Path
import re
import shutil
import socket

import pytest

from notebook_sources import recorded_cells
from tinytroupe.studio import kit, workspace
from tinytroupe.studio.files import ASSETS
from tinytroupe.studio.render import render
from tinytroupe.studio.runner import execute, validate_result


pytestmark = pytest.mark.core
ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = "Bottled Gazpacho Market Research.ipynb"
SURVEY = "data/empirical/07.19.2025 - Market Research - Bottled Gazpacho - Raw Data.csv"
RECORDING = ASSETS / "gazpacho-corrected-recording.json"


def pinned_source(path, citation):
    """A changed notebook or survey needs a new, source-checked edition before release."""
    assert path in citation
    digest = re.search(r"Git blob ([0-9a-f]{40})\b", citation)[1]
    data = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == digest, f"Refresh the edition for {path}"
    return data.decode("utf-8-sig")


@pytest.fixture(scope="module")
def record():
    return json.loads(RECORDING.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def cells(record):
    return recorded_cells(record, NOTEBOOK)


def test_distribution_and_coverage_match_both_original_samples(record, cells):
    frequency_table = "".join(cells[38]["outputs"][0]["data"]["text/plain"])
    counts = Counter({k: int(v) for k, v in re.findall(r"^([1-5])\s+(\d+)$", frequency_table, re.M)})
    simulated_n = re.search(r"Rated respondents: (\d+)/(\d+)", "".join(cells[40]["outputs"][0]["text"]))
    reference = csv.DictReader(io.StringIO(pinned_source(SURVEY, record["rating_reference"])))
    rows = list(reference)
    human = Counter(row["Vote"] for row in rows)
    scale = list("12345")
    survey = record["rating_control"]
    assert record["rating_scale"] == scale
    assert record["comparison"] == {
        "Simulated shoppers": {k: counts[k] for k in scale},
        survey: {k: human[k] for k in scale},
    }
    assert record["denominators"] == {
        "Simulated shoppers": dict(zip(("answered", "asked"), map(int, simulated_n.groups()))),
        survey: {"answered": sum(human[k] for k in scale), "asked": len(rows)},
    }
    published = json.dumps(record, ensure_ascii=False)
    assert not any(row["Explanation"] in published for row in rows)


def visible_message(output):
    """Check the Rich HTML display independently of the recording's text/plain projection."""
    markup = "".join(output.get("data", {}).get("text/html", []))
    lines = unescape(re.sub(r"<[^>]*>", "", markup)).strip().splitlines()
    if not lines:
        return "", ""
    words = (word for line in lines[1:] for word in re.sub(r"^\s*> ?", "", line).split())
    return lines[0].strip(), " ".join(words)


def test_all_public_turns_prompts_profiles_and_ratings_are_traceable(record, cells):
    expected = []
    for i, output in enumerate(cells[31]["outputs"]):
        header, text = visible_message(output)
        if header.endswith(" acts: [TALK]"):
            expected.append((i, header.removesuffix(" acts: [TALK]"), text))
    assert [(t["speaker"], t["text"]) for t in record["turns"]] == [(who, text) for _, who, text in expected]
    for turn, (i, _, _) in zip(record["turns"], expected):
        assert turn["type"] == "TALK" and turn["kind"] == "action"
        assert turn["source"].endswith(f"cell 31, output {i}")
    assert list(record["stimuli"].values()) == [
        visible_message(cells[30]["outputs"][i])[1] for i in (0, 4)
    ]

    # The rendered dataframe is separate from the extractor log used to prepare the recording.
    table = "".join(cells[37]["outputs"][0]["data"]["text/html"])
    ratings = dict(re.findall(r"<td>([^<>]+)</td>\s*<td>([1-5]|N/A)</td>", table))
    members = record["sample"]["members"]
    assert {m["name"]: m["outcome"] for m in members} == ratings
    biographies = ast.literal_eval("".join(cells[22]["outputs"][0]["data"]["text/plain"]))
    assert len(biographies) == len(members) == len(expected) == len(ratings) == 50
    assert set(ratings) == {speaker for _, speaker, _ in expected}
    for member, bio in zip(members, biographies):
        assert bio.startswith(member["bio"] + " ") and member["bio"].startswith(member["name"] + " is ")
        age = int(re.search(r"\b(\d+) year old\b", bio)[1])
        bounds = [int(v) for v in re.findall(r"\d+", member["group"])]
        assert bounds[0] <= age and (len(bounds) == 1 or age <= bounds[1])
    validate_result(record)


@pytest.mark.parametrize(("cutoff", "shoppers", "survey"), [(4, 12, 17), (5, 0, 7)])
def test_editable_analysis_recounts_without_model_use_or_new_participants(tmp_path, monkeypatch, record,
                                                                         cutoff, shoppers, survey):
    def offline(*args):
        pytest.fail("The recorded-data analysis must not contact a network service.")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    kit.initialize(tmp_path, "market-research", None, False)
    original = workspace.start(tmp_path, {**record, "kind": "recorded", "status": "completed"})
    stored = workspace.record_path(tmp_path, original["id"])
    before = stored.read_bytes()
    (tmp_path / "inputs").mkdir(exist_ok=True)
    shutil.copyfile(RECORDING, tmp_path / "inputs/recording.json")
    program = (ASSETS / "gazpacho-corrected.py.txt").read_text(encoding="utf-8")
    (tmp_path / "simulation.py").write_text(program.replace("MINIMUM_RATING = 4", f"MINIMUM_RATING = {cutoff}"),
                                           encoding="utf-8")
    run = execute(tmp_path)
    assert stored.read_bytes() == before and run["id"] != original["id"]
    assert run["kind"] == "recorded" and run["status"] == "completed" and run["source"] == record["source"]
    assert run["model_settings"]["model_free"] and not any(k in run for k in ("backend", "model", "model_uses"))
    assert run["comparison"] == record["comparison"] and run["denominators"] == record["denominators"]
    assert f"Simulated shoppers: {shoppers} of 50 valid" in run["comparison_summary"]
    assert f"Survey respondents: {survey} of 50 valid" in run["comparison_summary"]
    assert [t["text"] for t in run["turns"]] == [t["text"] for t in original["turns"]]
    if cutoff == 4:
        page = unescape(render(workspace.context(tmp_path), interactive=False))
        assert "2.64 vs 2.86" in page and "24%</strong>" in page and run["comparison_summary"] in page
        lead = run["findings"][0]
        assert lead["title"] in page and all(text in page for text in lead["excerpts"].values())
        assert all(f'href="#{turn}"' in page for turn in lead["evidence"])
