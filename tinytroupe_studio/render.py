"""Assemble the Studio page around the project’s selected components."""

from .components import StudyComponents, interview_dock, reading_band, report_header, stylesheet
from .files import ASSETS
from .model_settings import model_panel
from .quality import single_quality
from .study_reader import study_reader
from .theme import e, sticker


STUDY_LABELS = {"focus-group": "Focus group", "market-research": "Market research",
                "advertising": "Creative review", "custom": "Custom study"}
STUDY_GUIDES = {"focus-group": "host-listening", "market-research": "analyst-reviewing",
                "advertising": "presenter-comparing", "custom": "investigator-looking"}


def scene_art(template, run):
    """Match the masthead to the current activity, not a study's outcome."""
    if not run:
        return sticker("case-closed")
    if run["status"] == "running":
        return sticker("case-open")
    if run["status"] in {"partial", "failed"}:
        return sticker("investigator-noting")
    return sticker(STUDY_GUIDES[template])


def render(ctx, interactive=True, *, chat="", home_url="", study_ref=""):
    run = ctx["run"]
    title = run["question"] if run else (ctx["brief"].strip() or "What shall we explore?").splitlines()[0].lstrip("# ")
    kind = ("Recorded excerpt" if run and run["kind"] == "recorded" else "Simulation") if run else "Planning"
    status = e(run["status"].capitalize()) if run else "No run started"
    template = (run or {}).get("template", ctx["template"])
    study_type = e((run or {}).get("study_label", STUDY_LABELS[template]))
    description = (run or {}).get("description")
    intro = f'<p>{e(description)}</p>' if description else ""
    mast = "mast fit-mast" if run and ctx["blocks"][:1] == ["validation"] else "mast"
    history = ""
    if interactive and len(ctx["runs"]) > 1:
        options = []
        for index, rid in reversed(list(enumerate(ctx["runs"], start=1))):
            notes = sum(r["run_id"] == rid for r in ctx["requests"].values())
            chats = sum(t["run_id"] == rid for t in ctx["interviews"].values())
            detail = " · follow-ups" if notes else ""
            detail += " · participant chats" if chats else ""
            options.append(f'<option value="{e(rid)}"{" selected" if rid == ctx["active"] else ""}>'
                           f'Run {index} · {e(rid[:8])}{detail}</option>')
        current = ctx["runs"].index(ctx["active"]) + 1
        history = (f'<details class="history"><summary><span class="sr-only">Run history: </span>'
                   f'Run {current} of {len(options)}</summary>'
                   '<form class="choose-run"><label>Saved run <select name="run_id">'
                   + "".join(options) + '</select></label> <button>Open run</button><p role="status"></p></form></details>')
    home = home_url if interactive else ""
    header = report_header("Studio Home" if home else "Simulation studio", href=home, utility=history)
    band = reading_band((("study-findings", "Study findings"), ("simulation-quality", "Simulation quality")),
                        "study-findings", compare=bool(history)) if run else ""
    body = (f'{header}<div class="report-cover">'
            f'<div class="{mast}"><div class="mast-copy"><h1>{e(title)}</h1>{intro}'
            f'<div class="run-meta"><span class="study-type">{study_type}</span><span class="seal">{kind}</span>'
            f'<small>{status}</small>{model_panel(run, ctx.get("model_supplement"), compact=True)}</div></div>'
            f'<div class="scene" aria-hidden="true">{scene_art(template, run)}</div>'
            f'</div>{band}</div>')
    if not run:
        body += ('<section><h2>Set the scene</h2><p>Review the question and cast with your assistant. '
                 'Ask for a recorded walkthrough or agree on the scope of a live pilot.</p></section>'
                 f'<section><h2>Study brief</h2><div class="brief">{e(ctx["brief"].partition(chr(10))[2].strip())}</div></section>')
    else:
        components = StudyComponents(run, interactive=interactive)
        body += '<div id="study-findings">' + study_reader(ctx, components, interactive)
        if interactive:
            submit = f'Send to {e(chat)}' if chat else "Save request"
            note = (f'Sends the question to this {e(chat)} conversation. Its answer will appear here. '
                    'This does not start a simulation.' if chat else
                    'This view is not connected to chat. Save the question, then copy it into your conversation.')
            body += (f'<section id="follow-up"><h2 class="illustrated">{sticker("typewriter-draft")}Ask a follow-up</h2>'
                     '<form class="request"><label for="question">Question for chat <span id="selected"></span></label>'
                     '<input id="question" maxlength="2000" required placeholder="What should we investigate next?"> '
                     f'<button>{submit}</button></form><div id="receipt" role="status"></div>'
                     f'<p class="note">{note}</p>')
            for item in ctx["requests"].values():
                if item["run_id"] == run["id"]:
                    status = item["status"].capitalize()
                    if item["status"] == "pending":
                        status = {"queued": "Queued in GitHub Copilot", "unconfirmed": "Waiting for chat · delivery not confirmed"
                                  }.get(item.get("delivery"), "Saved · not sent")
                    reply = f'<p>{e(item["answer"])}</p>' if item.get("answer") else ""
                    copy = (f'<button data-copy="{e(item["id"])}">Copy for chat</button>'
                            if item["status"] == "pending" else "")
                    body += f'<article><strong>{e(item["question"])}</strong><p>{e(status)}</p>{reply}{copy}</article>'
            body += '</section>'
        body += '</div>' + single_quality(run, ctx.get("quality_review"), ctx.get("model_supplement"))
        body += f'<footer>{e(run.get("source", "TinyTroupe simulation"))} · {e(run["started"])}</footer>'
    style = stylesheet(interviews=interactive)
    if run:
        style += (ASSETS / "cross-run.css").read_text(encoding="utf-8")
    script = '<script defer src="studio.js"></script><script defer src="interviews.js"></script>' if interactive else ""
    if interactive:
        script += '<script defer src="population.js"></script>'
    dock = interview_dock(ctx) if interactive else ""
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{e(title)} · TinyTroupe</title><style>{style}</style>{script}<main data-revision="{ctx["revision"]}" '
            f'data-study="{e(study_ref)}" data-chat="{e(chat)}" data-run="{e(run["id"]) if run else ""}">{body}</main>{dock}</html>')
