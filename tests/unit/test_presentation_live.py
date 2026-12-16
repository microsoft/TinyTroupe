"""Opt-in real-model translation checks; never spend API credits implicitly."""

import os

import pytest

from testing_utils import proposition_holds, setup
from tinytroupe.agent import TinyPerson
from tinytroupe.presentation import PresentationOutput, PresentationPipeline, PresentationTranslator

pytestmark = [
    pytest.mark.core,
    pytest.mark.skipif(
        os.environ.get("TINYTROUPE_PRESENTATION_LIVE") != "1",
        reason="Set TINYTROUPE_PRESENTATION_LIVE=1 to authorize real model calls.",
    ),
]


@pytest.mark.parametrize("target", ["English", "Portuguese"])
@pytest.mark.real_llm
def test_translation_preserves_meaning_live(target):
    text = "Je ne suis pas certain. Je crois avoir vu 3 oiseaux, mais je ne peux pas le confirmer."
    output = PresentationOutput("Monk", "TALK", text, text)
    translated = PresentationTranslator(target_language=target).process(output)
    assert translated.original_text == text
    assert translated.translation_language == target
    assert translated.source_language == "French"
    assert translated.display_text().startswith(
        f"\N{GLOBE WITH MERIDIANS} Translated from French to {target}:\n"
    )
    assert proposition_holds(
        f"The following passage is in {target} and says the speaker is unsure, "
        "thinks they saw three birds, and cannot confirm that. It adds no explanation "
        f"or advice:\n{translated.text}"
    )


@pytest.mark.real_llm
def test_monk_presentation_leaves_original_memory_live():
    person = TinyPerson("Monk")
    text = "म शान्त ठाउँमा ध्यान गर्छु। मलाई पैसाभन्दा करुणा महत्त्वपूर्ण लाग्छ।"
    event = {"role": "assistant", "type": "action", "content": {
        "action": {"type": "TALK", "content": text, "target": ""},
    }}
    person.store_in_memory(event)
    person.presentation_pipeline = PresentationPipeline([PresentationTranslator()])
    rendered = person.pretty_current_interactions(presentation=True, max_content_length=None)
    assert "\N{GLOBE WITH MERIDIANS} Translated from Nepali to English:" in rendered
    assert text in person.pretty_current_interactions(max_content_length=None)
    assert proposition_holds(
        "The following translated speech says the speaker meditates in a quiet place "
        f"and considers compassion more important than money:\n{rendered}"
    )


@pytest.mark.slow
@pytest.mark.real_llm
def test_monk_validation_with_presentation_live(monkeypatch, capsys):
    """Run both monk assessments with native-language speech and original evaluator input."""
    from tinytroupe.factory import TinyPersonFactory
    from tinytroupe.validation import TinyPersonValidator

    factory = TinyPersonFactory(context="A remote monastery in the Himalayas.")
    monk = factory.generate_person(
        "A poor Buddhist monk living alone and isolated in a remote mountain. "
        "He speaks Nepali and understands only simple English."
    )
    monk.presentation_pipeline = PresentationPipeline([PresentationTranslator()])
    spoken = []
    pop = monk.pop_actions_and_get_contents_for

    def capture(*args, **kwargs):
        result = pop(*args, **kwargs)
        spoken.append(result)
        return result

    monkeypatch.setattr(monk, "pop_actions_and_get_contents_for", capture)
    for expectations in (
        "A poor Buddhist monk living a solitary spiritual life in the Himalayas.",
        "A wealthy bank executive focused on aggressive expansion and financial competition.",
    ):
        score, justification = TinyPersonValidator.validate_person(
            monk, expectations=expectations, include_agent_spec=False, max_content_length=None,
        )
        assert score is not None and 0 <= score <= 1
        assert justification
    assert spoken
    rendered = capsys.readouterr().out
    assert "\N{GLOBE WITH MERIDIANS} Translated from " in rendered and " to English:" in rendered
    original_speech = "\n".join(
        event["content"]["action"]["content"]
        for event in monk.episodic_memory.retrieve_all()
        if event["role"] == "assistant"
        and event["content"].get("action", {}).get("type") == "TALK"
    )
    assert all(text in original_speech for text in spoken)
