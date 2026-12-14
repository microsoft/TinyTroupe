"""Offline worker checks: real TinyPerson cognition; only the model transport is scripted."""

import json
from configparser import ConfigParser
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import pytest

from tinytroupe_studio.interview_engine import checkpoint_people, has_checkpoint
from tinytroupe_studio.interviews import save_participant_bindings
from tinytroupe.model_profiles import ModelProfiles, effective_endpoint, text_binding

ROOT = Path(__file__).resolve().parents[2]
MODULE = "tinytroupe_studio.interview_engine"


@pytest.fixture
def cast(tmp_path, monkeypatch):
    from tinytroupe.agent import TinyPerson

    monkeypatch.setattr(TinyPerson, "all_agents", {})
    person = TinyPerson("Iris / 李")
    person.define("occupation", "Cartographer")
    run = {"id": uuid4().hex}
    person.listen("meeting marker", communication_display=False)
    person.episodic_memory.commit_episode()
    person.listen("unfinished episode", communication_display=False)
    person.define("occupation", "Newly appointed chair")
    person._mental_state["attention"] = "study attention"
    person._mental_state["working_semantic_memory"] = ["study recollection"]
    person.semantic_memory.memories.append({"type": "consolidated", "content": "consolidated study fact"})
    person._image_registry["img_1"] = "private-image-path"
    person.episodic_memory.episodic_buffer[-1]["content"]["stimuli"][0].update(
        images=["img_1"], image_refs=person._image_registry)
    person._mental_faculties.append(object())  # Not serializable or executable in the worker.
    checkpoint_people(tmp_path, run, [person])
    assert run == {"id": run["id"], "interview_people": [person.name]}
    assert has_checkpoint(tmp_path, run["id"], person.name)
    assert not has_checkpoint(tmp_path, uuid4().hex, person.name)
    assert not has_checkpoint(tmp_path, run["id"], "Iris")
    assert (tmp_path / ".tinytroupe/interviews/.gitignore").read_text().strip() == "*"
    assert not (tmp_path / "outputs").exists()
    return run["id"], person.name


# Import a test-only bootstrap (never the study program) in each new worker.
# No sockets are allowed, including through an unexpected fallback or embedding client.
_BLOCK_NETWORK = """
import sys
def offline(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo'):
        raise AssertionError('network access in offline interview test')
sys.addaudithook(offline)
"""
_SCRIPTED = _BLOCK_NETWORK + """
import contextlib, json, logging
logging.disable(logging.CRITICAL)
with contextlib.redirect_stdout(sys.stderr):
    from tinytroupe.clients import register_client

def scripted(messages, **settings):
    from pathlib import Path
    from tinytroupe import config_manager
    assert settings.get('model', config_manager.get('model')) == 'test-model'
    with Path('transport.jsonl').open('a', encoding='utf-8') as log:
        print(json.dumps(messages), file=log)
    if 'private failure' in str(messages):
        raise RuntimeError('secret provider error')
    speech = 'follow-up reply' if 'first spoken reply' in str(messages) else 'first spoken reply'
    actions = [{'type':'THINK', 'content':'private deliberation', 'target':''}]
    if 'silence test' not in str(messages):
        actions.append({'type':'TALK', 'content':speech, 'target':''})
    actions.append({'type':'DONE', 'content':'', 'target':''})
    if 'malformed test' in str(messages):
        return {'role':'assistant', 'content':'{}'}
    return {'role':'assistant', 'content':json.dumps({
        'reasoning': 'scripted interview turn',
        'actions': actions,
        'cognitive_state': {'attention':'specific interest', 'emotions':'private feeling',
                            'goals':'continue', 'context':['interview context']}
    })}
from types import SimpleNamespace
register_client("openai", SimpleNamespace(send_message=scripted))
"""


def worker(root, request, *, scripted=True):
    # Today's default differs from the model used for the simulation.
    (root / "config.ini").write_text(
        "[Model:main]\nAPI_TYPE=openai\nMODEL=different-default\n"
        "[ActionGenerator]\nENABLE_ACTION_SAMPLING=False\n", encoding="utf-8")
    record = root / "outputs" / request["run_id"] / "run.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    if not record.exists():
        config = ConfigParser()
        config.read([ROOT / "tinytroupe/config.ini", root / "config.ini"])
        profile = ModelProfiles(config).resolve("text")
        run = {"kind": "live", "status": "running", "id": request["run_id"], "backend": "openai", "model": "test-model"}
        save_participant_bindings(root, run, {request["person"]: text_binding(profile, effective_endpoint(profile), "test-model")})
        record.write_text(json.dumps({**run, "status": "completed"}), encoding="utf-8")
    driver = root / "test-driver"
    driver.mkdir(exist_ok=True)
    (driver / "sitecustomize.py").write_text(_SCRIPTED if scripted else _BLOCK_NETWORK, encoding="utf-8")
    result = subprocess.run([sys.executable, "-m", MODULE], cwd=root, input=json.dumps(request),
                            capture_output=True, text=True,
                            env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, [driver, ROOT])),
                                 "OPENAI_API_KEY": "not-a-key"},
                            timeout=60)
    return result.returncode, json.loads(result.stdout)


