"""Editorial checks attached to a published result, not new simulation evidence."""

from tinytroupe.events import is_public_action, is_speech

from .theme import e
from .transcript import render_event


def checks_for(run, block):
    """Resolve a check to one finding; ambiguous or stale annotations must not be displayed."""
    resolved = []
    catalog = run.get("source_checks", {})
    if not isinstance(catalog, dict) or not isinstance(catalog.get(block, []), list):
        raise ValueError("Source checks must be lists keyed by report block.")
    for check in catalog.get(block, []):
        if not isinstance(check, dict) or not isinstance(check.get("finding"), str):
            raise ValueError("A source check must identify its published finding.")
        matches = [f for f in run["findings"] if f["title"] == check["finding"]]
        claim = check.get("claim")
        if len(matches) != 1 or not isinstance(claim, str) or not claim.strip():
            raise ValueError("A source check needs a claim and one matching published finding.")
        resolved.append((claim, matches[0]))
    return resolved


def annotated_text(text, checks):
    """Link exact phrases without changing a single character of the artifact."""
    spans = []
    for index, (claim, _) in enumerate(checks, 1):
        if text.count(claim) != 1:
            raise ValueError("A draft check must identify a unique verbatim phrase in the draft.")
        spans.append((text.index(claim), claim, index))
    parts, start = [], 0
    for offset, claim, index in sorted(spans):
        if offset < start:
            raise ValueError("Source check phrases must not overlap.")
        parts.extend((e(text[start:offset]), f'<a class="checked-phrase" href="#check-draft-{index}">{e(claim)}</a>'))
        start = offset + len(claim)
    return "".join(parts) + e(text[start:])


def check_notes(run, block, checks):
    """A self-contained margin note works in narrow canvases and script-free joint reports."""
    if not checks:
        return ""
    turns = {t["id"]: t for t in run["turns"]}
    notes = []
    for index, (claim, finding) in enumerate(checks, 1):
        citations = []
        for tid in [*finding.get("evidence", []), *finding.get("event_evidence", [])]:
            t = turns.get(tid)
            if not t:
                continue
            word = (is_speech(t) and tid in finding.get("evidence", []))
            if not word and not (is_public_action(t) and tid in finding.get("event_evidence", [])):
                continue
            citations.append(f'<details id="source-{block}-{index}-{e(tid)}"><summary>Read {e(t["speaker"])}’s {"words" if word else "action"}'
                             f'</summary>{render_event(t, scope=f"source-{block}-{index}")}</details>')
        notes.append(f'<li id="check-{block}-{index}" tabindex="-1"><q>{e(claim)}</q>'
                     f'<p>{e(finding["detail"])}</p>{"".join(citations)}</li>')
    title = "1 claim to verify" if len(checks) == 1 else f"{len(checks)} claims to verify"
    return f'<div class="source-checks"><h3>{title}</h3><ol>{"".join(notes)}</ol></div>'
