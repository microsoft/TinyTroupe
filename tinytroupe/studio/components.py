"""Reusable HTML fragments and the block catalog for Studio layouts (no engine imports)."""

from dataclasses import dataclass
import json
from typing import Callable

from tinytroupe.events import is_public_action, is_speech

from . import blocks
from .charts import ad_results
from .execution_view import execution_view, participant_inspector
from .files import ASSETS
from .population import population, sample_inspector
from .rankings import rank_comparison
from .source_checks import checks_for, check_notes
from .theme import artwork, e
from .transcript import conversation, render_event


@dataclass(frozen=True)
class Block:
    label: str
    render: Callable[[dict, bool], str]
    data: str
    tab: str

    def ready(self, run):
        value = run
        for field in self.data.split("."):
            value = value.get(field, {})
        return bool(value)

    def content(self, name, run, interactive):
        """Compose the result and its optional authored source checks on every reading surface."""
        result = self.render(run, interactive)
        if name != "draft":  # Draft places its checks alongside the verbatim artifact.
            result += check_notes(run, name, checks_for(run, name))
        return result


BLOCKS = {
    "findings": Block("Insights", blocks.findings, "findings", "Insights"),
    "conversation": Block("Conversation", conversation, "turns", "Insights"),
    "exchanges": Block("Interview exchanges", blocks.interview_exchanges, "exchanges", "Overview"),
    "cast": Block("Cast", blocks.cast, "population", "Overview"),
    "population": Block("Population", population, "sample", "Sampling"),
    "comparison": Block("Results", blocks.comparison, "comparison", "Overview"),
    "ranking": Block("Vote ranking", ad_results, "comparison.Simulated", "Overview"),
    "rank-comparison": Block("Rank comparisons", rank_comparison, "rank_comparison", "Overview"),
    "stimuli": Block("Materials", blocks.stimuli, "stimuli", "Materials"),
    "creatives": Block("Creative lineup", blocks.creative_lineup, "stimuli", "Materials"),
    "validation": Block("Persona checks", blocks.validation, "validation.verdicts", "Overview"),
    "draft": Block("Draft & brief", blocks.draft, "draft", "Overview"),
    "concepts": Block("Concept portfolio", blocks.concepts, "concepts.items", "Overview"),
}


def stylesheet(*, interviews=False):
    """Include once in a document containing Studio components."""
    files = ["studio.css", "execution.css", "interviews.css"] if interviews else ["studio.css"]
    return "\n".join((ASSETS / name).read_text(encoding="utf-8") for name in [*files, "population.css", "distribution.css"])


def report_header(label, *, href="", utility=""):
    """Wayfinding above the cover; reading controls belong with the report below."""
    destination = f'<a href="{e(href)}">{e(label)}</a>' if href else e(label)
    return (f'<header class="report-header"><div class="report-brand"><img src="{artwork("cast-logo.webp")}" '
            f'alt="TinyTroupe"><span aria-hidden="true">/</span>{destination}</div>{utility}</header>')


def reading_band(modes, selected, *, compare=False):
    """Attach the reading lenses to the cover, next to the sections they change."""
    book = '<path d="M2.5 3.5c2.4-.7 4.1-.3 5.5 1 1.4-1.3 3.1-1.7 5.5-1v8.2c-2.4-.6-4.1-.3-5.5 1-1.4-1.3-3.1-1.6-5.5-1zM8 4.5v8"/>'
    lens = '<circle cx="6.8" cy="6.8" r="4.3"/><path d="m10.2 10.2 3.4 3.4"/>'
    choices = "".join(f'<label><input type="radio" name="perspective" value="{e(key)}" aria-controls="{e(key)}"'
                      f'{" checked" if key == selected else ""}><span><svg aria-hidden="true" focusable="false" '
                      f'viewBox="0 0 16 16">{icon}</svg>{e(label)}</span></label>'
                      for (key, label), icon in zip(modes, (book, lens)))
    link = ('<a class="compare-runs" href="cross-run">Cross-run analysis <span aria-hidden="true">→</span></a>'
            if compare else "")
    return (f'<div class="reading-band"><fieldset class="cross-switch"><legend class="sr-only">Reading perspective'
            f'</legend>{choices}</fieldset>{link}</div>')


def interview_dock(ctx):
    """Interactive companion to a run; expose only the visible conversation, never engine state."""
    run_id = (ctx["run"] or {}).get("id")
    cast = [{"name": p["name"], "memory": p["memory"]} for p in ctx.get("interview_cast", []) if p["eligible"]]
    threads = []
    for t in ctx.get("interviews", {}).values():
        if t["run_id"] == run_id:
            messages = [{k: m[k] for k in ("id", "question", "status", "reply", "error") if k in m}
                        for m in t["messages"]]
            threads.append({**{k: t[k] for k in ("id", "person", "mode")}, "messages": messages})
    if not run_id or not (cast or threads):
        return ""
    erased = [key for key, owner in ctx.get("erased_interviews", {}).items() if owner == run_id]
    data = e(json.dumps({"run": run_id, "cast": cast, "threads": threads, "erased": erased}, ensure_ascii=False))
    content = (ASSETS / "interviews.html").read_text(encoding="utf-8")
    return f'<aside id="interview-dock" aria-label="Participant interviews" data-state="{data}" hidden>{content}</aside>'


class StudyComponents:
    """Build a layout from one run. Read-only reports expose cited evidence, not the full transcript."""

    def __init__(self, run, *, interactive=False):
        self._interactive = interactive
        speech = {t for f in run["findings"] for t in f.get("evidence", [])}
        speech.update(pair["turn"] for pair in run.get("exchanges", []))
        actions = {t for f in run["findings"] for t in f.get("event_evidence", [])}
        self._cited = [t for t in run["turns"] if (t["id"] in speech and is_speech(t))
                       or (t["id"] in actions and is_public_action(t))]
        self._run = run if interactive else {**run, "turns": self._cited}

    def block(self, name):
        """Render one registered section, including the anchor used by navigation."""
        content = BLOCKS[name].content(name, self._run, self._interactive)
        return f'<section id="block-{name}" class="block {name}">{content}</section>'

    def progress(self):
        """Place the execution monitor in a live layout without changing report scope."""
        return execution_view(self._run) if self._interactive else ""

    def participants(self):
        """Place the collapsed inspector alongside a local layout's navigation."""
        if self._interactive and self._run.get("sample"):
            return sample_inspector(self._run)
        return participant_inspector(self._run) if self._interactive else ""

    def event(self, turn_id, *, scope=""):
        """Place an individual visible event, optionally alongside its transcript."""
        for turn in self._run["turns"]:
            if turn["id"] == turn_id:
                return render_event(turn, interactive=self._interactive, scope=scope)
        raise KeyError(turn_id)

    def sources(self):
        """Supply citation targets when findings are displayed without the conversation block."""
        if not self._cited:
            return ""
        excerpts = conversation({**self._run, "turns": self._cited}, self._interactive)
        return f'<details id="citations"><summary>Source turns</summary>{excerpts}</details>'
