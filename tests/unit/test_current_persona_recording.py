"""Verify the validation edition against the maintained notebook without executing a cell."""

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


pytestmark = pytest.mark.core
ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = "examples/Creating and Validating Agents.ipynb"
REVISION = "8449140d1fef6be67660baff49eb4f68dead0782"


@pytest.fixture(scope="module")
def saved():
    record = recording("persona-validation")
    data = (ROOT / NOTEBOOK).read_bytes().replace(b"\r\n", b"\n")
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    assert f"{NOTEBOOK} · Git blob {blob} at revision {REVISION}" in record["source"]
    return record, json.loads(data)["cells"]


def _output(cell):
    output = cell["outputs"][0]
    return "".join(output["data"]["text/plain"] if "data" in output else output["text"])


def test_configuration_profiles_and_rubrics_come_from_saved_example(saved):
    record, cells = saved
    config = ConfigParser()
    config.read_string("[OpenAI]\n" + _output(cells[1]).split("[OpenAI]\n")[1].split("\n[")[0])
    settings = config["OpenAI"]
    assert (record["backend"], record["model"]) == (settings["api_type"], settings["model"])
    for key, value in record["model_settings"]["parameters"].items():
        assert str(value).lower() == settings[key].lower()
    assert 'update("reasoning_effort", "medium")' in "".join(cells[1]["source"])
    assert record["model_settings"]["parameters"]["reasoning_effort"] == "medium"

    validation = record["validation"]
    people = []
    for brief, bio, expectations, rubric in [(4, 6, 9, "Banker"), (14, 16, 18, "Monk")]:
        story = ast.literal_eval(_output(cells[bio]))
        person = story.split(" is a ", 1)[0]
        people.append(person)
        profile = validation["profiles"][person]
        definitions = ast.parse("".join(cells[brief]["source"])).body
        assert [profile["setting"], profile["brief"]] == [ast.literal_eval(d.value).strip() for d in definitions]
        assert profile["bio"] == story and f"cell {bio}, output 0" in profile["source"]
        expectation = ast.parse("".join(cells[expectations]["source"])).body[0]
        assert validation["rubrics"][rubric] == ast.literal_eval(expectation.value).strip()
    assert list(validation["profiles"]) == record["population"] == people


def test_verdicts_match_the_three_validator_calls_and_their_saved_results(saved):
    record, cells = saved
    people = dict(zip(("banker", "monk"), record["population"]))
    verdicts = record["validation"]["verdicts"]
    assert len(verdicts) == 3
    for check, i in zip(verdicts, (10, 19, 23)):
        call = ast.parse("".join(cells[i]["source"])).body[0].value
        assert call.func.attr == "validate_person"
        arguments = {kw.arg: kw.value for kw in call.keywords}
        assert check["person"] == people[call.args[0].id]
        assert check["rubric"].lower() + "_expectations" == arguments["expectations"].id
        assert check["includes_profile"] is ast.literal_eval(arguments["include_agent_spec"])
        assert check["score"] == float(_output(cells[i + 1]))
        assert check["reason"] == " ".join(_output(cells[i + 2]).split())
        assert all(f"cell {j}, output 0" in check["source"] for j in (i + 1, i + 2))


def test_each_public_interview_batch_keeps_a_matched_question_and_reply(saved):
    record, cells = saved
    turns = iter(record["turns"])
    for i, check in zip((10, 19, 23), record["validation"]["verdicts"]):
        person = check["person"]
        batch = 0
        for j, output in enumerate(cells[i]["outputs"]):
            html = "".join(output["data"]["text/html"])
            lines = unescape(re.sub(r"<[^>]+>", "", html)).strip().splitlines()
            header = lines[0].strip()
            if header not in (f"USER --> {person}: [CONVERSATION]", f"{person} acts: [TALK]"):
                continue
            text = " ".join(" ".join(re.sub(r"^\s*> ", "", line) for line in lines[1:]).split())
            turn = next(turns)
            assert turn["source"].startswith(f"cell {i}, output {j} (")
            if header.endswith("[CONVERSATION]"):
                batch += 1
                assert (turn["kind"], turn["type"], turn["speaker"], turn["target"]) == (
                    "stimulus", "CONVERSATION", "USER", person)
                question = int(re.search(r"\(question (\d+)", turn["source"])[1])
            else:
                assert (turn["kind"], turn["type"], turn["speaker"]) == ("action", "TALK", person)
                assert "target" not in turn
            assert turn["round"] == batch
            assert turn["scene"] == f"{person.split()[0]} · {check['rubric']} interview"
            if "(complete spoken reply" in turn["source"]:
                assert turn["text"] == text
            else:
                # The question and answer belong to the same numbered item, even in a clipped batch.
                segments = re.split(r"(?:^|\s)(\d+)\.\s+", text)
                items = {int(n): content.strip() for n, content in zip(segments[1::2], segments[2::2])}
                assert "(...)" not in items[question] and turn["text"] == items[question]
        assert batch == 3
    assert next(turns, None) is None
    validate_result(record)
