"""Data-only, text conversation branches of TinyPerson (not a simulation/world loader)."""

from copy import deepcopy

from .tiny_person import TinyPerson


def _text_events(events):
    """Keep the perceived text, not media attachments or paths to resolve later."""
    events = deepcopy(events)
    for event in events:
        content = event.get("content")
        if isinstance(content, dict):
            for stimulus in content.get("stimuli", []):
                stimulus.pop("images", None)
                stimulus.pop("image_refs", None)
    return events


def conversation_state(person: TinyPerson) -> dict:
    """Capture inert persona, cognition and memories. Never serialize a faculty or connector."""
    episodes = person.episodic_memory
    return {
        "persona": person._persona,
        "mental_state": {**person._mental_state, "accessible_agents": []},
        "memory": _text_events(episodes.memory),
        "buffer": _text_events(episodes.episodic_buffer),
        "fixed_prefix_length": episodes.fixed_prefix_length,
        "lookback_length": episodes.lookback_length,
        "semantic": person.semantic_memory.memories,
        "episode_events": person._current_episode_event_count,
        "actions_count": person.actions_count,
        "stimuli_count": person.stimuli_count,
    }


class _InterviewPerson(TinyPerson):
    """An interview has no world, tools, embedding lookups or live image inputs."""

    def retrieve_relevant_memories_for_current_context(self, top_k=7):
        # Without the world's embedding index we can still use the activated
        # memories and recent consolidated text, without another model call.
        recalled = list(self._mental_state["working_semantic_memory"] or [])
        for engram in self.semantic_memory.memories[-top_k:]:
            text = engram.get("content") if isinstance(engram, dict) else engram
            if isinstance(text, str) and text not in recalled:
                recalled.append(text)
        return recalled


def interview_turn(name, persona, state, question, *, fresh):
    """Restore a text branch and advance it by one normal TinyPerson action sequence."""
    if not isinstance(persona, dict) or persona.get("name") != name:
        raise ValueError("Invalid interview persona.")
    person = _InterviewPerson(name)
    person._persona.update(persona)
    if state is not None:
        person._mental_state.update(state["mental_state"], accessible_agents=[])
        person.episodic_memory.memory = _text_events(state["memory"])
        person.episodic_memory.episodic_buffer = _text_events(state["buffer"])
        person.episodic_memory.fixed_prefix_length = state["fixed_prefix_length"]
        person.episodic_memory.lookback_length = state["lookback_length"]
        person.semantic_memory.memories = state["semantic"]
        person._mental_state["working_semantic_memory"] = person.retrieve_relevant_memories_for_current_context()
        person._current_episode_event_count = state["episode_events"]
        person.actions_count = state["actions_count"]
        person.stimuli_count = state["stimuli_count"]

    frame = "You are now in a private interview. Answer the interviewer directly with a TALK action."
    if fresh:
        frame += " This interview began from your persona alone. Do not claim memories of the simulation."
    person.listen(f"{frame}\n\nInterviewer: {question}", communication_display=False)
    actions = person.act(return_actions=True, communication_display=False, max_sequence_attempts=1)
    speech = [a["action"]["content"].strip() for a in actions if a["action"].get("type") == "TALK"
              and isinstance(a["action"].get("content"), str) and a["action"]["content"].strip()]
    return "\n\n".join(speech), conversation_state(person)
