import pytest
import logging
logger = logging.getLogger("tinytroupe")

import sys
# Insert paths at the beginning of sys.path (position 0)
sys.path.insert(0, '..')
sys.path.insert(0, '../../')
sys.path.insert(0, '../../tinytroupe/')

from tinytroupe.examples import create_lisa_the_data_scientist, create_oscar_the_architect, create_marcos_the_physician
from tinytroupe.environment import TinyWorld
from testing_utils import *



def _ai_discussion_contribution_is_relevant(conversation, message):
    """Assess topical discussion, including its supporting coordination."""
    return proposition_holds(
        'The message below is a relevant contribution to the discussion of AI products, '
        'technology, or innovation in the supplied conversation. Assess conversational relevance,'
        ' not whether every utterance introduces a new product idea. A clarification or '
        'coordination step that supports this discussion can be relevant without itself '
        'containing substantive product commentary. An unrelated purpose is not made relevant '
        'merely by mentioning a participant or a topical word.'
        f"\n\n## Conversation\n{conversation}\n\n## Message\n{message}"
    )


@pytest.mark.core
@pytest.mark.real_llm
def test_run(setup, focus_group_world):

    # empty world
    world_1 = TinyWorld("Empty land", [])   
    world_1.run(2)

    # world with agents
    world_2 = focus_group_world
    world_2.broadcast("Discuss ideas for a new AI product you'd love to have.")
    world_2.run(2)

    # check integrity of conversation
    for agent in world_2.agents:
        conversation = agent.pretty_current_interactions()
        for msg in agent.episodic_memory.retrieve_all():
            if 'action' in msg['content'] and 'target' in msg['content']['action']:
                assert msg['content']['action']['target'] != agent.name, f"{agent.name} should not have any messages with itself as the target."
            
            # Semantic verification: if it's a TALK action, ensure it relates to AI product discussion
            if 'action' in msg['content'] and msg['content']['action'].get('type') == 'TALK':
                action_content = msg['content']['action'].get('content', '')
                if action_content:  # Only check if there's content
                    assert _ai_discussion_contribution_is_relevant(conversation, action_content), f"{agent.name} made an off-topic contribution: {action_content}"
            
            # TODO stimulus integrity check?
        

@pytest.mark.core
@pytest.mark.real_llm
def test_broadcast(setup, focus_group_world):

    world = focus_group_world
    world.broadcast("""
                Folks, we need to brainstorm ideas for a new baby product. Something moms have been asking for centuries and never got.

                Please start the discussion now.
                """)
    
    for agent in focus_group_world.agents:
        # did the agents receive the message?
        assert "Folks, we need to brainstorm" in agent.episodic_memory.retrieve_first(1)[0]['content']['stimuli'][0]['content'], f"{agent.name} should have received the message."
    
    # Run the world to let agents respond
    world.run(1)
    
    # Semantic verification: check that agent responses relate to baby products or brainstorming
    for agent in focus_group_world.agents:
        recent_actions = agent.episodic_memory.retrieve_first(3)  # Get recent actions
        for msg in recent_actions:
            if 'action' in msg['content'] and msg['content']['action'].get('type') == 'TALK':
                action_content = msg['content']['action'].get('content', '')
                if action_content and len(action_content) > 20:  # Only check substantial responses
                    assert proposition_holds(action_content + " - The message relates to baby products, parenting, or product brainstorming")


@pytest.mark.core
def test_encode_complete_state(setup, focus_group_world):
    world = focus_group_world

    # encode the state
    state = world.encode_complete_state()
    
    assert state is not None, "The state should not be None."
    assert state['name'] == world.name, "The state should have the world name."
    assert state['agents'] is not None, "The state should have the agents."

@pytest.mark.core
def test_decode_complete_state(setup, focus_group_world):
    world = focus_group_world

    name_1 = world.name
    n_agents_1 = len(world.agents)

    # encode the state
    state = world.encode_complete_state()
    
    # screw up the world
    world.name = "New name"
    world.agents = []

    # decode the state back into the world
    world_2 = world.decode_complete_state(state)

    assert world_2 is not None, "The world should not be None."
    assert world_2.name == name_1, "The world should have the same name."
    assert len(world_2.agents) == n_agents_1, "The world should have the same number of agents."



@pytest.mark.core
@pytest.mark.parametrize("case_id", [
    "retained-coordination", "product-question", "anaphoric-clarification",
    "discussion-coordination", "birthday-contact", "shopping",
    "topical-token", "unrelated-coordination",
    "unsignposted-birthday", "unsignposted-shopping",
    "unsignposted-topical-token", "unsignposted-football",
])
@pytest.mark.real_llm
def test_ai_discussion_relevance_controls(case_id):
    """Keep context-sensitive coordination distinct from unrelated conversation."""
    import json
    from pathlib import Path

    fixture = json.loads(
        (Path(__file__).parents[1] / "data/ai_discussion_relevance.json").read_text(
            encoding="utf-8"
        )
    )
    case = fixture["cases"][case_id]
    assert _ai_discussion_contribution_is_relevant(
        fixture["contexts"][case["context"]], case["message"]
    ) is case["expected"]
