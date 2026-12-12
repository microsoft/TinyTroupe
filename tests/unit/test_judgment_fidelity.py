"""Native rendering and example contracts for the direct-response candidate."""

import ast
import json
from pathlib import Path

import chevron
import pytest

from testing_utils import setup
from tinytroupe.agent import TinyPerson


pytestmark = pytest.mark.core
ROOT = Path(__file__).resolve().parents[2]
CHILDREN = "AI-enabled Children Story Telling Market Research 2.ipynb"
GAZPACHO = "Bottled Gazpacho Market Research 5 (with behavior correction).ipynb"
RULES = (
    "Judge the request that was actually made",
    "Separate a current reaction from an existing personal fact",
    "Keep the judgment and its record faithful",
    "Preserve what the response scale measures",
    "Preserve the scope of people, objects and access",
    "Make factual comparisons unambiguous",
    "Preserve the relationships in your reasons",
    "Preserve the scope of the judgment",
    "Keep experience claims at their supplied level",
    "Examples of experience scope, not opinions to imitate",
)


def questionnaire(filename):
    """Execute only the actual notebook's self-contained questionnaire definition."""
    notebook = json.loads((ROOT / "examples" / filename).read_text(encoding="utf-8"))
    source = next(
        "".join(cell["source"]) for cell in notebook["cells"]
        if cell["cell_type"] == "code"
        and "interviewer_main_question =" in "".join(cell["source"])
    )
    namespace = {}
    exec(compile(source, filename, "exec"), namespace)
    return namespace


@pytest.mark.parametrize("multi_action", [True, False])
def test_native_rendering_contains_each_judgment_rule_once(setup, multi_action):
    """Both native output modes receive the same nonprescriptive fidelity rules."""
    person = TinyPerson("Judgment contract respondent")
    person.action_generator.enable_multi_action_output = multi_action
    prompt = person.generate_agent_system_prompt()
    for rule in RULES:
        assert prompt.count(f"### {rule}\n") == 1
    assert "Implementation-only stochastic realization" not in prompt
    assert "Implementation-only realized current judgment" not in prompt
    assert "Separate an action from its consequences" not in prompt
    assert "REMAINING_GOALS_AFTER_ACTIONS" not in prompt
    expected = (
        "your full sequence of actions for this turn"
        if multi_action else "exactly one next action"
    )
    assert expected in prompt


def test_sampling_guidance_distinguishes_frequency_and_contrast_designs():
    """Relevant dimensions alone must not impose equal groups or endpoint quotas."""
    source = (ROOT / "tinytroupe/factory/prompts/sampling_plan.system.mustache").read_text(
        encoding="utf-8"
    )
    assert "Only when the experimenter explicitly requests an illustrative contrast design" in source
    assert "A per-directive quantity cap is an upper bound, not a target to fill." in source
    assert "When behavioral frequencies\nare unmeasured" in source
    assert "A compact plan is preferable to a long inventory." not in source
    assert "For an explicitly requested contrast design" in source


def test_biography_preservation_keeps_primary_requirement_precedence():
    """Literal retention must not revive a sampled fact rejected by an explicit requirement."""
    source = (ROOT / "tinytroupe/factory/prompts/generate_person.mustache").read_text(
        encoding="utf-8"
    )
    assert "Apply the primary-requirement precedence above before retaining sampled facts." in source
    assert "each compatible supplied concrete characteristic" in source
    assert "exact field name, a colon and space, and its exact supplied value" in source
    assert "A circumstance that makes an action easier or more attractive is not an exclusive" in source


def test_biography_prompt_preserves_sampled_json_verbatim():
    template = (ROOT / "tinytroupe/factory/prompts/generate_person.mustache").read_text(encoding="utf-8")
    sample = json.dumps({"occupation": "R&D engineer", "instrument": 'A 12" ruler'})
    assert sample in chevron.render(template, {"agent_particularities": sample})


def test_children_offer_retains_prices_and_distinguishes_access_and_review():
    """Offer clarification does not invent ownership, an image cadence, or advance review."""
    values = questionnaire(CHILDREN)
    introduction = values["interviewer_introduction"]
    question = values["interviewer_main_question"]
    assert "technically compatible with any smartphone or tablet already present" in introduction
    assert "APP FOR YOUR EXISTING PHONE OR TABLET" not in question
    assert question.count("APP FOR A COMPATIBLE PHONE OR TABLET") == 2
    assert question.count("US$ 10") == 2
    assert question.count("Would cost the same as a regular low-end smartphone or tablet.") == 2
    assert "No option requires unrestricted access or unsupervised use." in question
    assert "number and frequency of those\n  illustrations are unspecified" in question
    assert "established as either available or unavailable" in question
    assert "does not by itself establish that advance review is possible." in question


def test_gazpacho_offer_and_scale_remain_unchanged():
    """Population improvements do not secretly change the product or its rating anchors."""
    question = questionnaire(GAZPACHO)["interviewer_main_question"]
    assert "tomatoes, cucumbers, peppers, and olive oil" in question
    assert "ready-to-drink bottled gazpacho" in question
    for anchor in (
        "1: would NEVER buy it.", "2: very unlikely, but not impossible.",
        "3: maybe I would buy it, not sure.", "4: it is very likely.",
        "5: would CERTAINLY buy it.",
    ):
        assert anchor in question
    assert "350" not in question
    assert "$" not in question


@pytest.mark.parametrize("filename", [CHILDREN, GAZPACHO])
def test_questionnaire_does_not_force_exhaustive_deliberation(filename):
    """The preparatory thought supplies an honest-answer goal, not a reasoning style."""
    values = questionnaire(filename)
    assert values["inner_monologue"] == "I will answer the interviewer's question honestly."


@pytest.mark.parametrize("filename", [CHILDREN, GAZPACHO])
def test_edited_notebook_program_cells_compile(filename):
    """Preserve every notebook cell as valid Python without executing the experiment."""
    notebook = json.loads((ROOT / "examples" / filename).read_text(encoding="utf-8"))
    for index, cell in enumerate(notebook["cells"]):
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]), filename=f"{filename}:cell-{index}")
