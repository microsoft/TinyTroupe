"""Read-only, run-aligned sections for a cross-run study."""

from collections import Counter, defaultdict
import re
from urllib.parse import urlsplit

from tinytroupe.events import is_speech

from .components import BLOCKS
from .distribution import pending_control, rating_samples
from .model_settings import model_panel, public_error
from .theme import e
from .transcript import render_event


def _mark(tone, label):
    """Pair every visual signal with text; no meaning depends on color or hover."""
    symbol = {"strong": "✓", "mixed": "◐", "concern": "!", "neutral": "—", "active": "▶"}[tone]
    return (f'<span class="signal {tone}"><i aria-hidden="true">{symbol}</i>'
            f'<span>{e(label)}</span></span>')


def _outcome(status):
    tone = {"completed": "strong", "partial": "mixed", "interrupted": "concern",
            "failed": "concern", "running": "active"}.get(status, "neutral")
    return _mark(tone, status.capitalize())


def _bar(value, maximum, label, *, tone="count"):
    """A zero-based visual on the row's shared scale, alongside its exact printed value."""
    width = 100 * value / maximum if maximum else 0
    return (f'<div class="compare-value">{e(label)}</div><div class="compare-track {tone}" aria-hidden="true">'
            f'<i style="width:{width:.4f}%"></i></div>')


def matrix(runs, caption, rows, *, compact=False, editorial=()):
    """Keep the comparison axis fixed, including on a horizontally scrollable phone screen."""
    heads = "".join(f'<th scope="col"><small>Run {r["number"]}</small>{e(r["identity"])}</th>'
                    for r in runs.values())
    missing = _mark("neutral", "Not assessed")
    def group(items, heading=""):
        section = f'<tr><th scope="rowgroup" colspan="{len(runs)+1}">{e(heading)}</th></tr>' if heading else ""
        return ("<tbody>" + section + "".join(f'<tr><th scope="row">{e(label)}</th>' +
                "".join(f'<td>{cells.get(rid, missing)}</td>' for rid in runs) + '</tr>'
                for label, cells in items) + "</tbody>")
    body = group(rows, "Recorded measures & outcomes" if editorial else "")
    if editorial:
        body += group(editorial, "Editorial assessment · see Realism for evidence")
    cls = "cross-matrix score-matrix" if compact else "cross-matrix"
    return (f'<div class="cross-scroll" role="region" aria-label="{e(caption)}" tabindex="0">'
            f'<table class="{cls}" style="--run-columns:{len(runs)}"><caption>{e(caption)}</caption>'
            f'<thead><tr><th scope="col">Aspect</th>{heads}</tr></thead>{body}</table></div>')


def sampling(runs, note):
    """Compare published quotas within runs; never treat repeated casts as pooled respondents."""
    samples = {rid: r["sample"] for rid, r in runs.items() if "population" in r["visible"] and r.get("sample")}
    if not samples:
        return ""
    plans, observed = {}, {}
    for rid, s in samples.items():
        plans[rid] = Counter()
        for p in s.get("plan", []):
            plans[rid][p["group"]] += p["count"]
        observed[rid] = Counter(m.get("group") or "Unspecified" for m in s.get("members", []))
    groups = dict.fromkeys(g for counts in [*plans.values(), *observed.values()] for g in counts)
    def quota(actual, target):
        if target is None:
            return f'{actual} / —'
        return _mark("strong" if actual == target else "mixed", f'{actual} / {target}')
    rows = [("All profiles", {rid: quota(sum(observed[rid].values()), s.get("target"))
                              for rid, s in samples.items()})]
    rows += [(g, {rid: quota(observed[rid][g], plans[rid].get(g)) for rid in samples
                  if g in plans[rid] or g in observed[rid]}) for g in groups]
    methods = "".join(f'<details><summary>Run {runs[rid]["number"]} · sampling record</summary>'
                      f'<p>{e(s.get("frame", ""))}</p><p>{e(s.get("method", ""))}</p>'
                      + ('<ol class="sample-plan">' +
                         "".join(f'<li><b>{e(p["count"])}</b> {e(p["label"])}</li>' for p in s["plan"]) + '</ol>'
                         if s.get("plan") else "") + '</details>' for rid, s in samples.items())
    return ('<h2>Who was sampled?</h2>' + (f'<p>{e(note)}</p>' if note else
            '<p>Read each sample against its own plan. Matching quota counts need not mean matching people.</p>')
            + matrix(runs, "Generated / planned profiles · ✓ on target, ◐ off target", rows) + methods)


