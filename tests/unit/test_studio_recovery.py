"""Offline process, private snapshot and continuation contracts. No participant responses."""

from base64 import b64decode
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from textwrap import dedent
import time

import pytest

from tinytroupe.studio import kit, runner, workspace
from tinytroupe.studio.render import render

pytestmark = pytest.mark.core
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def study(tmp_path):
    """Build a scratch project with no model work."""
    kit.initialize(tmp_path, "custom", None, False)
    return tmp_path


def command(*options):
    """Run the checkout as a fresh process, with no dependency on an installed entry point."""
    return [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
            "from tinytroupe.studio.cli import main; sys.exit(main())", "run", "--allow-model-calls", *options]


def test_incomplete_parallel_round_does_not_advance_checkpoint(tmp_path, monkeypatch):
    """One silent completion is valid; a missing worker must leave its round unfinished."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.environment import TinyWorld
    from tinytroupe.studio import starters
    from tinytroupe.studio.progress import Progress, initial_steps

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(TinyPerson, "all_agents", {})
    monkeypatch.setattr(TinyWorld, "all_environments", {})
    rounds = iter([{"Iris": [], "Oscar": []}, {"Iris": []}])
    monkeypatch.setattr(TinyWorld, "run", lambda *args, **kwargs: [next(rounds)])
    monkeypatch.setattr(starters, "_extract", lambda *args: pytest.fail("Incomplete round reached extraction"))
    run = {"id": "fixture", "template": "focus-group", "brief": "Offline fixture",
           "steps": initial_steps(workspace.now()), "turns": [], "findings": []}
    boundaries = []
    with Progress(run, lambda record: None, lambda state: boundaries.append(run["steps"][1]["done"])) as publish:
        with pytest.raises(RuntimeError, match="Oscar"):
            starters.run_pilot(run, publish)
    assert boundaries == [0, 1] and run["steps"][1]["done"] == 1


def test_cli_result_is_json_even_with_engine_and_study_output(study):
    """Neither startup nor native or Python study output belongs to the result stream."""
    (study / "simulation.py").write_text(dedent("""
        import atexit
        import os
        def study(run, publish):
            atexit.register(print, "shutdown diagnostic")
            print("study diagnostic")
            os.write(1, b"native diagnostic\\n")
            run["model_settings"] = {"model_free": True}
    """))
    result = subprocess.run(command("--max-model-calls", "0"), cwd=study, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"run": workspace.context(study)["active"]}
    assert "study diagnostic" in result.stderr and "native diagnostic" in result.stderr
    assert "shutdown diagnostic" in result.stderr
    assert not (study / ".tinytroupe/bundles").exists()


def test_early_success_exit_is_a_failed_study(study):
    """A program cannot claim success while its run record says otherwise."""
    (study / "simulation.py").write_text("def study(run, publish): raise SystemExit(0)")
    result = subprocess.run(command(), cwd=study, capture_output=True, text=True, timeout=15)
    assert result.returncode != 0 and not result.stdout and "before completion" in result.stderr
    assert workspace.context(study)["run"]["status"] == "failed"


@pytest.mark.parametrize("graceful", [True, False])
def test_terminated_follow_up_reconciles_both_records(study, graceful):
    """Do not abandon live but quiet workers; preserve a published result after process death."""
    parent = runner.replay(study)
    workspace.request(study, key="child", run_id=parent["id"], revision=workspace.context(study)["revision"],
                      turn_id=None, question="Offline infrastructure check")
    (study / "simulation.py").write_text(dedent("""
        from pathlib import Path
        import time
        def study(run, publish):
            run["draft"] = "Infrastructure fixture"
            publish()
            Path("ready").touch()
            time.sleep(60)
    """))
    with subprocess.Popen(command("--request", "child"), cwd=study, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as p:
        try:
            deadline = time.monotonic() + 10
            while not (study / "ready").exists():
                assert p.poll() is None and time.monotonic() < deadline
                time.sleep(.02)
            live = workspace.context(study)["run"]
            assert live["status"] == "running"
            if graceful:
                p.terminate()
            else:
                p.kill()
            p.communicate(timeout=10)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
    ctx = workspace.context(study)
    run = ctx["run"]
    assert p.returncode != 0 and run["status"] == ctx["requests"]["child"]["status"] == "partial"
    assert run["steps"][0]["status"] == "interrupted" and run["finished"]
    assert run["draft"] == "Infrastructure fixture" and run["error"] == "Interrupted"
    if graceful and os.name != "nt":
        assert p.returncode == 128 + signal.SIGTERM and not run.get("recovered")
    else:
        assert run["recovered"] and run["recovered_at"]
        assert run["last_published_at"] == live["last_published_at"] <= run["recovered_at"]
        assert "finished" not in run["steps"][0]
    assert workspace.context(study)["revision"] == ctx["revision"]
    assert json.loads(workspace.record_path(study, parent["id"]).read_bytes()) == parent


def checkpointed(study):
    """Stop between units with private JSON state and no model or external effects."""
    (study / "config.ini").write_text("[Studio]\nPRIVATE_RUN_BUNDLES = true\n[Private]\nvalue=not-for-bundle\n")
    (study / "inputs").mkdir()
    (study / "inputs/count").write_bytes(b"123")
    (study / "simulation.py").write_text(dedent("""
        def study(run, publish):
            publish.plan("Prepare", "Finish")
            run["draft"] = "Unit one"
            publish.next_step()
            publish.checkpoint({"cursor": "private-cursor", "order": {"z": 0, "a": 1}})
            run["draft"] = "Uncommitted unit"
            raise KeyboardInterrupt()

        def resume(run, publish, state):
            assert state["cursor"] == "private-cursor" and run["draft"] == "Unit one"
            assert list(state["order"]) == ["z", "a"]
            run["draft"] += " and two"
    """))
    with pytest.raises(KeyboardInterrupt):
        runner.execute(study)
    return workspace.context(study)["run"]


def test_continuation_restores_only_the_checkpoint_and_keeps_parent(study):
    """A new invocation consumes a checkpoint once; snapshots stay outside public records."""
    parent = checkpointed(study)
    rid = parent["id"]
    record = workspace.record_path(study, rid)
    before = record.read_bytes()
    files = list((study / ".tinytroupe/bundles" / rid).glob("*.json"))
    assert len(files) == 2 and all(b"not-for-bundle" not in p.read_bytes() for p in files)
    bundle, = [p for p in files if p.name.startswith("bundle-")]
    snapshot = json.loads(bundle.read_bytes())
    for name in ("brief.md", "simulation.py", "inputs/count"):
        assert b64decode(snapshot["files_base64"][name]) == (study / name).read_bytes()
    if os.name != "nt":
        assert all(not p.stat().st_mode & 0o377 for p in files)
    assert b"private-cursor" not in before
    assert "private-cursor" not in render(workspace.context(study), interactive=False)
    result = runner.execute(study, resume=rid)
    assert result["id"] != rid and result["resumed_from"] == rid and result["status"] == "completed"
    assert result["draft"] == "Unit one and two" and record.read_bytes() == before
    assert all(step["status"] == "completed" for step in result["steps"])
    with pytest.raises(workspace.Conflict, match="already continued"):
        runner.execute(study, resume=rid)
    with pytest.raises(ValueError, match="stopped run"):
        runner.execute(study, resume=result["id"])


def test_refuse_changed_study_or_corrupt_checkpoint(study):
    """Reject incompatible state before starting another run."""
    parent = checkpointed(study)
    rid = parent["id"]
    for name in ("simulation.py", "brief.md", "inputs/count", "config.ini"):
        path = study / name
        original = path.read_bytes()
        path.write_bytes(original + b"\nchanged = yes")
        with pytest.raises(ValueError, match="changed"):
            runner.execute(study, resume=rid)
        path.write_bytes(original)
    checkpoint, = (study / ".tinytroupe/bundles" / rid).glob("checkpoint-*.json")
    checkpoint.chmod(0o600)
    checkpoint.write_bytes(b"{}")
    with pytest.raises(ValueError, match="integrity"):
        runner.execute(study, resume=rid)
    assert workspace.context(study)["runs"] == [rid]


def test_resume_cannot_silently_drop_an_earlier_allowance(study):
    """A continuation may receive a new budget, but never strip the previous cap by omission."""
    (study / "config.ini").write_text("[Studio]\nPRIVATE_RUN_BUNDLES = true\n")
    (study / "simulation.py").write_text(dedent("""
        def study(run, publish):
            publish.checkpoint({"done": 1})
            raise KeyboardInterrupt()
        def resume(run, publish, state):
            assert state["done"] == 1
    """))
    with pytest.raises(KeyboardInterrupt):
        runner.execute(study, max_calls=0)
    parent = workspace.context(study)["active"]
    with pytest.raises(ValueError, match="fresh allowance"):
        runner.execute(study, resume=parent)
    child = runner.execute(study, resume=parent, max_calls=0)
    assert child["model_limits"]["max_calls"] == 0 and child["status"] == "completed"


def test_private_checkpoint_cannot_split_an_open_scene(study):
    """An in-flight conversation does not define a resumable boundary."""
    (study / "config.ini").write_text("[Studio]\nPRIVATE_RUN_BUNDLES = True\n")
    (study / "simulation.py").write_text(dedent("""
        from tinytroupe.studio.starters import record_scene
        def study(run, publish):
            with record_scene(run, publish, 1):
                publish.checkpoint({})
    """))
    with pytest.raises(ValueError, match="Finish the scene"):
        runner.execute(study)
    assert "checkpoint_sha256" not in workspace.context(study)["run"]


@pytest.mark.parametrize("after_write", [False, True])
def test_crash_between_file_and_index_is_reconciled_once(study, after_write):
    """Lose the first publisher after file replacement, before the SQLite transaction returns."""
    parent = runner.replay(study)
    workspace.request(study, key="task", revision=workspace.context(study)["revision"],
                      run_id=parent["id"], turn_id=None, question="Inspect local inputs")
    script = dedent("""
        import os
        from pathlib import Path
        from tinytroupe.studio import runner, workspace
        save = workspace.save
        def stop_after_save(path, record):
            if not after_write and record["status"] == "running":
                os._exit(71)
            save(path, record)
            if record["status"] == "running":
                os._exit(71)
        workspace.save = stop_after_save
        runner.execute(Path.cwd(), request_id="task")
    """)
    proc = subprocess.run([sys.executable, "-c", f"import sys;sys.path.insert(0,{str(ROOT)!r});after_write={after_write}\n" + script],
                          cwd=study, timeout=15)
    assert proc.returncode == 71
    ctx = workspace.context(study)
    assert ctx["runs"] == [parent["id"], ctx["active"]]
    assert ctx["requests"]["task"]["result"] == ctx["active"]
    assert ctx["requests"]["task"]["status"] == ctx["run"]["status"] == "failed"
    assert workspace.context(study)["revision"] == ctx["revision"]
    with pytest.raises(workspace.Conflict):
        runner.execute(study, request_id="task")


def test_simultaneous_continuations_claim_one_child(study):
    """Even if both callers finish preflight, only the winning claim writes private material."""
    parent = checkpointed(study)
    cmd = command("--resume", parent["id"])
    with subprocess.Popen(cmd, cwd=study, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as first:
        other = subprocess.run(cmd, cwd=study, capture_output=True, timeout=30)
        out, err = first.communicate(timeout=30)
    assert sorted([first.returncode, other.returncode]) == [0, 1]
    assert b"already continued" in err + other.stderr
    ctx = workspace.context(study)
    assert ctx["runs"] == [parent["id"], json.loads(out + other.stdout)["run"]]
    assert len(list((study / ".tinytroupe/bundles").glob("*/bundle-*.json"))) == 2


def test_follow_up_tracks_latest_continuation_without_rewriting_attempts(study):
    """A follow-up can finish on a later attempt after the researcher has switched runs."""
    parent = runner.replay(study)
    workspace.request(study, key="task", revision=workspace.context(study)["revision"],
                      run_id=parent["id"], turn_id="t1", question="Read this source")
    (study / "config.ini").write_text("[Studio]\nPRIVATE_RUN_BUNDLES=True\n")
    (study / "simulation.py").write_text(dedent("""
        def study(run, publish):
            publish.checkpoint(1)
            raise KeyboardInterrupt()
        def resume(run, publish, state):
            if state == 1:
                publish.checkpoint(2)
                raise KeyboardInterrupt()
            assert run["follow_up"]["turn"]["id"] == "t1"
    """))
    with pytest.raises(KeyboardInterrupt):
        runner.execute(study, request_id="task")
    first = workspace.context(study)["active"]
    original = workspace.record_path(study, first).read_bytes()
    with pytest.raises(KeyboardInterrupt):
        runner.execute(study, resume=first)
    second = workspace.context(study)["active"]
    workspace.select(study, parent["id"], workspace.context(study)["revision"])
    final = runner.execute(study, resume=second)
    workspace.select(study, first, workspace.context(study)["revision"])
    ctx = workspace.context(study)
    assert ctx["requests"]["task"]["status"] == "completed"
    assert ctx["requests"]["task"]["result"] == ctx["continued_by"] == final["id"]
    assert final["request_id"] == "task" and workspace.record_path(study, first).read_bytes() == original
    page = render(ctx)
    assert "Open latest attempt" in page and "before resuming" not in page


def test_rejected_requests_and_missing_hook_leave_no_new_artifacts(study):
    """Admission checks do not import the procedure or consume the original checkpoint."""
    (study / "config.ini").write_text("[Studio]\nPRIVATE_RUN_BUNDLES=True\n")
    (study / "simulation.py").write_text(dedent("""
        def study(run, publish):
            publish.checkpoint(1)
            raise KeyboardInterrupt()
    """))
    with pytest.raises(workspace.Conflict):
        runner.execute(study, request_id="unknown")
    assert not (study / ".tinytroupe/bundles").exists()
    with pytest.raises(KeyboardInterrupt):
        runner.execute(study)
    before = workspace.context(study)
    files = set(study.rglob("*.json"))
    for _ in range(2):
        with pytest.raises(ValueError, match="must define resume"):
            runner.execute(study, resume=before["active"])
    assert workspace.context(study) == before and set(study.rglob("*.json")) == files


@pytest.mark.parametrize("retention, count", [("", 2), ("CHECKPOINT_RETENTION=all", 5)])
def test_checkpoint_retention_requires_explicit_fallback(study, retention, count):
    """Verify current-run retention, never silently repeat work on a broken latest boundary."""
    (study / "config.ini").write_text(f"[Studio]\nPRIVATE_RUN_BUNDLES=True\n{retention}\n")
    (study / "simulation.py").write_text(dedent("""
        def study(run, publish):
            for cursor in range(5):
                publish.checkpoint({"cursor": cursor})
            publish.checkpoint({"cursor": 4})
            raise KeyboardInterrupt()
        def resume(run, publish, state):
            run["cursor"] = state["cursor"]
    """))
    with pytest.raises(KeyboardInterrupt):
        runner.execute(study)
    parent = workspace.context(study)["run"]
    rid = parent["id"]
    folder = study / ".tinytroupe/bundles" / rid
    assert len(list(folder.glob("checkpoint-*.json"))) == len(parent["checkpoints"]) == count
    latest, fallback = parent["checkpoints"][:2]
    path = folder / f"checkpoint-{latest}.json"
    path.chmod(0o600)
    path.write_bytes(b"truncated")
    with pytest.raises(ValueError, match="integrity"):
        runner.execute(study, resume=rid)
    with pytest.raises(ValueError, match="retained"):
        runner.execute(study, resume=rid, checkpoint_id="0" * 64)
    result = subprocess.run(command("--resume", rid, "--checkpoint", fallback), cwd=study,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    child = workspace.context(study)["run"]
    assert child["resumed_checkpoint"] == fallback and child["cursor"] == 3
    assert (folder / f"checkpoint-{fallback}.json").is_file()
