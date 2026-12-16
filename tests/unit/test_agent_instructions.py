"""The assistant instructions and the architecture guide must describe the repository as it is."""

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.core

ROOT = Path(__file__).resolve().parents[2]
INSTRUCTIONS = ROOT / "AGENTS.md"
ARCHITECTURE = ROOT / "docs/guides/architecture.md"
# Backticked paths that name places in a study project or a generic folder, not in this repository.
NOT_REPOSITORY_PATHS = {".tinytroupe/kit.json", ".tinytroupe/project.json", "microsoft/", "outputs/", "prompts/"}


def cited_paths(document):
    """Relative Markdown links, and every backticked token with a slash, read from the repository root."""
    text = document.read_text(encoding="utf-8")
    links = {target.split("#")[0] for target in re.findall(r"\]\(([^)\s]+)\)", text)}
    links = {document.parent / target for target in links if target and "://" not in target}
    quoted = {token for token in re.findall(r"`([^`\s]+)`", text) if "/" in token} - NOT_REPOSITORY_PATHS
    return links | {ROOT / token for token in quoted}


@pytest.mark.parametrize("document", [INSTRUCTIONS, ARCHITECTURE], ids=lambda p: p.name)
def test_every_cited_path_exists(document):
    missing = sorted(str(p.resolve().relative_to(ROOT)) for p in cited_paths(document) if not p.exists())
    assert not missing, f"{document.name} cites paths that no longer exist: {missing}"


def test_architecture_map_covers_every_engine_module():
    mapped = set(re.findall(r"^\| `(tinytroupe/[^`]+)` \|", ARCHITECTURE.read_text(encoding="utf-8"), re.M))
    modules = {f"tinytroupe/{p.name}/" if p.is_dir() else f"tinytroupe/{p.name}"
               for p in (ROOT / "tinytroupe").iterdir()
               if p.name not in {"__init__.py", "__pycache__"} and not p.name.startswith(".")}
    assert modules <= mapped, f"Add to the architecture guide's map: {sorted(modules - mapped)}"
