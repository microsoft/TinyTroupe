"""Local-only views of a study's published milestones, events, and participant files."""

from collections import Counter, defaultdict
from hashlib import sha256

from tinytroupe.events import is_speech

from .theme import e
from .transcript import render_event


def _timing(item, observed, running, *, uncertain=False):
    """Render recorded boundaries, without inventing dates for an older run."""
    record = item if item.get("started") else observed
    if not record.get("started"):
        return ""
    start = e(record["started"])
    end = None if uncertain else record.get("finished")
    attrs = f' data-ended="{e(end)}"' if end else (' data-elapsing' if running else '')
    done = item.get("done", 0) - item.get("carried_units", 0)
    if not uncertain and done > 0 and item.get("total", 0) > 0:
        attrs += f' data-done="{e(done)}"'
    prefix = "Resumed" if "carried_units" in item else "Started" if record is item else "Observed start"
    return (f'<small class="exec-timing"{attrs}>{prefix} <time datetime="{start}">{start}</time>'
            '<span class="exec-duration"></span></small>')


def _profile_roster(members, board_id):
    """Open a published profile in the same inspector used by the Sampling tab."""
    if not members:
        return ""
    chips = []
    for member in members:
        name = e(member["name"])
        group = e(member.get("stratum") or member.get("group") or "")
        title = f' title="{group}"' if group else ""
        chips.append(f'<li><button type="button" data-browse-person="{name}"{title}>{name}</button></li>')
    return (f'<ul id="{e(board_id)}" class="exec-roster" aria-label="Published participant profiles">'
            f'{"".join(chips)}</ul>')


def _stage_measure(step, plan, notes):
    """Return measured stage units and their caption, never a time estimate."""
    activities = step.get("substeps", [])
    closed = len(activities) if step["status"] == "completed" else max(0, len(activities) - 1)
    current = activities[-1] if activities else {}
    if step.get("total", 0) > 0:
        return step["done"], step["total"], f'{step["done"]}/{step["total"]}'
    if plan:
        partial = (current["done"] / current["total"]
                   if closed < len(activities) and current.get("total", 0) > 0 else 0)
        return closed + partial, len(plan), f"{closed}/{len(plan)} substeps complete"
    if not activities and notes and all(type(n.get("confirmed")) is bool for n in notes):
        done = sum(n["confirmed"] for n in notes)
        return done, len(notes), f"{done}/{len(notes)} milestones confirmed"
    # A dynamically discovered activity's count is not its parent's denominator.
    caption = f'{current["done"]}/{current["total"]} in current substep' if "total" in current else ""
    if closed:
        caption = f"{closed} substeps complete" + (f" · {caption}" if caption else "")
    return None, 1, caption


def _track(label, detail, done, total):
    attrs = "" if done is None else f' aria-valuenow="{done:g}" style="--fill:{100 * done / total:.3f}%"'
    return (f'<span class="exec-track" role="progressbar" aria-label="{e(label)}" aria-valuemin="0" '
            f'aria-valuemax="{total}" aria-valuetext="{e(detail)}"{attrs}><i></i></span>')


def _substep_row(label, state, count="", timing=""):
    """Keep the visible status in text; the leading mark is decorative."""
    mark = "✓" if state == "Complete" else "•" if state == "In progress" else "–"
    return (f'<li><span class="exec-mark" aria-hidden="true">{mark}</span>'
            f'<div class="exec-activity">{e(label)}{timing}</div>'
            f'<span class="exec-activity-state">{state}{count}</span></li>')


