"""Interpret one run's evidence without inferring quality from model identity."""

from tinytroupe.events import is_public_action, is_speech

from .cross_sections import reference_result
from .distribution import choice_coverage
from .theme import e
from .model_settings import model_panel, public_error
from .transcript import render_event


def _assessed(run, review):
    if not isinstance(review, dict) or not all(isinstance(review.get(k), str) and review[k].strip()
                                              for k in ("summary", "source")):
        raise ValueError("A quality review needs a summary and its source.")
    criteria = review.get("criteria")
    if not isinstance(criteria, list) or not criteria:
        raise ValueError("Supply at least one quality criterion.")
    parts = []
    spoken = {t["id"]: t for t in run["turns"] if is_speech(t)}
    for index, c in enumerate(criteria):
        if not isinstance(c, dict) or not all(isinstance(c.get(k), str) and c[k].strip()
                                              for k in ("aspect", "judgment", "reason")):
            raise ValueError("Each quality criterion needs an aspect, judgment and reason.")
        ids = c.get("turns", [])
        if not isinstance(ids, list) or not all(isinstance(i, str) and i in spoken for i in ids) or len(ids) != len(set(ids)):
            raise ValueError("Quality evidence must cite distinct public spoken turns in this run.")
        evidence = "".join(render_event(spoken[i], scope=f'quality-{index}') for i in ids)
        parts.append(f'<div><dt>{e(c["aspect"])}</dt><dd><strong>{e(c["judgment"])}</strong>'
                     f'<p>{e(c["reason"])}</p>'
                     + (f'<details><summary>Read cited evidence ({len(ids)})</summary>{evidence}</details>' if ids else "")
                     + '</dd></div>')
    return (f'<h2>How well did this run answer the question?</h2><p>{e(review["summary"])}</p>'
            f'<dl class="quality-grid">{"".join(parts)}</dl><small>Editorial assessment · {e(review["source"])}</small>')


def single_quality(run, review=None, model_supplement=None):
    """Execution, coverage and reference agreement can be checked without an editorial review."""
    checks = []
    spoken = {t["id"]: t for t in run.get("turns", []) if is_speech(t) and t.get("text", "").strip()}
    findings = run.get("findings", [])
    if run.get("rating_control"):
        checks.append(("Agreement with the control", reference_result(run)))
    elif run.get("rank_comparison"):
        checks.append(("Rank comparison", "First-place or shortlist shares measure placement; Borda points use the whole "
                       "order. Read each group against its own denominator in the rank comparison. Agreement on one "
                       "measure does not establish agreement on the other."))
    else:
        checks.append(("Agreement with a reference", "No matched rating control recorded. "
                       "A plausible answer is not a measured match to real behavior."))
    for name, n in (run.get("denominators") or {}).items():
        single_choice = (run.get("choice_question") or run.get("rating_control")
                         or (name == "Simulated" and "ranking" in run.get("default_blocks", [])))
        if single_choice and name in run.get("comparison", {}):
            choice_coverage(run, name, run["comparison"][name])
        if n.get("asked") is not None and n.get("answered") is not None:
            checks.append((f"Response coverage · {name}", f'<b>{e(n["answered"])} of {e(n["asked"])} answered.</b> '
                           'Coverage does not establish that the response was in role or accurate.'))
        elif single_choice and n.get("answered") is not None:
            checks.append((f"Response coverage · {name}", f'{e(n["answered"])} valid; total asked and missing unknown.'))
    if spoken or findings:
        linked = sum(any(t in spoken for t in f.get("evidence", [])) for f in findings)
        actions = {t["id"] for t in run["turns"] if is_public_action(t)}
        linked_actions = sum(any(t in actions for t in f.get("event_evidence", [])) for f in findings)
        checks.append(("Traceability", f'{len(spoken)} public spoken turns from {len({t["speaker"] for t in spoken.values()})} '
                       f'speakers. {linked} of {len(findings)} published findings link to public speech. '
                       + (f'{linked_actions} link to recorded public actions. ' if linked_actions else '') +
                       'A citation lets you inspect an interpretation; it does not confirm it.'))
    sample = run.get("sample") or {}
    if sample.get("target") is not None:
        checks.append(("Sample coverage", f'{len(sample.get("members", []))} published profiles against a target of '
                       f'{e(sample["target"])}. Filling the sample does not make it representative.'))
    stopped = [s.get("label", "Unnamed stage") for s in run.get("steps", []) if s["status"] in ("failed", "interrupted")]
    state = "Recorded excerpt" if run.get("kind") == "recorded" else "Simulation"
    checks.append(("Execution", f'{state} · <b>{e(run["status"])}</b>. '
                   + (f'Interrupted stage: {e(", ".join(stopped))}. ' if stopped else "")
                   + (f'Recorded error: {e(public_error(run["error"]))}.' if run.get("error") else
                      'This is a record of the procedure, not a realism score.')))
    lead = (_assessed(run, review) if review is not None else
            '<h2>What can this run establish?</h2><p>These checks use the saved run. '
            'No separate editorial judgment of realism is recorded.</p>')
    rows = "".join(f'<div><dt>{e(name)}</dt><dd>{value}</dd></div>' for name, value in checks)
    return (f'<section id="simulation-quality" aria-label="Simulation quality">{lead}'
            f'<h3>Run settings</h3>{model_panel(run, model_supplement, details_id="quality-model-details")}'
            f'<h3>Evidence checks</h3><dl class="quality-grid">{rows}</dl>'
            f'<aside class="limits"><b>Study limits</b> {e(run.get("limitations", ""))}</aside></section>')
