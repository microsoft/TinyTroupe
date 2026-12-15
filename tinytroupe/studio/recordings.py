"""Published notebook editions available to both the CLI and Studio Home."""

from collections import Counter
from dataclasses import dataclass
import json

from .files import ASSETS, load


@dataclass(frozen=True)
class Edition:
    title: str
    file: str
    program: str | None = None


EDITIONS = {
    "focus-group": Edition("Product brainstorming", "recording.json", "focus-group.py.txt"),
    "advertising": Edition("TV advertisement evaluation", "advertising-recording.json", "advertising.py.txt"),
    "market-research": Edition("Bottled gazpacho market research", "gazpacho-corrected-recording.json",
                              "gazpacho-corrected.py.txt"),
    "persona-validation": Edition("Persona checks", "validation-recording.json"),
    "apartment-ad": Edition("Apartment ad creation", "apartment-recording.json"),
    "customer-interview": Edition("Customer interview", "customer-interview-recording.json", "customer-interview.py.txt"),
    "storytelling-devices": Edition("Storytelling device rankings", "storytelling-devices-recording.json",
                                   "storytelling-devices.py.txt"),
}

# Only for reading an existing study marker, never for advertising a second edition.
RETIRED_EXAMPLES = {"tv-ads-luna": "advertising", "gazpacho-corrected": "market-research"}


def recording(key):
    """Load one immutable edition and derive its displayed counts from its recorded ballots."""
    if key not in EDITIONS:
        raise ValueError(f"Unknown notebook edition {key!r}. Choose from {', '.join(EDITIONS)}.")
    spec = EDITIONS[key]
    record = load(ASSETS / spec.file)
    record.setdefault("template", key)
    if "ballots" in record:
        ballots = record["ballots"]
        counts = Counter(ballots)
        if counts.keys() - record["stimuli"].keys():
            raise ValueError(f"{key}: a recorded first choice has no corresponding material.")
        record["comparison"] = {"Simulated": {k: counts[k] for k in record["stimuli"]}}
        record.setdefault("denominators", {"Simulated": {"answered": len(ballots), "asked": len(ballots)}})
    return record


def matches_replay(saved, edition):
    """Compare published evidence, not the timestamp or local identity of a particular replay."""
    data = {k: v for k, v in saved.items() if k not in {"id", "started", "request_id"}}
    return data == {**edition, "kind": "recorded", "status": "completed"}


def study_files(key, record):
    """Create editable study files without treating a different template pilot as the notebook."""
    spec = EDITIONS[key]
    steps = "\n".join(f"- {s['title']}: {s['detail']}" for s in record.get("procedure_steps", []))
    population = "\n".join(f"- {p}" for p in record.get("population", []))
    brief = (f"# {record['question']}\n\n{record.get('description', spec.title)}\n\n"
             f"## Population\n{population}\n\n## Recorded procedure\n{steps}\n\n"
             f"## Source\n{record['source']}\n\n## Limitations\n{record['limitations']}\n\n"
             f"`tinytroupe replay --example {key}` reads the packaged edition. It does not execute this study.\n")
    files = {}
    if spec.program:
        brief += ("\n## Editable analysis\n`simulation.py` reanalyses the public evidence in `inputs/recording.json`. "
                  "Edit the selection or measure in the program to ask a different question of those records. "
                  "It does not generate people, repeat the notebook or start a model call.\n")
        files["inputs/recording.json"] = (json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode()
        files["simulation.py"] = (ASSETS / spec.program).read_bytes()
    else:
        files["simulation.py"] = (f'"""Recorded notebook study. Replay with: tinytroupe replay --example {key}"""\n\n'
                                  'def study(run, publish):\n'
                                  '    raise ValueError("Author a live procedure before running this notebook replay.")\n').encode()
    return {"brief.md": brief.encode(), **files}
