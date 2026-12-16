"""Install and update the reviewed inventory of study instructions, never study data."""

import difflib
import json
import re
from importlib.metadata import distribution
from pathlib import Path
from urllib.request import urlopen

from .files import ASSETS, digest, inside, load, save, write
from .recordings import EDITIONS, recording, study_files

GITHUB = "https://github.com/microsoft/TinyTroupe"
MARKER = ".tinytroupe/kit.json"
PROJECT_MARKER = ".tinytroupe/project.json"
SOURCE = ".tinytroupe/source.local"
EXTENSION = ".github/extensions/tinytroupe-studio/extension.mjs"
CONTRACTS = {"AGENTS.md": "study.md", ".github/copilot-instructions.md": "copilot-study.md",
             ".claude/skills/troupe/SKILL.md": "claude-study.md"}


def managed_path(name: str) -> bool:
    """Constrain both additions and retirements, including paths in an old project marker."""
    return name in CONTRACTS or name in ("CLAUDE.md", EXTENSION) or bool(re.fullmatch(
        r"\.agents/skills/[a-z0-9][a-z0-9-]*/(?:SKILL\.md|scripts/[a-z][a-z0-9_]*\.py)", name))


def kit_number(value: str) -> tuple[int, int]:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+\.[0-9]+", value):
        raise ValueError(f"Invalid kit version: {value!r}")
    major, minor = value.split(".")
    return int(major), int(minor)


def installed_reader():
    """Use the wheel's own RECORD, including its scheme-relative --user data paths."""
    checkout = Path(__file__).resolve().parents[2]
    if (checkout / "pyproject.toml").is_file() and (checkout / ".agents/skills").is_dir():
        return lambda name: inside(checkout, name).read_bytes()
    resources = {}
    for entry in distribution("tinytroupe").files or ():
        parts = entry.parts
        if "share" in parts:
            i = parts.index("share")
            if parts[i:i + 2] == ("share", "tinytroupe"):
                resources["/".join(parts[i + 2:])] = entry

    def read(name):
        if name.startswith("tinytroupe/studio/assets/"):
            return (ASSETS / Path(name).name).read_bytes()
        key = name.split("/", 1)[1]
        if key not in resources:
            raise ValueError(f"Installed TinyTroupe distribution is missing {name}. Reinstall the matching wheel.")
        return resources[key].locate().read_bytes()

    return read


def fetch(url: str) -> bytes:
    with urlopen(url, timeout=8) as response:
        data = response.read(512_001)
    if len(data) > 512_000:
        raise ValueError("Upstream kit file is too large.")
    return data


def bundle(source: str | None, *, installed: str | None = None):
    if source == GITHUB:
        revision = json.loads(fetch("https://api.github.com/repos/microsoft/TinyTroupe/commits/main"))["sha"]
        if not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError("Invalid upstream revision.")

        def read(relative):
            return fetch(f"https://raw.githubusercontent.com/microsoft/TinyTroupe/{revision}/{relative}")
    elif source:
        def read(relative):
            return inside(Path(source), relative).read_bytes()
    else:
        read = installed_reader()

    version = json.loads(read("tinytroupe/studio/assets/version.json"))
    upstream = kit_number(version.get("kit"))
    if installed is not None and upstream < kit_number(installed):
        raise ValueError(f"Refusing kit downgrade from {installed} to {version['kit']}. No files changed.")
    if version.get("protocol") != 2:
        raise ValueError("The upstream kit needs a different studio runtime. No files changed.")
    names = version.get("files")
    if (not isinstance(names, list) or not all(isinstance(n, str) and managed_path(n) for n in names)
            or len(names) != len(set(names)) or "AGENTS.md" not in names):
        raise ValueError("Invalid managed kit inventory. No files changed.")
    files = {name: b"@AGENTS.md\n" if name == "CLAUDE.md" else
             read(f"tinytroupe/studio/assets/{CONTRACTS[name]}" if name in CONTRACTS else name)
             for name in names}
    return {"kit": version["kit"], "protocol": version["protocol"]}, files


