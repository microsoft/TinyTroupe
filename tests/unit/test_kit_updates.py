"""A kit update owns only its reviewed instructions, not the researcher's work."""

from pathlib import Path
import shutil

import pytest

from tinytroupe.studio import kit
from tinytroupe.studio.files import load, save


pytestmark = pytest.mark.core
ROOT = Path(__file__).resolve().parents[2]
INVENTORY = Path("tinytroupe/studio/assets/version.json")


@pytest.fixture
def linked(tmp_path):
    source, project = tmp_path / "source", tmp_path / "project"
    for path in ("tinytroupe/studio/assets", ".agents/skills", ".github/extensions/tinytroupe-studio"):
        shutil.copytree(ROOT / path, source / path)
    kit.initialize(project, "custom", str(source), False)
    return project, source


def test_review_complete_inventory_and_keep_conflicting_retired_files(linked):
    project, source = linked
    old = ".agents/skills/migrate-model-config/scripts/migrate.py"
    new = ".agents/skills/new-study-method/SKILL.md"
    installed = (project / old).read_bytes()
    inventory = load(source / INVENTORY)
    inventory["files"].remove(old)
    inventory["files"].append(new)
    save(source / INVENTORY, inventory)
    (source / new).parent.mkdir()
    (source / new).write_text("Study guidance\n", encoding="utf-8")
    review = kit.update(project)
    assert set(review["changes"]) == {old, new}
    assert "/dev/null" in review["changes"][old]
    edited = b"Researcher's own bytes: \xff"
    (project / old).write_bytes(edited)
    assert kit.update(project)["conflicts"] == [old]
    with pytest.raises(ValueError, match="conflict"):
        kit.update(project, review["revision"])
    assert (project / old).read_bytes() == edited and not (project / new).exists()
    (project / old).write_bytes(installed)
    kit.update(project, review["revision"])
    assert (project / new).read_bytes() == (source / new).read_bytes()
    assert not (project / old).exists()
    assert kit.update(project)["status"] == "current"


@pytest.mark.parametrize("change, message", [
    ({"kit": "1.9"}, "downgrade"),
    ({"protocol": 99}, "different studio runtime"),
    ({"files": ["AGENTS.md", "brief.md"]}, "inventory"),
    ({"files": ["AGENTS.md", "AGENTS.md"]}, "inventory"),
])
def test_invalid_or_older_upstream_leaves_project_intact(linked, change, message):
    project, source = linked
    marker = (project / kit.MARKER).read_bytes()
    save(source / INVENTORY, {**load(source / INVENTORY), **change})
    for approved in (None, "not-an-authorization"):
        with pytest.raises(ValueError, match=message):
            kit.update(project, approved)
    assert (project / kit.MARKER).read_bytes() == marker


def test_invalid_old_ownership_cannot_remove_study_files(linked):
    project, _ = linked
    marker = load(project / kit.MARKER)
    brief = (project / "brief.md").read_bytes()
    marker["managed"]["brief.md"] = kit.digest(brief)
    save(project / kit.MARKER, marker)
    with pytest.raises(ValueError, match="installed kit inventory"):
        kit.update(project)
    assert (project / "brief.md").read_bytes() == brief


def test_older_marker_does_not_claim_unmanaged_files_even_when_bytes_match(linked):
    project, _ = linked
    marker = load(project / kit.MARKER)
    name = ".agents/skills/start-simulation-project/SKILL.md"
    marker.update(kit="1.20", protocol=1)
    del marker["managed"][name]
    save(project / kit.MARKER, marker)
    before = (project / name).read_bytes()
    review = kit.update(project)
    assert review["status"] == "conflict" and review["conflicts"] == [name]
    with pytest.raises(ValueError, match="conflict"):
        kit.update(project, review["revision"])
    assert (project / name).read_bytes() == before and load(project / kit.MARKER) == marker
    (project / name).unlink()
    review = kit.update(project)
    assert review["status"] == "available"
    kit.update(project, review["revision"])
    assert (project / name).read_bytes() == before and kit.update(project)["status"] == "current"
