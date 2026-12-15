"""Compare complete ordinal rankings; keep positional points separate from votes."""

from .distribution import choice_coverage
from .theme import e


def rank_comparison(run, interactive):
    """Render Borda points and placement counts, normalized over all recorded slots."""
    data = run["rank_comparison"]
    options = run["choice_labels"]
    groups = data["rank_counts"]
    size = len(options)
    cutoff = data.get("top_ranks", 1)
    if size < 2 or not groups or type(cutoff) is not int or not 1 <= cutoff < size:
        raise ValueError("Choose at least two options and a placement cutoff below the number of ranks.")

    points, placements, coverage = {}, {}, []
    for group, counts in groups.items():
        if counts.keys() != options.keys() or any(
            not isinstance(row, list) or len(row) != size or any(type(n) is not int or n < 0 for n in row)
            for row in counts.values()
        ):
            raise ValueError(f"{group}: supply nonnegative integer counts for every option and rank.")
        valid, asked = choice_coverage(run, group, {key: row[0] for key, row in counts.items()})
        if asked is None or any(sum(row) != valid for row in counts.values()) or any(
            sum(column) != valid for column in zip(*counts.values())
        ):
            raise ValueError(f"{group}: every complete ranking must use each option and position once; supply slots asked.")
        coverage.append(f"{e(group)}: {valid} of {asked} complete ({asked - valid} missing)")
        points[group] = {key: (sum(n * (size - rank) for rank, n in enumerate(row, 1)), asked * (size - 1))
                         for key, row in counts.items()}
        placements[group] = {key: (sum(row[:cutoff]), asked) for key, row in counts.items()}

    def table(label, values, units):
        heads = "".join(f'<th scope="col">{e(group)}</th>' for group in groups)
        rows = []
        for key, name in options.items():
            cells = []
            for index, group in enumerate(groups):
                count, maximum = values[group][key]
                share = count / maximum if maximum else None
                fraction = (f' <small>({share:.1%})</small><div class="survey-track series-{index % 2}" '
                            f'aria-hidden="true"><i style="width:{100 * share:.4f}%"></i></div>'
                            if share is not None else ' <small>(no denominator)</small>')
                cells.append(f'<td><b>{count}</b> / {maximum}{fraction}</td>')
            rows.append(f'<tr><th scope="row">{e(key)} · {e(name)}</th>{"".join(cells)}</tr>')
        return (f'<h3>{label}</h3><div class="fit-table-scroll"><table><caption class="sr-only">{label}</caption>'
                f'<thead><tr><th scope="col">Option</th>{heads}</tr></thead><tbody>{"".join(rows)}</tbody>'
                f'</table></div><p class="dist-note">{units}</p>')

    borda = table("Borda points", points, f"First place earns {size - 1} points, last earns zero. "
                  f"The maximum per option is {size - 1} × all slots, including missing rankings.")
    label = "First choices" if cutoff == 1 else f"Top {cutoff} placements"
    placement = table(label, placements, "Count and share of all slots placing the option "
                      + ("first." if cutoff == 1 else f"in the top {cutoff}. Each complete ranking contributes "
                                                     f"to {cutoff} options."))
    return (f'<div class="concept-lead"><h2>{e(data["title"])}</h2><div><p>{e(data["summary"])}</p></div></div>'
            f'<p>{" · ".join(coverage)}.</p><div class="block-row"><div>{borda}</div><div>{placement}</div></div>'
            f'<small>{e(data["source"])}</small>')
