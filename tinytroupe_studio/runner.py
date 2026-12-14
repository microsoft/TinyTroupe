"""Run an explicitly authorized project program in its own CLI process."""

from importlib.metadata import PackageNotFoundError, version
from contextlib import nullcontext
import runpy
import sys
from tinytroupe.events import is_public_action, is_speech
from tinytroupe.model_profiles import capture_model_use

from .files import digest, inside, load
from .kit import MARKER
from .model_settings import public_error, update_model_settings
from .progress import Progress, initial_steps
from .recordings import EDITIONS, RETIRED_EXAMPLES, recording
from .workspace import now, publish, start


def replay(root, example=None):
    marker = load(inside(root, MARKER))
    template = marker["template"]
    saved = marker.get("example")
    example = example or RETIRED_EXAMPLES.get(saved, saved) or (template if template in EDITIONS else "focus-group")
    return start(root, {**recording(example), "kind": "recorded", "status": "completed"})


def execute(root, request_id=None, *, local_only=False, max_calls=None, max_output_tokens=None):
    program = inside(root, "simulation.py")
    brief = inside(root, "brief.md").read_text(encoding="utf-8")
    marker = load(inside(root, MARKER))
    try:
        installed = version("tinytroupe")
    except PackageNotFoundError:
        installed = "source checkout"
    inputs = inside(root, "inputs")
    fingerprints = {str(p.relative_to(root)): digest(inside(root, str(p.relative_to(root))).read_bytes())
                    for p in inputs.rglob("*") if p.is_file()}
    if not brief.strip():
        raise ValueError("Write a research question in brief.md before starting a run.")
    started = now()
    run = start(root, {"kind": "live", "status": "running", "question": brief.splitlines()[0].lstrip("# "),
                       "brief": brief, "template": marker["template"], "kit": marker["kit"],
                       "library": installed, "program_sha256": digest(program.read_bytes()),
                       "inputs_sha256": fingerprints, "steps": initial_steps(started), "population": [], "turns": [], "findings": [],
                       "limitations": "Synthetic pilot; not representative of real participants."}, request_id, started=started)
    def save_progress(record):
        update_model_settings(record, snapshot() if snapshot is not None else [])
        publish(root, record)

    progress = Progress(run, save_progress)
    snapshot = None
    try:
        limits = nullcontext()
        if local_only or max_calls is not None or max_output_tokens is not None:
            from tinytroupe.clients import model_limits

            run["model_limits"] = dict(local_only=local_only, max_calls=max_calls, max_output_tokens=max_output_tokens)
            limits = model_limits(**run["model_limits"])
        with capture_model_use() as snapshot, progress, limits:
            before = _registered_people()
            study = runpy.run_path(str(program))["study"]
            study(run, progress)
        validate_result(run)
        if "interview_people" not in run:
            from .interview_engine import checkpoint_people

            names = {p.partition(" · ")[0] for p in run["population"] if isinstance(p, str)}
            names.update(t["speaker"] for t in run["turns"] if is_speech(t))
            participants = [person for name, person in _registered_people().items()
                            if name in names and person is not before.get(name)]
            if participants:
                checkpoint_people(root, run, participants)
        if bindings := snapshot.participant_bindings():
            from .interviews import save_participant_bindings

            save_participant_bindings(root, run, bindings)
        finished = now()
        progress.finish(finished)
        run.update(status="completed", finished=finished)
    except (Exception, KeyboardInterrupt, SystemExit) as exc:
        finished = now()
        progress.interrupt(finished)
        evidence = any(run.get(key) for key in ("turns", "findings", "draft", "concepts", "validation", "fieldwork", "comparison"))
        run.update(status="partial" if evidence else "failed", error=public_error(type(exc).__name__), finished=finished)
        save_progress(run)
        raise
    save_progress(run)
    return run


def _registered_people():
    """Do not import a model client for custom studies that do not use TinyPerson."""
    cls = getattr(sys.modules.get("tinytroupe.agent.tiny_person"), "TinyPerson", None)
    return dict(cls.all_agents) if cls is not None else {}


def validate_result(run):
    ids = [turn["id"] for turn in run["turns"]]
    if len(set(ids)) != len(ids):
        raise ValueError("Turn IDs must be unique.")
    speech = {turn["id"]: turn["text"] for turn in run["turns"] if is_speech(turn)}
    actions = {turn["id"] for turn in run["turns"] if is_public_action(turn)}
    for finding in run["findings"]:
        refs = set(finding.get("evidence", []))
        if not finding["title"] or not finding["detail"] or refs - set(ids):
            raise ValueError("A finding is incomplete or references an unknown turn.")
        excerpts = finding.get("excerpts", {})
        if refs - speech.keys() or excerpts.keys() - refs:
            raise ValueError("A quotation must reference a spoken action, not a stimulus or stage event.")
        if any(not isinstance(quote, str) or not quote.strip() or quote not in speech[tid] for tid, quote in excerpts.items()):
            raise ValueError("Finding excerpt must occur verbatim in a cited spoken turn.")
        if set(finding.get("event_evidence", [])) - actions:
            raise ValueError("Action evidence must reference a recorded public action.")
