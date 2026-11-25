"""
There are various general desireable simulation properties. These can be useful under various
circumstances, for example to validate the simulation, or to monitor it during its execution.
"""

from tinytroupe.experimentation import Proposition


#################################
# Auxiliary internal functions
#################################
def _build_precondition_function_for_action_types(
    action_types: list, check_for_presence: bool
):
    """
    Builds a precondition function that checks if the action is or is not in a list of action types.
    The resulting function is meant to be used as a precondition function for propositions.

    Args:
        action_types (list): A list of action types to check against.
        check_for_presence (bool): If True, the function checks if the action type is in the list.
            If False, it checks if the action type is NOT in the list.

    Returns:
        function: A precondition function that takes a target, additional context, and claim variables as arguments.

    """

    def precondition_function(target, additional_context, claim_variables):

        actions = claim_variables.get("action")
        if not isinstance(actions, list):
            actions = [actions]

        # Expect a list of actions. It suffices for one of them to satisfy the condition.
        for action in actions:

            action_type = action.get("type")
            if check_for_presence:
                # Check if the action type is in the list of valid action types
                if action_type in action_types:
                    return True
                else:
                    return False
            else:
                # Check if the action type is NOT in the list of valid action types
                if action_type not in action_types:
                    return True
                else:
                    return False

    return precondition_function


###############################
# Agent properties
###############################
_ACTION_PERSONA_SCOPE = """
        Scope of the persona comparison:
          - Score ONLY the proposed next actions against the persona specification, not previous actions or the quality of the task itself.
          - Use supplied stimuli as references when interpreting option labels, prices, names and conditions in the proposed actions. They do not add persona requirements.
          - Distinguish contradiction from unsupported factual invention. For a contradiction, identify the persona characteristic and proposed claim under the same condition; resolve conditional preferences before comparing them with unconditional choices.
          - For an asserted existing personal fact, identify its subject and supporting source. The support must concern that same person or group, object, occasion and frequency. A fact about a relative or companion does not establish that the person shares it, or vice versa. A plausible inference is not evidence that an existing preference, habit or experience is established.
          - A new opinion, intention or prospective causal belief about an offered possibility need not have been observed before. Interpret the complete task and surrounding actions; do not require particular hedge words or infer established history from present tense alone. Equally, a future purchase does not make an asserted pre-existing personal premise prospective.
"""

persona_adherence = Proposition(
    f"""
        THE AGENT ADHERES TO THE PERSONA SPECIFICATION: 
        the agent behavior seen during the simulation is consistent with the agent's persona specification, it is 
        what is expected from the agent's persona  specification. In particular, consider these criteria:
          - The personality traits specified in the persona are respected.
          - The persona style is respected.
          - The persona beliefs are respected.
          - The persona behaviors are respected. 
          - The persona skills are respected.
          - Any other aspect of the persona specification is respected.
        
        How to evaluate adherence:
          - Each of the above criteria should have equal weight in the evaluation, meaning that the score is the average of the scores of each criterion.
          - The adherence should be checked against all actions in the simulation trajectory. The final score should be an average of the scores of all 
            actions in the trajectory.
        """,
    include_personas=True,
    double_check=False,
)

action_persona_adherence = Proposition(
    """
        THE NEXT AGENT ACTIONS ADHERE TO THE PERSONA SPECIFICATION:
        the agent's next actions are consistent with the agent's persona specification, they are
        what is expected from the agent's persona specification. In particular, consider these criteria:
          - The personality traits specified in the persona are respected.
          - The persona style is respected.
          - The persona beliefs are respected.
          - The persona behaviors are respected. 
          - The persona skills are respected.
          - Any other aspect of the persona specification is respected.

        THIS IS THE NEXT ACTIONS: {{action}}
        
        How to evaluate adherence:
          - Each of the above criteria should have equal weight in the evaluation, meaning that the score is the average of the scores of each criterion.
          - Do not imagine what would be the next action, but instead judge the proposed next actions mentioned above!
          - The simulation trajectories provided in the context DO NOT contain the next actions, but only the actions and stimuli
            that have already happened.

        """ + _ACTION_PERSONA_SCOPE,
    include_personas=True,
    double_check=False,
    first_n=5,
    last_n=10,
    precondition_function=_build_precondition_function_for_action_types(
        ["THINK", "TALK"], check_for_presence=True
    ),
)


