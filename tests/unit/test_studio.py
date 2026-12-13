"""Offline end-to-end contracts shared by the three assistants."""

import ast
from collections import Counter
import csv
import json
import re
import runpy
from pathlib import Path
import shutil
import threading
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import pytest

from tinytroupe_studio import kit, workspace
from tinytroupe_studio.charts import ad_results
from tinytroupe_studio.chat import ChatLink, connected_studio
from tinytroupe_studio.files import ASSETS
from tinytroupe_studio.blocks import comparison
from tinytroupe_studio.components import StudyComponents
from tinytroupe_studio.cli import dispatch, parser
from tinytroupe_studio.render import render
from tinytroupe_studio.runner import execute, replay
from tinytroupe_studio.server import server

pytestmark = pytest.mark.core


@pytest.fixture(scope="module")
def recorded_sources():
    """Notebook excerpts at the recorded revision, not outputs of subsequent runs."""
    return json.loads((Path(__file__).resolve().parents[1] / "data/studio-replay-sources.json")
                      .read_text(encoding="utf-8"))["notebooks"]


@pytest.fixture
def study(tmp_path):
    root = tmp_path / "study"
    kit.initialize(root, "focus-group", None, False)
    return root


def test_kit_updates_only_reviewed_untouched_instructions(tmp_path):
    upstream = tmp_path / "upstream"
    for path in ("tinytroupe_studio/assets", ".agents/skills", ".github/extensions/tinytroupe-studio"):
        shutil.copytree(ASSETS.parents[1] / path, upstream / path)
    root = tmp_path / "study"
    assert not kit.initialize(root, "advertising", str(upstream), True)["conflicts"]
    assert not root.exists()
    kit.initialize(root, "advertising", str(upstream), False)
    program = (root / "simulation.py").read_bytes()
    upstream_contract = upstream / "tinytroupe_studio/assets/study.md"
    upstream_contract.write_text("Revised study instructions.\n", encoding="utf-8")
    review = kit.update(root)
    assert list(review["changes"]) == ["AGENTS.md"]
    upstream_contract.write_text("Another revision.\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Revision changed"):
        kit.update(root, review["revision"])
    review = kit.update(root)
    kit.update(root, review["revision"])
    assert (root / "AGENTS.md").read_bytes() == upstream_contract.read_bytes()
    (root / "AGENTS.md").write_text("Local instructions", encoding="utf-8")
    review = kit.update(root)
    assert review["conflicts"] == ["AGENTS.md"]
    with pytest.raises(ValueError):
        kit.update(root, review["revision"])
    assert (root / "simulation.py").read_bytes() == program
    assert (root / "AGENTS.md").read_text() == "Local instructions"
    with pytest.raises(ValueError, match="Refusing to replace"):
        kit.initialize(root, "focus-group", None, False)


def test_canvas_request_round_trip_and_stale_view(study):
    record = replay(study)
    with server(study) as http:
        worker = threading.Thread(target=http.serve_forever)
        worker.start()
        try:
            origin = f"http://127.0.0.1:{http.server_port}"
            page = urlopen(origin).read().decode()
            assert "Recorded excerpt" in page and 'href="#t1"' in page
            payload = dict(run_id=record["id"], turn_id="t1", key="workshop-1",
                           revision=workspace.context(study)["revision"], question="What about design handoffs?")

            def submit(data, source):
                req = Request(origin + "/request", data=json.dumps(data).encode(),
                              headers={"Content-Type": "application/json", "Origin": source})
                with urlopen(req) as res:
                    return json.load(res)

            assert submit(payload, origin)["status"] == "pending"
            assert submit(payload, origin)["id"] == "workshop-1"
            with pytest.raises(HTTPError) as stale:
                submit({**payload, "key": "second"}, origin)
            assert stale.value.code == 409
            with pytest.raises(HTTPError) as foreign:
                submit(payload, "https://unrelated.invalid")
            assert foreign.value.code == 403
        finally:
            http.shutdown()
            worker.join()
    current = workspace.context(study)
    workspace.answer(study, "workshop-1", "The excerpt does not establish that.", current["revision"])
    assert workspace.context(study)["requests"]["workshop-1"]["status"] == "answered"


def test_model_hero_uses_selected_record_only(study):
    from tinytroupe_studio.files import save
    from tinytroupe_studio.model_settings import configured_settings

    assert "when a run is recorded" in render(workspace.context(study))
    saved = replay(study)
    for interactive in (True, False):
        page = render(workspace.context(study), interactive)
        cover = page.split('<div class="report-cover">')[1].split('class="reading-band"')[0]
        visible, more = cover.split('<details class="run-settings" id="model-details">')
        assert "gpt-5-mini" not in visible
        assert all(value in more.split("</details>")[0] for value in ("gpt-5-mini", "128,000 tokens", "high", "o3-mini"))
        quality = page.split('<section id="simulation-quality"')[1].split('<details id="quality-model-details">')[0]
        assert "gpt-5-mini" in quality and "128,000 tokens" in quality
    old = workspace.start(study, {**saved, "model_settings": {}, "model": None, "backend": None})
    assert "Not recorded" in render(workspace.context(study))
    config = dict(api_type="ollama", num_ctx=12288, temperature=0, cache_api_calls=False,
                  reasoning_effort="high", base_url="private-endpoint", api_key="secret")
    settings = configured_settings(config)
    assert settings == {"num_ctx": 12288, "temperature": 0, "cache_api_calls": False}
    save(study / "outputs" / old["id"] / "model-settings.json",
         dict(parameters=settings, model="test<model>", backend="ollama", report_model="reviewer"))
    page = render(workspace.context(study), False)
    assert "12,288 tokens" in page and "test&lt;model&gt;" in page and "reviewer" in page
    assert not workspace.context(study)["run"]["model"]  # Display evidence does not authorize interviews.


