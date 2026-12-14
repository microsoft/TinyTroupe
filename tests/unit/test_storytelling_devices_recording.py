"""Verify the device study against one saved notebook execution, without running a cell."""

import ast
from collections import Counter
import hashlib
import json
import re
from xml.etree import ElementTree as ET

import pytest

from tinytroupe_studio import kit, workspace
from tinytroupe_studio.components import StudyComponents
from tinytroupe_studio.files import ASSETS
from tinytroupe_studio.rankings import rank_comparison
from tinytroupe_studio.runner import execute, validate_result


pytestmark = pytest.mark.core
NOTEBOOK = "examples/AI-enabled Children Storytelling Market Research.ipynb"
REVISION = "8449140d1fef6be67660baff49eb4f68dead0782"
BLOB = "57632baf62b6a3bb5130216d98daee9ae6073dba"
RECORDING = ASSETS / "storytelling-devices-recording.json"


@pytest.fixture(scope="module")
def cells():
    raw = (ASSETS.parents[1] / NOTEBOOK).read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == BLOB, "Refresh the current device study."
    return json.loads(raw)["cells"]


@pytest.fixture
def record():
    return json.loads(RECORDING.read_text(encoding="utf-8"))


def saved_table(cells, cell, output):
    html = "".join(cells[cell]["outputs"][output]["data"]["text/html"])
    table = ET.fromstring(re.search(r"<table\b.*?</table>", html, re.S)[0])
    headings = [h.text for h in table.findall("thead/tr/th")][1:]
    return [dict(zip(headings, (td.text for td in tr.findall("td")))) for tr in table.findall("tbody/tr")]


def test_rank_counts_coverage_and_display_match_saved_results(record, cells):
    assert record["source_notebook"] == {"path": NOTEBOOK, "revision": REVISION, "git_blob": BLOB}
    assert NOTEBOOK in record["source"] and BLOB in record["source"]
    first = {r["Option"]: r for r in saved_table(cells, 54, 1)}
    borda = {r["Option"]: r for r in saved_table(cells, 56, 1)}
    data = record["rank_comparison"]
    assert list(record["choice_labels"]) == list("ABCDE")

    html = rank_comparison(record, False)
    display = ET.fromstring(f"<root>{html}</root>").findall(".//table")
    assert [t.findtext("caption") for t in display] == ["Borda points", "First choices"]
    groups = {"Simulated parents": (45, "Treatment"), "Survey respondents": (41, "Control")}
    assert groups.keys() == data["rank_counts"].keys() == record["denominators"].keys()
    for group, (cell, prefix) in groups.items():
        # The saved dataset includes one rank column per option, distinct from the final tables.
        expr = ast.parse("".join(cells[cell]["outputs"][0]["data"]["text/plain"]), mode="eval")
        columns = ast.literal_eval(next(k.value for k in expr.body.keywords if k.arg == "key_results"))
        rows = list(zip(*(columns[f"{o}_rank"] for o in "ABCDE"), strict=True))
        complete = [row for row in rows if sorted(n for n in row if n is not None) == [1, 2, 3, 4, 5]]
        assert all(row in complete or all(n is None for n in row) for row in rows)
        assert record["denominators"][group] == {"asked": len(rows), "answered": len(complete)}
        assert len(rows) == 50 and len(complete) == (48 if prefix == "Treatment" else 50)
        for i, option in enumerate("ABCDE"):
            histogram = [sum(row[i] == r for row in complete) for r in range(1, 6)]
            assert data["rank_counts"][group][option] == histogram
            score = sum(5 - row[i] for row in complete)
            maximum = 4 * len(rows)
            assert score == float(borda[option][f"{prefix}_Borda"])
            assert score / maximum == pytest.approx(float(borda[option][f"{prefix}_Borda_Norm"]))
            assert histogram[0] / len(rows) == pytest.approx(float(first[option][f"{prefix}_FirstChoice"]))
            for table, count, denominator in zip(display, (score, histogram[0]), (maximum, len(rows))):
                group_index = [t.text for t in table.findall("thead/tr/th")][1:].index(group)
                td = table.findall("tbody/tr")[i].findall("td")[group_index]
                assert "".join(td.itertext()) == f"{count} / {denominator} ({count / denominator:.1%})"

    assert "tied at 19 each" in html and "wins" not in html.lower()


