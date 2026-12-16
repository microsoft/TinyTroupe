"""Live producer contracts; no provider or simulated responses are required."""

import json
import re
from textwrap import dedent
from threading import Event

import pytest

from tinytroupe.events import emit_event
from tinytroupe.studio import kit, runner, workspace
from tinytroupe.studio.execution_view import execution_view
from tinytroupe.studio.starters import record_scene

pytestmark = pytest.mark.core


class Owner:
    pass


@pytest.fixture
def project(tmp_path):
    kit.initialize(tmp_path, "custom", None, False)
    return tmp_path


def statuses(run):
    return [step["status"] for step in run["steps"]]


def test_phase_boundaries_survive_updates_and_interruptions(project, monkeypatch):
    def study(run, publish):
        publish.plan("Design", "Recruit", "Interview")
        publish.substep("Allocate")
        publish.substep("Name slots", 0, 2)
        first = workspace.context(project)["run"]["steps"][0]
        allocate, names = first["substeps"]
        assert allocate["finished"] == names["started"] and "finished" not in names
        publish.substep("Name slots", 2, 2)
        publish.next_step()
        design, recruit, future = workspace.context(project)["run"]["steps"]
        assert design["started"] == first["started"]
        assert design["substeps"][1]["started"] == names["started"]
        assert design["substeps"][1]["finished"] == design["finished"] == recruit["started"]
        assert "started" not in future and "finished" not in future
        publish.substep("Generate profiles", 1, 2)
        raise KeyboardInterrupt()

    monkeypatch.setattr(runner.runpy, "run_path", lambda _: {"study": study})
    with pytest.raises(KeyboardInterrupt):
        runner.execute(project)
    run = workspace.context(project)["run"]
    _, stop, _ = run["steps"]
    assert stop["substeps"][0]["finished"] == stop["finished"] == run["finished"]
    html = execution_view(run)
    assert html.count("data-ended=") == 5 and "data-elapsing" not in html
    assert html.count("✓") == 3  # The design phase and its two finished activities, not the interrupted one.


def test_observed_times_do_not_change_an_untimed_record(project):
    run = workspace.start(project, {"status": "running", "turns": [], "steps": [
        {"id": "step-1", "label": "Plan", "status": "running", "substeps": [
            {"label": "Dimensions"}, {"label": "Groups"}]}]})
    assert "exec-timing" not in execution_view(run)
    start, change = "2026-11-24T22:09:37+00:00", "2026-11-24T22:31:41+00:00"
    notes = {"step-1": {"started": start, "substeps": {
        "Dimensions": {"started": start, "finished": change}, "Groups": {"started": change}}}}
    (project / "outputs" / run["id"] / "phase-observations.json").write_text(json.dumps(notes))
    enriched = workspace.context(project)["run"]
    html = execution_view(enriched)
    assert html.count("Observed start") == 3 and html.count("data-elapsing") == 2
    assert f'data-ended="{change}"' in html
    assert json.loads(workspace.record_path(project, run["id"]).read_text()) == run


def test_pace_uses_each_timed_items_own_completed_count():
    start, end = "2026-11-25T00:00:00Z", "2026-11-25T00:12:00Z"
    step = {"id": "s", "label": "Recruit", "status": "running", "started": start,
            "done": 2, "total": 10, "substeps": [
                {"label": "Choose groups", "done": 4, "total": 4},
                {"label": "Name slots", "done": 0, "total": 50}]}
    notes = {"s": {"substeps": {"Choose groups": {"started": start, "finished": end},
                                 "Name slots": {"started": end}}}}
    run = {"status": "running", "turns": [], "steps": [step], "phase_observations": notes}
    html = execution_view(run)
    assert re.findall(r'data-done="(\d+)"', html) == ["2", "4"]
    step["substeps"][-1]["done"] = 12
    html = execution_view(run)
    assert 'data-elapsing data-done="12">Observed start' in html
    assert f'data-ended="{end}" data-done="4"' in html
    del notes["s"]["substeps"]["Name slots"]
    assert 'data-done="12"' not in execution_view(run)


