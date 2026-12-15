"""Small evidence spreads for the overview of a single run or a joint reading."""

from tinytroupe.events import is_speech

from .theme import e
from .transcript import render_event


def voice(run, tid, excerpt, slot, *, byline=""):
    """Make the cited public turn inspectable in place, including without scripts."""
    turn = next((t for t in run["turns"] if t["id"] == tid and is_speech(t)), None)
    if not turn or not isinstance(excerpt, str) or not excerpt.strip() or excerpt not in turn["text"]:
        raise ValueError("An overview quotation must occur verbatim in its run’s public spoken turn.")
    sample = run.get("sample") or {}
    matches = [m.get("outcome") for m in sample.get("members", []) if m["name"] == turn["speaker"]]
    choice = (f'<small>{e(sample.get("outcome_label", "Recorded outcome"))}: <b>{e(matches[0])}</b></small>'
              if len(matches) == 1 and matches[0] not in (None, "") else "")
    return (f'<figure><blockquote>“{e(excerpt)}”</blockquote><figcaption>{e(turn["speaker"])}'
            f'{f" · {e(byline)}" if byline else ""}{choice}</figcaption></figure>'
            f'<details><summary>Read source turn</summary>{render_event(turn, scope=f"overview-{slot}")}</details>')


def highlight(title, detail="", evidence=""):
    """Pair the editorial observation with its evidence rather than cloning a whole tab."""
    return (f'<div class="overview-item"><div><h3>{e(title)}</h3>'
            f'{f"<p>{e(detail)}</p>" if detail else ""}</div>'
            f'{f"<div class=overview-voice>{evidence}</div>" if evidence else ""}</div>')


def spread(items, more="", *, title="Findings in focus"):
    if not items:
        return ""
    return (f'<div class="overview-spread"><div class="overview-heading"><h2>{e(title)}</h2>{more}</div>'
            + "".join(items) + '</div>')


def finding_highlights(run, findings, *, limit, start=0):
    """Preview distinct published findings in editorial order; don't invent excerpts."""
    items = []
    seen = set()
    for finding in findings[start:]:
        title = finding["title"]
        if title in seen:
            continue
        seen.add(title)
        excerpt = next(iter(finding.get("excerpts", {}).items()), None)
        example = ""
        if excerpt:
            tid, text = excerpt
            if tid not in finding.get("evidence", []):
                raise ValueError("An overview excerpt must cite the finding’s evidence.")
            example = voice(run, tid, text, len(items))
        detail = finding.get("overview") or (finding["detail"] if not example or len(finding["detail"]) <= 280 else "")
        items.append(highlight(title, detail, example))
        if len(items) == limit:
            break
    return items
