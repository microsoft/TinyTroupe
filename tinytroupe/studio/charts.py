"""First-choice results for advertising studies. All labels also work in print."""

from html import escape
from .distribution import choice_coverage


def ad_headline(run):
    """Name a winner only when the published votes support one."""
    counts = run.get("comparison", {}).get("Simulated", {})
    total, _ = choice_coverage(run, "Simulated", counts)
    ranked = sorted(counts, key=counts.get, reverse=True)
    leaders = [key for key in ranked if total and counts[key] == counts[ranked[0]]]
    label = lambda key: escape(str(run.get("choice_labels", {}).get(key, f"Ad {key}")))

    if not total:
        headline = "No winner yet"
        caption = "No valid first choices recorded."
    elif len(leaders) > 1:
        headline = "Tied for first"
        caption = f'{" and ".join(label(k) for k in leaders)} received {counts[leaders[0]]} each.'
    else:
        first = ranked[0]
        verb = "wins" if run["status"] == "completed" else "leads so far"
        headline = f"{label(first)} {verb}"
        caption = f"{counts[first]} of {total} valid first choices."
        if len(ranked) > 1:
            margin = counts[first] - counts[ranked[1]]
            caption += f" A lead of {margin} vote{'s' if margin != 1 else ''} over second place."
    return headline, caption


def ad_results(run, interactive=False):
    """Rank categorical votes, keeping missing responses out of the shares."""
    counts = run.get("comparison", {}).get("Simulated", {})
    total, asked = choice_coverage(run, "Simulated", counts)
    colors = {key: i % 4 for i, key in enumerate(counts)}
    ranked = sorted(counts, key=counts.get, reverse=True)
    def label(key):
        return escape(str(run.get("choice_labels", {}).get(key, f"Ad {key}")))
    headline, caption = ad_headline(run)
    if asked is not None:
        missing = asked - total
        response = f"{asked} asked · {total} valid · {missing} missing"
    else:
        response = f"{total} valid first choices · total asked and missing unknown"

    bars = []
    for key in ranked:
        count = counts[key]
        share = 100 * count / total if total else 0
        bars.append(
            f'<li class="series shade-{colors[key]}"><div class="bar-label"><strong>{label(key)}</strong>'
            f'<span>{count} vote{"s" if count != 1 else ""} <b>{f"{share:.1f}%" if total else "—"}</b></span></div>'
            f'<div class="track" aria-hidden="true"><i style="width:{share:.5f}%"></i></div></li>'
        )
    board = (f'<div class="scoreboard"><h2>{headline}</h2><p>{caption}</p>'
             f'<figure><figcaption>Share of valid first choices</figcaption><ol class="bars">{"".join(bars)}</ol>'
             f'</figure><small>{response} · Simulated audience</small></div>')
    if ballots := run.get("ballots"):
        seats = "".join(f'<li class="shade-{colors[k]}" title="Ballot {i}: {label(k)}">'
                        f'<span class="sr-only">Ballot {i}, ad </span>{escape(k)}</li>'
                        for i, k in enumerate(ballots, 1))
        legend = "".join(f'<span><b class="swatch shade-{colors[k]}">{escape(k)}</b> {label(k)}</span>'
                         for k in counts)
        board += (f'<details class="ballot-book" id="ballots" open><summary>Inside the ballot box · {len(ballots)} votes</summary>'
                  f'<p>Each ticket is one simulated choice, in notebook order.</p>'
                  f'<ol class="ballots">{seats}</ol><div class="legend">{legend}</div></details>')
    return board
