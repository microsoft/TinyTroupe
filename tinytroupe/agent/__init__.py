"""
This module provides the main classes and functions for TinyTroupe's  agents.

Agents are the key abstraction used in TinyTroupe. An agent is a simulated person or entity that can interact with other agents and the environment, by
receiving stimuli and producing actions. Agents have cognitive states, which are updated as they interact with the environment and other agents.
Agents can also store and retrieve information from memory, and can perform actions in the environment. Different from agents whose objective is to
provide support for AI-based assistants or other such productivity tools, **TinyTroupe agents aim at representing human-like behavior**, which includes
idiossincracies, emotions, and other human-like traits, that one would not expect from a productivity tool.

The overall underlying design is inspired mainly by Cognitive Psychology, which is why agents have various internal cognitive states, such as attention, emotions, and goals.
It is also why agent memory, differently from other LLM-based agent platforms, has subtle internal divisions, notably between episodic and semantic memory.
Some behaviorist concepts are also present, such as the explicit and decoupled concepts of "stimulus" and "response" in the `listen` and `act` methods, which are key abstractions
to understand how agents interact with the environment and other agents.
"""

import logging

from pydantic import BaseModel

import tinytroupe.utils as utils

logger = logging.getLogger("tinytroupe")

###########################################################################
# Types and constants
###########################################################################
from typing import Any, List, Optional, TypeVar, Union

Self = TypeVar("Self", bound="TinyPerson")
AgentOrWorld = Union[Self, Any]


###########################################################################
# Data structures to enforce output format during LLM API call.
###########################################################################
class Action(BaseModel):
    type: str
    content: str
    target: str
    images: Optional[List[str]] = None  # image IDs for SHOW actions (e.g., ["img_1", "img_2"])


class CognitiveState(BaseModel):
    """The agent's state at the end of the action sequence in this response, not the state before planning or speaking. A question already answered by this response's TALK is no longer an unfinished answer task. Keep genuinely unfinished or durable goals, including goals waiting for information, and distinguish them from that completed answer. An attempted tool use is not evidence that an external outcome succeeded; require actual feedback for such a claim."""

    goals: str
    context: list[str]
    attention: str
    emotions: str


class CognitiveActionModel(BaseModel):
    action: Action
    cognitive_state: CognitiveState


class CognitiveActionModelWithReasoning(BaseModel):
    reasoning: str
    action: Action
    cognitive_state: CognitiveState


# New multi-action response formats (sequence per turn)
class CognitiveActionsModel(BaseModel):
    actions: List[Action]
    cognitive_state: CognitiveState


class CognitiveActionsModelWithReasoning(BaseModel):
    reasoning: str
    actions: List[Action]
    cognitive_state: CognitiveState


###########################################################################
# Exposed API
###########################################################################
# from. grounding ... ---> not exposing this, clients should not need to know about detailed grounding mechanisms
from .memory import (
    EpisodicConsolidator,
    EpisodicMemory,
    ReflectionConsolidator,
    SemanticMemory,
)
from .mental_faculty import (
    CustomMentalFaculty,
    FilesAndWebGroundingFaculty,
    RecallFaculty,
    TinyToolUse,
)
from .tiny_person import TinyPerson
from .action_sampler import ActionDistribution, ActionOption, ActionSampler, ActionSamplingError

__all__ = [
    "SemanticMemory",
    "EpisodicMemory",
    "EpisodicConsolidator",
    "ReflectionConsolidator",
    "CustomMentalFaculty",
    "RecallFaculty",
    "FilesAndWebGroundingFaculty",
    "TinyToolUse",
    "TinyPerson",
    "ActionDistribution",
    "ActionOption",
    "ActionSampler",
    "ActionSamplingError",
]