def initialize(root: Path, template: str | None, source: str | None, preview: bool, *, title=None, example=None) -> dict:
    record = recording(example) if example else None
    if record:
        template = record["template"]
        title = title or EDITIONS[example].title
    version, files = bundle(None)
    managed = {name: digest(data) for name, data in files.items()}
    marker = {**version, "managed": managed, "upstream": GITHUB if source == GITHUB else None}
    marker_path = PROJECT_MARKER if template is None else MARKER
    if title:
        marker["title"] = title
    if example:
        marker["example"] = example
    if record:
        marker["template"] = template
        files.update(study_files(example, record))
    elif template is not None:
        spec = load(ASSETS / "templates.json")[template]
        marker["template"] = template
        files["brief.md"] = (f"# {spec['question']}\n\n## Population\n{spec['population']}\n\n"
                             f"## Procedure\n{spec['procedure']}\n\n## Measures\n{spec['metrics']}\n\n"
                             "## Limitations\nSimulated responses are not empirical observations.\n").encode()
        files["simulation.py"] = (ASSETS / "simulation.py.txt").read_bytes()
    files[".tinytroupe/.gitignore"] = b"source.local\nworkspace.sqlite*\ninterviews/\nselected-project.local\n"
    if source and source != GITHUB:
        if "://" in source or not Path(source).is_dir():
            raise ValueError(f"Use an existing local clone or {GITHUB}.")
        files[SOURCE] = str(Path(source).resolve()).encode()
    paths = [*files, marker_path]
    conflict = [name for name in paths if inside(root, name).exists()]
    if preview:
        return {"create": paths, "conflicts": conflict}
    if conflict:
        raise ValueError("Refusing to replace: " + ", ".join(conflict))
    # Use exclusive creation so simultaneous initialization cannot overwrite files.
    for name, data in files.items():
        dest = inside(root, name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(data)
    save(inside(root, marker_path), marker)
    return {"project": str(root), "template": template}


def update(root: Path, approved: str | None = None) -> dict:
    marker_path = PROJECT_MARKER if inside(root, PROJECT_MARKER).is_file() else MARKER
    marker = load(inside(root, marker_path))
    local = inside(root, SOURCE)
    source = local.read_text(encoding="utf-8").strip() if local.exists() else marker["upstream"]
    if not source:
        return {"status": "unlinked", "installed": marker["kit"]}
    if marker.get("protocol") not in (1, 2):
        raise ValueError("The installed kit needs a different studio runtime. No files changed.")
    version, files = bundle(source, installed=marker["kit"])
    previous = marker["managed"]
    if not isinstance(previous, dict) or not all(managed_path(name) for name in previous):
        raise ValueError("Invalid installed kit inventory. No files changed.")
    managed = {name: digest(data) for name, data in files.items()}
    revision = digest(json.dumps([marker["kit"], previous, version, managed], sort_keys=True).encode())
    changes, conflicts = {}, []
    for name in sorted(previous.keys() | files.keys()):
        data = files.get(name)
        dest = inside(root, name)
        if (dest.exists() and not dest.is_file()
                or any(p.exists() and not p.is_dir() for p in dest.parents if p.is_relative_to(root))):
            conflicts.append(name)
            continue
        current = dest.read_bytes() if dest.is_file() else None
        if name not in previous and current is not None:
            # Matching bytes do not transfer ownership of a researcher's file.
            conflicts.append(name)
        elif current != data and (digest(current) if current is not None else None) != previous.get(name):
            conflicts.append(name)
        if current == data:
            continue
        changes[name] = "".join(difflib.unified_diff(
            (current or b"").decode(errors="replace").splitlines(True),
            (data or b"").decode(errors="replace").splitlines(True),
            "installed" if current is not None else "/dev/null", "upstream" if data is not None else "/dev/null"))
    status = ("conflict" if conflicts else "available" if changes or previous != managed
              or marker["kit"] != version["kit"] else "current")
    if approved is not None:
        if revision != approved or conflicts:
            raise ValueError("Revision changed or local edits conflict. Review 'project check' again.")
        for name in changes:
            if name in files:
                write(inside(root, name), files[name])
            else:
                inside(root, name).unlink()
        save(inside(root, marker_path), {**marker, **version, "managed": managed})
        status = "applied"
    return {"status": status, "installed": marker["kit"], "upstream": version["kit"],
            "revision": revision, "changes": changes, "conflicts": conflicts}
