import pytest
import logging
logger = logging.getLogger("tinytroupe")

import sys
# Insert paths at the beginning of sys.path (position 0)
sys.path.insert(0, '..')
sys.path.insert(0, '../../')
sys.path.insert(0, '../../tinytroupe/')

from tinytroupe.agent import TinyPerson

from testing_utils import *


#@pytest.mark.timeout(300)
class TestBrainstormingScenarios:

    @pytest.mark.core
    @pytest.mark.real_llm
    def test_brainstorming_scenario(self, setup, focus_group_world):
        world = focus_group_world

        world.broadcast(
            """
            Folks, we need to brainstorm ideas for a new product. Your mission is to discuss potential AI feature ideas
            to add to Microsoft Word. In general, we want features that make you or your industry more productive,
            taking advantage of all the latest AI technologies.

            Please start the discussion now.
            """
        )

        world.run(1)

        agent = TinyPerson.get_agent_by_name("Lisa Carter")

        agent.listen_and_act("Can you please summarize the ideas that the group came up with?")

        from tinytroupe.extraction import ResultsExtractor

        extractor = ResultsExtractor()

        results = extractor.extract_results_from_agent(
            agent,
            extraction_objective="Summarize the the ideas that the group came up with, explaining each idea as an item of a list. Describe in details the benefits and drawbacks of each.",
            situation="A focus group to brainstorm ideas for a new product.",
        )

        print("Brainstorm Results: ", results)

        assert proposition_holds(
            f"The following contains some ideas for new product features or entirely new products: '{results}'"
        ), "Proposition is false according to the LLM."