def test_source_checks_travel_with_verbatim_results_and_scoped_joint_notes(study):
    from tinytroupe_studio.cross_run import render_cross_run
    from tinytroupe_studio.files import save
    from tinytroupe_studio.source_checks import annotated_text

    first = replay(study, "apartment-ad")
    second = replay(study, "apartment-ad")
    joint = render_cross_run(study, offline=True)
    assert 'href="#joint-draft-1-check-draft-1"' in joint and 'id="joint-draft-1-check-draft-1"' in joint
    assert joint.count('<h3>2 claims to verify</h3>') == 1
    ctx = workspace.context(study)
    for interactive in (False, True):
        page = render(ctx, interactive)
        assert 'Read Oscar’s words' in page and "Compare with the original brief" in page
        assert 'href="#check-draft-2"' in page and 'id="check-draft-2"' in page
    for claims in (["missing"], ["is", "is fine"]):
        with pytest.raises(ValueError):
            annotated_text("This is fine", [(s, {}) for s in claims])
    path = study / "outputs" / second["id"] / "source-checks.json"
    save(path, {"draft": [{"claim": "High-quality photos", "finding": "No such finding"}]})
    with pytest.raises(ValueError, match="matching published finding"):
        render(workspace.context(study))
    assert json.loads(workspace.record_path(study, first["id"]).read_text()) == first


def test_non_draft_check_is_scoped_to_the_selected_result(study):
    from tinytroupe_studio.files import save
    run = replay(study, "advertising")
    ctx = workspace.context(study)
    assert '<div class="source-checks">' not in render(ctx)
    save(study / "outputs" / run["id"] / "source-checks.json",
         {"ranking": [{"claim": "One shopper’s reason", "finding": run["findings"][0]["title"]}]})
    report = render(workspace.context(study), False)
    assert 'id="check-ranking-1"' in report and 'Read Wesley' in report
    assert 'id="check-creatives-1"' not in report


def test_cross_run_navigation_and_export_leave_selection_untouched(study, monkeypatch):
    from tinytroupe_studio.cross_run import render_cross_run

    first = replay(study)
    assert 'href="cross-run"' not in render(workspace.context(study))
    with pytest.raises(ValueError, match="two saved runs"):
        render_cross_run(study)
    second = replay(study)
    before = workspace.context(study)
    page = render(before)
    assert 'Run 2 of 2' in page and 'href="cross-run"' in page
    assert page.index('</header>') < page.index('<h1>') < page.index('<fieldset class="cross-switch">')
    assert "Published in runs 1, 2" in render_cross_run(study)
    monkeypatch.chdir(study)
    report = Path(dispatch(parser().parse_args(["export", "--cross-run"]))["report"]).read_text()
    assert "How the runs differed" in report and "Findings across the records" in report and "<script" not in report
    after = workspace.context(study)
    assert after["revision"] == before["revision"] and after["active"] == second["id"]
    assert after["runs"] == [first["id"], second["id"]]


def test_cross_run_review_scopes_citations_and_marks_new_runs(study):
    from tinytroupe_events import is_speech
    from tinytroupe_studio.cross_run import REVIEW, render_cross_run
    from tinytroupe_studio.files import save

    a, b = replay(study), replay(study)
    t = next(t for t in a["turns"] if is_speech(t))
    refs = [dict(run=r["id"], turn=t["id"], excerpt=t["text"]) for r in (a, b)]
    review = dict(headline="A shared observation", summary="Two runs.", limitations="Not a poll.",
                  diagnosis="Repeated recording.", next_test="Independent samples.", source="Public turns.",
                  runs={r["id"]: {"note": "Same source."} for r in (a, b)},
                  themes=[{"title": "Evidence", "detail": "Two records.", "voices": refs}])
    save(study / REVIEW, review)
    replay(study)
    page = render_cross_run(study)
    assert "2 of 3 runs" in page
    overview = page.split('id="cross-run-overview" aria-label="Overview">')[1].split('</section>')[0]
    assert t["speaker"] in overview and 'Read source turn' in overview and 'Explore insights' in overview
    for r in (a, b):
        assert f'id="{r["id"]}--{t["id"]}"' in page
    refs[0]["excerpt"] = "Not in this turn"
    save(study / REVIEW, review)
    with pytest.raises(ValueError, match="verbatim"):
        render_cross_run(study)


def test_selected_run_quality_precedes_cross_run_analysis(study):
    from tinytroupe_studio.files import save

    assert 'name="perspective"' not in render(workspace.context(study))
    run = replay(study, "market-research")
    page = render(workspace.context(study), False)
    assert "46.0% distribution mismatch" in page and 'value="simulation-quality"' in page
    assert 'href="cross-run"' not in page and "<script" not in page
    save(study / "outputs" / run["id"] / "quality-review.json",
         {"summary": "Run-specific reading", "source": "Editorial", "criteria": [
             {"aspect": "Coverage", "judgment": "Reviewed", "reason": "Read the evidence.", "turns": ["not-speech"]}]})
    with pytest.raises(ValueError, match="public spoken"):
        render(workspace.context(study))
    replay(study, "focus-group")
    assert "Run-specific reading" not in render(workspace.context(study))


