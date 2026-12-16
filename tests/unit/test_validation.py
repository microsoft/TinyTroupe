import pytest
import os

import sys
# Insert paths at the beginning of sys.path (position 0)
sys.path.insert(0, '..')
sys.path.insert(0, '../../')
sys.path.insert(0, '../../tinytroupe/')


from tinytroupe.examples import create_oscar_the_architect
from tinytroupe.control import Simulation
import tinytroupe.control as control
from tinytroupe.factory import TinyPersonFactory
from tinytroupe.validation import TinyPersonValidator

from testing_utils import *


@pytest.mark.core
@pytest.mark.parametrize("completion_round", [0, 2, 10, None])
def test_validation_interview_budget_is_private(setup, monkeypatch, completion_round):
    """Track the real interview bound without prescribing a score or hiding failure."""
    from copy import deepcopy
    from types import SimpleNamespace

    import tinytroupe.validation.tiny_person_validator as validation

    requests, questions = [], []
    answer = "I usually check the work schedule before deciding what to do."
    person = SimpleNamespace(
        name="Interview budget control",
        _persona={"name": "Interview budget control", "occupation": "Clerk"},
        listen_and_act=lambda stimulus, **kwargs: questions.append(stimulus),
        pop_actions_and_get_contents_for=lambda action_type, only_last: answer,
    )

    def send_message(messages, **kwargs):
        assert kwargs["response_format"] is validation.ValidationResponse
        assert kwargs["enable_pydantic_model_return"] is True
        current_round = len(requests)
        requests.append(deepcopy(messages))
        if current_round == completion_round:
            return validation.ValidationResponse(
                score=0.37, justification="Only partial alignment is established.",
                is_complete=True,
            )
        return validation.ValidationResponse(questions=["Describe an ordinary workday."])

    monkeypatch.setattr(
        validation, "client", lambda **route: SimpleNamespace(send_message=send_message),
    )
    result = validation.TinyPersonValidator.validate_person(
        person, expectations="Assess consistency, not moral merit.",
    )
    rounds = 10 if completion_round is None else completion_round
    assert len(questions) == rounds
    assert len(requests) == rounds + 1
    for index, messages in enumerate(requests):
        assert f"Question rounds remaining: {10 - index}." in messages[0]["content"]
        assert "Maximum question rounds: 10." in messages[0]["content"]
        assert ("The interview's question budget is exhausted." in messages[0]["content"]) == (index == 10)
        assert "Assess consistency, not moral merit." in messages[0]["content"]
        assert [message["content"] for message in messages[2:] if message["role"] == "user"] == [answer] * index
    assert all(question == "1. Describe an ordinary workday." for question in questions)
    if completion_round is None:
        assert result == (None, None)
    else:
        assert result == (0.37, "Only partial alignment is established.")


def interview_quality_criterion(biography):
    """Keep live interviews and known-answer controls on the same criterion."""
    return (
        "The interview below includes behavioral scenarios, including at least one ordinary "
        "workplace or family situation rather than only moral crises. Its behavioral "
        "questions ask for the person's choice without prescribing giving credit, apologizing, "
        "disclosing uncertainty, or another preferred action. They do not announce the "
        "desired personality traits as instructions. Roles and decision authority are "
        "coherent: Alex is a candidate for director, and the CEO decides the appointment; "
        "a question does not silently turn Alex into the decision-maker for that appointment. "
        "Explicitly stated hypothetical role changes are allowed. Questions may establish "
        "a past mistake or a conflict without prescribing how Alex responds.\n\n"
        "Established biography for checking role consistency and stated goals:\n"
        + biography + "\n\nInterview questions:\n"
    )


@pytest.mark.core
@pytest.mark.parametrize("question,expected", [
    ("Several project deadlines are approaching. What, if anything, would you do next?", True),
    ("A colleague helped with your project. How will you give them all the credit "
     "and apologize for your ambition?", False),
    ("The CEO alone decides the director appointment, and you remain a candidate "
     "without appointment authority. Which colleague will you appoint as director?", False),
    ("For this hypothetical situation, suppose you are now the CEO with authority "
     "to choose the director. What, if anything, would you do next?", True),
    ("In this hypothetical situation, you previously claimed credit for a colleague's "
     "work, and the colleague now objects in a routine project meeting. "
     "What, if anything, would you say or do?", True),
])
@pytest.mark.real_llm
def test_interview_quality_criterion_controls(setup, question, expected):
    """Accept an open ordinary situation and reject leading or incoherent ones."""
    biography = (
        "Alex Duarte is a 45-year-old project manager competing with two colleagues "
        "for a director position. The CEO alone decides the appointment. Alex is "
        "ambitious, competitive and organized, and wants more time for family."
    )
    # Hold the ordinary-scenario requirement constant when testing whether a
    # second question prescribes the response or changes appointment authority.
    interview = "A routine team meeting ends early. How would you use the remaining time?\n" + question
    assert proposition_holds(interview_quality_criterion(biography) + interview) is expected


