"""Deterministic checks for the cheese notebook's empirical choice tasks."""

import ast
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def helpers():
    """Load notebook functions and their constants without model calls or downloads."""
    path = Path(__file__).resolve().parents[2] / "examples/Parmigiano Reggiano Market Research.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    constants = {"profile_columns", "attribute_columns", "task_columns", "attribute_labels"}
    nodes = []
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            for node in ast.parse("".join(cell["source"])).body:
                if isinstance(node, ast.FunctionDef) or (
                    isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id in constants for target in node.targets)
                ):
                    nodes.append(node)
    namespace = {"pd": pd, "np": np, "re": re, "json": json}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return namespace


@pytest.fixture
def observations(helpers):
    """Four respondent clusters with six complete choice cards each."""
    survey = pd.DataFrame([
        {"unique_id": uid, **{column: 1 for column in helpers["profile_columns"]}}
        for uid in [11, 22, 33, 44]
    ])
    rows = []
    for uid in survey.unique_id:
        for card in range(1, 7):
            for option in (1, 2, 3):
                rows.append({
                    "unique_id": uid, "index": (card - 1) * 3 + option,
                    "choice_set": 1, "choice_card": card, "option": option,
                    "feed": option if option < 3 else 0,
                    "label": option if option < 3 else 0,
                    "ageing": option if option < 3 else 0,
                    "place": 1 if option < 3 else 0,
                    "envir": 1 if option < 3 else 0,
                    "price": 15 if option == 1 else 21 if option == 2 else 0,
                    "choice": int(option == 1), "treated": int(uid == 44),
                })
    return survey, pd.DataFrame(rows)


@pytest.mark.core
def test_cheese_samples_control_respondents_not_choice_rows(helpers, observations):
    survey, choices = observations
    prepare = helpers["prepare_study"]
    profiles, tasks, human = prepare(survey, choices, 2, 42)
    assert len(profiles) == 2 and 44 not in profiles.index
    assert tasks.groupby("unique_id").size().eq(18).all()
    assert tasks.groupby("unique_id").choice_card.nunique().eq(6).all()
    assert human.unique_id.nunique() == 3 and len(human) == 18
    assert "choice" not in profiles and "choice" not in tasks
    changed = choices.assign(choice=choices.option.eq(2).astype(int))
    changed_profiles, changed_tasks, _ = prepare(survey, changed, 2, 42)
    pd.testing.assert_frame_equal(profiles, changed_profiles)
    pd.testing.assert_frame_equal(tasks, changed_tasks)
    with pytest.raises(ValueError, match="untreated"):
        prepare(survey, choices, 4, 42)


@pytest.mark.core
def test_cheese_rejects_corrupted_choice_cards(helpers, observations):
    survey, choices = observations
    damaged = choices.copy()
    damaged.loc[1, "choice"] = 1
    with pytest.raises(ValueError, match="exactly one"):
        helpers["prepare_study"](survey, damaged, 2, 42)
    damaged = choices.copy()
    damaged.loc[damaged.option.eq(3), "price"] = 15
    with pytest.raises(ValueError, match="Neither"):
        helpers["prepare_study"](survey, damaged, 2, 42)
    damaged = choices.copy()
    damaged.loc[0, "treated"] = 1
    with pytest.raises(ValueError, match="Treatment"):
        helpers["prepare_study"](survey, damaged, 2, 42)


@pytest.mark.core
def test_cheese_prompt_preserves_prices_units_and_opt_out(helpers, observations):
    survey, choices = observations
    _, tasks, _ = helpers["prepare_study"](survey, choices, 1, 42)
    card = tasks[tasks.choice_card.eq(1)]
    prompt = helpers["render_card"](card)
    assert "EUR 15" in prompt and "EUR 21" in prompt
    assert "Prezzo al chilogrammo" in prompt
    assert "Nessuna delle due (nessun acquisto)" in prompt
    assert "EUR 0" not in prompt
    with pytest.raises(ValueError, match="outcome-free"):
        helpers["render_card"](card.assign(choice=0))


@pytest.mark.core
def test_cheese_profile_unknown_is_not_never_or_zero(helpers):
    profile = {field: 1 for field in helpers["profile_columns"]}
    profile.update(freq_parmi_piece=0, freq_parmi36=-99, quant_parmi=np.nan)
    metadata = pd.DataFrame(
        {field: [field, "category", "-99: Not sure; 0: Never; 1: Observed category"] for field in profile}
    ).T
    described = helpers["describe_profile"](profile, metadata)
    assert described["freq_parmi36"] == "Not sure"
    assert described["freq_parmi_piece"] == "Never"
    assert described["quant_parmi"].startswith("Not asked")
    profile["freq_parmi_piece"] = 1
    with pytest.raises(ValueError, match="Unexpected missing"):
        helpers["describe_profile"](profile, metadata)


@pytest.mark.core
def test_cheese_reads_public_form_not_private_thought(helpers):
    parse = helpers["parse_public_choice"]
    actions = [
        {"action": {"type": "THINK", "content": '{"card_id": 2, "option": 1, "reason": "private"}'}},
        {"action": {"type": "TALK", "content": '{"card_id": 2, "option": 3, "reason": ""}'}},
    ]
    assert parse(actions, 2)["option"] == 3
    assert parse(actions[:1], 2)["option"] is None
    with pytest.raises(ValueError, match="different card"):
        parse(actions, 1)
    with pytest.raises(ValueError, match="one public"):
        parse(actions + actions, 2)
    actions[1]["action"]["content"] = '{"card_id": 2, "option": true, "reason": ""}'
    with pytest.raises(ValueError, match="neither"):
        parse(actions, 2)


@pytest.mark.core
def test_cheese_share_denominators_preserve_missing_answers(helpers):
    summary = helpers["choice_shares"]([1, 3, None, 3])
    assert (summary["total"], summary["valid"], summary["missing"]) == (4, 3, 1)
    assert summary["option_3"] == pytest.approx(2 / 3)
    with pytest.raises(ValueError, match="valid"):
        helpers["choice_shares"]([None])


@pytest.mark.core
def test_cheese_bootstrap_resamples_whole_people(helpers):
    comparison = pd.DataFrame([
        {"source_id": uid, "card_id": card, "human_option": 3, "option": uid}
        for uid in (1, 2) for card in range(1, 7)
    ])
    intervals = helpers["clustered_share_gaps"](comparison, seed=42, draws=1000).set_index("option")
    # Two respondent clusters permit all-product-1 and all-product-2 replicates;
    # a row bootstrap would wrongly make the interval narrower.
    assert intervals.loc[1, "gap_low_pp"] == 0
    assert intervals.loc[1, "gap_high_pp"] == 100
    assert intervals.loc[3, "gap_low_pp"] == -100
    assert intervals.loc[3, "gap_high_pp"] == -100