@pytest.mark.core
def test_joint_pool_counts_responses_not_runs_and_keeps_original_quality():
    from tinytroupe_studio.cross_totals import pooled_results

    baseline = dict(question="Would you buy it?", kind="recorded", source="notebook cell 37",
                    comparison={"Sim": {"1": 0, "2": 3}, "Human": {"1": 2, "2": 1}},
                    rating_control="Human", status="completed")
    live = dict(question=baseline["question"], kind="live", status="partial",
                turns=[dict(id="a", speaker="Alice", text="Score: 1"), dict(id="b", speaker="Bob", text="Score: 2")],
                fieldwork=[dict(name="Alice", turns=["a"], ballot=dict(turn="a", score="1", quote="Score: 1")),
                           dict(name="Bob", turns=["b"]), dict(status="No profile")])
    runs = {k: dict(r, id=k, number=i) for i, (k, r) in enumerate(
        [("old", baseline), ("replay", baseline), ("partial", live), ("other", dict(live, question="Different?"))], 1)}
    review = {"runs": {"partial": {"recovered_ballots": [dict(turn="b", score="2", quote="Score: 2")]}}}
    page = pooled_results(runs, review)
    assert "5 responses: 4 original ballots and 1 recovered" in page
    assert "20%</b> <small>(1)" in page and "80%</b> <small>(4)" in page
    assert "Human: 3 valid" in page and "Replay of run 1" in page
    # Unrecognised evidence and an already counted ballot may not inflate the total.
    review["runs"]["partial"]["recovered_ballots"][0]["quote"] = "Not spoken"
    with pytest.raises(ValueError, match="exact quote"):
        pooled_results(runs, review)
    review["runs"]["partial"]["recovered_ballots"] = [live["fieldwork"][0]["ballot"]]
    with pytest.raises(ValueError, match="two ratings"):
        pooled_results(runs, review)


def test_joint_first_choices_add_independent_votes_not_repeated_replays():
    from tinytroupe_studio.cross_totals import pooled_results

    base = dict(question="Which ad?", status="completed", default_blocks=["ranking"], source="cell 10",
                kind="recorded", comparison={"Simulated": {"A": 1, "B": 2}})
    runs = {k: dict(base, id=k, number=n) for n, k in enumerate(("first", "replay", "fresh"), 1)}
    runs["fresh"].update(kind="live", comparison={"Simulated": {"A": 3, "B": 1}})
    result = pooled_results(runs)
    assert "Pooled first choices" in result and "4 of 7 valid first choices" in result


def test_partial_overview_distinguishes_later_reading_and_verifies_its_public_excerpt(study):
    from tinytroupe_events import is_speech

    replay(study)
    workspace.compose(study, ["findings", "conversation"], workspace.context(study)["revision"])
    ctx = workspace.context(study)
    run = ctx["run"]
    run["status"] = "partial"
    t = next(t for t in run["turns"] if is_speech(t))
    reviewed = dict(title="An exception", detail="A later interpretation.",
                    evidence=[t["id"]], excerpts={t["id"]: t["text"]})
    ctx["retrospective"] = {"findings": [dict(title="Summary", detail="What survived the interruption."), reviewed]}
    for live in (True, False):
        page = render(ctx, live)
        assert "From the retrospective review" in page and "What survived the interruption." in page
        assert "An exception" in page and "Read source turn" in page
    reviewed["excerpts"][t["id"]] = "An invented quotation"
    with pytest.raises(ValueError, match="verbatim"):
        render(ctx)


def test_visual_scorecard_distinguishes_ties_missing_data_and_editorial_ratings(study):
    from tinytroupe_studio.cross_sections import diagnostic_sections
    from tinytroupe_studio.cross_run import _records

    ids = [replay(study)["id"] for _ in range(3)]
    runs = _records(study)
    cells = {ids[0]: dict(judgment="Mixed themes", reason="Two distinct themes.", rating="strong"),
             ids[1]: dict(judgment="Strong example", reason="Just one example.")}
    review = dict(runs={rid: dict(note="Recorded.", result=result) for rid, result in zip(ids, ([1, 2], [2, 4]))},
                  diagnosis="Compare separate criteria.", next_test="Repeat.",
                  realism=dict(summary="Editorial.", criteria=[dict(aspect="Variety", cells=cells)]),
                  measure=dict(label="Usable", rule="Per interview."))
    sections = diagnostic_sections(runs, review)
    score = sections["Scorecard"]
    assert score.count('style="width:50.0000%"') == 2 and '1 / 2' in score and '2 / 4' in score
    row = score.split('scope="row">Variety</th>')[1].split('</tr>')[0]
    assert row.index('>Strong<') < row.index('>Not rated<') < row.index('>Not assessed<')
    assert 'Strong example' in sections["Realism"]
    cells[ids[0]]["rating"] = "winner"
    with pytest.raises(ValueError, match="editorial rating"):
        diagnostic_sections(runs, review)


def test_cross_run_diagnostic_table_and_two_section_sets(study):
    from tinytroupe_studio.cross_run import render_cross_run

    replay(study, "market-research")
    replay(study, "market-research")
    page = render_cross_run(study, offline=True)
    assert page.index('</header>') < page.index('<h1>') < page.index('<fieldset class="cross-switch">')
    assert page.count('46.0% distribution mismatch') == 2
    assert 'id="cross-run-debug-realism"' in page and 'id="cross-run-sampling"' in page
    assert 'scope="col"><small>Run 2' in page and 'scope="row">Agreement with a reference' in page


