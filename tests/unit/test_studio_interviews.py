"""Local dispatch, privacy and exactly-once admission of participant interview turns."""

import json
from configparser import ConfigParser
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from tinytroupe.studio import interviews, kit, workspace
from tinytroupe.model_profiles import ModelProfiles, effective_endpoint, text_binding
from tinytroupe.studio.files import save
from tinytroupe.studio.render import render
from tinytroupe.studio.server import server

pytestmark = pytest.mark.core


def confirmed_study(root, actor_ini=""):
    """Prepare a separate fixture run with saved route receipts, not an upgraded replay."""
    config = ConfigParser()
    config.read(Path(__file__).resolve().parents[2] / "tinytroupe/config.ini")
    ini = "[Model:main]\nAPI_TYPE=openai\nMODEL=gpt-4.1-mini\n" + actor_ini
    config.read_string(ini)
    definitions = ModelProfiles(config).definitions
    (root / "config.ini").write_text(ini)
    run = workspace.start(root, {"kind": "live", "status": "running", "template": "custom", "question": "Fixture",
                                 "model": "gpt-4.1-mini", "backend": "openai", "population": [], "turns": [],
                                 "findings": [], "limitations": "Scripted test only.",
                                 "interview_profiles": {"Casey": "Test participant A.", "Reese": "Test participant B."}})
    bindings = {}
    for name in interviews.profiles(run):
        profile = definitions["local" if actor_ini and name == "Casey" else "main"]
        bindings[name] = text_binding(profile, effective_endpoint(profile))
    interviews.save_participant_bindings(root, run, bindings)
    run["status"] = "completed"
    workspace.publish(root, run)
    return run


def test_recorded_cast_is_read_only_but_bound_participants_can_chat(tmp_path):
    """A biography alone must not offer a live conversation."""
    from tinytroupe.studio.runner import replay

    kit.initialize(tmp_path, "custom", None, False)
    replay(tmp_path, "focus-group")
    ctx = workspace.context(tmp_path)
    assert ctx["interview_cast"] and not any(p["eligible"] for p in ctx["interview_cast"])
    html = render(ctx, interactive=True)
    assert 'id="interview-dock"' not in html and "Recorded participants are read-only" in html
    confirmed_study(tmp_path)
    assert 'id="interview-dock"' in render(workspace.context(tmp_path), interactive=True)


def test_interview_branches_remain_independent_and_outside_record(tmp_path, monkeypatch):
    root = tmp_path / "study"
    kit.initialize(root, "custom", None, False)
    run = confirmed_study(root)
    record = workspace.record_path(root, run["id"])
    original = record.read_bytes()
    calls = []

    def respond(root, data):
        previous = json.loads(Path(data["previous"]).read_text()) if data["previous"] else []
        calls.append((data["person"], previous, data["mode"]))
        save(Path(data["next_state"]), [*previous, data["question"]])
        return f"Private spoken turn {len(calls)}"

    monkeypatch.setattr(interviews, "_run_turn", respond)
    payload = dict(run_id=run["id"], person="Casey", thread_id="thread-a", key="first",
                   mode="fresh", allow_model_calls=True, question="Hello?", after=None,
                   **interviews.configuration(root, run, "Casey"))
    with pytest.raises(ValueError, match="approval"):
        interviews.send_turn(root, **{**payload, "allow_model_calls": False})
    with pytest.raises(ValueError, match="available"):
        interviews.send_turn(root, **{**payload, "mode": "memory"})
    with pytest.raises(workspace.Conflict, match="configuration"):
        interviews.send_turn(root, **{**payload, "model": "not-consented"})
    with pytest.raises(ValueError, match="available"):
        interviews.send_turn(root, **{**payload, "person": "Not a participant"})
    assert calls == []
    first = interviews.send_turn(root, **payload)
    assert first == interviews.send_turn(root, **payload)
    with pytest.raises(workspace.Conflict):
        interviews.send_turn(root, **{**payload, "key": "second", "question": "Too soon?"})
    interviews.send_turn(root, **{**payload, "thread_id": "thread-b", "person": "Reese"})
    second = interviews.send_turn(root, **{**payload, "key": "second", "after": "first", "question": "Why?"})
    assert calls == [("Casey", [], "fresh"), ("Reese", [], "fresh"), ("Casey", ["Hello?"], "fresh")]
    assert [m["status"] for m in second["messages"]] == ["answered", "answered"]
    ctx = workspace.context(root)
    assert ctx["interviews"]["thread-a"] == second and ctx["interviews"]["thread-b"]["person"] == "Reese"
    assert record.read_bytes() == original
    assert "Private spoken turn" not in render(ctx, interactive=False)
    erase = dict(thread_id="thread-a", run_id=run["id"], after="second")
    branch = root / ".tinytroupe/interviews/threads/thread-a"
    checkpoint = root / ".tinytroupe/interviews/checkpoints" / run["id"] / "original.json"
    save(checkpoint, {"memory": "original"})
    with pytest.raises(workspace.Conflict):
        interviews.erase_chat(root, **{**erase, "after": "first"})
    assert len(list(branch.glob("*.json"))) == 2
    assert interviews.erase_chat(root, **erase) == interviews.erase_chat(root, **erase) == {"erased": "thread-a"}
    ctx = workspace.context(root)
    assert set(ctx["interviews"]) == {"thread-b"} and not branch.exists()
    assert (branch.parent / "thread-b/first.json").is_file()
    assert record.read_bytes() == original and json.loads(checkpoint.read_text()) == {"memory": "original"}
    with pytest.raises(workspace.Conflict, match="erased"):
        interviews.send_turn(root, **payload)
    assert len(calls) == 3