def source_blocks(runs, names, *, exclude=(), section="joint"):
    """Show identical material once with attribution; scope the original block’s local anchors."""
    sections = []
    for name in names:
        grouped = defaultdict(list)
        for r in runs.values():
            if (r["id"], name) not in exclude and name in r["visible"] and BLOCKS[name].ready(r):
                # Identical-looking results for different materials are still separate observations.
                identity = r["id"] if name in ("comparison", "ranking") else None
                grouped[identity, BLOCKS[name].content(name, r, False)].append(r["number"])
        for (_, fragment), numbers in grouped.items():
            scope = f"{section}-{name}-{numbers[0]}-"
            fragment = re.sub(r' (id="|href="#)', lambda m: m[0] + scope, fragment)
            sources = ", ".join(map(str, numbers))
            sections.append(f'<div class="cross-material"><small>Source: run{"s" if len(numbers)>1 else ""} '
                            f'{sources}</small>{fragment}</div>')
    return "".join(sections)


def reference_result(run, *, compact=False):
    if not run.get("rating_control"):
        return _mark("neutral", "No control" if compact else "No rating control recorded")
    if pending_control(run):
        return _mark("neutral", "Comparison incomplete" if compact else "Counts for both groups were not recorded")
    sim, control, _, a, b = rating_samples(run)
    if not sum(a) or not sum(b):
        return _mark("neutral", "Insufficient ratings" if compact else f'{control} · insufficient valid ratings')
    gap = sum(abs(x / sum(a) - y / sum(b)) for x, y in zip(a, b)) / 2
    visual = _bar(gap, 1, f'{gap:.1%}' if compact else f'{gap:.1%} distribution mismatch', tone="mismatch")
    return visual if compact else (visual + f'<p>{e(sim)}: {sum(a)} valid · '
            f'{e(control)}: {sum(b)} valid. Total variation; zero is an exact distribution match.</p>')


def _realism(runs, review, reference):
    assessment = (review or {}).get("realism")
    rows, summary_rows = [], []
    if assessment is not None:
        if not isinstance(assessment, dict) or not isinstance(assessment.get("summary"), str):
            raise ValueError("A realism review needs an editorial summary.")
        criteria = assessment.get("criteria")
        if not isinstance(criteria, list) or not criteria:
            raise ValueError("Supply at least one realism criterion.")
        for i, criterion in enumerate(criteria):
            if not isinstance(criterion, dict) or not isinstance(criterion.get("aspect"), str):
                raise ValueError("Name each realism criterion.")
            cells = criterion.get("cells")
            if not isinstance(cells, dict) or not cells.keys() <= review["runs"].keys():
                raise ValueError("Realism evidence must belong to reviewed runs.")
            readings, marks = {}, {}
            for rid, cell in cells.items():
                if not isinstance(cell, dict) or not all(isinstance(cell.get(k), str) and cell[k].strip()
                                                        for k in ("judgment", "reason")):
                    raise ValueError("A realism cell needs a judgment and its reason.")
                turn_ids = cell.get("turns", [])
                if not isinstance(turn_ids, list) or not all(isinstance(t, str) for t in turn_ids):
                    raise ValueError("List the public turn IDs supporting the realism judgment.")
                spoken = {t["id"]: t for t in runs[rid]["turns"] if is_speech(t)}
                if any(t not in spoken for t in turn_ids) or len(set(turn_ids)) != len(turn_ids):
                    raise ValueError("Cite distinct public spoken turns from this run.")
                sources = "".join(render_event(spoken[t], scope=f"realism-{i}-{rid}") for t in turn_ids)
                rating = cell.get("rating")
                if "rating" in cell:
                    if rating not in ("strong", "mixed", "concern"):
                        raise ValueError("Use strong, mixed or concern for an editorial rating, or omit it.")
                    marks[rid] = _mark(rating, rating.capitalize())
                else:
                    marks[rid] = _mark("neutral", "Not rated")
                readings[rid] = ((marks[rid] + '<br>' if rating else '') + f'<b>{e(cell["judgment"])}</b><p>{e(cell["reason"])}</p>'
                                 + (f'<details><summary>Read evidence ({len(turn_ids)})</summary>{sources}</details>'
                                    if sources else ""))
            rows.append((criterion["aspect"], readings))
            if any("rating" in cell for cell in cells.values()):
                summary_rows.append((criterion["aspect"], marks))
    if not assessment and not any(r.get("rating_control") for r in runs.values()):
        return "", []
    rows.append(("Agreement with a reference", reference))
    lead = assessment["summary"] if assessment else "Compare each simulated distribution with its own named control."
    context = ""
    if assessment and "context" in assessment:
        source = assessment["context"]
        if not isinstance(source, dict) or not all(isinstance(source.get(k), str) for k in ("label", "url", "scope")):
            raise ValueError("Identify the realism reference and the scope of the comparison.")
        url = urlsplit(source["url"])
        if url.scheme != "https" or not url.hostname:
            raise ValueError("Use an HTTPS reference for realism context.")
        context = (f'<aside class="limits"><b>External context</b> <a href="{e(source["url"])}" '
                   f'rel="noreferrer">{e(source["label"])}</a>. {e(source["scope"])}</aside>')
    return ('<h2>How realistic were the results?</h2>' + f'<p>{e(lead)}</p>'
            + matrix(runs, "Plausibility and external agreement", rows) + context), summary_rows


