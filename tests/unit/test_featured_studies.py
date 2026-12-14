"""Verify the materialized studies against saved notebook outputs, without executing notebook cells."""

import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy

import pytest

from tinytroupe_studio import workspace
from tinytroupe_studio.cli import dispatch, parser
from tinytroupe_studio.files import ASSETS
from tinytroupe_studio.recordings import EDITIONS, recording
from tinytroupe_studio.runner import execute, replay

pytestmark = pytest.mark.core


def _notebook(title, record):
    raw = (ASSETS.parents[1] / "examples" / f"{title}.ipynb").read_bytes().replace(b"\r\n", b"\n")
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    assert blob in record["source"]
    return json.loads(raw)["cells"]


def _output(cells, cell, offset):
    out = cells[cell]["outputs"][offset]
    return re.sub(r"\x1b\[[0-9;]*m", "", "".join(out["data"]["text/plain"]))


def _public(lines):
    header, *body = lines.splitlines()
    assert body and all(line.lstrip().startswith(">") for line in body if line.strip())
    return header.strip(), " ".join(" ".join(line.lstrip().removeprefix(">") for line in body).split())


@pytest.mark.parametrize("edition", EDITIONS)
def test_current_gallery_source_matches_the_maintained_notebook(edition):
    source = recording(edition)["source"]
    citation = re.match(r"^(examples/[^/]+\.ipynb) · Git blob ([0-9a-f]{40})\b", source)
    assert citation, f"{edition}: cite the maintained notebook path and its Git blob."
    path, expected = citation.groups()
    raw = (ASSETS.parents[1] / path).read_bytes().replace(b"\r\n", b"\n")
    current = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    assert current == expected, f"{edition}: {path} changed. Review its saved outputs and refresh the packaged edition."


def test_customer_interview_is_four_ordered_delivered_questions_and_public_answers():
    record = recording("customer-interview")
    cells = _notebook("Interview with Customer", record)
    assert len(record["exchanges"]) == len(record["turns"]) == 4
    for cell, (pair, answer) in enumerate(zip(record["exchanges"], record["turns"]), start=9):
        asking, question = _public(_output(cells, cell, 0))
        speaking, reply = _public(_output(cells, cell, 2))
        assert asking == f"USER --> {answer['speaker']}: [CONVERSATION]"
        assert speaking == f"{answer['speaker']} acts: [TALK]"
        assert pair["question"] == question and answer["text"] == reply
        assert pair["turn"] == answer["id"] and pair["excerpt"] in reply
        assert pair["source"] == f"cell {cell}, output 0" and answer["source"] == f"cell {cell}, output 2"
    assert "comparison" not in record and "ballots" not in record


def test_current_tv_has_exact_materials_ordered_votes_and_public_reasons():
    record = recording("advertising")
    cells = _notebook("Advertisement for TV", record)
    copy = {item.targets[0].id[-1]: ast.literal_eval(item.value).strip()
            for item in ast.parse("".join(cells[3]["source"])).body
            if isinstance(item, ast.Assign) and re.fullmatch(r"tv_ad_[1-3]", item.targets[0].id)}
    assert record["stimuli"] == copy and len(copy) == 3
    assert record["ballots"] == [str(v["ad_number"]) for v in ast.literal_eval(_output(cells, 23, 0))]
    assert {str(k): v for k, v in ast.literal_eval(_output(cells, 25, 0)).items()} == Counter(record["ballots"])
    assert record["comparison"]["Simulated"] == {"1": 0, "2": 11, "3": 19}
    assert record["denominators"]["Simulated"] == {"answered": 30, "asked": 30}
    positions = []
    for turn in record["turns"]:
        cell, out = map(int, re.findall(r"\d+", turn["source"]))
        header, text = _public(_output(cells, cell, out))
        assert cell == 21 and header == f"{turn['speaker']} acts: [TALK]" and turn["text"] == text
        positions.append(out)
    assert positions == sorted(positions)


