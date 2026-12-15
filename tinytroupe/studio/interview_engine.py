"""Private interview persistence and the one-turn ``python -m`` worker.

Importing this module (including for a recorded study) does not import TinyTroupe.
"""

import json
import logging
import os
from pathlib import Path
import re
import sys

from .files import digest, inside, load, save
from .interviews import _confirmed_binding, _private_folder, interview_profile, simulation_model
from .workspace import record_path

__all__ = ["checkpoint_people", "has_checkpoint"]

_PRIVATE = Path(".tinytroupe/interviews")
_VERSION = 1


class _InterviewError(ValueError):
    """A fixed diagnostic safe to return across the process boundary."""


def _checkpoint(root, run_id, name):
    if not isinstance(run_id, str) or not re.fullmatch(r"[0-9a-zA-Z][0-9a-zA-Z_-]{0,99}", run_id):
        raise _InterviewError("Invalid interview run ID.")
    if not isinstance(name, str) or not name.strip():
        raise _InterviewError("Invalid interview participant.")
    return inside(root, _PRIVATE / "checkpoints" / run_id / (digest(name.encode()) + ".json"))


def has_checkpoint(root: Path, run_id: str, name: str) -> bool:
    """Whether this exact participant has a local checkpoint for this run."""
    try:
        return _checkpoint(root, run_id, name).is_file()
    except (ValueError, OSError):
        return False


def checkpoint_people(root: Path, run: dict, people) -> None:
    """Save each participant's current conversational state, without calling a model.

    Fresh uses the persona as it was before the first event. To fix an earlier
    baseline, call after authoring the cast and again after the study. Later
    calls update the memory branch only. Only names and model identities enter run.json.
    """
    from tinytroupe.agent.interview import conversation_state
    from tinytroupe import config_manager
    from tinytroupe.model_profiles import configured_parameters

    _private_folder(root)
    names = dict.fromkeys(run.get("interview_people", []))
    for person in people:
        name = person.name
        path = _checkpoint(root, run["id"], name)
        state = conversation_state(person)
        baseline = (load(path)["baseline"] if path.exists()
                    else getattr(person, "_persona_before_first_event", state["persona"]))
        save(path, {"version": _VERSION, "run_id": run["id"], "person": name,
                    "baseline": baseline, "state": state})
        names[name] = None
        if run.get("kind") == "live":
            profile = config_manager.resolve_model("text", person)
            run.setdefault("participant_models", {})[name] = {
                "profile": profile.name, "backend": profile.api_type, "model": profile.model,
                "parameters": configured_parameters(profile.settings)}
    run["interview_people"] = list(names)


def _thread_path(root, raw):
    if not isinstance(raw, str):
        raise _InterviewError("Invalid interview state path.")
    path = (root / raw).relative_to(root)
    relative = path.relative_to(_PRIVATE)
    if len(relative.parts) != 3 or relative.parts[0] != "threads" or relative.suffix != ".json":
        raise _InterviewError("Invalid interview state path.")
    return inside(root, path)


def _load_state(path, identity):
    try:
        data = load(path)
        if data["version"] == _VERSION and all(data[k] == v for k, v in identity.items()):
            return data
    except (KeyError, TypeError, ValueError, OSError):
        pass
    raise _InterviewError("The selected interview state is missing, invalid or belongs to another branch.")


def _turn(root, request):
    run_id, name, mode = (request[k] for k in ("run_id", "person", "mode"))
    checkpoint = _checkpoint(root, run_id, name)
    identity = {"run_id": run_id, "person": name}
    if mode not in ("memory", "fresh"):
        raise _InterviewError("Unknown interview mode.")
    if not all(isinstance(request[k], str) and request[k].strip() for k in ("question", "backend", "model")):
        raise _InterviewError("A question and the approved backend and model are required.")
    try:
        run = load(record_path(root, run_id))
        recorded = simulation_model(run, name)
    except (OSError, ValueError) as exc:
        raise _InterviewError("No confirmed simulation model. No interview reply was generated.") from exc
    if recorded != {k: request[k] for k in recorded}:
        raise _InterviewError("The approved backend or model changed from the simulation. No reply was generated.")
    try:
        binding = _confirmed_binding(root, run, name)
    except ValueError as exc:
        raise _InterviewError(str(exc)) from exc
    target = _thread_path(root, request["next_state"])
    if target.exists():
        raise _InterviewError("Interview turns cannot overwrite an earlier state.")
    state = None
    if request["previous"] is not None:
        previous = _thread_path(root, request["previous"])
        if previous.parent != target.parent:
            raise _InterviewError("Cannot continue a different interview thread.")
        prior = _load_state(previous, {**identity, "mode": mode})
        if prior.get("destination_sha256") != binding["destination_sha256"]:
            raise _InterviewError("This saved turn has no matching verified destination. The interview is read-only.")
        state = prior["state"]
        persona = state["persona"]
    elif checkpoint.is_file():
        saved = _load_state(checkpoint, identity)
        if mode == "memory":
            state = saved["state"]
            persona = state["persona"]
        else:
            persona = saved["baseline"]
    elif mode == "fresh" and isinstance(request["profile"], str) and request["profile"].strip():
        persona = {"name": name, "authored_profile": request["profile"]}
    else:
        raise _InterviewError("This starting memory or authored persona is not available.")

    # This process owns its engine configuration and registries. No cache,
    # auxiliary models, interpretation of a study program, or implicit retries.
    from tinytroupe import config_manager

    try:
        profile = interview_profile(config_manager.profiles, binding)
    except ValueError as exc:
        raise _InterviewError(str(exc)) from exc
    config_manager.update_multiple({"enable_memory_consolidation": False,
                                    "action_generator_enable_quality_checks": False})
    from tinytroupe.agent.interview import interview_turn

    _private_folder(root)
    with config_manager.approved_text_only(profile):
        reply, state = interview_turn(name, persona, state, request["question"], fresh=mode == "fresh")
    if not reply:
        raise _InterviewError("The participant produced no spoken reply. The turn was not saved.")
    save(target, {"version": _VERSION, **identity, "mode": mode,
                  "destination_sha256": binding["destination_sha256"], "state": state})
    return {"reply": reply}


def main():
    """Take one JSON request on stdin. Return only a reply or a safe error and nonzero exit."""
    # Silence native and Python output alike, including configuration dumps and
    # exit handlers. Never print provider exceptions, prompts or private cognition.
    with os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8") as protocol:
        with open(os.devnull, "w") as sink:
            os.dup2(sink.fileno(), 1)
            os.dup2(sink.fileno(), 2)
        logging.disable(logging.CRITICAL)
        try:
            result = _turn(Path.cwd(), json.load(sys.stdin))
        except _InterviewError as exc:
            result = {"error": str(exc)}
        except ImportError:
            result = {"error": "Install TinyTroupe and its engine dependencies to interview a participant."}
        except Exception:
            result = {"error": "Interview failed. Check the private state, model configuration and credentials."}
        print(json.dumps(result), file=protocol)
    return 1 if "error" in result else 0


if __name__ == "__main__":
    raise SystemExit(main())
