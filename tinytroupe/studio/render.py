"""Assemble the Studio page around the project’s selected components."""

from .components import StudyComponents, interview_dock, reading_band, report_header, stylesheet
from .evidence import checked_record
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
    run = checked_record(ctx["run"]) if ctx["run"] else None
    ctx = {**ctx, "run": run}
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
        body += ('<section><h2>Set the scene</h2><p>Try a recording first. Ask your assistant to open '
                 'Product brainstorming and trace a proposal to its speaker. No model account needed.</p>'
                 '<p>For a live pilot, review the program, participants, model routes and cost before you approve.</p></section>'
                 f'<section><h2>Study brief</h2><div class="brief">{e(ctx["brief"].partition(chr(10))[2].strip())}</div></section>')
    else:
        if run.get("evidence_issues"):
            body += ('<details class="run-note" open><summary>Some evidence could not be verified</summary>'
                     '<p>The original record is unchanged. Only findings that pass citation checks appear below.</p><ul>'
                     + "".join(f'<li>{e(issue)}</li>' for issue in run["evidence_issues"]) + '</ul></details>')
        if run.get("resumed_from"):
            body += (f'<p class="run-note"><strong>Continued from run {e(run["resumed_from"][:8])}.</strong> '
                     'Includes earlier evidence, not an independent sample.</p>')
        if run["status"] in {"partial", "failed"}:
            detail = ("The worker stopped. The recovery time is not the exact stop time."
                      if run.get("recovered") else "This study did not finish.")
            if interactive and ctx.get("continued_by"):
                detail += " This attempt has already been continued."
            elif interactive and ctx.get("resume_issue"):
                detail += " " + e(ctx["resume_issue"])
            elif interactive and run.get("checkpoint_sha256"):
                detail += (" Ask your assistant to check the saved checkpoint before resuming. "
                           "Work after that point may repeat and incur charges.")
            body += f'<p class="run-note"><strong>Run stopped.</strong> {detail}</p>'
            if interactive and ctx.get("continued_by"):
                body += _result_link(ctx["continued_by"])
        later = ctx.get("retrospective")
        if later is not None and "findings" in ctx["blocks"]:
            if not isinstance(later, dict) or not isinstance(later.get("findings"), list) or not later["findings"]:
                raise ValueError("A retrospective review needs a nonempty list of findings.")
            reviewed = checked_record({**run, "findings": later["findings"]}, strict=True)
            if not run["findings"]:
                # Only the reading view gets editorial findings, never the record or its quality assessment.
                ctx = {**ctx, "run": {**reviewed, "retrospective_only": True}}
        components = StudyComponents(ctx["run"], interactive=interactive)
        body += '<div id="study-findings">' + study_reader(ctx, components, interactive)
        if interactive:
            submit = f'Send to {e(chat)}' if chat else "Save request"
            note = (f'Sends the question to this {e(chat)} conversation. Its answer will appear here. '
                    'This does not start a simulation.' if chat else
                    'This view is not connected to chat. Save the question, then copy it into your conversation.')
            if run["kind"] == "recorded":
                note += " Recorded participants are read-only. Ask your assistant about the evidence instead."
            elif any(not p["eligible"] for p in ctx.get("interview_cast", [])):
                note += " Participants without a verified original model destination are read-only."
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
                    result = _result_link(item["result"]) if item.get("result") else ""
                    body += f'<article><strong>{e(item["question"])}</strong><p>{e(status)}</p>{reply}{copy}{result}</article>'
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


def _result_link(rid):
    """Open an existing attempt through the revision-checked run selector, never a new invocation."""
    return (f'<form class="choose-run"><input type="hidden" name="run_id" value="{e(rid)}">'
            f'<button>Open latest attempt · {e(rid[:8])}</button><p role="status"></p></form>')