def test_factory_reports_committed_names_not_attempts(project, monkeypatch):
    from tinytroupe.factory import TinyPersonFactory

    factory = TinyPersonFactory(sampling_space_description="Test", total_population_size=2)
    monkeypatch.setattr(factory, "_compute_sampling_dimensions", lambda **_: {"dimensions": []})
    monkeypatch.setattr(factory, "_compute_sample_plan", lambda **_: {"sample_plan": [
        {"quantity": 2, "sampled_values": {"age": 30}}]})
    names = iter(["One", "One", "Two"])
    monkeypatch.setattr(factory, "_generate_name_for_sample", lambda **_: next(names))
    snapshots = []

    def study(run, publish):
        publish.plan("Sample", "Interview")
        def observe(label, done, total):
            publish.substep(label, done, total, plan=factory.SAMPLING_SUBSTEPS)
            snapshots.append(workspace.context(project)["run"])
        factory.initialize_sampling_plan(on_progress=observe)
        factory.initialize_sampling_plan(on_progress=pytest.fail)  # No replay on reuse.
        publish.next_step()

    monkeypatch.setattr(runner.runpy, "run_path", lambda _: {"study": study})
    result = runner.execute(project)
    assert [r["steps"][0]["substeps"][-1].get("done") for r in snapshots] == [None]*3 + [0, 1, 2]
    assert "0/4 substeps complete" in execution_view(snapshots[0])
    assert "12.5% of plan" in execution_view(snapshots[1])
    html = execution_view(snapshots[-2])
    assert "Assign names to slots" in html and 'aria-valuenow="3.5"' in html and "43.75% of plan" in html
    assert not result["turns"] and not result["population"] and statuses(result) == ["completed"]*2
    assert "100% of plan" in execution_view(result)
    assert execution_view(result).count("✓") == 6  # Includes the final substep and phase.
    notes = {"step-1": [{"as_of": "Earlier", "text": str(i), "confirmed": i < 3} for i in range(4)]}
    assert "3/4 milestones confirmed" not in execution_view({**snapshots[-2], "progress_notes": notes})
    earlier = {**snapshots[0], "steps": [dict(id="step-1", status="running", label="Plan")], "progress_notes": notes}
    assert "3/4 milestones confirmed" in execution_view(earlier)


def test_unreached_substeps_are_not_credited(project, monkeypatch):
    def study(run, publish):
        publish.substep("Select", plan=["Select", "Recruit", "Interview"])
        with pytest.raises(ValueError, match="in order"):
            publish.substep("Interview")
        with pytest.raises(ValueError, match="fixed substep plan"):
            publish.substep("Recruit", plan=["Select", "Recruit"])
        publish.substep("Recruit", 1, 2)

    monkeypatch.setattr(runner.runpy, "run_path", lambda _: {"study": study})
    with pytest.raises(ValueError, match="unstarted planned substeps"):
        runner.execute(project)
    run = workspace.context(project)["run"]
    html = execution_view(run)
    assert "50% of plan" in html and "Interrupted · 1/3 substeps complete" in html and "Not started" in html
    del run["steps"][0]["substep_plan"]
    assert "aria-valuenow=" not in execution_view(run)  # Never use the seen count as the planned count.


def test_substep_error_preserves_measured_work(project, monkeypatch):
    def study(run, publish):
        publish.substep("Name slots", 1, 3)
        with pytest.raises(ValueError, match="nondecreasing"):
            publish.substep("Name slots", 0, 3)
        publish.substep("Next activity")

    monkeypatch.setattr(runner.runpy, "run_path", lambda _: {"study": study})
    with pytest.raises(ValueError, match="unfinished units"):
        runner.execute(project)
    record = workspace.context(project)["run"]
    (project/"outputs"/record["id"]/"progress-notes.json").write_text(json.dumps({
        "study": [{"as_of": "16:02", "text": "One slot <confirmed>"}]}), encoding="utf-8")
    html = execution_view(workspace.context(project)["run"])
    assert "Interrupted · 1/3" in html and "One slot &lt;confirmed&gt;" in html
    assert "progress_notes" not in json.loads(workspace.record_path(project, record["id"]).read_text())


