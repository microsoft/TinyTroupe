"""Opt-in, private run snapshots and data-only continuation points. Never execute a saved copy."""

from base64 import b64encode
import ast
from importlib.metadata import distributions
import json
import os
from pathlib import Path
import re
import sys

import tinytroupe
from tinytroupe.model_profiles import ModelProfiles, effective_endpoint
from .files import digest, inside, load
from .workspace import check_parent, record_path, transaction


def _encoded(value, *, ordered=False):
    """Use stable bytes for integrity checks, rejecting nonportable JSON numbers."""
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=not ordered).encode()


def _runtime_digest():
    """Detect source-checkout and prompt drift even when package versions did not change."""
    package = Path(tinytroupe.__file__).parent
    hashes = {file.relative_to(package).as_posix(): digest(file.read_bytes())
              for pattern in ("*.py", "*.mustache")
              for file in package.rglob(pattern) if file.is_file()}
    return digest(_encoded(hashes))


def snapshot(root, config, run):
    """Capture only the reviewed study files; fingerprint settings and destinations, never copy them."""
    profiles = ModelProfiles(config)
    settings = {s: dict(config.items(s, raw=True)) for s in config.sections() if s != "Studio"}
    endpoints = {k: effective_endpoint(p) for k, p in profiles.definitions.items()}
    files = {}
    for name, expected in {"simulation.py": run["program_sha256"], "brief.md": run["brief_sha256"],
                           **run["inputs_sha256"]}.items():
        if Path(name).name.lower() == "config.ini" or Path(name).name.lower().startswith(".env"):
            raise ValueError("Move configuration and credentials outside inputs/ before enabling private bundles.")
        data = inside(root, name).read_bytes()
        if digest(data) != expected:
            raise ValueError("Study files changed while capturing the private bundle.")
        files[name] = b64encode(data).decode("ascii")
    return {"version": 1, "files_base64": files, "template": run["template"],
            "kit": run["kit"], "library": run["library"], "python": sys.version,
            "runtime_sha256": _runtime_digest(),
            "dependencies": sorted({(d.name, d.version) for d in distributions() if d.name}),
            "configuration_sha256": digest(_encoded([settings, endpoints])),
            "local_only": run.get("model_limits", {}).get("local_only", False)}


def _folder(root, rid):
    """Confine private data to the local study, including on upgrades from older kits."""
    record_path(root, rid)
    return inside(root, f".tinytroupe/bundles/{rid}")


def seal(root, rid, name, value):
    """Write once; publish only the digest after the entire private file is durable."""
    folder = _folder(root, rid)
    folder.parent.mkdir(mode=0o700, exist_ok=True)
    ignore = folder.parent / ".gitignore"
    try:
        with ignore.open("x", encoding="utf-8") as stream:
            stream.write("*\n")
    except FileExistsError:
        if inside(root, ".tinytroupe/bundles/.gitignore").read_text(encoding="utf-8") != "*\n":
            raise ValueError("Private bundle directory must be excluded from version control.")
    folder.mkdir(mode=0o700, exist_ok=True)
    # Ordering can be part of a study's stimulus, e.g. presentation order of options.
    raw = _encoded(value, ordered=name == "checkpoint")
    fingerprint = digest(raw)
    path = folder / f"{name}-{fingerprint}.json"
    if name == "checkpoint" and path.exists():
        _verified(root, rid, name, fingerprint)
        return fingerprint
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    path.chmod(0o400)
    return fingerprint


def _verified(root, rid, name, fingerprint):
    """Only open a private file whose exact bytes match its published fingerprint."""
    if not isinstance(fingerprint, str) or not re.fullmatch("[a-f0-9]{64}", fingerprint):
        raise ValueError(f"Invalid private {name} fingerprint.")
    path = inside(root, f".tinytroupe/bundles/{rid}/{name}-{fingerprint}.json")
    raw = path.read_bytes()
    if digest(raw) != fingerprint:
        raise ValueError(f"Private {name} integrity check failed.")
    return raw


def checkpoint(root, run, state, bindings, *, keep_all):
    """Seal and read back the new boundary before retiring any prior boundary."""
    rid = run["id"]
    snapshot_run = {k: v for k, v in run.items() if k not in ("checkpoint_sha256", "checkpoints", "last_published_at")}
    fingerprint = seal(root, rid, "checkpoint", {"run": snapshot_run, "state": state, "bindings": bindings})
    _verified(root, rid, "checkpoint", fingerprint)
    old = run.get("checkpoints", [])
    retained = [fingerprint, *(prior for prior in old if prior != fingerprint)]
    if not keep_all and len(retained) > 1:
        _verified(root, rid, "checkpoint", retained[1])
        retained = retained[:2]
    run.update(checkpoint_sha256=fingerprint, checkpoints=retained)
    return [prior for prior in old if prior not in retained]


def retire(root, rid, fingerprints):
    """Only prune superseded files from this invocation after publication commits."""
    for fingerprint in fingerprints:
        _verified(root, rid, "checkpoint", fingerprint)
        path = _folder(root, rid) / f"checkpoint-{fingerprint}.json"
        if os.name == "nt":
            path.chmod(0o600)
        path.unlink()


def has_resume_hook(program):
    """Check the explicit, top-level three-argument procedure without importing study code."""
    try:
        tree = ast.parse(program.read_bytes(), filename=str(program))
    except (OSError, SyntaxError) as exc:
        raise ValueError("Cannot read a valid simulation.py to check resume eligibility.") from exc
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "resume":
            args = node.args
            positional = len(args.posonlyargs) + len(args.args)
            return (positional - len(args.defaults) <= 3 and (positional >= 3 or args.vararg is not None)
                    and None not in args.kw_defaults)
    return False


def resume_issue(root, run):
    """Explain local availability without executing the procedure or loading private state."""
    if not run.get("checkpoint_sha256") or not run.get("bundle_sha256"):
        return "No private continuation point was saved."
    folder = _folder(root, run["id"])
    if not folder.is_dir():
        return "The private bundle is not available in this study."
    try:
        supported = has_resume_hook(inside(root, "simulation.py"))
    except ValueError as exc:
        return str(exc)
    if not supported:
        return "The study must define resume(run, publish, state)."
    return None


def continuation(root, rid, bundle, limits, *, selection=None):
    """Only restart a compatible, stopped invocation from its last committed boundary."""
    with transaction(root) as workspace:
        check_parent(workspace, rid)
        parent = load(record_path(root, rid))
    if parent["id"] != rid or parent["status"] not in ("failed", "partial"):
        raise ValueError("Resume requires a stopped run with a saved private checkpoint.")
    if issue := resume_issue(root, parent):
        raise ValueError(issue)
    if digest(_encoded(bundle)) != parent["bundle_sha256"]:
        raise ValueError("Study, inputs, configuration or runtime changed. Restore the original or start a new study.")
    for key in ("max_calls", "max_output_tokens"):
        if parent.get("model_limits", {}).get(key) is not None and limits.get(key) is None:
            raise ValueError("Specify a fresh allowance for each previously bounded resource before resuming.")
    if selection is None:
        selection = parent["checkpoint_sha256"]
    elif selection not in parent.get("checkpoints", [parent["checkpoint_sha256"]]):
        raise ValueError("Choose a retained checkpoint from this run.")
    _verified(root, rid, "bundle", parent["bundle_sha256"])
    checkpoint = json.loads(_verified(root, rid, "checkpoint", selection))
    if checkpoint["run"]["id"] != rid or checkpoint["run"]["bundle_sha256"] != parent["bundle_sha256"]:
        raise ValueError("Checkpoint does not belong to this run.")
    return checkpoint, selection
