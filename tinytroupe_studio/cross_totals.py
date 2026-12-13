"""Pool comparable published observations, not rendered charts or run averages."""

from collections import Counter, defaultdict

from tinytroupe_events import is_speech

from .charts import ad_results
from .distribution import rating_comparison
from .theme import e


def _ballots(run, recovered, scale):
    """Count one attributed ballot per slot, including explicitly reviewed recoveries."""
    speech = {t["id"]: t for t in run.get("turns", []) if is_speech(t)}
    additions = {b["turn"]: b for b in recovered}
    if len(additions) != len(recovered):
        raise ValueError("Duplicate recovered ballot citation.")
    original, extra = Counter(), Counter()
    for slot in run.get("fieldwork", []):
        ballot = slot.get("ballot")
        reviews = [additions.pop(t) for t in slot.get("turns", []) if t in additions]
        if len(reviews) + bool(ballot) > 1:
            raise ValueError("A slot cannot contribute two ratings to the aggregate.")
        for b in ([ballot] if ballot else reviews):
            turn = speech.get(b["turn"])
            if (not turn or b["turn"] not in slot.get("turns", []) or turn["speaker"] != slot.get("name")
                    or not b.get("quote") or b["quote"] not in turn["text"] or b["score"] not in scale):
                raise ValueError("A pooled ballot must cite its own speaker, public turn, exact quote and scale.")
            (original if ballot else extra)[b["score"]] += 1
    if additions:
        raise ValueError("A recovered ballot must belong to a recorded interview slot.")
    return original, extra


def pooled_results(runs, review=None):
    """Render separate pools per question, response scale and set of alternatives."""
    groups = defaultdict(list)
    for run in runs.values():
        if run.get("status") != "running":
            groups[run["question"]].append(run)
    parts = []
    for question, records in groups.items():
        scales = set()
        for r in records:
            comp = r.get("comparison", {})
            control = r.get("rating_control")
            if control in comp and len(comp) == 2:
                sim = next(k for k in comp if k != control)
                if comp[sim].keys() == comp[control].keys():
                    scales.add((sim, control, tuple(sorted(comp[sim], key=int))))
        for sim, control, scale in sorted(scales):
            total, references, notes, seen = Counter(), set(), [], {}
            recovered_count = 0
            for r in records:
                comp = r.get("comparison", {})
                if comp and (set(comp) != {sim, control} or set(comp[sim]) != set(scale)
                             or set(comp[control]) != set(scale) or r.get("rating_control", control) != control):
                    continue
                if not comp and len(scales) != 1:
                    continue  # Without a declared scale this record cannot identify its pool.
                added = (review or {}).get("runs", {}).get(r["id"], {}).get("recovered_ballots", [])
                original, extra = _ballots(r, added, scale)
                if comp:
                    if any(type(n) is not int or n < 0 for counts in comp.values() for n in counts.values()):
                        raise ValueError("Pooled counts must be nonnegative integers.")
                    if original and original != Counter(comp[sim]):
                        raise ValueError("Published counts and recorded ballots disagree.")
                    original = Counter(comp[sim])
                    references.add(tuple(comp[control][k] for k in scale))
                label = f'Run {r["number"]}'
                source = r.get("source") if r.get("kind") == "recorded" else None
                if source and source in seen:
                    number, counts = seen[source]
                    if counts != original:
                        raise ValueError("Replays of one source disagree on the published counts.")
                    note = f"Replay of run {number}; not counted again."
                else:
                    if source:
                        seen[source] = r["number"], original
                    total.update(original)
                    total.update(extra)
                    recovered_count += sum(extra.values())
                    note = f"{sum(original.values())} original" + (f" + {sum(extra.values())} recovered" if extra else "")
                notes.append(f'<li><b>{label}</b> · {e(note)}</li>')
            if not sum(total.values()):
                continue
            name = "Pooled simulated responses"
            counts = {k: total[k] for k in scale}
            n = sum(counts.values())
            lead = (f'{n} responses: {n - recovered_count} original ballots'
                    + (f' and {recovered_count} recovered from cited public answers' if recovered_count else '')
                    + '. Each response has equal weight. Replays add no new responses.')
            if len(references) == 1 and sum(next(iter(references))):
                ref = dict(zip(scale, next(iter(references))))
                chart = rating_comparison(dict(comparison={name: counts, control: ref}, rating_control=control,
                    comparison_title="Pooled rating distribution", comparison_summary=lead,
                    comparison_caption=question + " · Reference distribution shown once."))
                chart = chart.replace(' id="full-distribution"', '')
            else:
                rows = "".join(f'<tr><th scope="row">{e(k)}</th><td>{v} ({100*v/n:.1f}%)</td></tr>'
                               for k, v in counts.items())
                chart = (f'<h2>Pooled rating distribution</h2><p>{e(question)}</p><p>{e(lead)}</p>'
                         f'<table><caption>No common reference distribution</caption><thead><tr><th>Rating</th>'
                         f'<th>{name}</th></tr></thead><tbody>{rows}</tbody></table>')
            parts.append('<div class="cross-material pooled-results">' + chart +
                         '<details><summary>How the runs contributed</summary><ul>' + "".join(notes) +
                         '</ul></details></div>')
        alternatives = defaultdict(list)
        for r in records:
            votes = r.get("comparison", {}).get("Simulated")
            if votes and "ranking" in r.get("default_blocks", r.get("visible", ())):
                labels = r.get("choice_labels", {})
                key = tuple(sorted((k, labels.get(k, f"Ad {k}")) for k in votes))
                alternatives[key].append(r)
        for choices, records_with_votes in alternatives.items():
            votes, seen = Counter(), {}
            for r in records_with_votes:
                counts = r["comparison"]["Simulated"]
                if any(type(v) is not int or v < 0 for v in counts.values()):
                    raise ValueError("Pooled first choices must be nonnegative integers.")
                source = r.get("source") if r.get("kind") == "recorded" else None
                if source and source in seen:
                    if seen[source] != counts:
                        raise ValueError("Replays of one source disagree on first choices.")
                    continue
                if source:
                    seen[source] = counts
                votes.update(counts)
            chart = ad_results(dict(comparison={"Simulated": votes}, choice_labels=dict(choices), status="completed"))
            parts.append(f'<div class="cross-material pooled-results"><h2>Pooled first choices</h2>'
                         f'<p>{e(question)} · Each recorded vote counts once.</p>{chart}</div>')
    return "".join(parts)
