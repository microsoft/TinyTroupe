"""Descriptive comparisons of two independent samples on the same rating scale."""

from math import ceil, sqrt

from .theme import e


def _number(value):
    return f"{value:.1f}".removesuffix(".0")


def _share_cell(count, total):
    share = 100 * count / total
    return f'<td><b>{_number(share)}%</b> <small>({count})</small></td>'


def _rating_plot(ratings, a, b, sim, control):
    """A paired plot on a common zero baseline. The adjacent table carries the exact accessible values."""
    if len(ratings) > 12:
        return ""
    totals = sum(a), sum(b)
    pairs = [(100*x/totals[0], 100*y/totals[1]) for x, y in zip(a, b)]
    ceiling = 25 * ceil(max(max(pair) for pair in pairs) / 25)
    left, right, top, base = 34, 358, 13, 133
    slot = (right - left) / len(ratings)
    width = min(17, slot * .33)
    marks = []
    for tick in range(0, ceiling + 1, 25):
        y = base - tick / ceiling * (base - top)
        marks.append(f'<path d="M{left} {y:g}H{right}"/><text x="28" y="{y+3:g}" text-anchor="end">{tick}%</text>')
    for i, (key, pair) in enumerate(zip(ratings, pairs)):
        center = left + (i + .5) * slot
        for series, pct in enumerate(pair):
            height = pct / ceiling * (base - top)
            x = center - width - 1 if series == 0 else center + 1
            marks.append(f'<rect class="series-{series}" x="{x:.3f}" y="{base-height:.3f}" '
                         f'width="{width:.3f}" height="{height:.3f}" rx="2"/>')
        marks.append(f'<text x="{center:.3f}" y="150" text-anchor="middle">{e(key)}</text>')
    return (f'<figure class="rating-plot" aria-hidden="true"><figcaption>Share by rating</figcaption>'
            f'<svg viewBox="0 0 364 156" focusable="false">{"".join(marks)}</svg>'
            f'<div class="plot-key"><span>{e(sim)}</span><span>{e(control)}</span></div></figure>')


def _moments(scores, counts):
    """Mean and sample standard deviation of the numerically scored responses."""
    total = sum(counts)
    mean = sum(x * n for x, n in zip(scores, counts)) / total
    sd = sqrt(sum(n * (x - mean)**2 for x, n in zip(scores, counts)) / (total - 1)) if total > 1 else None
    return mean, sd


def choice_coverage(run, group, counts):
    """Validate a one-choice-per-response instrument. Unknown coverage is not zero missing."""
    if any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError(f"{group}: choice counts must be nonnegative integers.")
    valid = sum(counts.values())
    denominator = run.get("denominators", {}).get(group, {})
    asked, answered = denominator.get("asked"), denominator.get("answered")
    if answered is not None and (type(answered) is not int or answered != valid):
        raise ValueError(f"{group}: answered must equal the number of valid choices.")
    if asked is not None and (type(asked) is not int or asked < valid):
        raise ValueError(f"{group}: asked must be an integer at least as large as the valid choice count.")
    return valid, asked


def pending_control(run):
    """A stopped or live study can have an announced reference but no reference counts yet."""
    groups = run.get("comparison", {})
    return (run.get("status") in {"running", "partial", "interrupted", "failed"} and bool(run.get("rating_control"))
            and (len(groups) < 2 or run["rating_control"] not in groups))


def rating_samples(run):
    """Return aligned counts for the simulation and its explicitly named control."""
    groups, control = run["comparison"], run["rating_control"]
    if len(groups) != 2 or control not in groups:
        raise ValueError("A rating comparison needs two groups and a named control.")
    sim = next(k for k in groups if k != control)
    if groups[sim].keys() != groups[control].keys():
        raise ValueError("Publish a count for every rating in both groups, including observed zeroes.")
    ratings = sorted(groups[control], key=int)
    a, b = ([groups[name][k] for k in ratings] for name in (sim, control))
    for group in (sim, control):
        choice_coverage(run, group, groups[group])
    return sim, control, ratings, a, b


def rating_comparison(run):
    """Compare observed shares, using the explicitly named control, never paired respondent errors."""
    sim, control, ratings, a, b = rating_samples(run)
    scores = list(map(int, ratings))
    na, nb = sum(a), sum(b)
    totals = []
    for group, valid in ((sim, na), (control, nb)):
        asked = run.get("denominators", {}).get(group, {}).get("asked")
        totals.append(f'{e(group)}: {valid}' + (f' of {e(asked)}' if asked is not None else "") + ' valid')
    coverage = " · ".join(totals)
    reference = (f'<p class="dist-note">Declared reference: {e(run["rating_reference"])}</p>'
                 if run.get("rating_reference") else "")
    if not na or not nb:
        return (f'<h2>Rating distributions</h2><p>{coverage}. '
                f'A distribution comparison needs valid ratings in both groups.</p>{reference}')
    gaps = [100 * (x / na - y / nb) for x, y in zip(a, b)]
    tv = sum(abs(g) for g in gaps) / 2
    rows = []
    for key, x, y, gap in zip(ratings, a, b, gaps):
        sign = "+" if gap > 0 else "−" if gap < 0 else ""
        side = "over" if gap >= 0 else "under"
        rows.append(f'<tr><th scope="row">{e(key)}</th>{_share_cell(x, na)}{_share_cell(y, nb)}'
                    f'<td><b>{sign}{_number(abs(gap))} pp</b><div class="dist-gap" aria-hidden="true">'
                    f'<i class="{side}" style="width:{abs(gap)/2:.4f}%"></i></div></td></tr>')
    mean_a, sd_a = _moments(scores, a)
    mean_b, sd_b = _moments(scores, b)
    def pair(x, y):
        return " vs ".join("—" if v is None else f"{v:.2f}" for v in (x, y))
    tests = run.get("comparison_test_note")
    notes = (f'<details class="dist-tests"><summary>Statistical tests from the notebook</summary>'
             f'<p>{e(tests)}</p></details>' if tests else "")
    plot = _rating_plot(ratings, a, b, sim, control)
    return (f'<div id="full-distribution" class="distribution"><div class="dist-lead"><div>'
            f'<h2>{e(run.get("comparison_title", "Rating distributions"))}</h2>'
            f'<p>{e(run.get("comparison_summary", ""))}</p></div>{plot}</div>'
            f'<table><caption>{e(run.get("comparison_caption", "Rating distribution"))}<small>'
            f'{coverage}</small></caption><thead><tr><th scope="col">Rating</th>'
            f'<th scope="col">{e(sim)}</th><th scope="col">{e(control)}</th><th scope="col">Share error</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table>'
            '<p class="dist-note">Share of valid responses (count). Error = simulation minus control, in percentage '
            'points: left of zero is too few, right is too many.</p></div>'
            f'<div class="dist-stats"><div><h3>Distribution mismatch</h3><strong>{_number(tv)}%</strong>'
            '<p>Share that would need to move between ratings to match the control (total variation distance).</p></div>'
            f'<div><h3>Average rating</h3><strong>{pair(mean_a, mean_b)}</strong>'
            f'<p>Simulation vs. control, in rating points.</p></div>'
            f'<div><h3>Spread of ratings</h3><strong>{pair(sd_a, sd_b)}</strong>'
            '<p>Sample standard deviation, in rating points. Smaller means less variation.</p></div></div>' + reference + notes)
