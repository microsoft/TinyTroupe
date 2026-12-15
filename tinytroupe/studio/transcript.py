"""Read a simulation as a sequence of events, rather than a terminal log."""

from html import escape
from itertools import groupby

from tinytroupe.events import is_speech, turn_style


def render_event(turn, *, interactive=False, scope=""):
    """Render one supplied event. Scope a second placement without changing its follow-up ID."""
    style = turn_style(turn)
    identifier = escape(str(turn["id"]), quote=True)
    anchor = f"{escape(scope)}--{identifier}" if scope else identifier
    actor = str(turn["speaker"])
    recipient = turn.get("target")
    incoming = turn.get("kind") in ("stimulus", "stimuli")
    subject = str(recipient) if incoming and recipient else actor
    counterpart = actor if incoming and recipient else recipient
    route = (f' <span class="route">{"from" if incoming else "to"} {escape("User" if counterpart == "USER" else str(counterpart))}</span>'
             if counterpart else "")
    glyphs = {"inner": "···", "stimulus": "↳", "action": "→", "direction": "✦", "cue": "•"}
    glyph = glyphs.get(style.lane) or "".join(part[0] for part in subject.split()[:2])
    text = escape(turn.get("text", "")) if style.record_text else ""
    label = style.label
    if label in ("Action", "Received", "Event"):
        label += f' · {turn.get("type") or turn.get("kind") or "unspecified"}'
    private = '<span class="route">not spoken</span>' if style.lane == "inner" else ""
    tag = "blockquote" if is_speech(turn) else "p"
    body = f'<{tag} class="event-text">{text}</{tag}>' if text else ""
    kind = "action / TALK" if is_speech(turn) else " / ".join(filter(None, [turn.get("kind"), turn.get("type")]))
    meta = [kind, turn.get("source"), turn.get("timestamp"), turn.get("justification")]
    if turn.get("images") and style.record_text:
        meta.append("Image references: " + ", ".join(map(str, turn["images"])))
    button = (f'<button type="button" data-turn="{identifier}">Ask about this turn</button>' if interactive else "")
    compact = style.lane in {"inner", "cue"}
    inspect = (f'<details class="event-info" id="info-{anchor}"><summary>Event details</summary>'
               f'<p>{" · ".join(escape(str(m)) for m in meta if m)} · {identifier}</p>'
               f'{button if compact else ""}</details>')
    if not interactive:
        inspect = f'<small>{escape(turn.get("source", ""))} · {identifier}</small>'
    return (f'<article id="{anchor}" class="turn lane-{style.lane}"><span class="event-mark" aria-hidden="true">'
            f'{escape(glyph)}</span><div class="event-script"><div class="event-line"><strong>{escape(subject)}</strong> '
            f'<span class="event-verb">{escape(label)}</span>{route}{private}</div>{body}'
            f'<div class="event-tools">{inspect}{"" if compact else button}</div></div></article>')


def conversation(run, interactive):
    turns = run["turns"]
    heading = "<h2>Conversation</h2>"
    if not turns:
        return heading + ("<p>No simulation events recorded yet.</p>" if interactive else "<p>No cited events.</p>")
    speech = sum(map(is_speech, turns))
    subtitle = "Selected notebook excerpts" if run.get("kind") == "recorded" else "Simulation transcript"
    if not interactive:
        subtitle = "Cited speech" if speech == len(turns) else "Cited events"
    count = f'{len(turns)} {"event" if len(turns) == 1 else "events"}'
    toolbar = ""
    if interactive and 0 < speech < len(turns):
        toolbar = ('<div class="reading-switch" role="group" aria-label="Transcript view">'
                   '<button type="button" data-reading="all" aria-pressed="true">All events</button>'
                   f'<button type="button" data-reading="speech" aria-pressed="false">Speech only ({speech})</button></div>')
    rounds = []
    for label, items in groupby(turns, key=lambda t: t.get("scene") or f'Round {t["round"]}'):
        rounds.append(f'<div class="script-round"><h3>{escape(label)}</h3><div class="script-track">'
                      + "".join(render_event(turn, interactive=interactive) for turn in items) + "</div></div>")
    return (f'<div class="transcript"><div class="script-head"><div>{heading}<small>{subtitle} · {count}</small></div>'
            f'{toolbar}</div>{"".join(rounds)}</div>')