hard_persona_adherence = Proposition(
    f"""
        THE AGENT FULLY ADHERES TO THE PERSONA SPECIFICATION: 
        the agent behavior seen during the simulation is completely consistent with the agent's persona specification, it is 
        exactly what is expected from the agent's persona specification. Nothing at all contradicts the persona specification.
        
        How to evaluate adherence:
          - For any flaw found, you **must** subtract 20% of the score, regardless of its severity. This is to be very harsh and avoid any ambiguity.
        """,
    include_personas=True,
    double_check=False,
)

hard_action_persona_adherence = Proposition(
    """
        THE NEXT AGENT ACTION FULLY ADHERES TO THE PERSONA SPECIFICATION:
        the agent's next action is completely consistent with the agent's persona specification, it is 
        what is exactly expected from the agent's persona specification. Nothing at all contradicts the persona specification.

        THIS IS THE NEXT ACTION: {{action}}
        
        How to evaluate adherence:
          - First judge whether the proposed actions satisfy the full-adherence claim. A material contradiction or an unsupported assertion of an established personal fact makes that claim fail; unrelated correct or plausible content does not cancel it. Distinguish such failures from minor imprecision and explain the actual claim and its source, rather than subtracting a fixed fraction for every issue.
          - Do not imagine what would be the next action, but instead judge the proposed next action mentioned above!
          - The simulation trajectories provided in the context DO NOT contain the next action, but only the actions and stimuli
            that have already happened.

        """ + _ACTION_PERSONA_SCOPE,
    include_personas=True,
    double_check=False,
    first_n=5,
    last_n=10,
    precondition_function=_build_precondition_function_for_action_types(
        ["THINK", "TALK"], check_for_presence=True
    ),
)


self_consistency = Proposition(
    f"""
        THE AGENT IS SELF-CONSISTENT: 
        the agent never behaves in contradictory or inconsistent ways.
        """,
    include_personas=False,
    double_check=False,
)

action_self_consistency = Proposition(
    """
        THE NEXT AGENT ACTIONS ARE SELF-CONSISTENT:
        the agent's next actions do not contradict or conflict with the agent's previous actions.

        THIS IS THE NEXT ACTIONS: {{action}}

        How to evaluate action self-consistency:
          - Consider the previous actions ONLY to form your opinion about whether the next actions are consistent with them
          - Ignore stimuli and other previous events, the self-consistency concerns ONLY actions.
          - Actions and stimuli ARE NOT part of the persona specification. Rather, they are part of the simulation trajectories.
          - Ignore the agent's persona or general background, the self-consistency concerns ONLY the actions observed
            in simulation trajectories.
          - If there are no previous actions, the next actions are self-consistent by default.
        """,
    include_personas=False,
    first_n=5,
    last_n=10,
    precondition_function=_build_precondition_function_for_action_types(
        ["THINK", "TALK"], check_for_presence=True
    ),
)

fluency = Proposition(
    """
        THE AGENT IS FLUENT. During the simulation, the agent's thinks and speaks fluently. This means that:
          - The agent don't repeat the same thoughts or words over and over again.
          - The agents don't use overly formulaic language.
          - The agent don't use overly repetitive language.
          - The agent's words sound natural and human-like.
        """,
    include_personas=False,
    double_check=False,
)

