"""Compare the apartment replay with the maintained notebook, without executing any cell."""

import ast
from configparser import ConfigParser
import hashlib
from html import unescape
import json
from pathlib import Path
import re

import pytest

from tinytroupe_studio.recordings import recording
from tinytroupe_studio.runner import validate_result
from tinytroupe_studio.source_checks import checks_for


pytestmark = pytest.mark.core
NOTEBOOK = "examples/Create Ad for Apartment.ipynb"
PUBLISHED_REVISION = "8449140d1fef6be67660baff49eb4f68dead0782"


@pytest.fixture(scope="module")
def edition():
    record = recording("apartment-ad")
    raw = (Path(__file__).resolve().parents[2] / NOTEBOOK).read_bytes().replace(b"\r\n", b"\n")
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    assert f"{NOTEBOOK} · Git blob {blob} at revision {PUBLISHED_REVISION}" in record["source"]
    return record, json.loads(raw)["cells"]


def test_effective_model_brief_and_extracted_ad_match_saved_execution(edition):
    record, cells = edition
    settings = ConfigParser()
    settings.read_string("[OpenAI]" + "".join(cells[1]["outputs"][0]["text"]).split("[OpenAI]", 1)[1])
    assert (record["backend"], record["model"]) == (settings["OpenAI"]["api_type"], settings["OpenAI"]["model"])
    for key, value in record["model_settings"]["parameters"].items():
        if key != "reasoning_effort":
            assert str(value).lower() == settings["OpenAI"][key].lower()
    effort = record["model_settings"]["parameters"]["reasoning_effort"]
    assert f'tinytroupe.config_manager.update("reasoning_effort", "{effort}")' in "".join(cells[1]["source"])

    inputs = {a.targets[0].id: ast.literal_eval(a.value).strip()
              for a in ast.parse("".join(cells[3]["source"])).body if isinstance(a, ast.Assign)}
    assert record["draft"]["brief"] == inputs["apartment_description"]
    assert inputs["task"] in record["procedure_steps"][0]["detail"]
    result = ast.literal_eval("".join(cells[8]["outputs"][1]["data"]["text/plain"]))
    assert record["draft"]["text"] == result["ad_copy"]
    assert "cell 8, output 1" in record["draft"]["source"] and "cell 3" in record["draft"]["brief_source"]


def test_all_and_only_public_speech_is_preserved_in_source_order(edition):
    record, cells = edition
    published = json.dumps(record, ensure_ascii=False)
    expected = []
    for i, output in enumerate(cells[7]["outputs"]):
        rich = "".join(output["data"]["text/html"])
        header, *body = unescape(re.sub(r"<[^>]+>", "", rich)).strip().splitlines()
        if step := re.search(r"Focus group step (\d+) of (\d+)", header):
            round_number = int(step[1])
            assert int(step[2]) == record["rounds"]
        if header.strip().endswith(("acts: [TALK]", "acts: [THINK]")):
            assert body and all(line.lstrip().startswith(">") for line in body)
            text = " ".join(line.lstrip().removeprefix(">").strip() for line in body)
            if header.strip().endswith("[TALK]"):
                expected.append((round_number, header.split(" acts:")[0], text, f"cell 7, output {i}"))
            elif text in published:
                pytest.fail(f"Private content from cell 7, output {i} appears in the recording.")
    assert [(t["round"], t["speaker"], t["text"], t["source"]) for t in record["turns"]] == expected
    assert all((t["kind"], t["type"]) == ("action", "TALK") for t in record["turns"])
    assert set(record["population"]) == {t["speaker"] for t in record["turns"]}
    validate_result(record)


def test_source_checks_identify_unconfirmed_words_in_the_draft(edition):
    record, _ = edition
    draft = record["draft"]
    notes = dict(checks_for(record, "draft"))
    assert set(notes) == {"bright apartment", "supermarkets"}
    assert "bright" not in draft["brief"] and "a very convenient supermarket" in draft["brief"]
    turns = {t["id"]: t["text"] for t in record["turns"]}
    for claim, spoken in [("bright apartment", "bright open integrated spaces"),
                          ("supermarkets", "nearby supermarket, bakery")]:
        assert draft["text"].count(claim) == 1 and claim not in draft["brief"]
        assert any(spoken in turns[ref] for ref in notes[claim]["evidence"])