def test_interviews_never_substitute_the_project_model(tmp_path, monkeypatch):
    kit.initialize(tmp_path, "custom", None, False)
    run = confirmed_study(tmp_path)
    project_config = tmp_path / "config.ini"
    project_config.write_text("[Model:main]\nAPI_TYPE=openai\nMODEL=different-default\n")
    assert interviews.configuration(tmp_path, run, "Casey") == {"backend": "openai", "model": "gpt-4.1-mini"}
    monkeypatch.setattr(interviews, "_run_turn", lambda *_: pytest.fail("Unexpected model call"))
    payload = dict(run_id=run["id"], person="Casey", mode="fresh", thread_id="a", key="one",
                   after=None, question="Hello?", allow_model_calls=True, backend="ollama", model="qwen2.5:1.5b")
    project_config.write_text("[Model:main]\nAPI_TYPE=ollama\nMODEL=qwen2.5:1.5b\n")
    with pytest.raises(ValueError, match="another backend"):
        interviews.send_turn(tmp_path, **payload)
    unpinned = workspace.start(tmp_path, {k: v for k, v in run.items() if k not in ("backend", "model", "participant_models")})
    with pytest.raises(ValueError, match="No simulation model"):
        interviews.send_turn(tmp_path, **{**payload, "run_id": unpinned["id"]})
    assert not workspace.context(tmp_path)["interviews"]


def test_each_participant_requires_consent_for_their_recorded_model(tmp_path, monkeypatch):
    kit.initialize(tmp_path, "custom", None, False)
    run = confirmed_study(tmp_path, "[Model:local]\nAPI_TYPE=ollama\nMODEL=recorded-local\n")
    (tmp_path / "config.ini").write_text("[Model:local]\nAPI_TYPE=ollama\nMODEL=newer-local\n")
    actor_model = interviews.configuration(tmp_path, run, "Casey")
    assert actor_model == {"backend": "ollama", "model": "recorded-local"}
    monkeypatch.setattr(interviews, "_run_turn", lambda *_: pytest.fail("Unexpected model call"))
    with pytest.raises(workspace.Conflict, match="configuration"):
        interviews.send_turn(tmp_path, run_id=run["id"], person="Casey", mode="fresh",
                             thread_id="chat", after=None, key="one", allow_model_calls=True,
                             question="Hello?", backend="openai", model=run["model"])


def test_interview_admission_rejects_cross_origin_and_pending_duplicates(tmp_path, monkeypatch):
    root = tmp_path / "study"
    kit.initialize(root, "custom", None, False)
    run = confirmed_study(root)
    entered, finish = threading.Event(), threading.Event()
    attempts = []

    def respond(_root, _data):
        attempts.append(1)
        entered.set()
        assert finish.wait(5)
        raise ValueError("Model unavailable")

    monkeypatch.setattr(interviews, "_run_turn", respond)
    with server(root) as http:
        web = threading.Thread(target=http.serve_forever)
        web.start()
        origin = f"http://127.0.0.1:{http.server_port}"
        config = json.load(urlopen(origin + "/interview-config"))
        assert config["run_id"] == run["id"]
        p = dict(person="Casey", mode="fresh", after=None, key="1", thread_id="l",
                 question="Hello", allow_model_calls=True, run_id=run["id"], **config["participants"]["Casey"])

        def post(payload=p, host=origin):
            return json.load(urlopen(Request(origin + "/interview-turn", json.dumps(payload).encode(),
                                             headers={"Origin": host, "Content-Type": "application/json"})))

        try:
            with pytest.raises(HTTPError) as bad:
                post(host="https://elsewhere.invalid")
            assert bad.value.code == 403
            worker = threading.Thread(target=post)
            worker.start()
            assert entered.wait(5)
            assert post()["messages"][-1]["status"] == "pending"
            with pytest.raises(HTTPError) as ongoing:
                urlopen(Request(origin + "/erase-interview",
                                json.dumps(dict(run_id=p["run_id"], thread_id="l", after="1")).encode(),
                                headers={"Origin": origin, "Content-Type": "application/json"}))
            assert ongoing.value.code == 409
            with pytest.raises(HTTPError) as busy:
                post({**p, "key": "2", "after": "1"})
            assert busy.value.code == 409
            finish.set()
            worker.join(5)
            msg = post()["messages"][0]
            assert attempts == [1] and msg["status"] == "failed" and "reply" not in msg
        finally:
            finish.set()
            http.shutdown()
            web.join()
