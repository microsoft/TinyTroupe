"""Branch private participant interviews off a finished run, one authorized turn at a time."""

import configparser
from datetime import datetime, timezone
from importlib.util import find_spec
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tinytroupe.model_profiles import (ModelProfile, ModelProfiles, PUBLIC_PARAMETERS, effective_endpoint,
                               require_local_route, text_binding)

from .files import digest, inside, load
from .workspace import Conflict, now, record_path, transaction

TURN_TIMEOUT = 180


def _binding_path(root, run_id, person):
    if not isinstance(person, str) or not person:
        raise ValueError("A participant is required.")
    run_id = record_path(root, run_id).parent.name
    return inside(root, f".tinytroupe/interviews/bindings/{run_id}/{digest(person.encode())}.json")


def save_participant_bindings(root, run, bindings):
    """Seal the live run's completed, unambiguous text routes outside its public evidence."""
    if run.get("kind") != "live" or run.get("status") != "running":
        raise ValueError("Interview bindings can only be recorded during the original live run.")
    _private_folder(root)
    for name, binding in bindings.items():
        if binding is None:
            continue
        path = _binding_path(root, run["id"], name)
        path.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as stream:
            json.dump({"version": 1, "run_id": run["id"], "person": name, "binding": binding}, stream)
        run.setdefault("participant_models", {})[name] = {
            k: binding[k] for k in ("profile", "backend", "model", "parameters")}


def _confirmed_binding(root, run, person):
    try:
        data = load(_binding_path(root, run["id"], person))
        if (run.get("status") == "completed" and data["version"] == 1
                and data["run_id"] == run["id"] and data["person"] == person):
            binding = data["binding"]
            saved = run["participant_models"][person]
            if (all(saved[k] == binding[k] for k in ("profile", "backend", "model", "parameters"))
                    and isinstance(binding["parameters"], dict)
                    and re.fullmatch(r"[a-f0-9]{64}", binding["destination_sha256"])):
                return binding
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise ValueError("No verified participant destination was preserved. This participant's interview is read-only.")


def simulation_model(run, person=None):
    """Only the run record can identify the model for a participant reply."""
    if run and person in run.get("participant_models", {}):
        run = run["participant_models"][person]
    if not run or not all(isinstance(run.get(k), str) and run[k].strip() for k in ("backend", "model")):
        raise ValueError("No simulation model was recorded for this run. Participant replies are unavailable.")
    return {k: run[k] for k in ("backend", "model")}


def interview_profile(profiles, binding):
    """Revalidate the original private route, then pin it and the saved participant parameters."""
    profile = profiles.definitions.get(binding["profile"])
    if profile is None or profile.api_type != binding["backend"]:
        raise ValueError("The recorded participant profile is missing or uses another backend. "
                         "Restore that profile before interviewing.")
    model = binding["model"]
    endpoint = effective_endpoint(profile)
    if (profile.api_type == "azure" and profile.model != model or
            text_binding(profile, endpoint, model)["destination_sha256"] != binding["destination_sha256"]):
        raise ValueError("The participant destination or deployment changed. No interview reply was generated.")
    if profiles.local_only:
        require_local_route(profile.api_type, endpoint, model, "text", profile.name)
    # Carry the actor's original generation settings, including an unset parameter, not today's defaults.
    parameters = {k: binding["parameters"].get(k) for k in PUBLIC_PARAMETERS if k in profile.settings
                  and k not in ("timeout", "max_attempts", "cache_api_calls")}
    return ModelProfile(profile.name, {**profile.settings, **parameters, "base_url": endpoint, "model": model,
                                       "cache_api_calls": False, "max_attempts": 1})


def configuration(root, run, person=None):
    """Keep local connection settings, but never use the current default as the interview model."""
    recorded = simulation_model(run, person)
    binding = _confirmed_binding(root, run, person)
    pkg = find_spec("tinytroupe")
    if not pkg or not pkg.origin:
        raise ValueError("Install TinyTroupe with its simulation dependencies to start an interview.")
    config = configparser.ConfigParser()
    try:
        defaults = Path(pkg.origin).with_name("config.ini")
        with defaults.open(encoding="utf-8") as stream:
            config.read_file(stream)
        custom = inside(root, "config.ini")
        if custom.exists():
            with custom.open(encoding="utf-8") as stream:
                config.read_file(stream)
        profiles = ModelProfiles(config)
    except (KeyError, ValueError, OSError, configparser.Error) as exc:
        raise ValueError("Check the model profiles in the study's config.ini before interviewing.") from exc
    interview_profile(profiles, binding)
    return recorded


