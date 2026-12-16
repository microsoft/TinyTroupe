"""Run an explicitly authorized project program in its own CLI process."""

from importlib.metadata import PackageNotFoundError, version
from contextlib import nullcontext
import runpy
import sys
from tinytroupe.events import is_speech
from tinytroupe.model_profiles import capture_model_use, read_model_config

from . import bundles
from .evidence import checked_record
from .files import digest, inside, load
from .kit import MARKER
from .model_settings import public_error, update_model_settings
from .progress import Progress, initial_steps
from .recordings import EDITIONS, RETIRED_EXAMPLES, recording
from .workspace import interrupt, now, publish, run_owner, start


class Terminated(KeyboardInterrupt):
    """CLI worker received a termination request."""


def studio_settings(config):
    """Validate Studio-only policy without starting the engine or inspecting credentials."""
    studio_keys = {"enforce_limits", "private_run_bundles", "max_model_calls", "checkpoint_retention"}
    for section in config.sections():
        if section != "Studio" and (section.strip().casefold() == "studio" or studio_keys.intersection(config[section])):
            raise ValueError("Use exactly [Studio] for study settings; INI section names are case-sensitive.")
    if config.has_section("Studio"):
        unknown = set(config["Studio"]) - studio_keys - {"max_output_tokens"}
        if unknown:
            raise ValueError(f"Unknown [Studio] option: {sorted(unknown)[0]}")
    enforced = config.getboolean("Studio", "ENFORCE_LIMITS", fallback=False)
    settings = {"enforce_limits": enforced,
                "private_run_bundles": config.getboolean("Studio", "PRIVATE_RUN_BUNDLES", fallback=False)}
    retention = config.get("Studio", "CHECKPOINT_RETENTION", fallback="2").lower()
    if retention not in ("2", "all"):
        raise ValueError("[Studio] CHECKPOINT_RETENTION must be 2 or all.")
    settings["checkpoint_retention"] = retention
    for option in ("max_model_calls", "max_output_tokens"):
        value = config.getint("Studio", option, fallback=None)
        if value is not None and value < 0:
            raise ValueError(f"[Studio] {option.upper()} must be nonnegative.")
        settings[option] = value
    if enforced and settings["max_model_calls"] is None and settings["max_output_tokens"] is None:
        raise ValueError("Set MAX_MODEL_CALLS or MAX_OUTPUT_TOKENS before enabling [Studio] ENFORCE_LIMITS.")
    return settings


def _limit(settings, option, explicit):
    """An explicit bound applies even when project enforcement is off."""
    configured = settings[option] if settings["enforce_limits"] else None
    return min((n for n in (configured, explicit) if n is not None), default=None)


def effective_limits(settings, max_calls, max_output_tokens):
    """Use the same effective allowances at preview and admission."""
    return {"max_calls": _limit(settings, "max_model_calls", max_calls),
            "max_output_tokens": _limit(settings, "max_output_tokens", max_output_tokens)}


def replay(root, example=None):
    marker = load(inside(root, MARKER))
    template = marker["template"]
    saved = marker.get("example")
    example = example or RETIRED_EXAMPLES.get(saved, saved) or (template if template in EDITIONS else "focus-group")
    return start(root, {**recording(example), "kind": "recorded", "status": "completed"})