def test_focus_group_links_speaker_refinements_separately_from_the_extractor_portfolio():
    record = recording("focus-group")
    cells = _notebook("Product Brainstorming", record)
    for turn in record["turns"]:
        cell, out = map(int, re.findall(r"\d+", turn["source"]))
        header, text = _public(_output(cells, cell, out))
        assert header == f"{turn['speaker']} acts: [TALK]" and turn["text"] in text
    extracted = ast.literal_eval(_output(cells, 12, 0))["ideas"]
    assert [item["title"] for item in record["concepts"]["items"]] == [idea["idea"] for idea in extracted]
    startup = "".join(cells[1]["outputs"][0]["text"])
    assert f"model = {record['model']}" in startup and "reasoning_effort" not in record["model_settings"]["parameters"]


@pytest.mark.parametrize(("edition", "evidence"), [
    ("customer-interview", "Can you elaborate on the fintechs?"),
    ("advertising", "19 of 30 valid first choices"),
    ("focus-group", "Ask which constraints change the design"),
    ("market-research", "2.64 vs 2.86"),
    ("storytelling-devices", "Borda"),
])
def test_materialized_featured_edition_replays_and_exports_its_own_study(tmp_path, monkeypatch, edition, evidence):
    def cli(*args):
        return dispatch(parser().parse_args(args))

    root = tmp_path / "study"
    cli("project", "init", str(root), "--example", edition)
    monkeypatch.chdir(root)
    run_id = cli("replay")["recorded_run"]
    run = workspace.context(root)["run"]
    assert run["id"] == run_id and run["kind"] == "recorded"
    assert run["source"] in (root / "brief.md").read_text(encoding="utf-8")
    stored = workspace.record_path(root, run_id).read_bytes()
    report = Path(cli("export")["report"]).read_text(encoding="utf-8")
    assert evidence in report and "<script" not in report
    assert replay(root)["source"] == run["source"] and workspace.record_path(root, run_id).read_bytes() == stored
    assert callable(runpy.run_path(str(root / "simulation.py"))["study"])
    assert json.loads((root / "inputs/recording.json").read_bytes())["source"] == run["source"]


@pytest.mark.parametrize("edition", ["customer-interview", "advertising", "focus-group",
                                     "market-research", "storytelling-devices"])
def test_editable_procedure_reads_original_data_without_claiming_an_independent_run(tmp_path, monkeypatch, edition):
    dispatch(parser().parse_args(["project", "init", str(tmp_path), "--example", edition]))
    monkeypatch.chdir(tmp_path)
    original = replay(tmp_path)
    original_bytes = workspace.record_path(tmp_path, original["id"]).read_bytes()
    analysis = execute(tmp_path)
    assert analysis["status"] == "completed" and analysis["kind"] == "recorded" and not analysis.get("model_uses")
    assert analysis["id"] != original["id"] and analysis["source"] == original["source"]
    assert analysis["model_settings"]["model_free"] is True and "model" not in analysis
    assert workspace.record_path(tmp_path, original["id"]).read_bytes() == original_bytes
    if edition == "customer-interview":
        assert analysis["exchanges"] == original["exchanges"]
    elif edition in {"market-research", "advertising"}:
        assert analysis["comparison"] == original["comparison"]
    elif edition == "storytelling-devices":
        assert analysis["rank_comparison"]["rank_counts"] == original["rank_comparison"]["rank_counts"]
    else:
        assert [f["title"] for f in analysis["findings"]] == ["Ask which constraints change the design"]
        assert [t["speaker"] for t in analysis["turns"]] == ["Oscar", "Marcos Almeida", "Lisa Carter", "Oscar"]


