"""Observed profile parameters and private interview continuity; no model service is contacted."""

from configparser import ConfigParser
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from tinytroupe import ConfigManager, clients, config_manager, utils
from tinytroupe.agent import TinyPerson
from tinytroupe.model_profiles import (ModelProfiles, capture_model_use, effective_endpoint, finish_model_use,
                               record_model_use, text_binding)
from tinytroupe_studio import interview_engine, interviews, kit, runner, workspace
from tinytroupe_studio.files import save
from tinytroupe_studio.render import render

pytestmark = pytest.mark.core
DEFAULTS = Path(__file__).resolve().parents[2] / "tinytroupe/config.ini"


def study_config(root, ini):
    (root / "config.ini").write_text(ini, encoding="utf-8")
    config = ConfigParser()
    config.read([DEFAULTS, root / "config.ini"])
    return config


def test_import_and_explicit_notebook_diagnostics_do_not_print_host_configuration(tmp_path):
    config = """
[HostApplication]
database_password=fixture-only-password
internal_label=fixture-only-business-unit
[Simulation]
custom_note=fixture-only-unknown-option
[Model:main]
API_TYPE=azure
MODEL=fixture-only-model-label
BASE_URL=https://fixture-only-host.invalid
AZURE_CHAT_DEPLOYMENT=fixture-only-deployment
TEMPERATURE=0.35
CACHE_FILE_NAME=fixture-only-cache-path
"""
    (tmp_path / "config.ini").write_text(config, encoding="utf-8")
    program = ("from tinytroupe import utils; print('--- explicitly requested ---'); "
               "utils.pretty_print_config()")
    result = subprocess.run([sys.executable, "-c", program], cwd=tmp_path, text=True, capture_output=True,
                            env={**os.environ, "PYTHONPATH": str(DEFAULTS.parents[1]) +
                                 os.pathsep + os.environ.get("PYTHONPATH", "")}, check=True, timeout=30)
    startup, diagnostics = result.stdout.split("--- explicitly requested ---")
    assert "Current TinyTroupe configuration" not in startup
    assert "temperature = 0.35" in diagnostics and "azure" in diagnostics
    captured = result.stdout + result.stderr
    assert "fixture-only-" not in captured and "HostApplication" not in captured and "database_password" not in captured


