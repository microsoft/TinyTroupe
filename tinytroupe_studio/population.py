"""Population composition, generation history and a paged public participant directory."""

from collections import Counter
import json

from tinytroupe_events import is_speech

from .theme import e, sticker


def population(run, interactive):
    sample = run.get("sample", {})
    if not sample:
        return "<h2>Population</h2><p>No sampling evidence published for this run.</p>"
    members, plan = sample.get("members", []), sample.get("plan", [])
    target = sample.get("target")
    planned = Counter()
    for row in plan:
        planned[row["group"]] += row["count"]
    observed = Counter(m.get("group") or "Not recorded" for m in members)
    groups = list(dict.fromkeys([*planned, *observed]))
    maximum = max([1, *planned.values(), *observed.values()])
    rows = []
    for group in groups:
        p, n = planned[group], observed[group]
        label = (f'<button type="button" data-browse-group="{e(group)}" aria-label="Browse agents: {e(group)}">{e(group)}</button>'
                 if interactive and n else e(group))
        rows.append(f'<tr data-band="{e(group)}"><th scope="row">{label}</th><td class="sample-tracks">'
                    f'<i class="quota" style="width:{p/maximum:.3%}"></i>'
                    f'<i class="actual" style="width:{n/maximum:.3%}"></i></td>'
                    f'<td>{p if plan else "—"}</td><td data-seen>{n}</td></tr>')
    chart = (f'<table class="sample-bands" data-maximum="{maximum}"><thead><tr><th>{e(sample.get("group_label","Group"))}</th>'
             f'<td></td><th>Planned</th><th>Generated</th></tr></thead><tbody>{"".join(rows)}</tbody></table>') if rows else ""
    lens = ""
    if interactive and sample.get("ordered") and members:
        lens = (f'<div class="sample-lens"><label for="sample-cursor">Generation timeline</label>'
                f'<output for="sample-cursor" id="sample-position">{len(members)} of {len(members)}</output>'
                f'<input type="range" id="sample-cursor" min="0" max="{len(members)}" value="{len(members)}">'
                '<small id="sample-moment">Move back to see how the recorded sample filled.</small>'
                '<button type="button" id="sample-inspect-latest">Inspect this agent →</button></div>')
    assigned = {m.get("stratum") for m in members}
    def plan_row(row):
        label = e(row["label"])
        text = (f'<button type="button" data-browse-stratum="{label}">{label}</button>'
                if interactive and row["label"] in assigned else f'<span>{label}</span>')
        return f'<li><b>{e(row["count"])}</b>{text}</li>'
    details = "".join(plan_row(r) for r in plan)
    dimensions = ", ".join(e(d) for d in sample.get("dimensions", []))
    method = (f'<details class="sample-more" id="sample-method"><summary>Sampling method'
              f'{" · " + str(len(plan)) + " planned groups" if plan else ""}</summary>'
              f'<p>{e(sample.get("method","No method description published."))}</p>'
              f'<ol class="sample-plan">{details}</ol>'
              + (f'<p><b>Design dimensions</b> · {dimensions}</p>' if dimensions else "")
              + f'<small>{e(sample.get("source",""))}</small></details>')
    browse = (f'<button class="sample-browse" type="button" data-browse-group="">Browse {len(members)} agents →</button>'
              if interactive and members else "")
    size = f"{len(members)} of {target}" if target is not None else str(len(members))
    return (f'<div class="sample-head"><div><h2>Inside the sample</h2><p>{e(size)} simulated agents published'
            f' · {e(sample.get("frame","Simulated population"))}</p></div>{sticker("investigator-looking")}</div>'
            f'{chart}{lens}<div class="sample-tools">{browse}</div>{method}')


def sample_inspector(run):
    sample = run["sample"]
    members = [{k: member[k] for k in ("name", "group", "stratum", "at", "bio", "outcome", "note") if k in member}
               for member in sample.get("members", [])]
    turns = {}
    for t in run["turns"]:
        if is_speech(t):
            turns.setdefault(t["speaker"], t["id"])
    for m in members:
        if m["name"] in turns:
            m["turn"] = turns[m["name"]]
    data = e(json.dumps(members, ensure_ascii=False))
    def options(values):
        return "".join(f'<option>{e(v)}</option>' for v in sorted(set(values)))
    groups = options(m.get("group") or "Not recorded" for m in members)
    outcomes = options(str(m["outcome"]) for m in members if m.get("outcome") is not None)
    return (f'<details class="people-files" id="participant-files" data-members="{data}">'
            f'<summary id="people-toggle">Participant files ({len(members)})</summary><aside aria-label="Participant files">'
            '<div class="people-head"><h2>Participant files</h2><button id="close-files" type="button" '
            'aria-label="Close participant files" data-close-files>×</button></div><div class="sample-directory">'
            '<label>Find an agent<input type="search" id="sample-search" placeholder="Name or profile text"></label>'
            f'<div class="sample-filters"><label>{e(sample.get("group_label","Group"))}<select id="sample-group">'
            f'<option value="">All groups</option>{groups}</select></label>'
            f'<label{" hidden" if not outcomes else ""}>{e(sample.get("outcome_label","Outcome"))}<select id="sample-outcome">'
            f'<option value="">All responses</option>{outcomes}</select></label></div>'
            '<p id="sample-scope" hidden></p><button id="sample-reset" type="button" hidden>Clear filters</button>'
            '<p id="sample-count" role="status"></p><div id="sample-list"></div><div class="sample-pages">'
            '<button type="button" id="sample-prev">Previous</button><button type="button" id="sample-next">Next</button>'
            '</div></div></aside></details>')