def execute(root, request_id=None, *, local_only=False, max_calls=None, max_output_tokens=None,
            resume=None, checkpoint_id=None):
    """Run trusted study source, or continue a sealed checkpoint in a new invocation."""
    if resume is not None and request_id is not None:
        raise ValueError("Choose either a follow-up or a continuation.")
    if checkpoint_id is not None and resume is None:
        raise ValueError("--checkpoint requires --resume RUN_ID.")
    config_file = inside(root, "config.ini")
    config, _ = read_model_config(config_file if config_file.exists() else None)
    settings = studio_settings(config)
    allowances = effective_limits(settings, max_calls, max_output_tokens)
    local_only = local_only or config.getboolean("Models.Requests", "LOCAL_ONLY", fallback=False)
    program = inside(root, "simulation.py")
    brief_bytes = inside(root, "brief.md").read_bytes()
    brief = brief_bytes.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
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
    data = {"kind": "live", "status": "running", "question": brief.splitlines()[0].lstrip("# "),
            "brief": brief, "template": marker["template"], "kit": marker["kit"],
            "library": installed, "program_sha256": digest(program.read_bytes()),
            "inputs_sha256": fingerprints, "steps": initial_steps(started), "population": [], "turns": [], "findings": [],
            "limitations": "Synthetic pilot; not representative of real participants."}
    limits = {}
    if local_only or any(n is not None for n in allowances.values()):
        limits = dict(local_only=local_only, **allowances)
        data["model_limits"] = limits
    bundle = None
    if settings["private_run_bundles"]:
        data["brief_sha256"] = digest(brief_bytes)
        bundle = bundles.snapshot(root, config, data)
    checkpoint = None
    if resume is not None:
        if not bundle:
            raise ValueError("Resume requires [Studio] PRIVATE_RUN_BUNDLES = True.")
        checkpoint, selected = bundles.continuation(root, resume, bundle, limits, selection=checkpoint_id)
        previous = checkpoint["run"]
        for key in ("model_limits", "model_uses", "usage", "checkpoint_sha256", "checkpoints"):
            previous.pop(key, None)
        data = {**previous, "resumed_from": resume, "resumed_checkpoint": selected}
        active = next(step for step in data["steps"] if step["status"] == "running")
        for item in [active, *active.get("substeps", [])[-1:]]:
            item.update(started=started, carried_units=item.get("done", 0))
        if limits:
            data["model_limits"] = limits
    keep_all = settings["checkpoint_retention"] == "all"

    def prepare(record, rid, request):
        """Only store private material once the request and parent have been accepted."""
        if bundle:
            record["bundle_sha256"] = bundles.seal(root, rid, "bundle", bundle)
        if checkpoint is not None:
            record.update(id=rid, started=started, request_id=request)
            bundles.checkpoint(root, record, checkpoint["state"], checkpoint["bindings"], keep_all=keep_all)

    with run_owner(root) as worker:
        run = start(root, data, request_id, started=started, worker=worker, prepare=prepare)
        return _execute(root, program, run, checkpoint, keep_all)


def _execute(root, program, run, checkpoint, keep_all):
    """Own finalization for normal returns, policy failures and graceful interrupts."""
    retired = []

    def save_progress(record):
        if record["status"] == "running":
            validate_result(record)
        update_model_settings(record, snapshot() if snapshot is not None else [])
        publish(root, record)
        if retired:
            expired = retired.copy()
            retired.clear()
            bundles.retire(root, record["id"], expired)

    def save_boundary(state):
        """Commit private state before publishing the corresponding public pointer."""
        validate_result(run)
        bindings = snapshot.participant_bindings()
        retired.extend(bundles.checkpoint(root, run, state, bindings, keep_all=keep_all))

    progress = Progress(run, save_progress, save_boundary if "bundle_sha256" in run else None)
    snapshot = None
    try:
        limits = nullcontext()
        if "model_limits" in run:
            from tinytroupe.clients import model_limits

            limits = model_limits(**run["model_limits"])
        with capture_model_use() as snapshot, progress, limits:
            before = _registered_people()
            namespace = runpy.run_path(str(program))
            if checkpoint is None:
                namespace["study"](run, progress)
            else:
                if not callable(namespace.get("resume")):
                    raise ValueError("The study must define resume(run, publish, state).")
                snapshot.restore_bindings(checkpoint["bindings"])
                namespace["resume"](run, progress, checkpoint["state"])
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
        interrupt(run, "Interrupted" if isinstance(exc, Terminated) else public_error(type(exc).__name__))
        save_progress(run)
        raise
    save_progress(run)
    return run


def _registered_people():
    """Do not import a model client for custom studies that do not use TinyPerson."""
    cls = getattr(sys.modules.get("tinytroupe.agent.tiny_person"), "TinyPerson", None)
    return dict(cls.all_agents) if cls is not None else {}


def validate_result(run):
    """Validate both citation and quotation presentation contracts before completion."""
    checked_record(run, strict=True)
