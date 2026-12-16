"""Repository → project → study addresses. Run selection stays inside the study."""

from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata

from . import kit
from .files import ASSETS, inside, load, write
from .recordings import EDITIONS, RETIRED_EXAMPLES, matches_replay, recording
from .workspace import record_path, transaction

ID = r"[a-z0-9]+(?:-[a-z0-9]+)*"
LOCAL = "local"
SELECTION = ".tinytroupe/selected-project.local"


def identifier(title):
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
        raise ValueError("Use a name between 1 and 100 characters.")
    ascii_name = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    key = re.sub("[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    if not key or key == LOCAL:
        raise ValueError("Choose a different name containing a letter or number.")
    return key


def children(root, folder, marker):
    base = inside(root, folder)
    if not base.is_dir():
        return {}
    return {p.name: p for p in sorted(base.iterdir())
            if re.fullmatch(ID, p.name) and not p.is_symlink() and p.is_dir() and inside(p, marker).is_file()}


@dataclass(frozen=True)
class Catalog:
    repo: Path

    def projects(self):
        found = children(self.repo, "projects", kit.PROJECT_MARKER)
        if any(inside(self.repo, m).is_file() for m in (kit.MARKER, kit.PROJECT_MARKER)):
            found[LOCAL] = self.repo
        return found

    def project(self, key):
        projects = self.projects()
        if key not in projects:
            raise ValueError("Unknown project. Read Studio Home for available projects.")
        return projects[key]

    def studies(self, key):
        root = self.project(key)
        found = children(root, "studies", kit.MARKER)
        if inside(root, kit.MARKER).is_file():
            found[LOCAL] = root
        return found

    def study(self, project, key):
        studies = self.studies(project)
        if key not in studies:
            raise ValueError("Unknown study in this project.")
        return studies[key]

    def selected(self):
        choices = self.projects()
        if not choices:
            raise ValueError("No projects here. Start with 'tinytroupe project create NAME'.")
        path = inside(self.repo, SELECTION)
        key = path.read_text(encoding="utf-8").strip() if path.is_file() else None
        return key if key in choices else next(iter(choices))

    def switch(self, key):
        self.project(key)
        write(inside(self.repo, SELECTION), key.encode())
        return self.address(key)

    def address(self, project, study=None):
        root = self.study(project, study) if study else self.project(project)
        route = f"p/{project}/" + (f"s/{study}/" if study else "")
        return {"project": project, "study": study, "directory": str(root), "route": route}

    def create_project(self, title, *, source=None):
        key = identifier(title)
        root = inside(self.repo, f"projects/{key}")
        kit.initialize(root, None, source, True)
        root.mkdir(parents=True, exist_ok=False)
        kit.initialize(root, None, source, False, title=title.strip())
        return self.switch(key)

    def create_study(self, project, title, template, *, example=None):
        if template not in load(ASSETS / "templates.json"):
            raise ValueError("Unknown study template.")
        key = identifier(title)
        parent = self.project(project)
        source_file = inside(parent, kit.SOURCE)
        source = source_file.read_text(encoding="utf-8").strip() if source_file.is_file() else project_info(parent).get("upstream")
        path = inside(parent, f"studies/{key}")
        kit.initialize(path, template, source, True)
        path.mkdir(parents=True, exist_ok=False)
        kit.initialize(path, template, source, False, title=title.strip(), example=example)
        return self.address(project, key)

    def home(self, key):
        root = self.project(key)
        title = project_info(root).get("title", root.name)
        studies, previous = [], []
        for sid, path in self.studies(key).items():
            marker = load(inside(path, kit.MARKER))
            with transaction(path) as state:
                run = load(record_path(path, state["active"])) if state["active"] else {}
                count = len(state["runs"])
            with inside(path, "brief.md").open(encoding="utf-8") as brief:
                question = run.get("question") or brief.readline().lstrip("# ").strip()
            item = {**self.address(key, sid), "title": marker.get("title", path.name),
                    "question": question, "runs": count, "kind": run.get("kind"),
                    "status": run.get("status"), "template": run.get("template", marker["template"]),
                    "label": run.get("study_label")}
            example = marker.get("example")
            if title == "TinyTroupe General Examples" and example in RETIRED_EXAMPLES:
                previous.append(item)
            else:
                if example in EDITIONS and run.get("kind") == "recorded":
                    item["current_example_selected"] = matches_replay(run, recording(example))
                studies.append(item)
        shared = inside(root, "shared")
        return {**self.address(key), "title": title,
                "projects": [{"id": pid, "title": project_info(p).get("title", p.name)} for pid, p in self.projects().items()],
                "studies": sorted(studies, key=lambda s: s["title"].casefold()),
                "previous_example_folders": previous,
                "shared": sorted(p.name for p in shared.iterdir()
                                 if not p.is_symlink() and not p.name.startswith(".")) if shared.is_dir() else []}


def project_info(path):
    marker = inside(path, kit.PROJECT_MARKER)
    return load(marker if marker.is_file() else inside(path, kit.MARKER))


def locate(path, *, allow_empty=False):
    """Discover only marked roots and their immediate conventional children, never neighboring repos."""
    for root in (path.resolve(), *path.resolve().parents):
        if inside(root, kit.MARKER).is_file():
            parent = root.parent.parent
            if root.parent.name == "studies" and any(inside(parent, m).is_file() for m in (kit.MARKER, kit.PROJECT_MARKER)):
                catalog, pid, _ = locate(parent)
                if catalog.study(pid, root.name) == root:
                    return catalog, pid, root.name
            return Catalog(root), LOCAL, LOCAL
        if inside(root, kit.PROJECT_MARKER).is_file():
            if root.parent.name == "projects":
                catalog = Catalog(root.parent.parent)
                if catalog.project(root.name) == root:
                    return catalog, root.name, None
            return Catalog(root), LOCAL, None
        catalog = Catalog(root)
        if children(root, "projects", kit.PROJECT_MARKER):
            return catalog, catalog.selected(), None
        if (root / ".git").exists():
            break
    if allow_empty:
        return Catalog(path.resolve()), None, None
    raise ValueError("No Studio here. Use 'tinytroupe project create NAME' or 'tinytroupe project init PATH'.")