def profiles(run):
    """Use authored identities, never turn an aggregate or a transcript into a persona."""
    result = dict(run.get("interview_profiles", {}))
    for name, profile in run.get("validation", {}).get("profiles", {}).items():
        if profile.get("bio"):
            result[name] = profile["bio"]
    for label in run.get("population", []):
        if isinstance(label, str) and " · " in label:
            name, role = label.split(" · ", 1)
            result.setdefault(name, role)
    return {name: text for name, text in result.items() if isinstance(text, str) and text.strip()}


def cast(root, run):
    """Keep authored participants visible without offering unverified interview destinations."""
    if not run or run["status"] != "completed":
        return []
    from .interview_engine import has_checkpoint

    bios = profiles(run)
    result = []
    for name in dict.fromkeys([*run.get("interview_people", []), *bios]):
        memory = has_checkpoint(root, run["id"], name)
        if memory or name in bios:
            try:
                _confirmed_binding(root, run, name)
            except ValueError:
                eligible = False
            else:
                eligible = run["kind"] == "live"
            result.append({"name": name, "memory": memory, "eligible": eligible})
    return result


def _run_turn(root, payload):
    """Use a separate registry per participant turn. The study cannot shadow the worker."""
    cmd = [sys.executable, "-I", "-c",
           "import runpy,sys;sys.path.insert(0,sys.argv[1]);"
           "runpy.run_module('tinytroupe.studio.interview_engine',run_name='__main__')",
           str(Path(__file__).resolve().parents[2])]
    try:
        proc = subprocess.run(cmd, cwd=root, text=True, input=json.dumps(payload), capture_output=True,
                              encoding="utf-8", timeout=TURN_TIMEOUT, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("The model timed out. No reply was saved; this turn will not be retried.") from exc
    try:
        response = json.loads(proc.stdout)
    except ValueError as exc:
        raise ValueError("The interview worker stopped without a reply. Check the engine installation.") from exc
    if proc.returncode:
        raise ValueError(response.get("error", "The interview worker stopped without saving a reply."))
    try:
        reply = response["reply"]
        if not isinstance(reply, str) or not reply.strip() or not Path(payload["next_state"]).is_file():
            raise ValueError()
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError("The participant did not return a spoken reply and a saved interview state.") from exc
    return reply.strip()


def _message_key(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,64}", value):
        raise ValueError("Invalid interview or message ID.")
    return value


def send_turn(root, *, run_id, person, mode, thread_id, key, after, question, allow_model_calls, backend, model):
    """Claim a turn transactionally before spending. Duplicate requests never invoke the model."""
    if allow_model_calls is not True:
        raise ValueError("Explicit approval for this model-backed turn is required.")
    _message_key(thread_id)
    _message_key(key)
    if after is not None:
        _message_key(after)
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
        raise ValueError("Write a message of at most 2,000 characters.")
    question = question.strip()
    if mode not in ("memory", "fresh") or not isinstance(person, str):
        raise ValueError("Choose a participant and starting memory.")
    with transaction(root) as state:
        if not run_id or run_id != state["active"]:
            raise Conflict("That run is no longer selected.")
        if thread_id in state.get("erased_interviews", {}):
            raise Conflict("This chat was erased. Start a new chat to send a question.")
        run = load(record_path(root, run_id))
        threads = state.setdefault("interviews", {})
        thread = threads.get(thread_id)
        if thread and (thread["run_id"], thread["person"], thread["mode"]) != (run_id, person, mode):
            raise Conflict("This interview belongs to a different participant, run or starting memory.")
        messages = thread["messages"] if thread else []
        duplicate = next((m for m in messages if m["id"] == key), None)
        if duplicate:
            if (duplicate["question"], duplicate["after"], duplicate["backend"], duplicate["model"]) != (
                    question, after, backend, model):
                raise Conflict("That message ID was already used.")
            return thread
        choices = {p["name"]: p["memory"] for p in cast(root, run)}
        if person not in choices or (mode == "memory" and not choices[person]):
            raise ValueError("This starting memory is not available for the selected participant.")
        if configuration(root, run, person) != {"backend": backend, "model": model}:
            raise Conflict("The approved model configuration does not match the simulation.")
        if any(m["status"] == "answered" and (m.get("backend"), m.get("model")) != (backend, model)
               for m in messages):
            raise Conflict("This interview contains replies from another model. Start a new interview with this participant.")
        last = messages[-1] if messages else None
        if (last and last["id"]) != after:
            raise Conflict("This interview changed. Read the latest turn before sending.")
        if last and last["status"] == "pending":
            raise Conflict("The previous message is still pending. It will not be sent again.")
        if not thread:
            thread = {"id": thread_id, "run_id": run_id, "person": person, "mode": mode, "messages": messages}
            threads[thread_id] = thread
        branch = f".tinytroupe/interviews/threads/{thread_id}"
        previous = next((inside(root, f"{branch}/{m['id']}.json") for m in reversed(messages)
                         if m["status"] == "answered"), None)
        snapshot = inside(root, f"{branch}/{key}.json")
        messages.append({"id": key, "after": after, "created": now(), "status": "pending", "question": question,
                         "backend": backend, "model": model})
    try:
        _private_folder(root)
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        reply = _run_turn(root, {"run_id": run_id, "person": person, "mode": mode, "question": question,
                                 "previous": str(previous) if previous else None, "next_state": str(snapshot),
                                 "profile": profiles(run).get(person, ""), "backend": backend, "model": model})
    except (OSError, ValueError) as exc:
        result = {"status": "failed", "error": str(exc) if isinstance(exc, ValueError) else "Interview storage unavailable."}
    else:
        result = {"status": "answered", "reply": reply}
    with transaction(root) as state:
        thread = state["interviews"].get(thread_id)
        if not thread:
            raise Conflict("This chat no longer exists.")
        msg = next(m for m in thread["messages"] if m["id"] == key)
        if msg["status"] == "pending":
            msg.update(result)
        return thread


def erase_chat(root, *, run_id, thread_id, after):
    """Erase one observed branch, not its participant's original checkpoint."""
    _message_key(thread_id)
    if after is not None:
        _message_key(after)
    with transaction(root) as state:
        if not run_id or run_id != state["active"]:
            raise Conflict("That run is no longer selected.")
        erased = state.setdefault("erased_interviews", {})
        if thread_id in erased:
            if erased[thread_id] != run_id:
                raise Conflict("That chat does not belong to this run.")
            return {"erased": thread_id}
        threads = state.get("interviews", {})
        thread = threads.get(thread_id)
        if thread is None and after is None:
            erased[thread_id] = run_id  # A draft-only slot has no private files.
            return {"erased": thread_id}
        if not thread or thread["run_id"] != run_id:
            raise Conflict("That chat does not belong to this run.")
        last = thread["messages"][-1]
        if last["status"] == "pending" or last["id"] != after:
            raise Conflict("The chat changed or a reply is pending. Review it before erasing.")
        branch = inside(root, f".tinytroupe/interviews/threads/{thread_id}")
        if branch.exists():
            if any(k != thread_id and k.lower() == thread_id.lower() for k in threads):
                raise Conflict("Cannot safely distinguish the saved chat directories.")
            try:
                shutil.rmtree(branch)
            except OSError as exc:
                raise ValueError("Could not remove the private chat files. The chat is still listed.") from exc
        del threads[thread_id]
        erased[thread_id] = run_id  # A delayed repeat of the first send must not recreate it.
    return {"erased": thread_id}


def recover_interviews(state):
    """If a Studio process died mid-turn, preserve uncertainty without replaying the model call."""
    for thread in state.get("interviews", {}).values():
        if not thread["messages"]:
            continue
        msg = thread["messages"][-1]
        if msg["status"] == "pending":
            age = datetime.now(timezone.utc) - datetime.fromisoformat(msg["created"])
            if age.total_seconds() > TURN_TIMEOUT + 60:
                msg.update(status="failed", error="Interview interrupted. No confirmed reply; not automatically retried.")


def _private_folder(root):
    """Keep checkpoints out of version control even in a study created with an older kit."""
    ignore = inside(root, ".tinytroupe/interviews/.gitignore")
    ignore.parent.mkdir(parents=True, exist_ok=True)
    try:
        with ignore.open("x", encoding="utf-8") as stream:
            stream.write("*\n")
    except FileExistsError:
        pass