def execution_view(run):
    """Show observed work only; a step without a denominator has no percentage."""
    steps = run.get("steps", [])
    if not steps:
        return ""
    events = defaultdict(list)
    for turn in run["turns"]:
        events[turn.get("step_id")].append(turn)
    profiles = defaultdict(list)
    step_ids = {s["id"] for s in steps}
    for member in run.get("sample", {}).get("members", []):
        key = member.get("step_id")
        profiles[key if key in step_ids else None].append(member)
    completed = sum(step["status"] == "completed" for step in steps)
    rows, credited = [], 0
    unknown = False
    for index, step in enumerate(steps, 1):
        key, label, status = step["id"], e(step["label"]), step["status"]
        scene = events[key]
        detail = {"running": "In progress", "completed": "Complete", "pending": "Waiting",
                  "interrupted": "Interrupted"}[status]
        if status == "pending" and run["status"] in ("partial", "failed"):
            detail = "Not started"
        activities = step.get("substeps", [])
        current = activities[-1] if activities else {}
        notes = run.get("progress_notes", {}).get(key, [])
        observed = run.get("phase_observations", {}).get(key, {})
        running = status == "running" and run["status"] == "running"
        uncertain = status == "interrupted" and run.get("recovered", False)
        timing = _timing(step, observed, running, uncertain=uncertain) if status != "pending" else ""
        plan = step.get("substep_plan") or observed.get("substep_plan", [])
        # An observation can describe the plan, but never override the actual sequence.
        if [a["label"] for a in activities] != plan[:len(activities)]:
            plan = []
        value, maximum, caption = _stage_measure(step, plan, notes)
        if status == "completed":
            value = maximum
        elif status == "pending":
            value = 0
        if caption and status != "pending":
            detail += f" · {caption}"
        if value is None:
            unknown = True
        else:
            credited += value / maximum
        track = _track(step["label"], detail, value, maximum)
        members = profiles[key]
        counts = [f'{len(items)} {unit}{"s" if len(items) != 1 else ""}'
                  for items, unit in ((members, "profile"), (scene, "event")) if items]
        count = " · ".join(counts)
        latest = (f'<small class="exec-latest">Latest profile · {e(members[-1]["name"])}</small>'
                  if members and status == "running" and run["sample"].get("ordered") else "")
        if current and status == "running":
            latest = f'<small class="exec-latest">{e(current["label"])}</small>' + latest
        branch = e(key)
        roster = _profile_roster(members, f"roster-stage-{key}")
        history = "".join(render_event(t, scope=f"execution-{key}", interactive=True) for t in scene)
        if activities or plan:
            items = []
            for pos, activity in enumerate(activities):
                state = "Complete" if pos < len(activities)-1 or status == "completed" else detail.split(" · ")[0]
                count_text = f' · {activity["done"]}/{activity["total"]}' if "total" in activity else ""
                clock = _timing(activity, observed.get("substeps", {}).get(activity["label"], {}),
                                running and pos == len(activities)-1, uncertain=uncertain and pos == len(activities)-1)
                items.append(_substep_row(activity["label"], state, count_text, clock))
            waiting = "Not started" if run["status"] in ("partial", "failed") else "Waiting"
            items.extend(_substep_row(name, waiting) for name in plan[len(activities):])
            history = f'<ol class="exec-substeps">{"".join(items)}</ol>' + history
        for note in notes:
            marker = "✓ " if note.get("confirmed") is True else ""
            history += f'<p class="exec-observation"><b>{marker}{e(note["as_of"])} · Operator observation</b> {e(note["text"])}</p>'
        if not history and not roster:
            hint = {"running": "Waiting for profiles or events from this step.",
                    "pending": "This step has not started."}.get(status, "No profiles or events linked to this step.")
            history = f'<p class="note">{hint}</p>'
        feed = (f'<div class="exec-feed" id="feed-{branch}" tabindex="0" aria-label="{label} activity">'
                f'{history}</div>') if history else ""
        phase_check = '<span class="exec-mark" aria-hidden="true">✓</span> ' if status == "completed" else ""
        rows.append(
            f'<details id="stage-{branch}" class="exec-stage" data-status="{status}"><summary id="stage-toggle-{branch}">'
            f'<span class="exec-num" aria-hidden="true">{index:02}</span><span class="exec-title">{label}{latest}{timing}</span>'
            f'<span class="exec-state">{phase_check}{detail}</span><span class="exec-count">{count}</span>'
            f'{track}</summary>'
            f'{roster}{feed}</details>')
    # Runs without publication-stage metadata can still show their actual cast.
    cast = (f'<div class="exec-cast"><strong>Published participant profiles · {len(profiles[None])}</strong>'
            f'{_profile_roster(profiles[None], "roster-cast")}</div>') if profiles[None] else ""
    summary = f"{completed} of {len(steps)} phases complete"
    determinate = len(steps) > 1 or not unknown
    if determinate:
        percent = f"{100 * credited / len(steps):.2f}".rstrip("0").rstrip(".")
        summary += f" · {percent}% of plan"
    overall = _track("Overall plan progress", summary, credited if determinate else None, len(steps))
    return (f'<details id="execution" class="execution"{" open" if run["status"] != "completed" else ""}>'
            f'<summary id="execution-toggle"><strong>Run progress</strong><span class="exec-overall" '
            f'title="Each phase counts equally. Measured work within a phase counts toward it; this is not an ETA.">'
            f'{summary}{overall}</span></summary><div class="exec-stages">{cast}{"".join(rows)}</div></details>')


