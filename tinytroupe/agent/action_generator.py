import copy
import hashlib
import json
import statistics
from pathlib import Path

import tinytroupe.utils as utils
from tinytroupe.clients import client
from tinytroupe.control import current_simulation, transactional
from tinytroupe.experimentation import Proposition
from tinytroupe.utils import JsonSerializableRegistry
from tinytroupe.validation import propositions
from tinytroupe.agent.action_sampler import (
    ActionDistribution, ActionSampler, ActionSamplingError,
)


class ActionGenerator(JsonSerializableRegistry):

    serializable_attributes = [
        "model_profiles",
        "max_attempts", "enable_quality_checks", "enable_regeneration",
        "enable_direct_correction", "enable_quality_check_for_persona_adherence",
        "enable_quality_check_for_selfconsistency", "enable_quality_check_for_fluency",
        "enable_quality_check_for_suitability", "enable_quality_check_for_similarity",
        "continue_on_failure", "quality_threshold", "max_action_similarity",
        "enable_reasoning_step", "enable_multi_action_output", "enable_grounding_checks",
        "enable_action_sampling", "enable_distribution_checks", "action_sampler",
        "_pending_selection", "last_distribution_diagnostics",
        "regeneration_attempts", "direct_correction_attempts", "regeneration_failures",
        "direct_correction_failures", "regeneration_scores", "direct_correction_scores",
        "total_actions_produced", "total_original_actions_succeeded",
    ]

    def __init__(
        self,
        max_attempts=2,
        enable_quality_checks=True,
        enable_regeneration=True,
        enable_direct_correction=False,  # TODO enable_direct_correction not working very well yet
        enable_quality_check_for_persona_adherence=True,
        enable_quality_check_for_selfconsistency=True,
        enable_quality_check_for_fluency=True,
        enable_quality_check_for_suitability=False,
        enable_quality_check_for_similarity=False,
        continue_on_failure=True,
        quality_threshold=7,
        max_action_similarity=0.6,
        enable_reasoning_step=True,
        enable_multi_action_output=True,
        enable_grounding_checks=True,
        enable_action_sampling=True,
        action_sampler=None,
        enable_distribution_checks=True,
        *,
        model_profiles: dict[str, str] | None = None,
    ):
        """
        Initializes the ActionGenerator.

        Args:
            max_attempts (int): The maximum number of attempts to generate an action.
            model_profiles: Operation-to-profile assignments for this generator's private
                grounding checks and repairs. Actor proposals and realizations belong to TinyPerson.
            enable_quality_checks (bool): Master switch for semantic action verification:
              enabled quality scores, distribution grounding, and turn/selection checks.
              If False, only deterministic structural validation runs; sampling uses
              proposal and realization calls without semantic checks or corrections.
            enable_regeneration (bool): Whether to try to make the agent regenerate the action if the first attempt fails.
            enable_direct_correction (bool): Whether to directly correct the action if the first attempt fails, without asking the agent to regenerate it.
            enable_quality_check_for_persona_adherence (bool): Whether to check the action for persona adherence.
            enable_quality_check_for_selfconsistency (bool): Whether to check the action for self-consistency.
            enable_quality_check_for_fluency (bool): Whether to check the action for fluency.
            enable_quality_check_for_suitability (bool): Whether to check the action for suitability.
            continue_on_failure (bool): Whether to return the last tentative action, even if it fails to pass quality checks.
               Presumably, the last tentative action is the one that is most likely to be correct, since it has gone through the most iterations of regeneration and correction.
            quality_threshold (int): The minimum score for each quality check for the action to be considered good quality.
            enable_reasoning_step (bool): Whether to include a separate factual grounding note before actions.
              Enabled by default. This is an out-of-world implementation check, not the person's thoughts
              or an additional psychological faculty. It is independent of the model's reasoning effort.
              The note is not committed to the person's cognitive state or episodic memory.
            enable_multi_action_output (bool): If True, the LLM is expected to output the full sequence of actions for the turn (ending with DONE).
            enable_grounding_checks (bool): When enable_quality_checks is True, check
              factual grounding of the complete turn before commitment. Adds one model call normally and
              at most max_attempts field-local corrections and rechecks when either
              regeneration or direct correction is enabled. Grounding failure raises
              even when continue_on_failure is True.
            enable_action_sampling (bool): Elicit private behavioral alternatives and
              externally select one per turn before ordinary action generation.
              Enabled by default. When enable_quality_checks is True, selection consistency
              is checked even if factual grounding is disabled. Structural validation
              always applies; retries never redraw the same pending choice.
            action_sampler (ActionSampler, optional): Independent, serializable sampler.
              Defaults to a new sampler initialized from system entropy.
            enable_distribution_checks (bool): When enable_quality_checks is True,
              check every option before sampling. Uses the same correction bound
              and switches; failure leaves the sampler's random state unchanged.
        """

        self.model_profiles = dict(model_profiles or {})
        self.max_attempts = max_attempts
        self.regeneration_attempts = 0
        self.direct_correction_attempts = 0

        self.enable_quality_checks = enable_quality_checks
        self.enable_regeneration = enable_regeneration
        self.enable_direct_correction = enable_direct_correction
        self.enable_multi_action_output = enable_multi_action_output
        self.enable_grounding_checks = enable_grounding_checks
        self.enable_action_sampling = enable_action_sampling
        self.enable_distribution_checks = enable_distribution_checks
        self.last_distribution_diagnostics = []
        self.action_sampler = action_sampler if action_sampler is not None else ActionSampler()
        self._pending_selection = None

        self.enable_quality_check_for_persona_adherence = (
            enable_quality_check_for_persona_adherence
        )
        self.enable_quality_check_for_selfconsistency = (
            enable_quality_check_for_selfconsistency
        )
        self.enable_quality_check_for_fluency = enable_quality_check_for_fluency
        self.enable_quality_check_for_suitability = enable_quality_check_for_suitability
        self.enable_quality_check_for_similarity = enable_quality_check_for_similarity

        self.continue_on_failure = continue_on_failure
        self.quality_threshold = quality_threshold
        self.max_action_similarity = max_action_similarity

        self.enable_reasoning_step = enable_reasoning_step

        self._initialize_quality_propositions()

        # initialize statistics
        self.regeneration_failures = 0
        self.direct_correction_failures = 0
        self.regeneration_scores = []
        self.direct_correction_scores = []
        self.total_actions_produced = 0
        self.total_original_actions_succeeded = 0

    def _initialize_quality_propositions(self):
        """Keep evaluation objects agent-local and outside serialized generator state."""
        self.action_persona_adherence = propositions.hard_action_persona_adherence.copy()
        self.action_self_consistency = propositions.action_self_consistency.copy()
        self.action_fluency = propositions.action_fluency.copy()
        self.action_suitability = propositions.action_suitability.copy()

    def _post_deserialization_init(self, **kwargs):
        if not hasattr(self, "model_profiles"):
            self.model_profiles = {}
        self._initialize_quality_propositions()

    # New public API returning the full sequence of actions for the turn
    def generate_next_actions(self, agent, current_messages: list):
        action_or_actions, role, content, all_negative_feedbacks = (
            self.generate_next_action(agent, current_messages)
        )

        # Normalize to sequence
        if isinstance(action_or_actions, list):
            actions = action_or_actions
        else:
            actions = [action_or_actions]

        if self.enable_multi_action_output:
            self._validate_action_sequence(actions)

        return actions, role, content, all_negative_feedbacks

    @staticmethod
    def _validate_action_sequence(actions):
        """Reject incomplete turns instead of inventing an agent's decision to stop."""
        from tinytroupe.agent import logger

        if (
            not isinstance(actions, list)
            or not actions
            or any(not isinstance(action, dict) for action in actions)
            or actions[-1].get("type") != "DONE"
            or any(action.get("type") == "DONE" for action in actions[:-1])
        ):
            message = "Expected a nonempty action sequence ending with exactly one final DONE."
            logger.warning(message)
            # TinyPerson's existing bounded retry invalidates this cached response.
            raise KeyError(message)

    def generate_next_action(self, agent, current_messages: list):

        from tinytroupe.agent import (
            logger,
        )  # import here to avoid circular import issues

        # clean up (remove unnecessary elements) and copy the list of current messages to avoid modifying the original ones
        current_messages = [
            {
                "role": msg["role"],
                "content": (
                    copy.deepcopy(msg["content"])
                    if isinstance(msg["content"], str) or (
                        isinstance(msg["content"], list) and msg["content"]
                        and all(
                            isinstance(part, dict) and part.get("type") in ("text", "image_url")
                            for part in msg["content"]
                        )
                    )
                    else json.dumps(msg["content"])
                ),
            }
            for msg in current_messages
        ]

        # ----- Vision / multimodal injection ------------------------------------------------
        # If any user message contains stimuli with image IDs, resolve them to actual
        # multimodal content arrays so the LLM can *see* the images when deciding how to act.
        self._inject_multimodal_images(agent, current_messages)
        check_turn = self.enable_quality_checks and (
            self.enable_grounding_checks or self.enable_action_sampling
        )
        incoming_state = (
            copy.deepcopy(agent._mental_state) if check_turn else None
        )
        if self.enable_action_sampling:
            selected_option = self._prepare_selection(current_messages, actor=agent)
        else:
            self._pending_selection = None
            selected_option = None

        # starts with no feedback
        cur_feedback = None
        all_negative_feedbacks = []

        best_action = None
        best_role = None
        best_content = None
        best_score = float("-inf")
        original_score = None

        def update_best(tentative_action, role, content, total_score):
            nonlocal best_action, best_role, best_content, best_score
            if total_score > best_score:
                best_action = tentative_action
                best_role = role
                best_content = content
                best_score = total_score

        def finish_return(tentative_action, role, content, final_score):
            if original_score is not None and final_score > original_score:
                logger.warning(
                    f"[{agent.name}] improved total quality from {original_score} to {final_score}"
                )

            # ensure that tentative_action and content are dicts or lists where applicable
            if isinstance(tentative_action, str):
                tentative_action = json.loads(tentative_action)
            if isinstance(content, str):
                content = json.loads(content)

            from tinytroupe.agent.turn_grounding import ground_turn, validate_turn

            if self.enable_multi_action_output:
                self._validate_action_sequence(content["actions"])
            validate_turn(content, self._response_model())
            self._validate_selected_type(content, selected_option)
            if check_turn:
                content, grounding_feedback = ground_turn(
                    self._with_grounding_note(current_messages),
                    content,
                    self._response_model(),
                    incoming_state,
                    max_corrections=(
                        self.max_attempts
                        if self.enable_regeneration or self.enable_direct_correction else 0
                    ),
                    selected_option=selected_option,
                    check_grounding=self.enable_grounding_checks,
                    component=self,
                )
                all_negative_feedbacks.extend(
                    json.dumps(report, ensure_ascii=False) for report in grounding_feedback
                )
                self._validate_selected_type(content, selected_option)

            tentative_action = content["actions" if self.enable_multi_action_output else "action"]
            return tentative_action, role, content, all_negative_feedbacks

        # First attempt to generate an action or actions
        tentative, role, content = self._generate_tentative_action(
            agent,
            current_messages,
            feedback_from_previous_attempt=cur_feedback,
            previous_tentative_action=None,
            previous_llm_role=None,
            previous_llm_content=None,
        )

        # TODO obsolete?
        #
        # If model returned multi-action payload, we will score based on the first action
        # def pick_reference_action_for_scoring(tentative_action_or_actions):
        #    if (
        #        isinstance(tentative_action_or_actions, list)
        #        and tentative_action_or_actions
        #    ):
        #        # Prefer first action
        #        return tentative_action_or_actions[0]
        #    return tentative_action_or_actions

        def remove_done_actions(tentative_action_or_actions):
            if isinstance(tentative_action_or_actions, list):
                return [
                    action
                    for action in tentative_action_or_actions
                    if action is not None and isinstance(action, dict) and action.get("type") != "DONE"
                ]
            return tentative_action_or_actions

        tentative_action_for_quality = remove_done_actions(
            tentative  # TODO remove pick_reference_action_for_scoring(tentative)
        )

        if self.enable_quality_checks:
            # First quality check (single-action proxy)
            good_quality, total_score, cur_feedback = self._check_action_quality(
                "Original Action", agent, tentative_action=tentative_action_for_quality
            )

            update_best(tentative, role, content, total_score)
            if original_score is None:
                original_score = total_score
            if good_quality:
                self.total_original_actions_succeeded += 1
                # Found a good action(s), let's return it now
                return finish_return(tentative, role, content, total_score)
            else:
                logger.warning(
                    f"[{agent.name}] Original action did not pass quality checks: {cur_feedback}"
                )
                all_negative_feedbacks.append(cur_feedback)

            # GENERATE AND REGENERATE the action by the agent
            if self.enable_regeneration:
                for attempt in range(self.max_attempts):

                    # Generate tentative action
                    tentative, role, content = self._generate_tentative_action(
                        agent,
                        current_messages,
                        feedback_from_previous_attempt=cur_feedback,
                        previous_tentative_action=tentative,
                        previous_llm_role=role,
                        previous_llm_content=content,
                    )
                    logger.debug(f"[{agent.name}] Tentative action: {tentative}")
                    self.regeneration_attempts += 1

                    tentative_action_for_quality = remove_done_actions(
                        tentative
                    )  # TODO remove pick_reference_action_for_scoring(tentative)

                    good_quality, total_score, cur_feedback_single = (
                        self._check_action_quality(
                            f"Action Regeneration ({attempt})",
                            agent,
                            tentative_action=tentative_action_for_quality,
                        )
                    )

                    update_best(tentative, role, content, total_score)
                    if good_quality:
                        # Found a good action(s), let's return it now
                        return finish_return(tentative, role, content, total_score)
                    else:
                        self.regeneration_failures += 1
                        self.regeneration_scores.append(total_score)
                        all_negative_feedbacks.append(cur_feedback_single)
                        cur_feedback = cur_feedback_single

            # CORRECT OR REPHRASE the action directly
            if self.enable_direct_correction:
                for attempt in range(self.max_attempts):
                    # Only meaningful for single action, so pick the last action for correction
                    last_action = remove_done_actions(
                        tentative
                    )  # TODO remove pick_reference_action_for_scoring(tentative)
                    corrected_action, role, content = self._correct_action(
                        last_action,
                        feedback=(
                            f"{cur_feedback}\nPreserve this selected behavioral choice: "
                            f"{json.dumps(selected_option, ensure_ascii=False)}"
                            if selected_option is not None else cur_feedback
                        ),
                        llm_role=role,
                        llm_content=content,
                    )
                    logger.warning(
                        f"[{agent.name}] Rephrased the action directly as: {corrected_action}"
                    )
                    self.direct_correction_attempts += 1

                    good_quality, total_score, cur_feedback = (
                        self._check_action_quality(
                            f"Direct Action Correction or Rephrasing ({attempt})",
                            agent,
                            tentative_action=remove_done_actions(corrected_action),
                        )
                    )
                    update_best(corrected_action, role, content, total_score)
                    if good_quality:
                        # Return corrected single action
                        return finish_return(
                            corrected_action, role, content, total_score
                        )
                    else:
                        self.direct_correction_failures += 1
                        self.direct_correction_scores.append(total_score)
                        all_negative_feedbacks.append(cur_feedback)

            # If we got here, all attempts to generate a good action failed
            if self.continue_on_failure:
                logger.warning(
                    f"[{agent.name}] All attempts to generate a good action failed. Returning the best one."
                )
                return finish_return(best_action, best_role, best_content, best_score)

            else:
                raise PoorQualityActionException()

        else:
            # If we got here, it means that the action(s) was generated without quality checks
            return finish_return(tentative, role, content, None)

    def _response_model(self):
        """Select the same actor schema for generation and complete-turn validation."""
        from tinytroupe.agent import (
            CognitiveActionModel, CognitiveActionModelWithReasoning,
            CognitiveActionsModel, CognitiveActionsModelWithReasoning,
        )

        if self.enable_multi_action_output:
            return CognitiveActionsModelWithReasoning if self.enable_reasoning_step else CognitiveActionsModel
        return CognitiveActionModelWithReasoning if self.enable_reasoning_step else CognitiveActionModel

    def _prepare_selection(self, messages, *, actor="TinyPerson"):
        """Keep one private choice across repeated requests for the same uncommitted turn."""
        from tinytroupe.agent import logger
        from pydantic import ValidationError

        check_distribution = self.enable_quality_checks and self.enable_distribution_checks
        request_key = hashlib.sha256(json.dumps(
            {"messages": messages, "schema": self._response_model().model_json_schema()},
            sort_keys=True, ensure_ascii=False,
        ).encode("utf-8")).hexdigest()
        if self._pending_selection is None or (
            self.enable_multi_action_output and self._pending_selection["request_key"] != request_key
        ):
            prompt = (Path(__file__).parent / "prompts" / "action_distribution.mustache").read_text(
                encoding="utf-8", errors="replace"
            )
            response = self._send_actor_messages(
                [*messages, {"role": "system", "content": prompt}], ActionDistribution,
                actor=actor,
            )
            try:
                if not isinstance(response, dict) or not isinstance(response.get("content"), str):
                    raise ValueError("The distribution model returned no structured response.")
                distribution = ActionDistribution.model_validate_json(response["content"])
            except (ValidationError, ValueError) as error:
                logger.error("Invalid private action distribution: %s", error)
                raise ActionSamplingError("Invalid private action distribution; no choice was sampled.") from error
            self.last_distribution_diagnostics = []
            if check_distribution:
                from tinytroupe.agent.distribution_grounding import (
                    DistributionGroundingError, ground_distribution,
                )

                try:
                    distribution, self.last_distribution_diagnostics = ground_distribution(
                        messages, distribution,
                        component=self,
                        max_corrections=(
                            self.max_attempts
                            if self.enable_regeneration or self.enable_direct_correction else 0
                        ),
                    )
                except DistributionGroundingError as error:
                    self.last_distribution_diagnostics = copy.deepcopy(error.diagnostics)
                    logger.error("Private distribution qualification failed: %s", error)
                    raise
            selection = self.action_sampler.sample(distribution)
            self._pending_selection = {
                "request_key": request_key, "option": selection.option.instruction(), "primary_realized": False,
                "distribution_checked": check_distribution,
            }
        elif check_distribution and not self._pending_selection.get("distribution_checked", False):
            raise ActionSamplingError(
                "The pending choice was sampled without distribution checks. "
                "Keep its original settings or start a fresh simulation; it cannot be redrawn."
            )
        option = copy.deepcopy(self._pending_selection["option"])
        if not self.enable_multi_action_output:
            option["primary_action_already_realized"] = self._pending_selection["primary_realized"]
        return option

    def on_action_committed(self, action):
        """Advance the private choice only after the person commits a real action."""
        if self._pending_selection is not None:
            if action["type"] == self._pending_selection["option"]["action_type"]:
                self._pending_selection["primary_realized"] = True
            if action["type"] == "DONE":
                self._pending_selection = None

    def _validate_selected_type(self, content, selected_option):
        """Reject a structurally different choice before any action can be committed."""
        if selected_option is None:
            return
        actions = content["actions"] if "actions" in content else [content["action"]]
        primary = selected_option["action_type"]
        missing_primary = (
            not any(action["type"] == primary for action in actions)
            if self.enable_multi_action_output else (
                actions[0]["type"] == "DONE" and primary != "DONE"
                and not self._pending_selection["primary_realized"]
            )
        )
        if missing_primary or (
            primary == "DONE" and any(action["type"] not in {"THINK", "DONE"} for action in actions)
        ):
            raise ActionSamplingError(f"The turn does not realize the sampled primary action {primary!r}.")

    @staticmethod
    def _send_actor_messages(messages, response_model, *, actor):
        """Use the same native transport and vision routing for both output types."""
        send_kwargs = {"response_format": response_model}
        has_images = ActionGenerator._has_multimodal_content(messages)
        if any(isinstance(msg.get("content"), list) for msg in messages):
            send_kwargs["dedent_messages"] = False
        return client(component=actor, operation="vision" if has_images else "text").send_message(
            messages, **send_kwargs,
        )

    def _with_grounding_note(self, messages):
        """Append the out-of-world audit instruction without changing source context."""
        result = messages.copy()
        if self.enable_reasoning_step:
            result.append({
                "role": "system",
                "content": (Path(__file__).parent / "prompts" / "action_grounding.mustache").read_text(
                    encoding="utf-8", errors="replace"
                ).strip(),
            })
        return result

    def _generate_tentative_action(
        self,
        agent,
        current_messages,
        feedback_from_previous_attempt=None,
        previous_tentative_action=None,
        previous_llm_role=None,
        previous_llm_content=None,
    ):

        from tinytroupe.agent import logger

        self.total_actions_produced += 1

        # shallow clone current_messages
        current_messages_context = current_messages.copy()

        logger.debug(f"[{agent.name}] Sending messages to OpenAI API")
        logger.debug(f"[{agent.name}] Last interaction: {current_messages[-1]}")

        selected_option = (
            copy.deepcopy(self._pending_selection["option"])
            if self.enable_action_sampling and self._pending_selection is not None else None
        )
        if selected_option is not None and not self.enable_multi_action_output:
            selected_option["primary_action_already_realized"] = self._pending_selection["primary_realized"]
        if feedback_from_previous_attempt and selected_option is not None:
            current_messages_context.append({
                "role": "user",
                "content": (
                    "The following tentative turn was rejected and was NOT committed:\n"
                    f"{json.dumps(previous_llm_content, ensure_ascii=False)}\n"
                    "Improve its realization while retaining the already selected choice. "
                    "Do not switch judgments, choose another option, or substitute DONE.\n"
                    f"Quality feedback:\n{feedback_from_previous_attempt}"
                ),
            })
        elif feedback_from_previous_attempt:
            current_messages_context.append(
                {
                    "role": "user",
                    "content": f"""
                                WARNING! TENTATIVE ACTION GENERATION FAILED IN QUALITY CHECKS!

                                You were about to produce the following action(s), as a sequence for the previous actions or feedbacks (if any):
                                      ```
                                      {previous_tentative_action}
                                      ```
                                   
                                However, it failed to pass the quality checks (as described in the quality feedback below), and therefore it was aborted and not added
                                to the simulation trajectory.

                                Now you **must** try again to generate a **BETTER** action or sequence of actions, such that the quality issues mentioned in the feedback are addressed,
                                or instead issue a DONE action and stop for this turn if it is unclear how to improve quality. 
                                Your objective is to **PASS** the quality checks this time if possible.

                                You can choose either to FIX somehow the action(s) you were about to produce, or to generate something COMPLETELY NEW and DIFFERENT.  
                                Each time your tentative action fail a quality check, you should be MORE RADICAL in your changes, and try to produce 
                                something that is **very** different from the previous attempts.

                                If it is unclear how to produce a better action, you can choose to issue a DONE action instead. 
                                **It is better to stop acting than to act poorly.**
                                
                                In general, desireable properties of the action are:
                                  - The action is consistent with the agent's persona, it is what one would expect from the agent given its persona.
                                  - The action is self-consistent, it does not contradict the agent's previous actions.
                                  - The action is fluent and natural, and does not repeat itself or use overly formulaic language.
                                
                                {feedback_from_previous_attempt}
                                """,
                }
            )

            current_messages_context.append(
                {
                    "role": "system",
                    "content": "Now generate a better action or sequence of actions based on the above feedback, and finish with a DONE action if you are done.",
                }
            )

        current_messages_context = self._with_grounding_note(current_messages_context)
        if selected_option is not None:
            prompt = (Path(__file__).parent / "prompts" / "action_realization.mustache").read_text(
                encoding="utf-8", errors="replace"
            )
            current_messages_context.append({
                "role": "system",
                "content": prompt + "\nSelected option:\n" + json.dumps(selected_option, ensure_ascii=False),
            })
        next_message = self._send_actor_messages(current_messages_context, self._response_model(), actor=agent)

        logger.debug(f"[{agent.name}] Received message: {next_message}")

        role, content = next_message["role"], utils.extract_json(
            next_message["content"]
        )

        # Support both single-action and multi-action payloads
        if "actions" in content:
            actions = content["actions"]
            self._validate_action_sequence(actions)
            return actions, role, content
        elif "action" in content:
            action = content["action"]
            return action, role, content
        else:
            # Neither key present — log and raise so @repeat_on_error can retry
            logger.warning(f"[{agent.name}] Response missing both 'actions' and 'action' keys. Content keys: {list(content.keys())}")
            raise KeyError(f"Response missing both 'actions' and 'action' keys: {list(content.keys())}")

    ###############################################################################################
    # Multimodal / vision helpers
    ###############################################################################################

    @staticmethod
    def _inject_multimodal_images(agent, messages: list) -> None:
        """
        Scan *messages* for user messages whose JSON content contains stimuli with
        image IDs.  When found, resolve the IDs via the agent's ``_image_registry``
        and replace the message ``content`` with an OpenAI multimodal content array
        (text + image_url parts).

        The method mutates *messages* in-place.
        """
        from tinytroupe.utils.media import build_multimodal_content_array
        from tinytroupe import config_manager as _cm

        for msg in messages:
            if msg.get("role") != "user":
                continue

            # msg["content"] is a JSON string at this point
            text_content = msg["content"]
            try:
                parsed = json.loads(text_content) if isinstance(text_content, str) else text_content
            except (json.JSONDecodeError, TypeError):
                continue

            if not isinstance(parsed, dict):
                continue

            stimuli = parsed.get("stimuli", [])
            if not isinstance(stimuli, list):
                continue

            # Collect image refs from all stimuli in this message
            image_refs: list[str] = []
            for s in stimuli:
                for img_id in (s.get("images") or []):
                    ref = agent._image_registry.get(img_id)
                    if ref is not None:
                        image_refs.append(ref)

            if image_refs:
                # Convert to multimodal content array
                msg["content"] = build_multimodal_content_array(
                    text=text_content if isinstance(text_content, str) else json.dumps(parsed),
                    image_refs=image_refs,
                    detail=_cm.resolve_model("vision", component=agent).settings["vision_detail"],
                )

    @staticmethod
    def _has_multimodal_content(messages: list) -> bool:
        """Only actual image parts, not arrays of text parts, require vision."""
        return any(isinstance(m.get("content"), list) and
                   any(isinstance(p, dict) and p.get("type") == "image_url" for p in m["content"])
                   for m in messages)

    ###############################################################################################
    # Quality evaluation methods
    ###############################################################################################

    def _check_action_quality(self, stage, agent, tentative_action):

        from tinytroupe.agent import (
            logger,
        )  # import here to avoid circular import issues

        #
        # Compute various propositions about the action
        #
        (
            persona_adherence_passed,
            persona_adherence_score,
            persona_adherence_feedback,
        ) = self._check_proposition(
            agent,
            self.action_persona_adherence,
            tentative_action,
            enable_proposition_check=self.enable_quality_check_for_persona_adherence,
        )

        selfconsistency_passed, selfconsistency_score, selfconsistency_feedback = (
            self._check_proposition(
                agent,
                self.action_self_consistency,
                tentative_action,
                minimum_required_qty_of_actions=1,
                enable_proposition_check=self.enable_quality_check_for_selfconsistency,
            )
        )

        fluency_passed, fluency_passed_score, fluency_feedback = (
            self._check_proposition(
                agent,
                self.action_fluency,
                tentative_action,
                enable_proposition_check=self.enable_quality_check_for_fluency,
            )
        )

        suitability_passed, suitability_score, suitability_feedback = (
            self._check_proposition(
                agent,
                self.action_suitability,
                tentative_action,
                enable_proposition_check=self.enable_quality_check_for_suitability,
            )
        )

        similarity_passed, similarity_score, similarity_feedback = (
            self._check_next_action_similarity(
                agent,
                tentative_action,
                threshold=self.max_action_similarity,
                enable_similarity_check=self.enable_quality_check_for_similarity,
            )
        )

        # put the results together
        good_quality = (
            persona_adherence_passed
            and selfconsistency_passed
            and fluency_passed
            and suitability_passed
            and similarity_passed
        )
        total_score = (
            persona_adherence_score
            + selfconsistency_score
            + fluency_passed_score
            + suitability_score
            + (similarity_score * Proposition.MAX_SCORE)
        )

        combined_feedback = "\n\n".join([
            persona_adherence_feedback,
            selfconsistency_feedback,
            fluency_feedback,
            suitability_feedback,
            similarity_feedback,
        ])

        # give verdict
        if good_quality:
            return True, total_score, combined_feedback

        else:

            failure_feedback = f"""
                # Quality feedback

                This is the action that was about to be generated by the agent:
                    {tentative_action}

                Unfortunately, the action failed to pass the quality checks, and therefore was aborted and not added to the similation trajectory. 
                The following problems were detected.
                """

            if not persona_adherence_passed:
                failure_feedback += f"""
                ## Problem: The action does not adhere to the persona specification.
                {persona_adherence_feedback}

                ### RECOMMENDATIONS FOR IMPROVEMENT
                Please follow the recommendations below when trying to generate this action again.

                Use the feedback above to generate a better action.
                {self.action_persona_adherence.recommendations_for_improvement()}

                """

            if not selfconsistency_passed:
                failure_feedback += f"""
                ## Problem: The action is not self-consistent.
                {selfconsistency_feedback}

                ### RECOMMENDATIONS FOR IMPROVEMENT
                Please follow the recommendations below when trying to generate this action again.

                Use the feedback above to generate a better action.
                {self.action_self_consistency.recommendations_for_improvement()}

                """

            if not fluency_passed:
                failure_feedback += f"""
                ## Problem: The action is not fluent.
                {fluency_feedback}

                ### RECOMMENDATIONS FOR IMPROVEMENT
                Please follow the recommendations below when trying to generate this action again.

                Use the feedback above to generate a better action.
                {self.action_fluency.recommendations_for_improvement()}
                
                """

            if not suitability_passed:
                failure_feedback += f"""
                ## Problem: The action is not suitable to the situation or task.
                {suitability_feedback}

                ### RECOMMENDATIONS FOR IMPROVEMENT
                Please follow the recommendations below when trying to generate this action again.

                Use the feedback above to generate a better action.
                {self.action_suitability.recommendations_for_improvement()}

                """

            if not similarity_passed:
                failure_feedback += f"""
                ## Problem: The action is too similar to the previous one.
                {similarity_feedback}

                """

            logger.warning(
                f"[{agent.name}][{stage}] failed to pass quality checks: {failure_feedback}"
            )
            return False, total_score, failure_feedback

    def _check_proposition(
        self,
        agent,
        proposition,
        tentative_action,
        minimum_required_qty_of_actions=0,
        enable_proposition_check=True,
    ):

        from tinytroupe.agent import (
            logger,
        )  # import here to avoid circular import issues

        if enable_proposition_check:
            if agent.actions_count >= minimum_required_qty_of_actions:
                result = proposition.score(
                    target=agent,
                    claim_variables={"action": tentative_action},
                    return_full_response=True,
                )

                value_with_justification = f"Score = {result['value']} (out of {Proposition.MAX_SCORE}). Justification = {result['justification']}"

                logger.debug(
                    f"[{agent.name}] Proposition '{proposition.__class__.__name__}' evaluation result: {value_with_justification}"
                )

                if result["value"] >= self.quality_threshold:
                    return True, result["value"], value_with_justification
                else:
                    return False, result["value"], value_with_justification

            else:
                return (
                    True,
                    Proposition.MAX_SCORE,
                    f"The proposition is trivially true due to the lack of enough actions for comparison.",
                )
        else:
            # If the proposition check is disabled, we assume it passed
            return (
                True,
                Proposition.MAX_SCORE,
                f"The proposition check is disabled, so it is assumed to have passed.",
            )

    def _check_next_action_similarity(
        self, agent, proposed_next_action, threshold, enable_similarity_check=True
    ):
        """
        Checks the similarity between the agent's current action and a proposed next action.
        High similarity indicates that the proposed action is too similar to the current one, and this
        check fails.
        """
        from tinytroupe.agent import (
            logger,
        )  # import here to avoid circular import issues

        if enable_similarity_check:
            similarity = utils.next_action_jaccard_similarity(
                agent, proposed_next_action
            )
            logger.debug(f"[{agent.name}] Next-action Jaccard similarity: {similarity}")

            if similarity >= threshold:
                logger.warning(
                    f"[{agent.name}] Next-action Jaccard similarity is above the threshold ({threshold})."
                )
                return (
                    False,
                    similarity,
                    f"Similarity = {similarity} (range: 0.0 to 1.0). The action is too similar to the previous one.",
                )
            else:
                logger.debug(
                    f"[{agent.name}] Next-action Jaccard similarity is below the threshold ({threshold})."
                )
                return (
                    True,
                    similarity,
                    f"Similarity = {similarity} (range: 0.0 to 1.0). The action is sufficiently different from the previous one.",
                )

        else:
            # If the similarity check is disabled, we assume it passed
            return (
                True,
                0.0,
                f"The similarity check is disabled, so it is assumed to have passed.",
            )

    ################################################################################################
    # Action correction methods
    ################################################################################################

    def _correct_action(self, action, feedback, llm_role, llm_content):
        """Correct nonterminal content without changing the response shape or DONE."""
        if isinstance(action, list):
            corrected = copy.deepcopy(llm_content)
            for index, item in enumerate(corrected["actions"]):
                if item["type"] != "DONE":
                    replacement, _, _ = self._correct_action(
                        item, feedback, llm_role, {"action": item}
                    )
                    corrected["actions"][index] = replacement
            return corrected["actions"], llm_role, corrected

        situation = f"""
            The following action by an agent was observed:
                
                {action}

            However, it does not conform to expectations about this agent behavior, 
            due to the following reasons.
            {feedback}
            """
        # restructured_situation =\
        #    utils.restructure_as_observed_vs_expected(\

        #        """)
        # rule = utils.formulate_corrective_rule(restructured_situation)
        rules = utils.extract_observed_vs_expected_rules(situation, model_component=self)
        rephrased_action_content = utils.correct_according_to_rule(
            action["content"], rules, model_component=self
        )

        # copy action
        rephrased_action = action.copy()

        # update content
        rephrased_action["content"] = rephrased_action_content

        # replace in the 'action' key in the original llm content message
        llm_content = copy.deepcopy(llm_content)
        llm_content["action"] = rephrased_action

        return rephrased_action, llm_role, llm_content

    def get_statistics(self):
        regeneration_failure_rate = (
            self.regeneration_failures / self.regeneration_attempts
            if self.regeneration_attempts
            else 0
        )
        direct_correction_failure_rate = (
            self.direct_correction_failures / self.direct_correction_attempts
            if self.direct_correction_attempts
            else 0
        )

        regeneration_mean_score = (
            statistics.mean(self.regeneration_scores) if self.regeneration_scores else 0
        )
        regeneration_sd_score = (
            statistics.stdev(self.regeneration_scores)
            if len(self.regeneration_scores) > 1
            else 0
        )

        direct_correction_mean_score = (
            statistics.mean(self.direct_correction_scores)
            if self.direct_correction_scores
            else 0
        )
        direct_correction_sd_score = (
            statistics.stdev(self.direct_correction_scores)
            if len(self.direct_correction_scores) > 1
            else 0
        )

        original_success_rate = (
            self.total_original_actions_succeeded / self.total_actions_produced
            if self.total_actions_produced
            else 0
        )

        return {
            "regeneration_failure_rate": regeneration_failure_rate,
            "direct_correction_failure_rate": direct_correction_failure_rate,
            "regeneration_mean_score": regeneration_mean_score,
            "regeneration_sd_score": regeneration_sd_score,
            "direct_correction_mean_score": direct_correction_mean_score,
            "direct_correction_sd_score": direct_correction_sd_score,
            "total_actions_produced": self.total_actions_produced,
            "total_original_actions_succeeded": self.total_original_actions_succeeded,
            "original_success_rate": original_success_rate,
            "regeneration_success_rate": 1 - regeneration_failure_rate,
            "direct_correction_success_rate": 1 - direct_correction_failure_rate,
        }


class PoorQualityActionException(Exception):
    def __init__(self, message="The generated action is of poor quality"):
        self.message = message
        super().__init__(self.message)
