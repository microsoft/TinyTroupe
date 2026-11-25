"""Population setup uses observed covariates without exposing survey outcomes."""

import json
from pathlib import Path

import pandas as pd
import pytest


pytestmark = pytest.mark.core
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
CASES = [
    (
        "AI-enabled Children Story Telling Market Research 2.ipynb",
        ["Age Range", "Gender Identity", "Kids Toy Buying Frequency"],
    ),
    (
        "Bottled Gazpacho Market Research 5 (with behavior correction).ipynb",
        ["Age Range", "Gender Identity"],
    ),
]


def population_cells(filename):
    """Read the actual setup and factory-construction cells without running a survey."""
    notebook = json.loads((EXAMPLES / filename).read_text(encoding="utf-8"))
    sources = [
        "".join(cell["source"]) for cell in notebook["cells"]
        if cell["cell_type"] == "code"
    ]
    setup = next(source for source in sources if "sampling_covariate_columns =" in source)
    construction = next(
        source for source in sources if source.startswith("factory = TinyPersonFactory")
    )
    return setup, construction


@pytest.mark.parametrize("filename, allowed_columns", CASES)
def test_population_setup_preserves_joint_covariates(monkeypatch, filename, allowed_columns):
    """Only approved covariates reach the actual factory population description."""
    read_csv = pd.read_csv
    reads = []

    def read_covariates(path, **kwargs):
        assert kwargs["usecols"] == allowed_columns
        frame = read_csv(path, **kwargs)
        reads.append(frame.copy(deep=True))
        return frame

    class FactoryCapture:
        def __init__(self, **parameters):
            self.parameters = parameters

    monkeypatch.chdir(EXAMPLES)
    monkeypatch.setattr(pd, "read_csv", read_covariates)
    namespace = {"pd": pd, "json": json, "TinyPersonFactory": FactoryCapture}
    setup, construction = population_cells(filename)
    exec(setup, namespace)
    exec(construction, namespace)

    assert len(reads) == 1
    assert list(reads[0].columns) == allowed_columns
    expected = (
        reads[0].groupby(allowed_columns).size()
        .reset_index(name="count").to_dict("records")
    )
    assert namespace["reference_strata"] == expected
    assert sum(row["count"] for row in expected) == 50
    assert all(set(row) == {*allowed_columns, "count"} for row in expected)
    parameters = namespace["factory"].parameters
    assert parameters["total_population_size"] == 50
    assert parameters["context"] == namespace["context"]
    assert parameters["sampling_space_description"] == namespace["demographic_specification"]
    assert json.dumps(expected, indent=2) in parameters["sampling_space_description"]
    specification = parameters["sampling_space_description"]
    assert "Choose one categorical option per task-relevant behavioral dimension" in specification
    assert "the singleton rule concerns behavioral characteristics, not observed covariates" in specification
    if filename.startswith("Bottled Gazpacho"):
        assert "separate ingredient attitudes to tomatoes, cucumbers, and sweet bell peppers" in specification
        assert "food_trial_decision_process" in specification
        assert "prior_gazpacho_consumption" in specification
        assert "42/33/14/4/5/1" in specification
        assert "21/17/7/2/3/0" in specification
        assert "investigator-selected 4% vegetarian-or-vegan union proxy" in specification
        assert "The transfers to this cohort are unvalidated." in specification


@pytest.mark.parametrize("filename, allowed_columns", CASES)
@pytest.mark.parametrize("invalid", ["empty", "missing"])
def test_population_setup_rejects_unusable_covariates(
    monkeypatch, filename, allowed_columns, invalid
):
    """Missing calibration data must not silently become an invented population."""
    frame = pd.DataFrame(columns=allowed_columns)
    if invalid == "missing":
        frame.loc[0] = ["35-44", None] + ["Frequently"] * (len(allowed_columns) - 2)
    monkeypatch.setattr(pd, "read_csv", lambda *args, **kwargs: frame)
    setup, _ = population_cells(filename)
    with pytest.raises(ValueError, match="nonempty, complete sampling covariates"):
        exec(setup, {"pd": pd, "json": json})
