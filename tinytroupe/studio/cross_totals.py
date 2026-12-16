"""Pool comparable published observations, not rendered charts or run averages."""

from collections import Counter, defaultdict
import json
import re

from tinytroupe.events import is_speech

from .charts import ad_results
from .distribution import choice_coverage, pending_control, rating_comparison, rating_samples
from .theme import e


def _ballots(run, recovered, scale):
    """Count one attributed ballot per slot, including explicitly reviewed recoveries."""
    speech = {t["id"]: t for t in run.get("turns", []) if is_speech(t)}
    additions = {b["turn"]: b for b in recovered}
    if len(additions) != len(recovered):
        raise ValueError("Duplicate recovered ballot citation.")
    original, extra = Counter(), Counter()
    cited = set()
    for slot in run.get("fieldwork", []):
        ballot = slot.get("ballot")
        reviews = [additions.pop(t) for t in slot.get("turns", []) if t in additions]
        if len(reviews) + bool(ballot) > 1:
            raise ValueError("A slot cannot contribute two ratings to the aggregate.")
        for b in ([ballot] if ballot else reviews):
            turn = speech.get(b["turn"])
            if b["turn"] in cited:
                raise ValueError("A ballot turn cannot count for more than one interview slot.")
            if (not turn or b["turn"] not in slot.get("turns", []) or turn["speaker"] != slot.get("name")
                    or not b.get("quote") or b["quote"] not in turn["text"] or b["score"] not in scale):
                raise ValueError("A pooled ballot must cite its own speaker, public turn, exact quote and scale.")
            (original if ballot else extra)[b["score"]] += 1
            cited.add(b["turn"])
    if additions:
        raise ValueError("A recovered ballot must belong to a recorded interview slot.")
    return original, extra


def _replay_source(run):
    """A second Git revision containing the same notebook blob is not a second observation."""
    source = run.get("source") if run.get("kind") == "recorded" else None
    return re.sub(r"(\bGit blob [0-9a-f]{40,64}) at revision [0-9a-f]{40,64}\b", r"\1", source) if source else None


def _materials(run, keys=()):
    stimuli = run.get("stimuli")
    if stimuli and all(stimuli.values()) and all(k in stimuli for k in keys):
        return "materials", json.dumps(stimuli, sort_keys=True)
    if source := _replay_source(run):
        return "recording", source
    return "unidentified", run["id"]


def _choice_groups(runs):
    """Only records declaring the same question, measure and conditions may share a pool."""
    groups = defaultdict(list)
    for r in runs.values():
        if r.get("status") not in ("completed", "partial", "interrupted"):
            continue
        comp, control = r.get("comparison", {}), r.get("rating_control")
        instrument = (r["question"], r.get("choice_question"))
        if (control and not pending_control(r)) or (r.get("rating_scale") and (comp or r.get("fieldwork"))):
            if control and not pending_control(r):
                sim, _, scale, _, _ = rating_samples(r)
            else:
                sim, scale = "Simulated", r["rating_scale"]
                if comp and set(comp.get(sim, {})) != set(scale):
                    raise ValueError("Published ratings do not match the declared rating scale.")
            groups["comparison", instrument, _materials(r), tuple(scale)].append((r, sim, None))
        votes = comp.get("Simulated")
        if votes and not (control or r.get("rating_scale")) and "ranking" in r.get("visible", r.get("default_blocks", ())):
            measure = r.get("first_choice_measure")
            if measure is not None:
                if not isinstance(measure, dict):
                    raise ValueError("A first-choice measure must name the measure and its categories.")
                label, mapping = measure.get("label"), measure.get("categories")
                if (not isinstance(label, str) or not label.strip() or not isinstance(mapping, dict) or set(mapping) != set(votes)
                        or any(not isinstance(v, str) or not v.strip() for v in mapping.values())):
                    raise ValueError("A first-choice measure must name the measure and map every option to a category.")
                condition = "measure", label
                labels = {v: v for v in mapping.values()}
            else:
                condition, mapping = _materials(r, votes), None
                labels = {k: r.get("choice_labels", {}).get(k, f"Ad {k}") for k in votes}
            groups["ranking", instrument, condition, tuple(sorted(labels.items()))].append((r, "Simulated", mapping))
    return groups


def _ancestors(run, runs):
    """Follow continuation IDs, not timestamps, even when an intervening run lacks this measure."""
    chain = [run["id"]]
    while parent := run.get("resumed_from"):
        if parent in chain:
            raise ValueError("Circular continuation history.")
        chain.append(parent)
        if parent not in runs:
            break
        run = runs[parent]
    return chain


def _contribution(record, scale, review):
    """Validate the counts and named ballots before comparing attempts in one lineage."""
    run, group, mapping = record
    published = run.get("comparison", {}).get(group)
    keys = tuple(published) if published is not None else scale
    added = (review or {}).get("runs", {}).get(run["id"], {}).get("recovered_ballots", [])
    original, extra = _ballots(run, added, keys)
    if published is not None:
        if (original or extra) and original != Counter(published):
            raise ValueError("Published counts and recorded ballots disagree.")
        original = Counter(published)
    valid, denominator = choice_coverage(run, group, original)
    if denominator is not None and valid + sum(extra.values()) > denominator:
        raise ValueError("Recovered choices would exceed the number asked.")
    ballots = {(s["name"], b["turn"], b["score"], b["quote"])
               for s in run.get("fieldwork", []) if (b := s.get("ballot"))}
    ballots.update((None, b["turn"], b["score"], b["quote"]) for b in added)
    return original, extra, valid, denominator, ballots