def test_session_delivery_is_explicit_idempotent_and_bound_to_one_chat(study):
    record = replay(study)
    events = []
    link = ChatLink("Claude Code", events.append, ready=False)
    with connected_studio(study, link) as url:
        origin = f"http://{urlsplit(url).netloc}"
        payload = dict(run_id=record["id"], turn_id="t1", key="question-1",
                       revision=workspace.context(study)["revision"], question="What did the participant say?")

        def post(base, path="send"):
            return json.load(urlopen(Request(base + path, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json", "Origin": origin})))

        with pytest.raises(HTTPError) as not_ready:
            post(url)
        assert not_ready.value.code == 409 and not events
        link.ready = True
        assert "Send to Claude Code" in urlopen(url).read().decode()
        with pytest.raises(HTTPError):
            post(origin + "/")
        assert post(url)["delivery"] == post(url)["delivery"] == "unconfirmed"
        assert [item["id"] for item in events] == ["question-1"]
        with pytest.raises(workspace.Conflict):
            workspace.answer(study, "question-1", "Wrong chat", connection="another")
        workspace.answer(study, "question-1", "Recorded statement, not human evidence.", connection=link.id)
        assert "Recorded statement, not human evidence." in urlopen(url).read().decode()
    assert workspace.context(study)["runs"] == [record["id"]]


def test_project_navigation_is_shared_by_chat_and_home(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def cli(*args):
        return dispatch(parser().parse_args(args))

    examples = cli("project", "examples")
    shelf = cli("home")
    assert len(shelf["studies"]) == 5 and all(s["runs"] == 1 for s in shelf["studies"])
    assert shelf["shared"] and shelf["project"] == examples["project"]
    events = []
    link = ChatLink("GitHub Copilot", events.append)
    with connected_studio(tmp_path, link) as base:
        origin = "http://" + urlsplit(base).netloc

        def post(url, data):
            return json.load(urlopen(Request(url, data=json.dumps(data).encode(),
                                             headers={"Content-Type": "application/json", "Origin": origin})))

        with urlopen(base) as response:
            home = response.url
            assert home == base + shelf["route"] and b"TV advertisement evaluation" in response.read()
        second = post(home + "create-project", {"title": "Campaign planning"})
        assert cli("home")["project"] == "campaign-planning"
        empty = origin + second["url"]
        assert b"No studies yet" in urlopen(empty).read()
        study_url = origin + post(empty + "create-study", {"title": "Copy test", "template": "advertising"})["url"]
        assert study_url == base + cli("home", "--study", "copy-test")["route"]
        assert b"No run started" in urlopen(study_url).read()
        assert post(empty + "switch", {"project": examples["project"]})["url"] == urlsplit(home).path
        with pytest.raises(HTTPError) as collision:
            post(empty + "create-study", {"title": "Copy test", "template": "custom"})
        assert collision.value.code == 409

        # Use the same study-local request key twice, then answer in reverse after switching Home.
        for address in shelf["studies"][:2]:
            root = Path(address["directory"])
            state = workspace.context(root)
            post(base + address["route"] + "send", dict(key="question", run_id=state["active"],
                 turn_id=None, question="What supports that?", revision=state["revision"]))
        cli("project", "switch", "campaign-planning")
        for event in reversed(events):
            root, key = link.origin(event["ticket"])
            assert str(root) == event["study"]
            workspace.answer(root, key, root.name, connection=link.id)
        for address in shelf["studies"][:2]:
            root = Path(address["directory"])
            assert workspace.context(root)["requests"]["question"]["answer"] == root.name
            monkeypatch.chdir(root)
            assert cli("home")["route"] == shelf["route"]
            assert b"Studio Home" in urlopen(base + address["route"]).read()
        assert urlopen(base).url == empty


def test_standalone_study_home_preserves_run_and_excludes_neighbors(study, tmp_path, monkeypatch):
    sibling = tmp_path / "unrelated"
    kit.initialize(sibling, "custom", None, False)
    replay(study)
    monkeypatch.chdir(study)
    before = workspace.context(study)
    shelf = dispatch(parser().parse_args(["home"]))
    assert len(shelf["studies"]) == 1 and shelf["studies"][0]["directory"] == str(study)
    assert workspace.context(study) == before
    with connected_studio(study, ChatLink("Test", lambda item: None)) as base:
        assert b"Recorded excerpt" in urlopen(base).read()
        assert b"Studio Home" in urlopen(base + shelf["route"]).read()
        with pytest.raises(HTTPError):
            urlopen(base + "p/unrelated/")


def test_custom_program_follow_up_and_failure_preserve_parent(study):
    parent = replay(study)
    root_record = workspace.record_path(study, parent["id"])
    original = root_record.read_bytes()
    workspace.request(study, key="extend", revision=workspace.context(study)["revision"], run_id=parent["id"],
                      turn_id="t2", question="Can we check the source?")
    (study / "simulation.py").write_text(
        "def study(run, publish):\n"
        "    run['turns'] = [run['follow_up']['turn']]\n"
        "    publish()\n"
        "    raise ValueError('Analysis stopped')\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Analysis stopped"):
        execute(study, "extend")
    ctx = workspace.context(study)
    assert ctx["run"]["status"] == ctx["requests"]["extend"]["status"] == "partial"
    assert ctx["run"]["follow_up"]["parent"] == parent["id"] and ctx["run"]["turns"][0]["id"] == "t2"
    with pytest.raises(workspace.Conflict):
        execute(study, "extend")
    assert root_record.read_bytes() == original


def test_saved_run_portability_and_report_scope(study):
    record = replay(study)
    (study / ".tinytroupe/workspace.sqlite").unlink()
    ctx = workspace.context(study)
    assert ctx["active"] == record["id"]
    ctx["run"]["turns"].append({"id": "unshared", "speaker": "Someone", "text": "Not for export", "round": 1})
    ctx["run"]["findings"][0]["title"] = "<Private note>"
    report = render(ctx, interactive=False)
    assert "Not for export" not in report and "<script" not in report
    assert "&lt;Private note&gt;" in report and "Recorded excerpt" in report
    workspace.compose(study, ["findings"], ctx["revision"])
    with pytest.raises(workspace.Conflict):
        workspace.compose(study, ["cast"], ctx["revision"])
    assert 'id="t1"' in render(workspace.context(study))


@pytest.mark.parametrize("demo", ["focus-group", "advertising", "market-research", "persona-validation", "apartment-ad"])
def test_each_demo_supplies_its_own_layout(study, demo):
    run = replay(study, demo)
    ctx = workspace.context(study)
    for interactive in (True, False):
        page = render(ctx, interactive)
        sections = re.findall(r'<section id="block-([^"]+)"', page)
        expected = run["default_blocks"]
        if interactive and "cast" in expected:
            expected = ["cast", *(b for b in expected if b != "cast")]
        assert sections == expected
        if interactive:
            links = re.findall(r'data-study-tab href="#([^"]+)"', page)
            assert links[0] == "study-overview" and len(links) == len(set(links)) > 1
            assert {"study-findings", "study-participants"}.isdisjoint(links)
            assert all(page.count(f'id="{target}"') == 1 for target in links)
        else:
            assert all(page.count(f'href="#block-{name}"') == 1 for name in sections)


def test_project_can_regroup_the_same_run_without_changing_its_evidence(study, monkeypatch):
    run = replay(study, "persona-validation")
    record = workspace.record_path(study, run["id"])
    original = record.read_bytes()
    monkeypatch.chdir(study)
    revision = workspace.context(study)["revision"]
    dispatch(parser().parse_args(["compose", "cast+findings", "validation", "--revision", str(revision)]))
    ctx = workspace.context(study)
    assert ctx["rows"] == [["cast", "findings"], ["validation"]]
    for interactive in (True, False):
        page = render(ctx, interactive)
        assert '<div class="block-row"><section id="block-cast"' in page
        if interactive:
            assert page.index('id="study-overview"') < page.index('id="block-cast"') < page.index('id="block-validation"')
            assert 'id="study-participants"' not in page
        else:
            assert [page.index(f'id="block-{k}"') for k in ctx["blocks"]] == sorted(
                page.index(f'id="block-{k}"') for k in ctx["blocks"])
        assert 'id="citations"' in page and 'href="#t2"' in page and 'id="t2"' in page
    for invalid in ([["cast", "findings"], "cast"], ["missing"], [[]]):
        with pytest.raises(ValueError):
            workspace.compose(study, invalid, ctx["revision"])
    assert record.read_bytes() == original


def test_roster_and_empty_sections_do_not_generate_tabs(study):
    replay(study)
    ctx = workspace.context(study)
    page = render(ctx)
    assert page.index(ctx["run"]["findings"][0]["title"]) < page.index('id="block-cast"') < page.index('id="study-insights"')
    ctx["run"].update(findings=[], turns=[])
    page = render(ctx)
    assert 'id="study-overview"' in page and 'id="block-cast"' in page and 'id="participant-files"' in page
    assert 'data-study-tab href=' not in page and 'id="study-insights"' not in page


def test_concept_portfolio_keeps_source_with_each_proposal(study):
    run = replay(study)
    run["concepts"] = dict(title="Two alternatives", summary="Not a vote.", source="Scene 3", items=[
        dict(title="Check a claim", workflow="Find a citation.", tradeoff="Stale sources.",
             original=dict(title="A & B", workflow="Find <evidence>.", tradeoff="Coverage.")),
        dict(title="Reuse a paragraph", workflow="Copy the source.", tradeoff="Permissions.")])
    for interactive in (True, False):
        block = StudyComponents(run, interactive=interactive).block("concepts")
        first, second = block.split('id="concept-2"')
        assert "Check a claim" in first and "A &amp; B" in first and "&lt;evidence&gt;" in first
        assert "Reuse a paragraph" in second and "<details" not in second
        assert "original brief" not in block.lower()


def test_event_component_can_stand_alone_and_repeat_without_rebinding(study):
    run = replay(study, "persona-validation")
    local = StudyComponents(run, interactive=True)
    assert local.event("t2") in local.block("conversation")
    another = local.event("t2", scope="highlight")
    assert 'id="highlight--t2"' in another and 'id="info-highlight--t2"' in another
    assert 'data-turn="t2"' in another and 'data-turn="highlight--t2"' not in another
    report = StudyComponents(run)
    assert 'data-turn=' not in report.event("t2")
    with pytest.raises(KeyError):
        report.event("q2")


def test_live_publication_unveils_results_and_keeps_private_state_out_of_reports(study):
    run = workspace.start(study, {"kind": "live", "status": "running", "template": "advertising",
        "question": "Which ad?", "population": [], "turns": [], "findings": [], "limitations": "Pilot",
        "steps": [{"id": "s1", "label": "Create copy", "status": "running"},
                  {"id": "s2", "label": "Collect votes", "status": "pending"}]})
    page = render(workspace.context(study))
    assert 'id="stage-s1"' in page and 'id="block-ranking"' not in page
    assert 'id="block-creatives"' not in page and 'id="block-findings"' not in page
    run.update(stimuli={"A": "Apartment A", "B": "Apartment B"}, population=["Iris · editor"],
               agent_details={"Iris": {"Role": "Copy <editor>"}}, turns=[
                   dict(id="t1", step_id="s1", round=1, speaker="Iris", kind="action", type="THINK", text="secret thought")])
    run["steps"][0]["status"] = "completed"
    run["steps"][1].update(status="running", done=1, total=4)
    workspace.publish(study, run)
    ctx = workspace.context(study)
    page = render(ctx)
    assert 'id="block-creatives"' in page and 'id="block-ranking"' not in page
    assert 'aria-valuemax="4"' in page and 'aria-valuenow="1"' in page
    assert 'id="execution-s1--t1"' in page and 'id="participant-files"><summary' in page
    assert 'Copy &lt;editor&gt;' in page and 'secret thought' not in page
    report = render(ctx, interactive=False)
    assert 'id="participant-files"' not in report and 'id="execution-s1--t1"' not in report


@pytest.mark.parametrize("template", ["market-research", "advertising", "custom"])
def test_starter_opens_without_model_calls(tmp_path, template):
    kit.initialize(tmp_path, template, None, False)
    ctx = workspace.context(tmp_path)
    assert ctx["run"] is None
    assert ctx["brief"].splitlines()[0][2:] in render(ctx)
    assert "No run started" in render(ctx)


def test_external_program_publishes_cited_results(study):
    (study / "simulation.py").write_text(
        "def study(run, publish):\n"
        "    run['turns'].append(dict(id='r1', speaker='Recorded participant', round=1, text='Keep the original.'))\n"
        "    publish()\n"
        "    run['findings'].append(dict(title='Preserve the source', detail='A preference in the record.', evidence=['r1']))\n",
        encoding="utf-8")
    result = execute(study)
    assert result["status"] == "completed"
    report = render(workspace.context(study), False)
    assert 'href="#r1"' in report and "Keep the original." in report


def test_ad_replay_matches_notebook_and_preserves_focus_group(study, recorded_sources):
    first = replay(study)
    record = replay(study, "advertising")
    cells = recorded_sources["examples/Advertisement for TV.ipynb"]
    assert record["ballots"] == [str(number) for number in cells["23:0:ad_number"]]
    tally = ast.literal_eval(cells["25:0"])
    assert record["comparison"]["Simulated"] == {str(k): v for k, v in tally.items()}
    source = ast.parse(cells["3:source"])
    assert record["stimuli"] == {n.targets[0].id[-1]: ast.literal_eval(n.value).strip()
                                 for n in source.body if isinstance(n, ast.Assign)}
    for turn in record["turns"]:
        cell, output = map(int, re.findall(r"\d+", turn["source"]))
        raw = cells[f"{cell}:{output}"]
        excerpt = " ".join(re.sub(r"\x1b\[[0-9;]*m", "", raw).replace("> ", "").split())
        assert turn["text"] in excerpt
    ctx = workspace.context(study)
    assert ctx["blocks"][:2] == ["ranking", "creatives"] and first["id"] in ctx["runs"]
    report = render(ctx, interactive=False)
    assert "Samsung family ad wins" in report and "76.7%" in report and 'href="#t2"' in report
    assert "data:image/webp;base64," in report and "<script" not in report


def test_default_ad_replay_and_explicit_composition(tmp_path):
    kit.initialize(tmp_path, "advertising", None, False)
    assert replay(tmp_path)["template"] == "advertising"
    workspace.compose(tmp_path, ["cast"], workspace.context(tmp_path)["revision"])
    assert replay(tmp_path, "focus-group")["template"] == "focus-group"
    assert workspace.context(tmp_path)["blocks"] == ["cast"]


def test_survey_keeps_ordinal_scale_and_comparison_groups():
    html = comparison({"template": "market-research",
                       "comparison": {"Simulated": {"1": 1, "2": 3}, "Empirical": {"1": 3, "2": 0}}}, False)
    assert html.index("<th>1</th>") < html.index("<th>2</th>")
    assert "<th>Empirical</th>" in html and "75%" in html and "wins" not in html


def test_ratings_compare_shares_not_counts_and_use_named_control():
    run = {"rating_control": "Reference", "comparison": {
        "Reference": {"5": 2, "1": 2}, "Simulation": {"1": 1, "5": 3}}}
    html = comparison(run, True)
    assert html.index('scope="row">1') < html.index('scope="row">5')
    assert "−25 pp" in html and "+25 pp" in html and "<strong>25%</strong>" in html
    # Both series use the same axis: a 50% survey bar is twice the 25% simulated bar.
    heights = [float(h) for h in re.findall(r'<rect class="series-[01]"[^>]* height="([\d.]+)"', html)]
    assert len(heights) == 4 and heights[1] == pytest.approx(2 * heights[0])
    run["comparison"]["Reference"] = {"1": 10, "5": 30}
    assert "<strong>0%</strong>" in comparison(run, False)
    del run["comparison"]["Reference"]["1"]
    with pytest.raises(ValueError, match="every rating"):
        comparison(run, True)


def test_gazpacho_replay_matches_both_sources(tmp_path):
    kit.initialize(tmp_path, "market-research", None, False)
    record = replay(tmp_path)
    repo = ASSETS.parents[1]
    cells = json.loads((repo / "examples/archive/Bottled Gazpacho Market Research 5.ipynb").read_text(encoding="utf-8"))["cells"]
    printed = "".join(cells[37]["outputs"][0]["data"]["text/plain"])
    sim = Counter({k: int(v) for k, v in re.findall(r"^([1-5])\s+(\d+)$", printed, re.M)})
    with (repo / "data/empirical/07.19.2025 - Market Research - Bottled Gazpacho - Raw Data.csv").open(
            encoding="utf-8-sig", newline="") as f:
        survey = Counter(row["Vote"] for row in csv.DictReader(f))
    for group, src in zip(("Simulated shoppers", "Survey respondents"), (sim, survey)):
        assert record["comparison"][group] == {str(n): src[str(n)] for n in range(1, 6)}
        assert sum(src.values()) == record["denominators"][group]["answered"] == 50
    for interactive in (True, False):
        page = render(workspace.context(tmp_path), interactive)
        block = page.partition('id="block-comparison"')[2].partition("</section>")[0]
        assert re.findall(r"<b>([+−]?\d+) pp</b>", block) == ["−22", "+10", "+36", "−10", "−14"]
        assert "<strong>46%</strong>" in block and "0.60 vs 1.36" in block and "2.82 vs 2.86" in block
        assert block.index('<table>') < block.index('<details')
    for turn in record["turns"]:
        cell, output = map(int, re.findall(r"\d+", turn["source"]))
        text = "".join(cells[cell]["outputs"][output]["data"]["text/plain"])
        assert turn["text"] in " ".join(re.sub(r"\x1b\[[0-9;]*m", "", text).replace("> ", "").split())


def test_insight_emphasis_preserves_verbatim_text_and_citation():
    from tinytroupe_studio.blocks import findings

    text = "Only if it's < $5 & chilled."
    finding = {"title": "A condition", "detail": "One shopper’s limit.", "evidence": ["t"],
               "excerpts": {"t": text}, "excerpt_emphasis": {"t": ["< $5 & chilled"]}}
    run = {"turns": [{"id": "t", "speaker": "Iris", "text": text}], "findings": [finding]}
    page = findings(run, False)
    assert "“Only if it&#x27;s <strong>&lt; $5 &amp; chilled</strong>.”" in page
    assert 'href="#t"' in page and run["turns"][0]["text"] == text
    finding["excerpt_emphasis"]["t"] = ["under $5"]
    with pytest.raises(ValueError, match="verbatim"):
        findings(run, True)


def test_insight_citations_use_only_the_speakers_recorded_outcome():
    from tinytroupe_studio.blocks import findings

    run = {"sample": {"outcome_label": "Choice & rank", "members": [
        {"name": "Iris", "outcome": 0}, {"name": "Alex", "outcome": "A < B"}]},
        "turns": [{"id": name, "speaker": name, "text": "Maybe."} for name in ("Alex", "Guest", "Iris")],
        "findings": [{"title": "Options", "detail": "", "evidence": ["Alex", "Guest", "Iris"],
                      "excerpts": {"Alex": "Maybe.", "Guest": "Maybe."}}]}
    page = findings(run, True)
    captions = re.findall(r"<figcaption>(.*?)</figcaption>", page)
    assert 'href="#Alex"' in captions[0] and "Choice &amp; rank: <b>A &lt; B</b>" in captions[0]
    assert 'href="#Guest"' in captions[1] and "citation-outcome" not in captions[1]
    assert 'href="#Iris"' in page and "Choice &amp; rank: <b>0</b>" in page


def test_gazpacho_sample_is_reproducible_and_export_is_aggregate_only(study):
    run = replay(study, "market-research")
    build = runpy.run_path(str(ASSETS.parents[1] / "examples/studio/build_gazpacho_sample.py"))
    sample = run["sample"]
    assert sample == build["sample_from_notebook"]()
    assert run["turns"] == build["speech_from_notebook"]()
    assert Counter(m["stratum"] for m in sample["members"]) == {r["label"]:r["count"] for r in sample["plan"]}
    assert [m["at"] for m in sample["members"]] == sorted(m["at"] for m in sample["members"])
    ctx = workspace.context(study)
    public = render(ctx, False)
    assert "Inside the sample" in public and sample["members"][0]["bio"] not in public
    assert "data-members=" not in public and 'id="sample-cursor"' not in public
    assert 'id="sample-cursor"' in render(ctx) and "62%" in public and "26%" in public


def test_population_plan_precedes_generated_profiles(study):
    run = replay(study)
    run["sample"] = {"target":4, "plan":[{"label":"Local readers", "group":"Local", "count":4}]}
    from tinytroupe_studio.components import BLOCKS
    assert BLOCKS["population"].ready(run)
    fragment = StudyComponents(run, interactive=True).block("population")
    assert "0 of 4" in fragment and "Local readers" in fragment and "Generation timeline" not in fragment


@pytest.mark.parametrize(("counts", "status", "message"), [
    ({"A": 0, "B": 0}, "completed", "No winner yet"),
    ({"A": 1, "B": 1}, "completed", "Tied for first"),
    ({"A": 2, "B": 0}, "running", "Ad A leads so far"),
])
def test_ad_charts_distinguish_missing_tied_and_provisional_votes(counts, status, message):
    html = ad_results({"comparison": {"Simulated": counts}, "denominators": {"Simulated": {"asked": 3}},
                       "status": status})
    assert message in html and " wins" not in html
    assert f"{3 - sum(counts.values())} missing" in html


def test_stickers_follow_study_activity_without_identifying_participants(study):
    assert 'data-sticker="case-closed"' in render(workspace.context(study))
    replay(study, "advertising")
    ctx = workspace.context(study)
    report = render(ctx, interactive=False)
    assert 'data-sticker="presenter-comparing"' in report and 'data-sticker="typewriter-draft"' not in report
    assert 'data-sticker' not in report.partition('id="block-conversation"')[2].partition("</section>")[0]
    ctx["run"]["status"] = "running"
    assert 'data-sticker="case-open"' in render(ctx)


def test_validation_replay_preserves_each_judgment_and_its_rubric(study, recorded_sources):
    run = replay(study, "persona-validation")
    cells = recorded_sources["examples/Creating and Validating Agents.ipynb"]
    checks = run["validation"]["verdicts"]
    assert [(c["rubric"], c["includes_profile"]) for c in checks] == [("Banker", True), ("Monk", False), ("Banker", False)]
    assert checks[1]["person"] == checks[2]["person"]
    for check, i in zip(checks, (11, 20, 24)):
        assert check["score"] == float(cells[f"{i}:0"])
        assert check["reason"] == " ".join(cells[f"{i + 1}:0"].split())
    ctx = workspace.context(study)
    report = render(ctx, interactive=False)
    matrix = report.split('<table class="fit-matrix">')[1].split("</table>")[0]
    assert ctx["blocks"][0] == "validation" and matrix.count("Not tested") == 1
    assert "Profile shown" in matrix and "Profile withheld" in matrix
    for i in range(len(checks)):
        assert f'href="#check-body-{i}"' in matrix and f'id="check-body-{i}"' in report
    # A repeated check must not replace the original measurement in its cell.
    checks.append({**checks[0], "score": 0.8})
    ctx["run"] = run
    repeated = render(ctx).split('<table class="fit-matrix">')[1].split("</table>")[0]
    cell = repeated.split("<td>")[1].split("</td>")[0]
    assert 'href="#check-body-0"' in cell and 'href="#check-body-3"' in cell


def test_interview_transcript_sources_and_evidence_boundary(study, recorded_sources):
    from tinytroupe_studio.runner import validate_result
    from tinytroupe_studio.starters import _evidence

    run = replay(study, "persona-validation")
    cells = recorded_sources["examples/Creating and Validating Agents.ipynb"]
    for turn in run["turns"]:
        cell, output = map(int, re.findall(r"\d+", turn["source"])[:2])
        raw = cells[f"{cell}:{output}"]
        excerpt = " ".join(re.sub(r"\x1b\[[0-9;]*m", "", raw).replace("> ", "").split())
        assert f'[{turn["type"]}]' in excerpt and turn["text"] in excerpt
    ctx = workspace.context(study)
    page = render(ctx)
    assert 'data-turn="q2"' in page and 'href="#t2"' in page
    assert '<h3>Lucas · Monk interview</h3>' in page and '<h3>Lucas · Banker interview</h3>' in page
    ctx["run"] = run
    prompt = run["turns"][0]
    assert not _evidence(run, prompt["speaker"], prompt["text"])
    run["findings"][0]["evidence"].append(prompt["id"])
    with pytest.raises(ValueError, match="spoken action"):
        validate_result(run)
    report = render(ctx, False)
    assert prompt["text"] not in report and 'href="#q1"' not in report and 'id="t1"' in report


def test_world_capture_preserves_deliveries_with_rich_disabled(monkeypatch):
    from tinytroupe.agent import TinyPerson
    from tinytroupe.environment import TinyWorld
    from tinytroupe_events import capture_events

    monkeypatch.setattr(TinyPerson, "communication_display", False)
    monkeypatch.setattr(TinyWorld, "communication_display", False)
    a, b = TinyPerson("Transcript A"), TinyPerson("Transcript B")
    world = TinyWorld("Transcript room", [a, b])
    with capture_events(world) as events:
        world.broadcast("The same question.")
        a.think("Private content.")
    assert [(e["type"], e["target"]) for e in events] == [
        ("CONVERSATION", a.name), ("CONVERSATION", b.name), ("THOUGHT", a.name)]
    assert "Private content." not in str(events) and not world._displayed_communications_buffer
    a.listen("Outside the capture.")
    assert len(events) == 3


def test_rich_and_html_recognize_the_same_events():
    from tinytroupe.utils.rendering import RichTextStyle
    from tinytroupe_events import STYLES, event_style
    from tinytroupe_studio.transcript import conversation

    for kind, subtype in [*STYLES, ("action", "CUSTOM_ACTION")]:
        style = event_style(kind, subtype)
        assert RichTextStyle.get_style_for(kind, subtype) == style.rich
        page = conversation({"turns": [dict(kind=kind, type=subtype, id="one", speaker="A", round=1,
                                            text="Content & more", target="B")]}, True)
        assert f'lane-{style.lane}' in page and style.label in page
        assert ("Content &amp; more" in page) == style.record_text
        if subtype == "CUSTOM_ACTION":
            assert subtype in page and "<blockquote" not in page


def test_apartment_replay_keeps_extracted_copy_separate_from_the_brief(study, recorded_sources):
    run = replay(study, "apartment-ad")
    saved = ast.literal_eval(recorded_sources["examples/Create Ad for Apartment.ipynb"]["8:1"])
    assert run["draft"]["text"] == saved["ad_copy"]
    assert "virtual tour" not in run["draft"]["brief"] and "virtual tour" in run["turns"][1]["text"]
    ctx = workspace.context(study)
    report = render(ctx, interactive=False)
    assert ctx["blocks"][0] == "draft" and 'id="original-brief"' in report and "scoreboard" not in report.split("<main")[1]
