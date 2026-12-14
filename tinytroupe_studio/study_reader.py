"""Compose a study's reading views from its selected report blocks."""

from .components import BLOCKS
from .model_settings import public_error
from .overview import finding_highlights, highlight, spread, voice
from .theme import e


def procedure(run):
    """Describe documented steps, never manufacture a timeline for a replay."""
    steps = run.get("procedure_steps", [])
    if not steps:
        return ""
    items = "".join(f'<li><strong>{e(s["title"])}</strong><p>{e(s["detail"])}</p>'
                    f'<small>{e(s.get("source", ""))}</small></li>' for s in steps)
    return f'<div class="study-method"><h2>How we got here</h2><ol>{items}</ol></div>'


def takeaway(run, ready):
    """Lead with a result from the selected components, not the first event in a transcript."""
    if "findings" in ready and run["findings"]:
        finding = run["findings"][0]
        title, detail = e(finding["title"]), e(finding["detail"])
    else:
        title = "Study in progress" if run["status"] == "running" else "Study record"
        detail = ("No headline result has been published yet." if run["status"] == "running"
                  else "The selected sections contain the available evidence; no headline result was supplied.")
    return f'<div class="study-takeaway"><h2>{title}</h2><p>{detail}</p></div>'


def study_reader(ctx, components, interactive):
    run, blocks = ctx["run"], ctx["blocks"]
    ready = {b for b in blocks if BLOCKS[b].ready(run)}
    limits = f'<aside class="limits"><b>Reading this study</b> {e(run["limitations"])}</aside>'
    alert = (f'<p role="alert">Run interrupted: {e(public_error(run["error"]))}. Inspect the saved results before retrying.</p>'
             if run.get("error") else "")
    sources = components.sources() if "findings" in ready and "conversation" not in ready else ""
    rows = [[b for b in row if b in ready] for row in ctx["rows"]]
    sections = []
    roster = ""
    for row in filter(None, rows):
        contents = "".join(components.block(b) for b in row)
        if interactive and row == ["cast"]:
            roster = contents
            continue
        if len(row) > 1:
            contents = f'<div class="block-row">{contents}</div>'
        if interactive and row == ["conversation"] and "findings" in ready:
            contents = (f'<details id="study-transcript"><summary>Read the conversation · {len(run["turns"])} '
                        f'recorded events</summary>{contents}</details>')
        sections.append((BLOCKS[row[0]].tab, contents + (sources if "findings" in row else "")))
    method = procedure(run)
    already_in_overview = {b for row in rows if row and BLOCKS[row[0]].tab == "Overview" for b in row}
    measured = "".join(html for tab, html in sections if tab == "Overview")
    has_result = bool(already_in_overview - {"cast"})
    lead = measured or takeaway(run, ready)
    digest = ""
    if "findings" in ready and "findings" not in already_in_overview:
        later = ctx.get("retrospective")
        if later is not None and (not isinstance(later, dict) or not isinstance(later.get("findings"), list)
                                  or not later["findings"]):
            raise ValueError("A retrospective review needs a nonempty list of findings.")
        findings = later["findings"] if later else run["findings"]
        if later and findings and not measured:
            lead = (f'<div class="study-takeaway"><h2>What the saved answers show</h2><p>{e(findings[0]["detail"])}</p>'
                    '<small>Retrospective reading of the partial run, not its original synthesis.</small></div>')
        more = '<a href="#study-insights">Explore insights →</a>' if interactive and any(
            tab == "Insights" for tab, _ in sections) else ""
        items = finding_highlights(run, findings, limit=1 if has_result else 3, start=0 if has_result else 1)
        if not items and not has_result and findings and findings[0].get("excerpts"):
            tid, text = next(iter(findings[0]["excerpts"].items()))
            items = [highlight("In their words", evidence=voice(run, tid, text, 0))]
        digest = spread(items, more, title="From the retrospective review" if later else "Findings in focus")
    sample = run.get("sample") or {}
    if "population" in ready and "population" not in already_in_overview and sample.get("frame"):
        link = '<a href="#study-sampling">Explore sampling →</a>' if interactive and any(
            tab == "Sampling" for tab, _ in sections) else ""
        count = len(sample.get("members", []))
        digest += (f'<aside class="overview-sample"><strong>Who took part</strong>'
                   f'<span>{e(sample["frame"])} · {count} published profiles</span>{link}</aside>')
    if not interactive:
        links = "".join(f'<a href="#block-{b}">{e(BLOCKS[b].label)}</a>' for b in blocks if b in ready)
        first = sections[0][1] if sections else ""
        opening = first + digest if sections and sections[0][0] == "Overview" else (
            (lead if not measured and digest else "") + digest + first)
        return (f'<nav aria-label="Study sections">{links}</nav>{alert}' + opening + limits + method
                + "".join(html for _, html in sections[1:]))

    overview = components.progress() + alert + lead + digest + limits + method
    if not method and not run.get("steps") and run.get("source"):
        overview += f'<div class="study-method"><h2>Source record</h2><p>{e(run["source"])}</p></div>'
    pages = {"Overview": [overview, roster]}
    for tab, html in sections:
        if tab != "Overview":
            pages.setdefault(tab, []).append(html)
    if len(pages) == 1:
        return (components.participants() +
                f'<div class="study-page" id="study-overview">{overview}{roster}</div>')
    order = [label for label in ("Overview", "Sampling", "Materials", "Insights") if label in pages]
    links = "".join(f'<a id="read-{t.lower()}" data-study-tab href="#study-{t.lower()}">{t}</a>' for t in order)
    panels = "".join(f'<div class="study-page" id="study-{t.lower()}" aria-labelledby="read-{t.lower()}">'
                     f'{"".join(parts)}</div>' for t, parts in pages.items())
    return (f'<nav class="study-nav" aria-label="Study views"><div class="study-tabs">{links}</div>'
            f'{components.participants()}</nav>{panels}')
