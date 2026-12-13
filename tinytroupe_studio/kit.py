"""Initialize a study and review updates to a fixed list of managed text files."""

import difflib
import json
import re
import sysconfig
from pathlib import Path
from urllib.request import urlopen

from .files import ASSETS, digest, inside, load, save, write

GITHUB = "https://github.com/microsoft/TinyTroupe"
SKILL_FILES = (
    "design-and-run-study/SKILL.md",
    "present-study-results/SKILL.md",
    "migrate-model-config/SKILL.md",
    "migrate-model-config/scripts/migrate.py",
)
MARKER = ".tinytroupe/kit.json"
PROJECT_MARKER = ".tinytroupe/project.json"
SOURCE = ".tinytroupe/source.local"
EXTENSION = ".github/extensions/tinytroupe-studio/extension.mjs"


def fetch(url: str) -> bytes:
    with urlopen(url, timeout=8) as response:
        data = response.read(512_001)
    if len(data) > 512_000:
        raise ValueError("Upstream kit file is too large.")
    return data


def bundle(source: str | None):
    if source == GITHUB:
        revision = json.loads(fetch("https://api.github.com/repos/microsoft/TinyTroupe/commits/main"))["sha"]
        if not re.fullmatch("[0-9a-f]{40}", revision):
            raise ValueError("Invalid upstream revision.")

    def read(relative: str) -> bytes:
        if source == GITHUB:
            return fetch(f"https://raw.githubusercontent.com/microsoft/TinyTroupe/{revision}/{relative}")
        if source:
            return inside(Path(source), relative).read_bytes()
        if relative.startswith(".agents/") or relative == EXTENSION:
            checkout = Path(__file__).resolve().parents[1] / relative
            installed = Path(sysconfig.get_path("data")) / "share/tinytroupe" / relative.split("/", 1)[1]
            return (checkout if checkout.is_file() else installed).read_bytes()
        return (ASSETS / Path(relative).name).read_bytes()

    version = json.loads(read("tinytroupe_studio/assets/version.json"))
    if version["protocol"] != 1:
        raise ValueError("The upstream kit needs a different studio runtime. No files changed.")
    files = {"AGENTS.md": read("tinytroupe_studio/assets/study.md"), "CLAUDE.md": b"@AGENTS.md\n",
             EXTENSION: read(EXTENSION),
             ".github/copilot-instructions.md": read("tinytroupe_studio/assets/copilot-study.md"),
             ".claude/skills/troupe/SKILL.md": read("tinytroupe_studio/assets/claude-study.md")}
    for relative in SKILL_FILES:
        path = f".agents/skills/{relative}"
        files[path] = read(path)
    return version, files


def initialize(root: Path, template: str | None, source: str | None, preview: bool, *, title=None, example=None) -> dict:
    version, files = bundle(None)
    managed = {name: digest(data) for name, data in files.items()}
    marker = {**version, "managed": managed, "upstream": GITHUB if source == GITHUB else None}
    marker_path = PROJECT_MARKER if template is None else MARKER
    if title:
        marker["title"] = title
    if example:
        marker["example"] = example
    if template is not None:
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
    version, files = bundle(source)
    managed = {name: digest(data) for name, data in files.items()}
    revision = digest(json.dumps([version, managed], sort_keys=True).encode())
    changes, conflicts = {}, []
    for name, data in files.items():
        dest = inside(root, name)
        current = dest.read_bytes() if dest.is_file() else None
        if current == data:
            continue
        if (digest(current) if current is not None else None) != marker["managed"].get(name):
            conflicts.append(name)
        changes[name] = "".join(difflib.unified_diff(
            (current or b"").decode().splitlines(True), data.decode().splitlines(True), "installed", "upstream"))
    status = "conflict" if conflicts else "available" if changes or marker["kit"] != version["kit"] else "current"
    if approved is not None:
        if revision != approved or conflicts:
            raise ValueError("Revision changed or local edits conflict. Review 'project check' again.")
        for name in changes:
            write(inside(root, name), files[name])
        save(inside(root, marker_path), {**marker, **version, "managed": managed})
        status = "applied"
    return {"status": status, "installed": marker["kit"], "upstream": version["kit"],
            "revision": revision, "changes": changes, "conflicts": conflicts}