def test_public_speech_is_not_extraction_or_survey_commentary(record, cells):
    expected = []
    for index, output in enumerate(cells[28]["outputs"]):
        rich = "".join(output.get("data", {}).get("text/html", []))
        if not rich:
            continue
        text = "".join(ET.fromstring(rich).itertext())
        head, _, body = text.partition("\n")
        if match := re.fullmatch(r"(.+) acts: \[TALK\]\s*", head):
            lines = [line.strip() for line in body.splitlines() if line.strip()]
            assert all(line.startswith(">") for line in lines)
            expected.append((index, match[1], " ".join(" ".join(line[1:] for line in lines).split())))

    turns = record["turns"]
    assert all(t["kind"] == "action" and t["type"] == "TALK" for t in turns)
    assert [(int(re.search(r"Cell 28, output (\d+)", t["source"])[1]), t["speaker"], t["text"])
            for t in turns] == expected

    scores = {r["name"]: r["response"] for r in saved_table(cells, 34, 0)}
    spoken = {t["speaker"]: re.match(r"Ranking: ([A-E](?:, [A-E]){4})\.", t["text"])[1].replace(", ", "-")
              for t in turns}
    missing = {n for n, order in scores.items() if order == "N/A"}
    errors = "".join(cells[28]["outputs"][145]["text"])
    assert missing == set(re.findall(r"Agent (.+?) generated an exception:", errors))
    assert spoken == {n: order for n, order in scores.items() if n not in missing}
    assert len(spoken) == len(turns) == 48
    minibios = ast.literal_eval("".join(cells[19]["outputs"][0]["data"]["text/plain"]))
    members = record["sample"]["members"]
    assert len(scores) == len(members) == record["sample"]["target"] == 50
    assert [m["bio"] for m in members] == minibios
    assert {m["name"]: m["outcome"] for m in members} == scores
    for member in members:
        name, age = re.match(r"(.+?) is an? (\d+) year old ", member["bio"]).groups()
        lo, hi = map(int, member["group"].split("–"))
        assert name == member["name"] and lo <= int(age) <= hi

    validate_result(record)
    cited = {ref for f in record["findings"] for ref in f["evidence"]}
    report_turns = StudyComponents(record, interactive=False).block("conversation")
    assert {t["id"] for t in turns if f'id="{t["id"]}"' in report_turns} == cited


def test_written_materials_and_config_are_from_the_same_notebook(record, cells):
    # The full product descriptions are in the written instrument; the Rich broadcast preview is clipped.
    literals = [n.value.value for n in ast.parse("".join(cells[9]["source"])).body
                if isinstance(n, (ast.Assign, ast.AugAssign)) and isinstance(n.value, ast.Constant)]
    instrument = " ".join(" ".join(literals).split())
    materials = record["stimuli"]
    assert len(materials) == 7
    for key, label in record["choice_labels"].items():
        assert f"({key}) {materials[f'{key} · {label}']}" in instrument
    assert all(text in instrument for text in materials.values())
    config = "".join(cells[1]["outputs"][0]["text"])
    assert f"model = {record['model']}\n" in config and f"api_type = {record['backend']}\n" in config
    for key, value in record["model_settings"]["parameters"].items():
        assert f"{key} = {value}\n" in config


def test_rank_comparison_rejects_an_impossible_position_total(record):
    counts = record["rank_comparison"]["rank_counts"]["Simulated parents"]["A"]
    counts[1] += 1
    counts[2] -= 1  # Same number of people and first choices, but two second places on one ballot.
    with pytest.raises(ValueError, match="option and position once"):
        rank_comparison(record, True)


@pytest.mark.parametrize("cutoff", [2, 1])
def test_editable_procedure_reanalyzes_the_archive_without_replacing_it(tmp_path, record, cells, cutoff):
    kit.initialize(tmp_path, "custom", None, False)
    original = workspace.start(tmp_path, {**record, "kind": "recorded", "status": "completed"})
    path = workspace.record_path(tmp_path, original["id"])
    before = path.read_bytes()
    (tmp_path / "inputs").mkdir(exist_ok=True)
    (tmp_path / "inputs/recording.json").write_bytes(RECORDING.read_bytes())
    procedure = (ASSETS / "storytelling-devices.py.txt").read_text(encoding="utf-8")
    if cutoff == 1:
        procedure = procedure.replace("TOP_RANKS = 2", "TOP_RANKS = 1")
    (tmp_path / "simulation.py").write_text(procedure, encoding="utf-8")
    result = execute(tmp_path)
    assert result["id"] != original["id"] and path.read_bytes() == before
    assert (tmp_path / "inputs/recording.json").read_bytes() == RECORDING.read_bytes()
    assert result["kind"] == "recorded" and result["study_label"] == "Offline reanalysis"
    assert result["status"] == "completed" and result["source"] == original["source"]
    assert not result.get("model_uses") and result["model_settings"]["model_free"]
    assert "model" not in result and "backend" not in result and result["turns"] == []
    placements = Counter(option for row in saved_table(cells, 34, 0) if row["response"] != "N/A"
                         for option in row["response"].split("-")[:cutoff])
    page = rank_comparison(result, False)
    if cutoff == 2:
        assert placements.most_common(1) == [("C", 33)]
        assert "Top 2 placements" in page and "Simulated parents: Illustrated app (33 of 50 slots)." in page
        assert "Survey respondents: Illustrated app (28 of 50 slots)." in page
    else:
        assert set(placements.most_common(2)) == {("B", 19), ("C", 19)}
        assert "No AI storyteller, Illustrated app tied at 19 of 50 slots each." in page
        assert "Survey respondents: Illustrated device (16 of 50 slots)." in page
