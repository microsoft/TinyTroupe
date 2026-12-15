"""Materialize one offline examples project from the packaged notebook excerpts."""

import json
from pathlib import Path

from .catalog import Catalog, identifier, project_info
from .files import inside, load, save
from .kit import MARKER
from .recordings import EDITIONS, recording, study_files
from .workspace import select_packaged_replay


def general_examples(catalog: Catalog):
    title = "TinyTroupe General Examples"
    key = identifier(title)
    if key in catalog.projects():
        if project_info(catalog.project(key)).get("title") != title:
            raise ValueError("An unrelated project already occupies the examples directory.")
        project = catalog.switch(key)
    else:
        project = catalog.create_project(title)
    existing = catalog.studies(key)
    for example, edition in EDITIONS.items():
        path = existing.get(identifier(edition.title))
        if path and load(inside(path, MARKER)).get("example") != example:
            raise ValueError(f"An unrelated study already occupies {path.name}.")
    receipts = {}
    for example, edition in EDITIONS.items():
        record = recording(example)
        if path := existing.get(identifier(edition.title)):
            study = path
        else:
            address = catalog.create_study(key, edition.title, record["template"], example=example)
            study = Path(address["directory"])
        receipt = select_packaged_replay(study, record)
        if path:
            # Study programs and inputs belong to the researcher, even when they
            # originally came from a packaged example. Never replace them on refresh.
            different = [name for name, data in study_files(example, record).items()
                         if not (p := inside(study, name)).is_file() or p.read_bytes() != data]
            if different:
                receipt["local_files_preserved"] = different
                receipt["new_study_command"] = f"tinytroupe project init NEW_DIRECTORY --example {example}"
        receipts[example] = receipt
        if record.get("interview_profiles"):
            resource = inside(Path(project["directory"]), f"shared/{example}-profiles.json")
            if not resource.exists():
                save(resource, record["interview_profiles"])
            elif resource.read_bytes() != (json.dumps(record["interview_profiles"], ensure_ascii=False, indent=2) + "\n").encode():
                receipt["shared_file_preserved"] = resource.name
    return {**project, "editions": receipts}
