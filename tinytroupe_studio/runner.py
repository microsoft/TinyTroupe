"""Run an explicitly authorized project program in its own CLI process."""

from importlib.metadata import PackageNotFoundError, version
from collections import Counter
import runpy
import sys
from tinytroupe_events import is_speech
from tinytroupe_models import capture_model_use

from .files import ASSETS, digest, inside, load
from .kit import MARKER
from .model_settings import configured_settings
from .progress import Progress, initial_steps
from .workspace import now, publish, start


RECORDINGS = {"focus-group": "recording.json", "advertising": "advertising-recording.json",
              "market-research": "gazpacho-recording.json", "persona-validation": "validation-recording.json",
              "apartment-ad": "apartment-recording.json"}


def replay(root, example=None):
    marker = load(inside(root, MARKER))
    template = marker["template"]
    example = example or marker.get("example") or (template if template in RECORDINGS else "focus-group")
    recording = load(ASSETS / RECORDINGS[example])
    if example == "market-research":
        recording["sample"] = load(ASSETS / "gazpacho-sample.json")
    recording.setdefault("template", example)
    if "ballots" in recording:
        ballots = recording["ballots"]
        tally = Counter(ballots)
        recording["comparison"] = {"Simulated": {key: tally[key] for key in recording["stimuli"]}}
        recording["denominators"] = {"Simulated": {"answered": sum(tally.values()), "asked": len(ballots)}}
    return start(root, {**recording, "kind": "recorded", "status": "completed"})


def execute(root, request_id=None):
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
        # Custom/model-free programs need not import the inference engine. Only capture
        # settings after the study identifies a matching model and backend itself.
        config = getattr(sys.modules.get("tinytroupe"), "config_manager", None)
        if (config is not None and "model_settings" not in record and record.get("model")
                and record["model"] == config.get("model") and record.get("backend") == config.get("api_type")):
            record["model_settings"] = {"source": "TinyTroupe configuration at first publication",
                                        "parameters": configured_settings(config)}
        if snapshot is not None and (used := snapshot()):
            record["model_uses"] = used
        publish(root, record)

    progress = Progress(run, save_progress)
    snapshot = None
    try:
        with capture_model_use() as snapshot, progress:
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
        finished = now()
        progress.finish(finished)
        run.update(status="completed", finished=finished)
    except (Exception, KeyboardInterrupt, SystemExit) as exc:
        finished = now()
        progress.interrupt(finished)
        run.update(status="partial" if run["turns"] else "failed", error=type(exc).__name__, finished=finished)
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
    speech = {turn["id"] for turn in run["turns"] if is_speech(turn)}
    for finding in run["findings"]:
        if not finding["title"] or not finding["detail"] or set(finding["evidence"]) - set(ids):
            raise ValueError("A finding is incomplete or references an unknown turn.")
        if set(finding["evidence"]) - speech:
            raise ValueError("A quotation must reference a spoken action, not a stimulus or stage event.")
