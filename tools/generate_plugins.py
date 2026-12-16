"""Build the two skills-only TinyTroupe plugins and their native marketplace catalogs."""

import argparse
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MARKETPLACE = "tinytroupe"
REPOSITORY = "https://github.com/microsoft/TinyTroupe"
SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
CATALOGS = tuple(Path(folder, "marketplace.json") for folder in (
    ".github/plugin", ".claude-plugin", ".agents/plugins",
))

# Only these skills are distributed. The checkout router and the Studio bridges
# are not plugins and must not be added implicitly when a project is opened.
ROLES = {
    "tinytroupe-study": (
        "Design a TinyTroupe study, inspect recorded results, or migrate a model configuration offline.",
        ("start-simulation-project", "design-and-run-study", "present-study-results", "migrate-model-config"),
    ),
    "tinytroupe-maintainer": (
        "Develop TinyTroupe and review repository status and intake against trusted maintainer policy.",
        ("develop-tinytroupe", "maintainer-status", "maintainer-intake"),
    ),
}
SKILL_ASSETS = {"migrate-model-config": ("scripts/migrate.py",)}


def json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def plugin_version(root):
    """Translate the checkout's literal [project] version, including PEP 440 prereleases.

    Only the project's three-part release spelling is supported. Reading this single
    literal requires neither a TOML dependency on Python 3.10 nor installed metadata.
    """
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    project = re.search(r"(?ms)^\[project\][ \t]*\n(.*?)(?=^\[|\Z)", text)
    versions = re.findall(r"""(?m)^version[ \t]*=[ \t]*["'](\d+\.\d+\.\d+)(?:(a|b|rc)(\d+))?["'][ \t]*(?:#.*)?$""",
                          project[1] if project else "")
    if len(versions) != 1:
        raise ValueError("Expected one literal [project] version such as 0.10.0 or 0.10.0rc1")
    release, stage, number = versions[0]
    stage_name = {"a": "alpha", "b": "beta", "rc": "rc"}
    return release if not stage else f"{release}-{stage_name[stage]}.{number}"


def files_below(directory):
    """Read plain distribution files only; never follow links into another tree."""
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Refusing a symbolic link: {path}")
        if path.is_file():
            yield path


def release_files(root):
    """Map owned release paths to their exact bytes without importing TinyTroupe."""
    files = {}
    entries, codex_entries = [], []
    version = plugin_version(root)
    for name, (description, skills) in ROLES.items():
        base = Path("plugins", name)
        metadata = {
            "name": name, "version": version, "description": description,
            "author": {"name": "Microsoft"}, "repository": REPOSITORY, "license": "MIT",
        }
        files[base / "plugin.json"] = json_bytes({"$schema": SCHEMA, **metadata})
        files[base / ".claude-plugin/plugin.json"] = json_bytes(metadata)
        files[base / "LICENSE"] = (root / "LICENSE").read_bytes()
        for skill in skills:
            source = root / ".agents/skills" / skill
            allowed = {"SKILL.md", *SKILL_ASSETS.get(skill, ())}
            actual = {p.relative_to(source).as_posix() for p in files_below(source)
                      if "__pycache__" not in p.parts and p.suffix != ".pyc" and p.name != ".DS_Store"}
            if source.resolve() != source or actual != allowed:
                raise ValueError(f"Review canonical files for {skill}: missing {sorted(allowed - actual)}, "
                                 f"unexpected {sorted(actual - allowed)} (only plain local files are distributed)")
            for relative in sorted(allowed):
                files[base / "skills" / skill / relative] = (source / relative).read_bytes()
        source_path = "./" + base.as_posix()
        entries.append({"name": name, "source": source_path, "description": description, "version": version})
        codex_entries.append({
            "name": name, "source": {"source": "local", "path": source_path},
            "policy": {"installation": "AVAILABLE", "authentication": "ON_USE"},
            "category": "Productivity",
        })
    catalog = {
        "name": MARKETPLACE, "description": "Skills for TinyTroupe researchers and maintainers.",
        "owner": {"name": "Microsoft"}, "plugins": entries,
    }
    files[CATALOGS[0]] = files[CATALOGS[1]] = json_bytes(catalog)
    files[CATALOGS[2]] = json_bytes({
        "name": MARKETPLACE, "interface": {"displayName": "TinyTroupe"}, "plugins": codex_entries,
    })
    return files


def synchronize(root, check):
    """Generate or compare bytes; prune only obsolete files inside the two owned bundles."""
    expected = release_files(root)
    actual = set()
    for path in expected:
        if (root / path).resolve() != root / path:
            raise ValueError(f"Refusing a linked output path: {path}")
    for name in ROLES:
        actual.update(path.relative_to(root) for path in files_below(root / "plugins" / name))
    stale = actual - expected.keys()
    changed = [p for p, data in expected.items() if not (root / p).is_file() or (root / p).read_bytes() != data]
    if check:
        for path in sorted([*stale, *changed]):
            print(f"Plugin release drift: {path}", file=sys.stderr)
        return not (stale or changed)
    for path in sorted(stale):
        (root / path).unlink()
    for path in changed:
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(expected[path])
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "No host CLI, credentials, or model required. Run without options after editing "
        "the canonical skills; use --check in CI to report drift on stderr."
    ))
    parser.add_argument("--check", action="store_true", help="compare without writing; exit 1 if release files differ")
    args = parser.parse_args()
    try:
        return 0 if synchronize(ROOT, args.check) else 1
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Plugin generation failed: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
