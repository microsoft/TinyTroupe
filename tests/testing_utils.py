"""
Testing utilities.
"""
import os
import sys
import logging
from time import sleep
from pydantic import BaseModel

sys.path.insert(0, '../../tinytroupe/')
sys.path.insert(0, '../../')
sys.path.insert(0, '..')

from tinytroupe.clients import client, force_api_cache
from tinytroupe import control
from tinytroupe.agent import TinyPerson
from tinytroupe.environment import TinyWorld, TinySocialNetwork
from tinytroupe.factory import TinyPersonFactory
from tinytroupe.factory.tiny_factory import TinyFactory
import pytest
import importlib

import conftest

##################################################
# global constants
##################################################
EXPORT_BASE_FOLDER = os.path.join(os.path.dirname(__file__), "outputs/exports")
TEMP_SIMULATION_CACHE_FILE_NAME = os.path.join(os.path.dirname(__file__), "simulation_test_case.cache.json")

# Fixed datetime used by TinyWorld in tests to ensure API cache keys remain
# stable across CI runs.  Without this, datetime.now() would produce a
# different system prompt on each run, invalidating cached LLM responses.
from datetime import datetime as _dt
FIXED_TEST_DATETIME = _dt(2025, 1, 1, 12, 0, 0)

# Note: API caching is now configured in conftest.py via pytest_configure hook
# to ensure CLI options (--use_cache, --refresh_cache) are parsed before configuration


##################################################
# File management
##################################################

def remove_file_if_exists(file_path):
    """
    Removes the file at the given path if it exists.
    """
    if os.path.exists(file_path):
        os.remove(file_path)

# remove temporary files
remove_file_if_exists(TEMP_SIMULATION_CACHE_FILE_NAME)


##################################################
# Simulation checks utilities
##################################################
def contains_action_type(actions, action_type):
    """
    Checks if the given list of actions contains an action of the given type.
    """
    
    for action in actions:
        if action["action"]["type"] == action_type:
            return True
    
    return False

def contains_action_content(actions:list, action_content: str):
    """
    Checks if the given list of actions contains an action with the given content.
    """
    
    for action in actions:
        # checks whether the desired content is contained in the action content
        if action_content.lower() in action["action"]["content"].lower():
            return True
    
    return False

def contains_stimulus_type(stimuli, stimulus_type):
    """
    Checks if the given list of stimuli contains a stimulus of the given type.
    """
    
    for stimulus in stimuli:
        if stimulus["type"] == stimulus_type:
            return True
    
    return False

def contains_stimulus_content(stimuli, stimulus_content):
    """
    Checks if the given list of stimuli contains a stimulus with the given content.
    """
    
    for stimulus in stimuli:
        # checks whether the desired content is contained in the stimulus content
        if stimulus_content.lower() in stimulus["content"].lower():
            return True
    
    return False

def terminates_with_action_type(actions, action_type):
    """
    Checks if the given list of actions terminates with an action of the given type.
    """
    
    if len(actions) == 0:
        return False
    
    return actions[-1]["action"]["type"] == action_type


class PropositionAssessment(BaseModel):
    """Evidence and verdict for a stated proposition."""

    justification: str
    holds: bool


def assess_proposition(proposition: str) -> PropositionAssessment:
    """Return both the verdict and the evidence the evaluator used to reach it."""
    system_prompt = (
        "Check whether the following proposition is true or false. Assess only the "
        "requirements it states; do not add requirements or weaken its quantifiers. "
        "Give a concise justification grounded in the supplied text or facts, then "
        "report whether the proposition holds. Identify the specific contradiction "
        "or missing support for a false verdict. Return the required JSON structure."
        " Treat conjunctive requirements as all mandatory, including exclusions. "
        "Check a prohibition against its entire stated set, not only some members: "
        "one counterexample violates 'none' or 'every'. The holds verdict must agree "
        "with the justification; a violated requirement or missing necessary support "
        "makes it false even when the other requirements are satisfied."
        " Judge explicit commitments in context, not a stronger interpretation: "
        "asking what someone would say or do does not prescribe a preferred response, "
        "and mentioning a topic or relationship does not require endorsing it."
        " For a claim about a supplied passage, assess that passage against the stated "
        "criterion. Do not demand independent real-world verification of its subjects "
        "unless the criterion asks for that verification."
    )
    assessment = client().send_message(
        [{"role": "system", "content": system_prompt},
         {"role": "user", "content": f"Proposition: {proposition}"}],
        response_format=PropositionAssessment,
        enable_pydantic_model_return=True,
    )
    if assessment is None:
        raise ValueError("The proposition evaluator returned no assessment.")
    logging.getLogger("tinytroupe").debug(
        "Proposition assessment: %s", assessment.model_dump()
    )
    return assessment


def proposition_holds(proposition: str) -> bool:
    """Judge a proposition's stated requirements."""
    return assess_proposition(proposition).holds


def create_test_system_user_message(user_prompt, system_prompt="You are a helpful AI assistant."):
    """
    Creates a list containing one system message and one user message. 
    """
    
    messages = [{"role": "system", "content": system_prompt}]
    
    if user_prompt is not None:
        messages.append({"role": "user", "content": user_prompt})
    
    return messages

def agents_personas_are_equal(agent1, agent2, ignore_name=False):
    """
    Checks if the configurations of two agents are equal.
    """

    ignore_keys = []
    if ignore_name:
        ignore_keys.append("name")
    
    for key in agent1._persona.keys():
        if key in ignore_keys:
            continue
        
        if agent1._persona[key] != agent2._persona[key]:
            return False
    
    return True

def agent_first_name(agent):
    """
    Returns the first name of the agent.
    """
    return agent.name.split()[0]
############################################################################################################
# I/O utilities
############################################################################################################

def get_relative_to_test_path(path_suffix):
    """
    Returns the path to the test file with the given suffix.
    """
    
    return os.path.join(os.path.dirname(__file__), path_suffix)


############################################################################################################
# Fixtures
############################################################################################################

@pytest.fixture(scope="function")
def focus_group_world():
    import tinytroupe.examples as examples   
    
    world = TinyWorld("Focus group", [examples.create_lisa_the_data_scientist(), examples.create_oscar_the_architect(), examples.create_marcos_the_physician()])
    return world

#
# This always runs before tests to ensure entities are reset
#
@pytest.fixture(scope="function", autouse=True)
def setup():
    control.reset()
    TinyPerson.clear_agents()
    TinyWorld.clear_environments()
    TinyFactory.clear_factories()
    TinyPersonFactory.clear_factories()

    # Pin TinyWorld's default datetime so that agent prompts (which include
    # the current datetime) produce stable API cache keys across test runs.
    TinyWorld.default_initial_datetime = FIXED_TEST_DATETIME

    yield

    # Restore production default after each test
    TinyWorld.default_initial_datetime = None