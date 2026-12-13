"""Materialize one offline examples project from the packaged notebook excerpts."""

from pathlib import Path

from .catalog import Catalog
from .files import ASSETS, load, save, write
from .runner import RECORDINGS, replay


TITLES = {"focus-group": "Product brainstorming", "advertising": "TV advertisement evaluation",
          "market-research": "Bottled gazpacho market research", "persona-validation": "Persona checks",
          "apartment-ad": "Apartment ad creation"}


def general_examples(catalog: Catalog):
    project = catalog.create_project("TinyTroupe General Examples")
    for example, title in TITLES.items():
        recording = load(ASSETS / RECORDINGS[example])
        template = recording.get("template", example)
        address = catalog.create_study(project["project"], title, template, example=example)
        study = Path(address["directory"])
        record = replay(study, example)
        write(study / "brief.md", (f"# {record['question']}\n\nNotebook replay: {record['source']}\n\n"
                                  f"{record['limitations']}\n").encode())
        write(study / "simulation.py", (f'"""Recorded notebook study. Replay with: tinytroupe replay --example {example}"""\n\n'
                                       'def study(run, publish):\n'
                                       '    raise ValueError("Author a live procedure before running this notebook replay.")\n').encode())
        if record.get("interview_profiles"):
            save(Path(project["directory"]) / "shared" / (example + "-profiles.json"), record["interview_profiles"])
    return project
