"""Regression coverage for the denominators used by Colombia's survey summaries."""

import json
import textwrap
from pathlib import Path

import pandas as pd
import pytest


@pytest.mark.core
@pytest.mark.parametrize("responses", [
    ["1"] * 4 + ["2"] * 23 + ["N/A"] * 3,
    ["1", "N/A"],
    ["2", "N/A"],
    ["N/A", "N/A"],
    [],
])
def test_colombia_summaries_label_nonresponses(responses, capsys):
    """Choice-only percentages must not describe missing answers or the whole population."""
    path = Path(__file__).parents[2] / "examples/Tendencia de Compra en eComerce Colombia (Spanish).ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    sources = ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]
    functions = next(source for source in sources if "def analizar_razones_por_grupo(" in source)
    executive = next(source for source in sources if "# Resumen ejecutivo\n" in source)
    selected = sum(response in ("1", "2") for response in responses)
    frame = pd.DataFrame({"response": responses, "justification": ["Public explanation."] * len(responses)})
    namespace = {"textwrap": textwrap, "df": frame}
    exec(functions, namespace)
    for source in ("analizar_razones_por_grupo(df)", executive.split("# Resumen ejecutivo\n", 1)[1]):
        exec(source, namespace)
        output = capsys.readouterr().out
        assert f"Base: {selected} respuestas con elección; {len(responses) - selected} sin elección" in output
        assert f"excluidas de estos porcentajes; {len(responses)} respuestas en total." in output
        assert "Todos los agentes" not in output
        assert "Considere ajustar" not in output
        if not selected:
            assert "No hubo respuestas con elección; no se calculan porcentajes." in output
        elif responses.count("1") and responses.count("2"):
            assert "4/27 (15%)" in output
            assert "23/27 (85%)" in output
        else:
            assert "Entre las respuestas con elección" in output
