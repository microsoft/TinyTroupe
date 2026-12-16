"""Presentation vocabulary shared by the engine and the offline studio (stdlib only)."""

from contextlib import contextmanager
from dataclasses import dataclass
import json
from threading import RLock
from weakref import WeakKeyDictionary


@dataclass(frozen=True)
class EventStyle:
    label: str
    lane: str
    rich: str
    record_text: bool = False


STYLES = {
    ("action", "TALK"): EventStyle("Spoke", "speech", "bold green3", True),
    ("action", "THINK"): EventStyle("Thought", "inner", "green"),
    ("action", "DONE"): EventStyle("Finished turn", "cue", "grey82"),
    ("action", "SHOW"): EventStyle("Showed something", "action", "purple", True),
    ("action", "REACH_OUT"): EventStyle("Reached out", "action", "purple", True),
    ("action", "META_REFLECTION"): EventStyle("Reflected", "inner", "purple"),
    ("action", ""): EventStyle("Action", "action", "purple", True),
    ("stimulus", "CONVERSATION"): EventStyle("Heard", "stimulus", "bold italic cyan1", True),
    ("stimulus", "VISUAL"): EventStyle("Saw", "stimulus", "italic", True),
    ("stimulus", "SOCIAL"): EventStyle("Social observation", "stimulus", "italic", True),
    ("stimulus", "THOUGHT"): EventStyle("Inner stimulus", "inner", "dim italic cyan1"),
    ("stimulus", "INTERNAL_GOAL_FORMULATION"): EventStyle("Internal goal", "inner", "italic"),
    ("stimulus", ""): EventStyle("Received", "stimulus", "italic", True),
    ("step", ""): EventStyle("World step", "cue", "bold", True),
    ("intervention", ""): EventStyle("Intervention", "direction", "bright_magenta", True),
}
OTHER = EventStyle("Event", "action", "italic")


def event_style(kind, event_type=""):
    kind = "stimulus" if kind == "stimuli" else kind
    return STYLES.get((kind, event_type), STYLES.get((kind, ""), OTHER))


def turn_style(turn):
    """Untyped study turns are the original speech-only format."""
    if "kind" not in turn and "type" not in turn:
        return STYLES["action", "TALK"]
    return event_style(turn.get("kind"), turn.get("type", ""))


def is_speech(turn):
    return turn_style(turn).lane == "speech"


def is_public_action(turn):
    """An observable action, not speech, a delivered stimulus or private cognition."""
    return turn.get("kind") == "action" and turn_style(turn).lane == "action"


# Scoped to an agent/world, not the process or an individual worker thread.
_listeners = WeakKeyDictionary()
_lock = RLock()


def recording(owner):
    with _lock:
        return owner in _listeners


@contextmanager
def _listen(owner, destination, append):
    with _lock:
        if owner in _listeners:
            raise ValueError("Already recording this agent or world.")
        _listeners[owner] = destination, append
    try:
        yield
    finally:
        with _lock:
            del _listeners[owner]


@contextmanager
def capture_events(owner):
    """Collect ordered presentation events without enabling Rich or copying mental state."""
    events = []
    with _listen(owner, events, events.append):
        yield events


class EventBuffer:
    """One ordered stream across scoped captures; consumers process batches outside the lock."""

    def __init__(self):
        self._pending = []

    def capture(self, owner, tag):
        """Tag events at their source (e.g. with a scene number)."""
        return _listen(owner, self, lambda event: self._pending.append((tag, event)))

    def drain(self):
        """Transfer pending events without copying or blocking emitters during publication."""
        with _lock:
            batch, self._pending = self._pending, []
        return batch


def emit_event(owner, kind, payload, actor, target="", *, timestamp=None):
    """Record a small display projection. Never serialize the full model response."""
    with _lock:
        # A scoped agent can also be a member of a captured world.
        if not _listeners:
            return
        sinks = [_listeners[x] for x in (owner, getattr(owner, "environment", None))
                 if x is not None and x in _listeners]
        if not sinks:
            return
        subtype = payload.get("type", "")
        style = event_style(kind, subtype)
        text = payload.get("content", "") if style.record_text else ""
        # Rich accepts structured content too; never pass arbitrary objects into study JSON.
        if not isinstance(text, str):
            text = json.dumps(text, ensure_ascii=False) if text is not None else ""
        entry = {"kind": kind, "type": subtype, "speaker": actor, "target": target or "", "text": text}
        if timestamp:
            entry["timestamp"] = timestamp
        if kind == "intervention" and payload.get("justification"):
            entry["justification"] = payload["justification"]
        if payload.get("images") and style.record_text:
            entry["images"] = list(payload["images"])
        # When both the agent and its world feed one stream, prefer the agent's tag.
        seen = set()
        for destination, append in sinks:
            if id(destination) not in seen:
                append(entry)
                seen.add(id(destination))