def participant_inspector(run):
    """Display only published profile fields and public activity, never engine checkpoints."""
    files = {}
    for label in run.get("population", []):
        if isinstance(label, str) and " · " in label:
            name, role = label.split(" · ", 1)
            files[name] = {"Role": role}
    for name in run.get("interview_people", []):
        files.setdefault(name, {})
    for name, bio in run.get("interview_profiles", {}).items():
        files.setdefault(name, {})["Profile"] = bio
    for name, profile in run.get("validation", {}).get("profiles", {}).items():
        fields = files.setdefault(name, {})
        for field, title in (("bio", "Profile"), ("setting", "Setting"), ("brief", "Creation brief"), ("source", "Source")):
            if profile.get(field):
                fields[title] = profile[field]
    for name, fields in run.get("agent_details", {}).items():
        files.setdefault(name, {}).update(fields)
    counts = defaultdict(Counter)
    for t in run["turns"]:
        incoming = t.get("kind") in ("stimulus", "stimuli")
        name = t.get("target") if incoming else t.get("speaker")
        if name and (incoming or t.get("kind") == "action" or is_speech(t)) and name != "USER":
            files.setdefault(name, {})
            counts[name]["stimulus" if incoming else "turn" if is_speech(t) else "action"] += 1
    other_labels = [label for label in run.get("population", []) if isinstance(label, str)
                    and label.partition(" · ")[0] not in files]
    if not files and not other_labels:
        return ""
    entries = []
    for name, fields in files.items():
        key = sha256(name.encode()).hexdigest()[:16]
        rows = "".join(f'<dt>{e(k)}</dt><dd>{e(v)}</dd>' for k, v in fields.items() if isinstance(v, str) and v)
        labels = {"stimulus": ("stimulus received", "stimuli received"),
                  "turn": ("spoken turn", "spoken turns"), "action": ("other action", "other actions")}
        activity = " · ".join(f"{n} {labels[kind][n != 1]}" for kind, n in counts[name].items())
        entries.append(f'<details id="person-{key}"><summary id="person-toggle-{key}">{e(name)}</summary>'
                       + (f'<dl>{rows}</dl>' if rows else '<p class="note">No profile published for this participant.</p>')
                       + (f'<p class="people-activity">Recorded activity · {activity}</p>' if activity else "")
                       + "</details>")
    count = f' <span>({len(entries)})</span>' if entries else ""
    population = (f'<h3>Published population</h3><ul>{"".join(f"<li>{e(label)}</li>" for label in other_labels)}</ul>'
                  if other_labels else "")
    return (f'<details class="people-files" id="participant-files"><summary id="people-toggle">Participant files{count}'
            f'</summary><aside aria-label="Published participant details"><div class="people-head"><h2>Participant files</h2>'
            f'<button id="close-files" type="button" aria-label="Close participant files" data-close-files>×</button></div>'
            f'<p class="note">Profiles and activity published in this study.</p>{population}{"".join(entries)}</aside></details>')
