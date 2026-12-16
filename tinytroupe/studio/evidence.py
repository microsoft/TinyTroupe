"""One citation contract for live studies and non-destructive reads of saved studies."""

from collections import Counter

from tinytroupe.events import is_public_action, is_speech


def emphasis_spans(text, phrases):
    """Locate non-overlapping highlights without changing the source quotation."""
    if not isinstance(phrases, list):
        raise ValueError("Excerpt emphasis must be a list of phrases.")
    spans = []
    start = 0
    for phrase in phrases:
        offset = text.find(phrase, start) if isinstance(phrase, str) and phrase.strip() else -1
        if offset < 0:
            raise ValueError("Each emphasis phrase must occur verbatim in the excerpt, in reading order.")
        start = offset + len(phrase)
        spans.append((offset, start))
    return spans


def _references(finding, key):
    """Reject malformed reference collections rather than treating strings as lists."""
    refs = finding.get(key, [])
    if not isinstance(refs, list) or not all(isinstance(t, str) and t for t in refs):
        raise ValueError("Evidence must be a list of turn IDs.")
    return set(refs)


def check_citations(finding, turns):
    """Check one interpretation against the unambiguous public events."""
    refs = _references(finding, "evidence")
    if refs - turns.keys():
        raise ValueError("A finding references an unknown turn.")
    excerpts = finding.get("excerpts", {})
    if (not isinstance(excerpts, dict) or excerpts.keys() - refs
            or any(not is_speech(turns[tid]) for tid in refs)):
        raise ValueError("A quotation must reference a spoken action, not a stimulus or stage event.")
    emphasis = finding.get("excerpt_emphasis", {})
    if not isinstance(emphasis, dict) or emphasis.keys() - excerpts.keys():
        raise ValueError("Excerpt emphasis must refer to this finding’s quoted excerpts.")
    for tid, quote in excerpts.items():
        text = turns[tid].get("text")
        if not isinstance(quote, str) or not quote.strip() or not isinstance(text, str) or quote not in text:
            raise ValueError("Finding excerpt must occur verbatim in a cited spoken turn.")
        emphasis_spans(quote, emphasis.get(tid, []))
    if any(tid not in turns or not is_public_action(turns[tid]) for tid in _references(finding, "event_evidence")):
        raise ValueError("Action evidence must reference a recorded public action.")


def checked_record(run, *, strict=False):
    """Fail on invalid publication, or project only valid findings without rewriting a historical run."""
    counts = Counter(t["id"] for t in run["turns"])
    turns = {t["id"]: t for t in run["turns"] if counts[t["id"]] == 1}
    problems = []
    if len(turns) != len(run["turns"]):
        if strict:
            raise ValueError("Turn IDs must be unique.")
        problems.append("Events with duplicate turn IDs were excluded.")
    valid = []
    findings = run.get("findings", [])
    if not isinstance(findings, list):
        if strict:
            raise ValueError("Findings must be a list.")
        problems.append("Malformed findings excluded: expected a list.")
        findings = []
    for index, finding in enumerate(findings, 1):
        try:
            if not isinstance(finding, dict) or not all(isinstance(finding.get(k), str) and finding[k].strip()
                                                       for k in ("title", "detail")):
                raise ValueError("A finding needs a title and detail.")
            check_citations(finding, turns)
        except ValueError as exc:
            if strict:
                raise
            problems.append(f"Finding {index} excluded: {exc}")
        else:
            valid.append(finding)
    if not problems:
        return run
    result = dict(run, turns=list(turns.values()), findings=valid, evidence_issues=problems)
    if run.get("source_checks"):
        titles = {f["title"] for f in valid}
        result["source_checks"] = {block: [c for c in checks if c["finding"] in titles]
                                   for block, checks in run["source_checks"].items()}
    return result