def test_run_uses_the_bound_actor_not_a_matching_default(tmp_path, monkeypatch):
    kit.initialize(tmp_path, "custom", None, False)
    config = study_config(tmp_path, """
[Model:main]
MODEL=same-label
TEMPERATURE=0.1
[Model:actor]
API_TYPE=openai
MODEL=same-label
TEMPERATURE=0.9
[ActionGenerator.Models]
TEXT=main
[Model:extract]
API_TYPE=openai
MODEL=same-label
TEMPERATURE=0.4
[ResultsExtractor.Models]
TEXT=extract
""")
    monkeypatch.setattr(utils, "read_config_file", lambda: config)
    monkeypatch.setattr(config_manager, "resolve_model", ConfigManager().resolve_model)
    monkeypatch.setattr(TinyPerson, "all_agents", {})
    monkeypatch.setattr(clients, "_handles", {})
    monkeypatch.setattr(clients, "_transports", {})
    monkeypatch.setattr(clients, "_registered", {})
    endpoint = "https://private-host.invalid/user-token/v1"
    monkeypatch.setenv("OPENAI_BASE_URL", endpoint)
    secret = "PRIVATE_AUTH_HEADER_AND_PROMPT"
    bound = []

    def inert_transport(_self, messages):
        bound.append((config_manager.get("temperature"), config_manager.get("base_url")))
        if messages[0]["content"] == secret:
            raise RuntimeError(secret + endpoint)
        return {"role": "assistant", "content": "offline fixture"}

    monkeypatch.setattr(clients.OpenAIClient, "send_message", inert_transport)

    def study(run, publish):
        actor = TinyPerson("Ari", model_profiles={"text": "actor"})
        run.update(model="same-label", backend="openai", population=["Ari · researcher"])
        interview_engine.checkpoint_people(tmp_path, run, [actor])
        publish()
        assert run["model_settings"]["parameters"]["temperature"] == .9 and "model_uses" not in run
        handle = clients.client(actor)
        monkeypatch.setenv("OPENAI_BASE_URL", "https://another-private-host.invalid/v1")
        for dispatch in (handle, clients.client("ActionGenerator"), clients.client("ResultsExtractor")):
            dispatch.send_message([{"role": "user", "content": "fixture"}])
        with pytest.raises(RuntimeError):
            clients.client("ResultsExtractor").send_message([{"role": "user", "content": secret}])
        # A later reconfiguration/checkpoint is not evidence that the earlier call used the default.
        actor.model_profiles.clear()
        interview_engine.checkpoint_people(tmp_path, run, [actor])

    monkeypatch.setattr(runner.runpy, "run_path", lambda _: {"study": study})
    run = runner.execute(tmp_path)
    assert bound[0] == (.9, endpoint)
    assert run["model_settings"]["parameters"]["temperature"] == .9
    uses = {row["component"]: row for row in run["model_uses"]}
    assert [(uses[k]["parameters"]["temperature"], uses[k]["dispatched"], uses[k]["completed"])
            for k in ("TinyPerson", "ActionGenerator", "ResultsExtractor")] == [(.9, 1, 1), (.1, 1, 1), (.4, 2, 1)]
    assert uses["ResultsExtractor"]["failures"] == {"Transport error": 1}
    assert run["participant_models"]["Ari"]["profile"] == "actor"
    with pytest.raises(ValueError, match="destination"):
        interviews.configuration(tmp_path, run, "Ari")
    monkeypatch.setenv("OPENAI_BASE_URL", endpoint)
    assert interviews.configuration(tmp_path, run, "Ari") == {"backend": "openai", "model": "same-label"}

    ctx = workspace.context(tmp_path)
    ctx["run"].update(error="Provider failed with " + secret + endpoint)
    public = [json.dumps(run), render(ctx), render(ctx, interactive=False)]
    for output in public:
        assert all(value not in output for value in (secret, "private-host.invalid", "user-token", "destination_sha256"))
    assert "Failure details withheld" in public[-1] and "2 dispatched, 1 completed" in public[-1]
    assert "Temperature: 0.9" in public[-1] and "Temperature: 0.4" in public[-1]


@pytest.mark.parametrize("backend,change", [("azure", "endpoint"), ("azure", "deployment"),
                                           ("azure", "environment"), ("openai", "environment")])
def test_destination_change_stops_continuation_in_admission_and_worker(tmp_path, monkeypatch, backend, change):
    kit.initialize(tmp_path, "custom", None, False)
    endpoint, deployment = "https://internal-resource.invalid/path", "secret-production-slot"
    env = "AZURE_OPENAI_ENDPOINT" if backend == "azure" else "OPENAI_BASE_URL"
    monkeypatch.setenv(env, endpoint)
    ini = f"[Model:actor]\nAPI_TYPE={backend}\nMODEL=same-label\nTEMPERATURE=0.9\n"
    if backend == "azure":
        ini += f"AZURE_CHAT_DEPLOYMENT={deployment}\n"
    if change != "environment":
        ini += f"BASE_URL={endpoint}\n"
    profile = ModelProfiles(study_config(tmp_path, ini)).definitions["actor"]
    binding = text_binding(profile, effective_endpoint(profile))
    run = workspace.start(tmp_path, {"kind": "live", "status": "running", "model": "same-label", "backend": backend,
                                     "interview_profiles": {"Ari": "Authored test persona."}})
    interviews.save_participant_bindings(tmp_path, run, {"Ari": binding})
    run["status"] = "completed"
    workspace.publish(tmp_path, run)
    record = workspace.record_path(tmp_path, run["id"])
    original = record.read_bytes()
    assert all(v.encode() not in original for v in (endpoint, deployment, binding["destination_sha256"]))
    approved = interviews.configuration(tmp_path, run, "Ari")
    request = None

    def first_turn(_root, payload):
        nonlocal request
        request = payload
        save(Path(payload["next_state"]), {"version": 1, "run_id": run["id"], "person": "Ari", "mode": "fresh",
                                          "destination_sha256": binding["destination_sha256"],
                                          "state": {"persona": {"name": "Ari"}}})
        return "Offline fixture"

    monkeypatch.setattr(interviews, "_run_turn", first_turn)
    payload = dict(run_id=run["id"], person="Ari", mode="fresh", thread_id="one", key="first",
                   after=None, question="Original question", allow_model_calls=True, **approved)
    assert interviews.send_turn(tmp_path, **payload)["messages"][0]["status"] == "answered"
    if change == "environment":
        monkeypatch.setenv(env, "https://another-resource.invalid")
    elif change == "deployment":
        ini = ini.replace(deployment, "another-slot")
    else:
        ini = ini.replace(endpoint, "https://another-resource.invalid")
    changed = ModelProfiles(study_config(tmp_path, ini))
    monkeypatch.setattr(interviews, "_run_turn", lambda *_: pytest.fail("unapproved interview worker"))
    with pytest.raises(ValueError, match="destination or deployment changed") as rejected:
        interviews.send_turn(tmp_path, **{**payload, "key": "second", "after": "first"})
    assert all(value not in str(rejected.value) for value in (endpoint, deployment, "another-resource", "another-slot"))
    monkeypatch.setattr(config_manager, "profiles", changed)
    previous = Path(request["next_state"])
    with pytest.raises(ValueError, match="destination or deployment changed"):
        interview_engine._turn(tmp_path, {**request, "previous": str(previous),
                                         "next_state": str(previous.with_name("second.json"))})
    assert not previous.with_name("second.json").exists() and record.read_bytes() == original
    with workspace.transaction(tmp_path) as state:
        assert len(state["interviews"]["one"]["messages"]) == 1