def _latest_contributions(records, runs, scale, review):
    """Replace a contribution only when its descendant still contains the earlier observations."""
    selected, notes = {}, []
    ordered = [(_ancestors(record[0], runs), record) for record in records]
    for chain, record in sorted(ordered, key=lambda entry: len(entry[0])):
        run, _, mapping = record
        result = _contribution(record, scale, review)
        root = chain[-1]
        if root in selected:
            (previous, _, old_mapping), prior = selected[root]
            counts, extras, _, asked, ballots = result
            old_counts, old_extras, _, old_asked, old_ballots = prior
            if (previous["id"] not in chain or mapping != old_mapping or not old_ballots <= ballots
                    or not (old_counts + old_extras <= counts + extras)
                    or (old_asked is not None and (asked is None or asked < old_asked))):
                notes.append(f'Run {run["number"]} excluded: its observations do not confirm the '
                             f'contribution from run {previous["number"]}. Review both attempts.')
                continue
            notes.append(f'Run {run["number"]} continues run {previous["number"]}; inherited responses count once.')
        selected[root] = record, result
    return list(selected.values()), notes


def pooled_results(runs, review=None, *, included=None):
    """Render supported pools and leave unmatched measurements on their original run cards."""
    parts = []
    for (block, (question, _), condition, scale), records in _choice_groups(runs).items():
        if len(records) < 2:
            continue
        contributions, lineage_notes = _latest_contributions(records, runs, scale, review)
        if len(contributions) < 2:
            parts.extend(f'<p class="note">{e(note)}</p>' for note in lineage_notes)
            continue
        total, seen, references = Counter(), {}, set()
        notes = [f'<li>{e(note)}</li>' for note in lineage_notes]
        asked, unknown, recovered_count, partial = 0, False, 0, False
        for (r, group, mapping), (original, extra, valid, denominator, _) in contributions:
            comp = r.get("comparison", {})
            recovered = sum(extra.values())
            if (control := r.get("rating_control")) and not pending_control(r):
                identity = (r.get("rating_reference") or _replay_source(r) or r.get("source") or r["id"],
                            r.get("inputs_sha256", {}).get("inputs/survey.csv"))
                _, reference_asked = choice_coverage(r, control, comp[control])
                references.add((control, identity, tuple(comp[control][k] for k in scale), reference_asked))
            source = _replay_source(r)
            observation = original, denominator, extra, mapping
            if source and source in seen:
                number, previous = seen[source]
                if previous != observation:
                    raise ValueError("Replays of one source disagree on the measurement, counts or coverage.")
                note = f"Replay of run {number}; not counted again."
            else:
                if source:
                    seen[source] = r["number"], observation
                for counts in (original, extra):
                    for k, n in counts.items():
                        total[mapping[k] if mapping else k] += n
                recovered_count += recovered
                partial |= r["status"] != "completed"
                unknown |= denominator is None
                asked += denominator or 0
                note = (f"{r['status']}; {valid} originally published"
                        + (f" + {recovered} recovered" if recovered else "")
                        + (f"; {denominator} asked, {denominator-valid-recovered} missing." if denominator is not None
                           else "; asked and missing unknown."))
            notes.append(f'<li><b>Run {r["number"]}</b> · {e(note)}</li>')
        n = sum(total.values())
        coverage = ("Total asked and missing unknown." if unknown else f"{asked} asked · {n} valid · {asked-n} missing.")
        note = (f'{n} responses: {n-recovered_count} originally published'
                + (f' and {recovered_count} recovered from cited public answers' if recovered_count else '')
                + '. Each response has equal weight. Replays add no new responses.'
                + (' Includes incomplete runs.' if partial else ''))
        if block == "ranking":
            labels = dict(scale)
            chart = ad_results(dict(comparison={"Simulated": {k: total[k] for k in labels}},
                                    denominators={"Simulated": {"asked": None if unknown else asked}},
                                    choice_labels=labels, status="partial" if partial else "completed"))
            level = f" · {condition[1]}" if condition[0] == "measure" else ""
            chart = f'<h2>Pooled first choices{e(level)}</h2><p>{e(question)} · {e(note)}</p>{chart}'
        else:
            name, counts = "Pooled simulated responses", {k: total[k] for k in scale}
            lead = f"{note} {coverage}"
            if n and len(references) == 1 and sum(next(iter(references))[2]):
                control, _, ref, ref_asked = next(iter(references))
                chart = rating_comparison(dict(comparison={name: counts, control: dict(zip(scale, ref))},
                    denominators={name: {"asked": None if unknown else asked}, control: {"asked": ref_asked}},
                    rating_control=control, comparison_title="Pooled rating distribution", comparison_summary=lead,
                    comparison_caption=question + " · Reference distribution shown once.")).replace(' id="full-distribution"', '')
            else:
                rows = "".join(f'<tr><th scope="row">{e(k)}</th><td>{v}'
                               + (f' ({100*v/n:.1f}%)' if n else '') + '</td></tr>' for k, v in counts.items())
                chart = (f'<h2>Pooled rating distribution</h2><p>{e(question)}</p><p>{e(lead)}</p>'
                         f'<table><caption>No comparable shares against a common reference</caption><thead><tr><th>Rating</th>'
                         f'<th>{name}</th></tr></thead><tbody>{rows}</tbody></table>')
        if included is not None:
            included.update((r["id"], block) for r, _, _ in records)
        parts.append('<div class="cross-material pooled-results">' + chart +
                     '<details><summary>How the runs contributed</summary><ul>' + "".join(notes) + '</ul></details></div>')
    return "".join(parts)