def diagnostic_sections(runs, review):
    """Keep observed counts, editorial realism judgments and execution provenance separate."""
    reference = {rid: reference_result(r) for rid, r in runs.items()}
    realism, editorial = _realism(runs, review, reference)
    entries = review["runs"] if review else {}
    measure = review.get("measure") if review else None
    score = []
    if measure:
        score.append((measure["label"], {rid: _bar(*v["result"], " / ".join(map(str, v["result"])), tone="coverage")
                                         for rid, v in entries.items() if v.get("result")}))
    speakers = {rid: len({t["speaker"] for t in r["turns"] if is_speech(t) and t.get("text", "").strip()})
                for rid, r in runs.items()}
    score.append(("Public speakers", {rid: _bar(n, max(speakers.values()), n) for rid, n in speakers.items()}))
    score.append(("Run outcome", {rid: _outcome(r["status"]) for rid, r in runs.items()}))
    score.append(("Control mismatch · lower is closer", {rid: reference_result(r, compact=True) for rid, r in runs.items()}))
    lead = review["diagnosis"] if review else "Compare saved results, not model reputations. Volume and completion do not establish quality."
    overview = ('<h2>How the runs differed</h2>'
                + matrix(runs, "Run scorecard", score, compact=True, editorial=editorial)
                + f'<p>{e(lead)}</p>' + (f'<p class="note">{e(measure["rule"])}</p>' if measure else ""))
    if entries:
        overview += ('<details><summary>Read the notes for each run</summary>'
                     + matrix(runs, "What changed the reading", [("Diagnostic note", {rid: e(v["note"]) for rid, v in entries.items()})])
                     + '</details>')
    originals = source_blocks(runs, ("ranking", "comparison"), section="diagnostic")
    if originals:
        overview += '<details><summary>Inspect original run distributions</summary>' + originals + '</details>'
    if not realism:
        overview += '<aside class="limits"><b>Realism not assessed.</b> No plausibility review or matched rating control was published.</aside>'
    if review:
        overview += f'<div class="study-takeaway"><h3>What would settle the comparison?</h3><p>{e(review["next_test"])}</p></div>'
    first = next(iter(runs.values()))
    def execution(run):
        stages = [f'<div class="stage-reading">{_outcome(s["status"])}<br>{e(s.get("label", s["id"]))}</div>'
                  for s in run.get("steps", [])]
        return ("".join(stages) or _outcome(run["status"])) + (f'<p>{e(public_error(run["error"]))}</p>' if run.get("error") else "")
    def fingerprint(run, key):
        if first.get(key) is None or run.get(key) is None:
            return "Not recorded"
        return "Reference" if run is first else "Matches Run 1" if run[key] == first[key] else "Differs from Run 1"
    rows = [
        ("Source", {rid: e(r.get("source") or "Not recorded") for rid, r in runs.items()}),
        ("Study question", {rid: e(r["question"]) for rid, r in runs.items()}),
        ("Stages", {rid: execution(r) for rid, r in runs.items()}),
        ("Study program", {rid: fingerprint(r, "program_sha256") for rid, r in runs.items()}),
        ("Input files", {rid: fingerprint(r, "inputs_sha256") for rid, r in runs.items()}),
        ("Model settings", {rid: model_panel(r, details_id=f"model-{rid}") for rid, r in runs.items()})]
    return {"Scorecard": overview, **({"Realism": realism} if realism else {}),
            "Execution": '<h2>What ran, and under what conditions?</h2>' + matrix(runs, "Execution records", rows)}