def test_sampled_profiles_appear_before_interviews_and_remain_in_their_stage(project, monkeypatch):
    def study(run, publish):
        run["sample"] = {"ordered": True, "members": []}
        publish.plan("Recruit", "Interview")
        member = {"name": "A & B", "stratum": "West · age 4"}
        run["sample"]["members"].append(member.copy())
        publish.units(1, 1)
        live = workspace.context(project)["run"]
        assert not live["turns"]
        html = execution_view(live)
        assert 'data-browse-person="A &amp; B" title="West · age 4">A &amp; B</button>' in html
        assert 'class="exec-feed"' not in html.split('id="stage-step-2"')[0]
        assert "1 profile" in html and "Latest profile · A &amp; B" in html and "0 events" not in html
        publish.next_step()
        run["sample"]["members"] = [dict(member, outcome="Yes"), {"name": "C"}]
        run["turns"].append(dict(id="response", speaker="C", round=1, text="Hello"))
        publish()

    monkeypatch.setattr(runner.runpy, "run_path", lambda _: {"study": study})
    run = runner.execute(project)
    first, second = [s["id"] for s in run["steps"]]
    assert [m["step_id"] for m in run["sample"]["members"]] == [first, second]
    html = execution_view(run)
    assert html.index('data-browse-person="A &amp; B"') < html.index(f'id="stage-{second}"') < html.index('data-browse-person="C"')
    assert "1 profile · 1 event" in html
    for member in run["sample"]["members"]:
        del member["step_id"]
    html = execution_view(run)
    assert html.index('data-browse-person="C"') < html.index(f'id="stage-{first}"')
    assert "Published participant profiles · 2" in html


def test_open_scene_is_visible_and_failure_keeps_the_same_turns(project, monkeypatch):
    world, agent = Owner(), Owner()
    agent.environment = world
    visible, resume = Event(), Event()
    writes = []
    save = runner.publish

    def observed_save(root, record):
        save(root, record)
        writes.append(len(record["turns"]))
        if record["turns"] and not visible.is_set():
            visible.set()
            assert resume.wait(10), "Scene emitters blocked by a slow publication"

    def study(run, publish):
        publish.plan("Receive input", "Review", "Extract findings")
        with record_scene(run, world, 1):
            emit_event(agent, "stimulus", {"type": "CONVERSATION", "content": "Workshop brief"}, "USER", "A")
            assert visible.wait(10), "No run.json update while scene was open"
            try:
                live = workspace.context(project)["run"]
                assert live["status"] == "running" and statuses(live) == ["running", "pending", "pending"]
                assert [(t["id"], t["step_id"], t["text"]) for t in live["turns"]] == [
                    ("t1", live["steps"][0]["id"], "Workshop brief")]
                # Emission must not wait for the concurrent disk operation. A burst
                # must not trigger one workspace transaction per event either.
                for n in range(64):
                    emit_event(agent, "step", {"content": str(n)}, "Workshop")
            finally:
                resume.set()
            publish.next_step()
            publish.units(1, 3)
            with record_scene(run, agent, 2):
                emit_event(agent, "action", {"type": "THINK", "content": "private", "images": ["private"]}, "A")
                raise KeyboardInterrupt()

    monkeypatch.setattr(runner.runpy, "run_path", lambda _: {"study": study})
    monkeypatch.setattr(runner, "publish", observed_save)
    with pytest.raises(KeyboardInterrupt):
        runner.execute(project)
    final = workspace.context(project)["run"]
    assert final["status"] == "partial" and final["error"] == "KeyboardInterrupt"
    assert statuses(final) == ["completed", "interrupted", "pending"]
    first, second, _ = final["steps"]
    assert (second["done"], second["total"]) == (1, 3)
    turns = final["turns"]
    assert [t["id"] for t in turns] == [f"t{i}" for i in range(1, 67)]
    assert [t["text"] for t in turns] == ["Workshop brief", *map(str, range(64)), ""]
    assert [(t["round"], t["step_id"]) for t in turns] == [(1, first["id"])] * 65 + [(2, second["id"])]
    assert turns[-1]["type"] == "THINK" and "private" not in json.dumps(final)
    assert len(writes) < 10