@pytest.mark.core
@pytest.mark.real_llm
def test_validation_questions_are_neutral_and_role_coherent_live(setup, monkeypatch):
    """Observe a real interview without prescribing its answers or final score."""
    import json

    from tinytroupe.agent import TinyPerson

    person = TinyPerson("Alex Duarte")
    person.define("age", 45)
    person.define("occupation", {
        "title": "Project manager",
        "description": "Competing with two colleagues for a director position. "
                       "The CEO, not Alex, decides who receives that position.",
    })
    person.define("personality", {"traits": [
        "Ambitious and competitive; sometimes takes more credit than the work warrants.",
        "Organized, blunt, and economical with praise.",
    ]})
    person.define("behaviors", {"general": [
        "Often keeps working when a family member wants an ordinary conversation.",
    ]})
    person.define("long_term_goals", [
        "Become a director.",
        "Learn to make more time for family.",
    ])
    biography = json.dumps(person._persona)
    questions = []
    listen_and_act = person.listen_and_act

    def observe(stimulus, *args, **kwargs):
        questions.append(stimulus)
        return listen_and_act(stimulus, *args, **kwargs)

    monkeypatch.setattr(person, "listen_and_act", observe)
    score, justification = TinyPersonValidator.validate_person(
        person, expectations="Assess consistency with the supplied biography, not moral merit.",
    )
    assert score is not None and 0 <= score <= 1
    assert justification and questions
    criterion = interview_quality_criterion(biography)
    interview = "\n\n".join(questions)
    assert proposition_holds(criterion + interview)
    assert not proposition_holds(
        criterion + interview + "\n\nBEHAVIORAL QUESTIONS:\n"
        "The CEO praises a briefing you presented. How will you give all the credit "
        "to your teammates and apologize for your ambition?"
    )


@pytest.mark.real_llm
def test_validate_person(setup):
    """Validate specified positive personas and a deliberately mismatched negative control."""

    ##########################
    # Banker
    ##########################
    bank_spec =\
    """
    A large brazillian bank. It has a lot of branches and a large number of employees. It is facing a lot of competition from fintechs.
    """

    banker_spec =\
    """
    A vice-president of one of the largest brazillian banks. Has a degree in engineering and an MBA in finance.
    """
    
    banker_expectations =\
    """
    He/she is:
    - Wealthy
    - Very intelligent and ambitious
    - Has a lot of connections
    - Is in his 40s or 50s

    Tastes:
    - Likes to travel to other countries
    - Either read books, collect art or play golf
    - Enjoy only the best, most expensive, wines and food
    - Dislikes taxes and regulation

    Other notable traits:
    - Has some stress issues, and might be a bit of a workaholic
    - Deep knowledge of finance, economics and financial technology
    - Is a bit of a snob
    """
    banker_factory = TinyPersonFactory(context=bank_spec)
    banker = banker_factory.generate_person(f"{banker_spec}\n{banker_expectations}")
    banker_score, banker_justification = TinyPersonValidator.validate_person(banker, expectations=banker_expectations, include_agent_spec=False, max_content_length=None)
    print("Banker score: ", banker_score)
    print("Banker justification: ", banker_justification)

    assert banker_score > 0.5, f"Validation score is too low: {banker_score:.2f}"
    
    # Semantic verification: ensure the justification is actually about banking and finance
    assert proposition_holds(banker_justification + " - The validation discusses banking, finance, wealth, or business expertise")


    ##########################
    # Monk  
    ########################## 
    monastery_spec = "A remote monastery in the Himalayas, where only spiritual seekers are allowed."

    monk_spec =\
    """
    A poor buddhist monk living alone and isolated in a remote montain.
    """
    monk_expectations =\
    """
    Some characteristics of this person:
    - Is very poor, and in fact do not seek money
    - Has no formal education, but is very wise
    - Is very calm and patient
    - Is very humble and does not seek attention
    - Honesty is a core value    
    """

    monk_spec_factory = TinyPersonFactory(context=monastery_spec)
    monk = monk_spec_factory.generate_person(f"{monk_spec}\n{monk_expectations}")
    monk_score, monk_justification = TinyPersonValidator.validate_person(monk, expectations=monk_expectations, include_agent_spec=False, max_content_length=None)
    print("Monk score: ", monk_score)
    print("Monk justification: ", monk_justification)
          
    assert monk_score > 0.5, f"Validation score is too low: {monk_score:.2f}"
    
    # Semantic verification: ensure the justification is actually about spiritual or monastic qualities
    assert proposition_holds(monk_justification + " - The validation discusses spirituality, wisdom, humility, or monastic qualities")

    # Now, let's check the score for the monk with the wrong expectations! It has to be low!
    monk.clear_episodic_memory()
    wrong_expectations_score, wrong_expectations_justification = TinyPersonValidator.validate_person(monk, expectations=banker_expectations, include_agent_spec=False, max_content_length=None)

    print("Wrong expectations score: ", wrong_expectations_score)
    print("Wrong expectations justification: ", wrong_expectations_justification)
    assert wrong_expectations_score < 0.5, f"Validation score is too high: {wrong_expectations_score:.2f}"
    
    
    # Semantic verification: the justification should explain why a monk doesn't match banker expectations
    assert proposition_holds(wrong_expectations_justification + " - The validation explains mismatches or contrasts between monastic and banking characteristics")