def request_for(run_id, name, mode):
    return {"run_id": run_id, "person": name, "mode": mode, "profile": "recorded profile only",
            "question": "opening question", "previous": None,
            "next_state": ".tinytroupe/interviews/threads/one/first.json",
            "model": "test-model", "backend": "openai"}


@pytest.mark.core
@pytest.mark.parametrize("mode", ["fresh", "memory"])
def test_both_modes_branch_real_state_and_continue_in_a_new_process(tmp_path, cast, mode):
    request = request_for(*cast, mode)
    checkpoint = next((tmp_path / ".tinytroupe/interviews/checkpoints").rglob("*.json"))
    original = checkpoint.read_bytes()
    assert b"private-image-path" not in original
    assert worker(tmp_path, request) == (0, {"reply": "first spoken reply"})
    first = tmp_path / request["next_state"]
    before = first.read_bytes()
    request.update(question="second question", previous=str(first), next_state=str(first.with_name("second.json")))
    assert worker(tmp_path, request) == (0, {"reply": "follow-up reply"})
    prompts = (tmp_path / "transport.jsonl").read_text().splitlines()
    assert len(prompts) == 2
    for prompt in prompts:
        assert "opening question" in prompt and "recorded profile only" not in prompt
        for marker in ("meeting marker", "unfinished episode", "Newly appointed chair",
                       "study recollection", "consolidated study fact"):
            assert (marker in prompt) == (mode == "memory")
        assert ("Cartographer" in prompt) == (mode == "fresh")
    assert ("study attention" in prompts[0]) == (mode == "memory")
    for marker in ("private deliberation", "private feeling", "specific interest"):
        assert marker in prompts[1]
    assert "second question" in prompts[1] and "first spoken reply" in prompts[1]
    assert first.read_bytes() == before and checkpoint.read_bytes() == original


@pytest.mark.core
def test_recorded_profile_cannot_restore_simulation_memories(tmp_path):
    request = request_for(uuid4().hex, "Lee", "memory")
    status, failure = worker(tmp_path, request, scripted=False)
    assert status and "not available" in failure["error"]
    request["mode"] = "fresh"
    assert worker(tmp_path, request) == (0, {"reply": "first spoken reply"})
    prompt = (tmp_path / "transport.jsonl").read_text()
    assert "recorded profile only" in prompt and "Do not claim memories" in prompt


def test_builtin_pilot_checkpoints_the_actual_respondents(tmp_path, monkeypatch):
    from tinytroupe.agent import TinyPerson
    from tinytroupe_studio import starters

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(TinyPerson, "all_agents", {})
    monkeypatch.setattr(TinyPerson, "communication_display", False)
    monkeypatch.setattr(TinyPerson, "listen_and_act", TinyPerson.listen)
    monkeypatch.setattr(starters, "_extract", lambda *args: {"choice": None, "reason": "No speech", "quote": ""})
    run = {"id": uuid4().hex, "template": "market-research", "brief": "private survey marker",
           "findings": [], "turns": []}
    starters.run_pilot(run, lambda: None)
    assert run["interview_people"] == ["Iris", "Oscar"]
    for name in run["interview_people"]:
        assert has_checkpoint(tmp_path, run["id"], name)
    for file in (tmp_path / ".tinytroupe/interviews/checkpoints").rglob("*.json"):
        snapshot = json.loads(file.read_text())
        assert "private survey marker" in str(snapshot["state"]["buffer"])
        assert "private survey marker" not in str(snapshot["baseline"])


@pytest.mark.parametrize("updates,error", [
    ({"model": "no-longer-approved"}, "backend or model changed"),
    ({"backend": "no-longer-approved"}, "backend or model changed"),
    ({"question": "silence test"}, "no spoken reply"),
    ({"question": "private failure"}, "Interview failed"),
    ({"question": "malformed test"}, "Interview failed"),
])
def test_no_state_or_fabricated_reply_on_failure(tmp_path, updates, error):
    request = {**request_for(uuid4().hex, "Lee", "fresh"), **updates}
    status, failure = worker(tmp_path, request, scripted="question" in updates)
    assert status != 0 and set(failure) == {"error"} and error in failure["error"]
    assert "secret provider" not in failure["error"] and not (tmp_path / request["next_state"]).exists()
    calls = tmp_path / "transport.jsonl"
    assert (len(calls.read_text().splitlines()) if calls.exists() else 0) == int("question" in updates)
    assert not list(tmp_path.glob("*.log"))


def test_checking_availability_does_not_import_the_engine(tmp_path):
    subprocess.run([sys.executable, "-S", "-c",
                    "import sys; from pathlib import Path; from tinytroupe_studio.interview_engine import has_checkpoint;"
                    "assert not has_checkpoint(Path.cwd(), 'run', 'Name');assert 'tinytroupe.utils' not in sys.modules"],
                   cwd=tmp_path, env={**os.environ, "PYTHONPATH": str(ROOT)}, check=True)