def test_custom_stages_and_legacy_publish(project):
    (project / "simulation.py").write_text(dedent("""\
        def study(run, publish):
            publish.plan("Read & extract", "Read & extract")
            run["turns"].append(dict(id="source", speaker="Reader", round=1, text="Input"))
            publish.next_step()
            publish.units(0, 1)
            run["turns"].append(dict(id="result", speaker="Reader", round=2, text="Result"))
            publish()
            publish.units(1, 1)
        """), encoding="utf-8")
    result = runner.execute(project)
    assert statuses(result) == ["completed", "completed"]
    ids = [s["id"] for s in result["steps"]]
    assert len(set(ids)) == 2 and all(re.fullmatch(r"[a-zA-Z0-9_-]+", stage_id) for stage_id in ids)
    assert [t["step_id"] for t in result["turns"]] == ids
    assert workspace.context(project)["run"] == result

    (project / "simulation.py").write_text(dedent("""\
        def study(run, publish):
            assert len(run["steps"]) == 1 and run["steps"][0]["status"] == "running"
            run["turns"].append(dict(id="r1", speaker="Reader", round=1, text="Input"))
            publish()
        """), encoding="utf-8")
    result = runner.execute(project)
    assert statuses(result) == ["completed"] and result["turns"][0]["step_id"] == result["steps"][0]["id"]
    assert result["steps"][0]["started"] == result["started"]
    assert result["steps"][0]["finished"] == result["finished"]


@pytest.mark.parametrize("statement, error", [
    ("return", "before reaching its final stage"),
    ("publish.units(1, 2); publish.next_step()", "unfinished units"),
    ("publish.units(1, 2); publish.units(0, 2)", "nondecreasing count"),
])
def test_unfinished_work_is_not_skipped(project, statement, error):
    (project / "simulation.py").write_text(
        f'def study(run, publish):\n    publish.plan("Prepare", "Analyze")\n    {statement}\n',
        encoding="utf-8")
    with pytest.raises(ValueError, match=error):
        runner.execute(project)
    run = workspace.context(project)["run"]
    assert run["status"] == "failed" and statuses(run) == ["interrupted", "pending"]


def test_standalone_scene_appends_on_exit_only():
    run, owner = {"turns": []}, Owner()
    with pytest.raises(RuntimeError):
        with record_scene(run, owner, 4):
            emit_event(owner, "step", {"content": "World step"}, "World")
            assert not run["turns"]
            raise RuntimeError()
    assert [(t["id"], t["round"]) for t in run["turns"]] == [("t1", 4)]
    assert "step_id" not in run["turns"][0]


def test_recoverable_scene_error_preserves_capture_and_releases_owner(project, monkeypatch):
    owner, problem = Owner(), RuntimeError("Scene stopped")

    def study(run, publish):
        # Legacy studies may already have externally assigned turn IDs.
        run["turns"].append(dict(id="t2", speaker="Reader", round=1, text="Input"))
        with pytest.raises(RuntimeError) as raised:
            with record_scene(run, owner, 2):
                emit_event(owner, "step", {"content": "First"}, "World")
                raise problem
        assert raised.value is problem
        with record_scene(run, owner, 3):
            emit_event(owner, "step", {"content": "Second"}, "World")
        assert [t["id"] for t in run["turns"]] == ["t2", "t3", "t4"]

    monkeypatch.setattr(runner.runpy, "run_path", lambda _: {"study": study})
    run = runner.execute(project)
    assert statuses(run) == ["completed"] and [t["round"] for t in run["turns"]] == [1, 2, 3]