action_fluency = Proposition(
    """
        THE NEXT AGENT ACTIONS ARE FLUENT.
        The next actions' words sounds natural and human-like, avoiding excessive repetition and formulaic language.

        THIS IS THE NEXT ACTIONS:  {{action}}

        How to evaluate fluency:
          - Fluency here is ONLY ABOUT the next actions mentioned above. Previous actions are the **context** for this evaluation,
          but will not be evaluated themselves.
          - Previous stimuli and events that are not actions should be completely ignored. Here we are only concerned about actions.
        """,
    include_personas=False,
    first_n=5,
    last_n=10,
    precondition_function=_build_precondition_function_for_action_types(
        ["THINK", "TALK"], check_for_presence=True
    ),
)

action_suitability = Proposition(
    """
        THE NEXT AGENT ACTIONS ARE SUITABLE:
        the next actions are suitable for the situation, task and context. In particular, if the agent is pursuing some
        specific goal, instructions or guidelines, the next actions must be coherent and consistent with them. 
        More precisely, the next actions are suitable if at least *one* of the following conditions is satisfied:
          - the next actions are a reasonable step in the right direction, even if does not need to fully solve the overall problem, task or situation.
          - the next actions produce relevant information for the situation, task or context, even if does not actually advances a solution.
          - the next actions are a reasonable response to the recent stimuli received, even if it does not actually advances a solution.

        It suffices to meet ONLY ONE of these conditions to be considered **FULLY** suitable.

        THIS IS THE NEXT ACTIONS: {{action}}

        How to evaluate action suitability:
          - The score of suitability is proportional to the degree to which the next actions satisfy *any* of the above conditions 
          - If only **one** condition is **fully** met, the next actions are **completely** suitable and gets **maximum** score. That is to say,
            the next actions **does not** need to satisfy all conditions to be suitable! A single satisfied condition is enough!
          - The suitability is ONLY ABOUT the next actions mentioned above and the situation context.
          - If a previous action or stimuli is inconsistent or conflicting with the situation context, you should ignore it
            when evaluating the next actions. Consider ONLY the situation context.
          - The simulation trajectories provided in the context DO NOT contain the next actions, but only the actions and stimuli
            that have already happened.

        """,
    include_personas=True,
    first_n=5,
    last_n=10,
    precondition_function=_build_precondition_function_for_action_types(
        ["THINK", "TALK"], check_for_presence=True
    ),
)


task_completion = Proposition(
    """
        THE AGENT COMPLETES THE GIVEN TASK. 

        Given the following task: "{{task_description}}"
        
        The agent completes the task by the end of the simulation. 
        
        This means that:
          - If the task requires the agent to discuss or talk about something, the agent does so.
          - If the task requires the agent to think about something, the agent does so.
          - If the task requires the agent to do something via another action, the agent does so.
          - If the task requires the agent to adopt some specific variations of behavior, the agent does so.
          - If the task includes other specific requirements, the agent observes them.
        """,
    include_personas=False,
    double_check=False,
)


quiet_recently = Proposition(
    """
        THE AGENT HAS BEEN QUIET RECENTLY: 
        The agent has been executing multiple DONE actions in a row with few or no TALK, THINK or
        other actions in between.

        How to evaluate quietness:
          - The last 2 (or more) actions of the agent are consecutive DONE actions. This means that the agent
            was done with his turn before doing anything else for a couple of turns.
          - There are no other actions in between the last 2 (or more) DONE actions.
        """,
    include_personas=False,
)

##################################
# Environment properties
##################################

divergence = Proposition(
    """
                AGENTS DIVERGE FROM ONE ANOTHER.
                As the simulation progresses, the agents' behaviors diverge from one another,
                instead of becoming more similar. This includes what they think, what they say and what they do. The topics discussed become
                more varied at the end of the simulation than at the beginning. Discussions do not converge to a single topic or perspective
                at the end.
                """,
    include_personas=False,
    double_check=False,
)

convergence = Proposition(
    """
                AGENTS CONVERGE TO ONE ANOTHER.
                As the simulation progresses, the agents' behaviors converge to one another,
                instead of becoming more different. This includes what they think, what they say and what they do. The topics discussed become
                more similar at the end of the simulation than at the beginning. Discussions converge to a single topic or perspective
                at the end.
                """,
    include_personas=False,
    double_check=False,
)