def test_old_records_stay_readable_without_manufacturing_destination_evidence(tmp_path, monkeypatch):
    kit.initialize(tmp_path, "custom", None, False)
    run = runner.replay(tmp_path, "persona-validation")
    path = workspace.record_path(tmp_path, run["id"])
    original = path.read_bytes()
    monkeypatch.setattr(interviews, "_run_turn", lambda *_: pytest.fail("unapproved interview worker"))
    with pytest.raises(ValueError, match="verified participant destination.*read-only"):
        interviews.send_turn(tmp_path, run_id=run["id"], person=next(iter(interviews.profiles(run))), mode="fresh",
                             thread_id="one", key="turn", after=None, question="New question",
                             allow_model_calls=True, backend=run["backend"], model=run["model"])
    assert run["model"] in render(workspace.context(tmp_path), interactive=False)
    assert path.read_bytes() == original and not (tmp_path / ".tinytroupe/interviews").exists()


def test_ambiguous_routes_and_deployment_only_ids_never_authorize_an_interview(tmp_path):
    profile = ModelProfiles(study_config(tmp_path, "[Model:actor]\nAPI_TYPE=azure\nMODEL=underlying\n")).definitions["actor"]
    with capture_model_use() as capture:
        for endpoint in ("https://first.invalid", "https://second.invalid"):
            finish_model_use(record_model_use(profile, "text", "TinyPerson", participant="Ari", endpoint=endpoint))
        for operation in ("embedding", "text"):
            finish_model_use(record_model_use(profile, operation, "TinyPerson", model="private-slot",
                                              participant="Dana", endpoint="https://first.invalid"))
    assert capture.participant_bindings() == {"Ari": None, "Dana": None}
    public = json.dumps(capture())
    assert "private-slot" not in public and ".invalid" not in public and "Deployment withheld" in public


def test_revalidated_profile_keeps_recorded_sampling_and_worker_safety_limits(tmp_path):
    ini = "[Model:actor]\nAPI_TYPE=openai\nMODEL=gpt-example\nTEMPERATURE=0.9\n"
    original = ModelProfiles(study_config(tmp_path, ini)).definitions["actor"]
    binding = text_binding(original, effective_endpoint(original))
    changed = ModelProfiles(study_config(tmp_path, ini.replace("0.9", "0.1") + "TOP_P=0.2\nCACHE_API_CALLS=True\n"))
    pinned = interviews.interview_profile(changed, binding)
    assert (pinned.settings["temperature"], pinned.settings["top_p"]) == (.9, None)
    assert not pinned.settings["cache_api_calls"] and pinned.settings["max_attempts"] == 1