def test_reopening_examples_adds_missing_editions_without_rewriting_existing_studies(tmp_path, monkeypatch):
    from tinytroupe_studio.catalog import Catalog

    monkeypatch.chdir(tmp_path)
    catalog = Catalog(tmp_path)
    project = catalog.create_project("TinyTroupe General Examples")
    existing = Path(catalog.create_study(project["project"], "Product brainstorming", "focus-group",
                                         example="focus-group")["directory"])
    saved = replay(existing)
    (existing / "brief.md").write_text("Researcher's own brief\n", encoding="utf-8")
    record = workspace.record_path(existing, saved["id"])
    before = record.read_bytes()
    for _ in range(2):
        dispatch(parser().parse_args(["project", "examples"]))
        shelf = catalog.home(project["project"])
        assert len(shelf["studies"]) == 7 and all(study["runs"] == 1 for study in shelf["studies"])
    assert record.read_bytes() == before and (existing / "brief.md").read_text() == "Researcher's own brief\n"


def test_refresh_selects_the_current_edition_and_preserves_history_programs_and_previous_folders(tmp_path, monkeypatch):
    from tinytroupe_studio.catalog import Catalog
    from tinytroupe_studio.files import save
    from tinytroupe_studio.home import render_home
    from tinytroupe_studio.kit import MARKER
    from tinytroupe_studio.render import render

    monkeypatch.chdir(tmp_path)
    catalog = Catalog(tmp_path)
    project = catalog.create_project("TinyTroupe General Examples")["project"]
    current = Path(catalog.create_study(project, "TV advertisement evaluation", "advertising", example="advertising")["directory"])
    previous = Path(catalog.create_study(project, "TV ads: Luna edition", "advertising")["directory"])
    marker = json.loads((previous / MARKER).read_bytes())
    save(previous / MARKER, {**marker, "example": "tv-ads-luna"})
    archive = {**recording("advertising"), "kind": "recorded", "status": "completed", "source": "Old test recording",
               "description": "Original local study.", "question": "Older question?"}
    old = workspace.start(current, archive)
    former = workspace.start(previous, archive)
    protected = {workspace.record_path(p, r["id"]): workspace.record_path(p, r["id"]).read_bytes()
                 for p, r in ((current, old), (previous, former))}
    for path, data in [(current / "simulation.py", b"# private researcher program\n"),
                       (current / "inputs/recording.json", b'{"private":"local"}\n')]:
        path.write_bytes(data)
        protected[path] = data
    def refresh():
        return dispatch(parser().parse_args(["project", "examples"]))["editions"]
    result = refresh()
    assert set(result) == set(EDITIONS) == {"advertising", "market-research", "focus-group", "storytelling-devices",
                                             "customer-interview", "persona-validation", "apartment-ad"}
    receipt = result["advertising"]
    assert receipt["status"] == "added current replay"
    assert set(receipt["local_files_preserved"]) == {"simulation.py", "inputs/recording.json"}
    ctx = workspace.context(current)
    assert ctx["active"] == receipt["run"] and len(ctx["runs"]) == 2 and ctx["run"]["source"] == recording("advertising")["source"]
    workspace.select(current, old["id"], ctx["revision"])
    assert "Older question?" in render(workspace.context(current), False)
    assert "Saved selection · not the current replay" in render_home(catalog.home(project))
    assert refresh()["advertising"]["status"] == "selected current replay"
    assert refresh()["advertising"]["status"] == "current" and workspace.context(current)["runs"] == ctx["runs"]
    shelf = catalog.home(project)
    assert len(shelf["studies"]) == 7
    assert all(s["current_example_selected"] for s in shelf["studies"])
    assert [s["study"] for s in shelf["previous_example_folders"]] == ["tv-ads-luna-edition"]
    assert "Previously installed example folders" in render_home(shelf)
    assert len(workspace.context(previous)["runs"]) == 1
    assert replay(previous)["source"] == recording("advertising")["source"]
    assert all(path.read_bytes() == data for path, data in protected.items())


def test_repeated_publication_of_identical_notebook_blob_does_not_duplicate_votes():
    from tinytroupe_studio.cross_totals import pooled_results

    current = dict(recording("advertising"), kind="recorded", status="completed", number=2, id="current")
    old = {**current, "number": 1, "id": "previous",
           "source": re.sub(r"at revision [0-9a-f]{40}", "at revision " + "1" * 40, current["source"])}
    assert "30 responses: 30 originally published" in pooled_results({"previous": old, "current": current})
