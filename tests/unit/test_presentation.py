"""Presentation mechanics; model quality is exercised separately with real calls."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from types import SimpleNamespace

import pytest
from rich.text import Text

from testing_utils import setup
from tinytroupe import config_manager
from tinytroupe.agent import TinyPerson
from tinytroupe.environment import TinyWorld
from tinytroupe.presentation import (
    PresentationActionFilter, PresentationOutput, PresentationPipeline,
    PresentationProcessingError, PresentationTranslator, PresentationTruncator,
)
from tinytroupe.presentation import translator as module

pytestmark = pytest.mark.core


def record(text="Bonjour [bold]ami[/bold]", action_type="TALK"):
    return PresentationOutput("Monk", action_type, text, text)


@pytest.fixture
def translation_client(monkeypatch):
    calls = []

    def send(messages, **kwargs):
        calls.append(copy.deepcopy(messages))
        return module.TranslationResponse(status="translated", source_language="French", text="Hello [bold]friend[/bold]")

    transport = SimpleNamespace(send_message=send)
    monkeypatch.setattr(module, "client", lambda: transport)
    return calls, transport


def test_pipeline_identity_filter_order_and_originals(translation_client):
    calls, _ = translation_client
    original = record()
    assert PresentationPipeline().process(original) is original
    with pytest.raises(FrozenInstanceError):
        original.text = "changed"
    pipeline = PresentationPipeline([
        PresentationActionFilter(include={"THINK"}),
        PresentationTranslator(),
    ])
    assert pipeline.process(original) is None
    assert calls == []
    assert PresentationActionFilter(exclude={"THINK"}).process(original) is original
    assert PresentationActionFilter(include=set()).process(original) is None
    for stage in (
        SimpleNamespace(process=lambda output: "invalid"),
        SimpleNamespace(process=lambda output: replace(output, original_text="altered")),
        SimpleNamespace(process=lambda output: replace(output, target="Someone else")),
    ):
        with pytest.raises(PresentationProcessingError):
            PresentationPipeline([stage]).process(original)


@pytest.mark.parametrize("limit,expected", [(None, "abcdef"), (6, "abcdef"), (3, "abc (...)"), (0, " (...)")])
def test_truncation_preserves_evidence(limit, expected):
    output = PresentationTruncator(limit).process(record("abcdef"))
    assert output.text == expected
    assert output.original_text == "abcdef"
    assert output.original_display == expected


@pytest.mark.parametrize("invalid", [-1, True, 1.5])
def test_invalid_truncation_limit(invalid):
    with pytest.raises(ValueError):
        PresentationTruncator(invalid)


def test_translation_scope_cache_and_original_toggle(translation_client, monkeypatch):
    calls, _ = translation_client
    translator = PresentationTranslator()
    for output in (record("", "TALK"), record("  ", "THINK"), record("payload", "WRITE_DOCUMENT")):
        assert translator.process(output) is output
    assert not calls
    original = record()
    translated = translator.process(original)
    assert translated.display_text() == "\N{GLOBE WITH MERIDIANS} Translated from French to English:\nHello [bold]friend[/bold]"
    assert translated.original_text == original.text
    translator.show_original = True
    assert "\n\nOriginal:\n" + original.text in translator.process(original).display_text()
    assert len(calls) == 1
    translator.target_language = "Portuguese"
    assert translator.process(original).display_text().startswith("\N{GLOBE WITH MERIDIANS} Translated from French to Portuguese:")
    assert len(calls) == 2
    monkeypatch.setitem(config_manager._config, "reasoning_effort", "low")
    translator.process(original)
    assert len(calls) == 3
    translator._CACHE_LIMIT = 2
    translator.process(record("A different passage"))
    assert len(translator._cache) == 2


def test_concurrent_translation_reuses_one_response(translation_client):
    calls, _ = translation_client
    translator = PresentationTranslator()
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(translator.process, [record()] * 16))
    assert len(calls) == 1
    assert all(result.text == results[0].text for result in results)


@pytest.mark.parametrize("response", [
    None,
    module.TranslationResponse(status="translated", source_language="French", text=""),
    module.TranslationResponse(status="translated", source_language="", text="Hello"),
    module.TranslationResponse(status="untranslatable", source_language="Unidentified language", text=""),
    module.TranslationResponse(status="unchanged", source_language="English", text="Changed"),
])
def test_translation_failure_is_explicit_and_not_cached(translation_client, response):
    _, transport = translation_client
    transport.send_message = lambda *args, **kwargs: response
    translator = PresentationTranslator()
    with pytest.raises(PresentationProcessingError):
        translator.process(record())
    assert not translator._cache


def test_already_target_language_stays_unlabeled(translation_client):
    _, transport = translation_client
    transport.send_message = lambda *args, **kwargs: module.TranslationResponse(status="unchanged", source_language="English", text="Hello")
    original = record("Hello")
    assert PresentationTranslator().process(original) is original


def test_agent_raw_history_and_display_are_separate(translation_client):
    person = TinyPerson("Monk")
    action = {"type": "TALK", "content": "Bonjour [bold]ami[/bold]", "target": ""}
    event = {"role": "assistant", "type": "action", "content": {"action": action}}
    person.store_in_memory(event)
    person.presentation_pipeline = PresentationPipeline([PresentationTranslator()])
    before = copy.deepcopy(person.episodic_memory.retrieve_all())
    raw = person.pretty_current_interactions(max_content_length=None)
    assert "Bonjour" in raw and not translation_client[0]
    rendered = person.pretty_current_interactions(presentation=True, max_content_length=None)
    assert "\N{GLOBE WITH MERIDIANS} Translated from French to English:" in rendered and "Bonjour" not in rendered
    assert "[bold]friend[/bold]" in Text.from_markup(rendered).plain
    assert person.episodic_memory.retrieve_all() == before
    person.presentation_pipeline = PresentationPipeline([PresentationActionFilter(include={"THINK"})])
    assert "Bonjour" not in person.pretty_current_interactions(presentation=True)
    assert "Bonjour" in person.pretty_current_interactions()


def test_world_inheritance_delivery_and_replay(translation_client, capsys):
    source, target = TinyPerson("Monk"), TinyPerson("Reader")
    world = TinyWorld("Translation world", [source, target])
    pipeline = PresentationPipeline([PresentationTranslator()])
    world.presentation_pipeline = pipeline
    assert source.get_presentation_pipeline() is pipeline
    target.presentation_pipeline = PresentationPipeline()
    assert target.get_presentation_pipeline() is not pipeline
    target.listen("Bonjour", source=source)
    original = copy.deepcopy(target.episodic_memory.retrieve_all())
    assert "\N{GLOBE WITH MERIDIANS} Translated from French to English:" in capsys.readouterr().out
    assert "Bonjour" in json.dumps(original)
    assert world._displayed_communications_buffer[-1]["content"]["stimuli"][0]["content"] == "Bonjour"
    pipeline.processors[0].show_original = True
    world.pop_and_display_latest_communications()
    assert "Original:" in capsys.readouterr().out
    assert len(translation_client[0]) == 1
    assert target.episodic_memory.retrieve_all() == original
    state = world.encode_complete_state()
    assert "presentation_pipeline" not in state
    assert all("presentation_pipeline" not in agent for agent in state["agents"])
    world.decode_complete_state(state)
    assert world.presentation_pipeline is pipeline
    assert source.get_presentation_pipeline() is pipeline


def test_filtering_world_delivery_has_no_orphan_targets(translation_client, capsys):
    source, first, second = TinyPerson("Monk"), TinyPerson("First"), TinyPerson("Second")
    world = TinyWorld("Filtered world", [source, first, second])
    world.presentation_pipeline = PresentationPipeline([
        PresentationActionFilter(exclude={"TALK"}), PresentationTranslator(),
    ])
    first.listen("Bonjour", source=source)
    second.listen("Bonjour", source=source)
    assert not capsys.readouterr().out
    assert not translation_client[0]
    assert len(world._displayed_communications_buffer) == 2
    world.presentation_pipeline = PresentationPipeline()
    world.pop_and_display_latest_communications()
    rendered = capsys.readouterr().out
    assert "Bonjour" in rendered and "+ -->" in rendered


def test_failed_presentation_does_not_interrupt_action_commit(translation_client, monkeypatch, capsys):
    _, transport = translation_client
    transport.send_message = lambda *args, **kwargs: None
    person = TinyPerson("Monk")
    person.presentation_pipeline = PresentationPipeline([PresentationTranslator()])
    actions = [{"type": "TALK", "content": "Bonjour", "target": ""},
               {"type": "DONE", "content": "", "target": ""}]
    monkeypatch.setattr(person.action_generator, "generate_next_actions",
                        lambda *args: (actions, "assistant", {}, []))
    monkeypatch.setattr(person, "consolidate_episode_memories", lambda: None)
    effects, committed = [], []
    person._mental_faculties = [SimpleNamespace(
        process_action=lambda agent, action: effects.append(action),
        actions_definitions_prompt=lambda: "", actions_constraints_prompt=lambda: "",
    )]
    monkeypatch.setattr(person.action_generator, "on_action_committed", committed.append)
    result = person.act(return_actions=True)
    assert [item["action"] for item in result] == actions
    assert effects == committed == actions
    assert person.actions_count == 2
    assert person.pop_actions_and_get_contents_for("TALK", False) == "Bonjour"
    assert "Presentation error" in capsys.readouterr().out


def test_free_agent_replay_uses_current_pipeline(translation_client, capsys):
    person = TinyPerson("Monk")
    person._display_communication("assistant", {"action": {
        "type": "TALK", "content": "Bonjour", "target": "",
    }}, "action")
    assert "Bonjour" in capsys.readouterr().out
    pipeline = PresentationPipeline([PresentationTranslator()])
    person.presentation_pipeline = pipeline
    state = person.encode_complete_state()
    person.decode_complete_state(state)
    assert person.presentation_pipeline is pipeline
    person.pop_and_display_latest_communications()
    assert "\N{GLOBE WITH MERIDIANS} Translated from French to English:" in capsys.readouterr().out


def test_validator_receives_original_actions(translation_client, monkeypatch):
    import tinytroupe.validation.tiny_person_validator as validation
    person = TinyPerson("Monk")
    person.presentation_pipeline = PresentationPipeline([PresentationTranslator()])
    actions = [{"type": "TALK", "content": "Bonjour", "target": ""},
               {"type": "DONE", "content": "", "target": ""}]
    monkeypatch.setattr(person.action_generator, "generate_next_actions",
                        lambda *args: (actions, "assistant", {}, []))
    monkeypatch.setattr(person, "consolidate_episode_memories", lambda: None)
    requests = []

    def evaluate(messages, **kwargs):
        requests.append(copy.deepcopy(messages))
        if len(requests) == 1:
            return validation.ValidationResponse(questions=["Describe your day."])
        return validation.ValidationResponse(is_complete=True, score=0.5, justification="Test assessment.")

    monkeypatch.setattr(validation, "client", lambda: SimpleNamespace(send_message=evaluate))
    assert validation.TinyPersonValidator.validate_person(person)[0] == 0.5
    assert requests[-1][-1]["content"] == "Bonjour"
    assert translation_client[0]


def test_unsimplified_presentation_preserves_payload(translation_client):
    person = TinyPerson("Monk")
    person.presentation_pipeline = PresentationPipeline([PresentationTranslator()])
    content = {"action": {"type": "TALK", "content": "Bonjour", "target": ""},
               "cognitive_state": {"goals": ["meditate"]}}
    before = copy.deepcopy(content)
    rendered = person._pretty_action("assistant", content, simplified=False, presentation=True)
    assert "\N{GLOBE WITH MERIDIANS} Translated from French to English:" in rendered and "meditate" in rendered
    assert content == before


def test_transport_failure_can_be_retried(translation_client):
    _, transport = translation_client
    translator = PresentationTranslator()

    def fail(*args, **kwargs):
        raise module.httpx.ConnectError("Connection unavailable")

    transport.send_message = fail
    with pytest.raises(PresentationProcessingError, match="Connection unavailable"):
        translator.process(record())
    assert not translator._cache
    transport.send_message = lambda *args, **kwargs: module.TranslationResponse(status="translated", source_language="French", text="Hello")
    assert translator.process(record()).text == "Hello"


def test_translated_paragraphs_and_original_are_separate(translation_client):
    _, transport = translation_client
    transport.send_message = lambda *args, **kwargs: module.TranslationResponse(
        status="translated", source_language="French", text="First paragraph.\n\nSecond paragraph.",
    )
    person = TinyPerson("Monk")
    person.presentation_pipeline = PresentationPipeline([PresentationTranslator(show_original=True)])
    rendered = person._pretty_action("assistant", {"action": {
        "type": "TALK", "content": "Premier paragraphe.\n\nDeuxieme paragraphe.", "target": "",
    }}, presentation=True)
    lines = Text.from_markup(rendered).plain.splitlines()
    assert any(line.strip().endswith("\N{GLOBE WITH MERIDIANS} Translated from French to English:") for line in lines)
    assert any(line.strip().endswith("Original:") for line in lines)
    assert any(line.strip().endswith("First paragraph.") for line in lines)
    assert "" in lines


def test_disabled_display_makes_no_translation_calls(translation_client, monkeypatch):
    person = TinyPerson("Monk")
    person.presentation_pipeline = PresentationPipeline([PresentationTranslator()])
    actions = [{"type": "TALK", "content": "Bonjour", "target": ""},
               {"type": "DONE", "content": "", "target": ""}]
    monkeypatch.setattr(person.action_generator, "generate_next_actions",
                        lambda *args: (actions, "assistant", {}, []))
    monkeypatch.setattr(person, "consolidate_episode_memories", lambda: None)
    assert person.act(communication_display=False, return_actions=True)
    assert not translation_client[0]


def test_widget_escapes_presentation_html():
    from tinytroupe.ui.jupyter_widgets import AgentChatJupyterWidget
    widget = AgentChatJupyterWidget([TinyPerson("Monk")])
    widget.conversation_history = [{
        "sender": "<Monk>", "timestamp": "12:00", "type": "agent",
        "message": "\N{GLOBE WITH MERIDIANS} Translated from French to English:\n<script>alert(1)</script>",
    }]
    widget.update_conversation_display()
    assert "<script>" not in widget.conversation_display.value
    assert "&lt;script&gt;" in widget.conversation_display.value


def test_widget_filtering_does_not_invent_speech(monkeypatch, translation_client):
    import tinytroupe.ui.jupyter_widgets as widgets_module

    person = TinyPerson("Monk")
    person.presentation_pipeline = PresentationPipeline([
        PresentationActionFilter(exclude={"TALK"}), PresentationTranslator(),
    ])
    monkeypatch.setattr(person, "listen_and_act", lambda *args, **kwargs: [
        {"action": {"type": "TALK", "content": "Bonjour", "target": ""}},
    ])
    widget = widgets_module.AgentChatJupyterWidget([person])
    widget.message_input.unobserve(widget._handle_input_change, names="value")
    widget.message_input.value = "Hello"
    monkeypatch.setattr(widget, "start_loading_animation", lambda entry: None)
    monkeypatch.setattr(widget, "stop_loading_animation", lambda: None)
    monkeypatch.setattr(widgets_module.threading, "Thread",
                        lambda target, daemon: SimpleNamespace(start=target))
    widget.send_message()
    assert widget.conversation_history[-1]["type"] == "status"
    assert widget.conversation_history[-1]["message"] == "No visible speech or thoughts."
    assert not translation_client[0]