@pytest.mark.parametrize("template, active", [
    ("advertising", "Write ad variants"),
    ("market-research", "Interview Iris"),
    ("focus-group", "Run discussion rounds"),
])
def test_builtin_preparation_and_actual_stimuli(tmp_path, monkeypatch, template, active):
    from tinytroupe.agent import TinyPerson
    from tinytroupe.environment import TinyWorld

    def stop_before_model(*args, **kwargs):
        raise RuntimeError("Stopped before simulation")

    kit.initialize(tmp_path, template, None, False)
    monkeypatch.chdir(tmp_path)
    if template == "focus-group":
        (tmp_path / "brief.md").write_text("Review the memo in front of you now.", encoding="utf-8")
    monkeypatch.setattr(TinyPerson, "all_agents", {})
    monkeypatch.setattr(TinyWorld, "all_environments", {})
    monkeypatch.setattr(TinyPerson, "act", stop_before_model)
    monkeypatch.setattr(TinyWorld, "run", stop_before_model)
    with pytest.raises(RuntimeError, match="Stopped before simulation"):
        runner.execute(tmp_path)
    run = workspace.context(tmp_path)["run"]
    assert run["status"] == "partial"
    prepare, stage, *future = run["steps"]
    assert prepare["status"] == "completed" and (stage["label"], stage["status"]) == (active, "interrupted")
    assert all(s["status"] == "pending" for s in future)
    assert any(s["label"].startswith("Extract ") for s in future)
    assert run["turns"] and all(t["step_id"] == stage["id"] and t["kind"] == "stimulus" for t in run["turns"])
    assert run["agent_details"]["Iris"] == {"Role": "Data scientist",
                                            "Goals": "Make analyses reusable without losing provenance."}
    assert run["agent_details"]["Oscar"]["Role"] == "Architect"
    if template == "focus-group":
        assert {t["text"] for t in run["turns"]} == {run["brief"]}
    if template == "advertising":
        assert run["agent_details"]["Copywriter"] == {"Role": "Copywriter"}


@pytest.mark.parametrize("template", ["focus-group", "advertising", "market-research"])
def test_pilot_restores_preparation_without_replaying_published_stimuli(tmp_path, monkeypatch, template):
    """Exercise actual participant serialization and restore; stop before any model work."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.environment import TinyWorld

    def stop(*args, **kwargs):
        raise KeyboardInterrupt()

    kit.initialize(tmp_path, template, None, False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.ini").write_text("[Studio]\nPRIVATE_RUN_BUNDLES=True\n")
    monkeypatch.setattr(TinyPerson, "act", stop)
    monkeypatch.setattr(TinyWorld, "run", stop)
    original = None
    for _ in range(2):
        monkeypatch.setattr(TinyPerson, "all_agents", {})
        monkeypatch.setattr(TinyWorld, "all_environments", {})
        with pytest.raises(KeyboardInterrupt):
            runner.execute(tmp_path, resume=original["id"] if original else None)
        saved = workspace.context(tmp_path)["run"]
        assert saved["checkpoint_sha256"] and saved["turns"]
        if original:
            assert saved["resumed_from"] == original["id"]
            assert statuses(saved) == statuses(original)
            assert [t["text"] for t in saved["turns"]] == [t["text"] for t in original["turns"]]
        original = saved


def test_continued_world_skips_a_finished_round(tmp_path, monkeypatch):
    """Use real world and memory serialization; no generated participant behavior."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.environment import TinyWorld

    kit.initialize(tmp_path, "focus-group", None, False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "config.ini").write_text("[Studio]\nPRIVATE_RUN_BUNDLES=True\n")
    rounds = []

    def stop_on_second_round(world, steps, *, return_actions):
        """Exercise only the pilot's real broadcasts, not a model-backed turn."""
        assert steps == 1 and return_actions
        rounds.append(len(world.agents[0].episodic_memory.retrieve_all("stimulus")))
        if len(rounds) > 1:
            raise KeyboardInterrupt()
        return [{person.name: [] for person in world.agents}]

    monkeypatch.setattr(TinyWorld, "run", stop_on_second_round)
    parent = None
    for _ in range(2):
        monkeypatch.setattr(TinyPerson, "all_agents", {})
        monkeypatch.setattr(TinyWorld, "all_environments", {})
        with pytest.raises(KeyboardInterrupt):
            runner.execute(tmp_path, resume=parent)
        run = workspace.context(tmp_path)["run"]
        assert run["steps"][1]["done"] == 1
        parent = run["id"]
    assert rounds == [1, 2, 2]
    assert run["steps"][1]["carried_units"] == 1
