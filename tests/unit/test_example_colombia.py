"""Regression coverage for the denominators used by Colombia's survey summaries."""

import json
import textwrap
from pathlib import Path

import pandas as pd
import pytest


def notebook_sources():
    """Read the maintained notebook's analysis cells."""
    path = Path(__file__).parents[2] / "examples/Tendencia de Compra en eComerce Colombia (Spanish).ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    return ["".join(cell["source"]) for cell in notebook["cells"] if cell["cell_type"] == "code"]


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
    sources = notebook_sources()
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


@pytest.mark.core
def test_colombia_group_sizes_ignore_model_arithmetic(capsys):
    """A wrong count in model output must not override the validated survey table."""
    sources = notebook_sources()
    functions = next(s for s in sources if "def contar_respuestas(" in s)
    synthesis = next(s for s in sources if "# Resumen ejecutivo\n" in s)
    responses = ["1"] * 14 + ["2"] * 12 + ["N/A"] * 4
    frame = pd.DataFrame({
        "name": [f"Person {i}" for i in range(30)],
        "response": responses, "justification": ["Public reason."] * 30,
    })
    settings = []

    class RecordingExtractor:
        def __init__(self, **kwargs):
            settings.append(kwargs)

        def extract_results_from_world(self, world):
            return {
                "option_1_count": 999, "option_2_count": 11,
                "option_1_reasons": ["Lower price."], "option_2_reasons": ["Warranty."],
            }

    namespace = {
        "df": frame, "json": json, "textwrap": textwrap,
        "ResultsExtractor": RecordingExtractor, "audiencia": object(),
    }
    exec(functions, namespace)
    exec(synthesis, namespace)
    output = capsys.readouterr().out
    assert "14 persona(s)" in output and "12 persona(s)" in output
    assert "11 persona(s)" not in output and "999 persona(s)" not in output
    assert settings[0]["fields"] == ["option_1_reasons", "option_2_reasons"]
    assert [len(namespace["evidencia_por_grupo"][key]) for key in ("1", "2")] == [14, 12]
    assert "Base: 26 respuestas con elección; 4 sin elección" in output


@pytest.mark.core
@pytest.mark.parametrize("responses", [["1", None], ["1", "3"], ["1", 2]])
def test_colombia_counts_reject_invalid_categories(responses):
    sources = notebook_sources()
    namespace = {}
    exec(next(s for s in sources if "def contar_respuestas(" in s), namespace)
    with pytest.raises(ValueError, match="Respuestas no válidas"):
        namespace["contar_respuestas"](pd.DataFrame({"response": responses}))


@pytest.mark.core
@pytest.mark.parametrize("results", [
    [{"response": "1"}],
    [{"response": "1"}, None],
])
def test_colombia_extraction_does_not_drop_people(results):
    from types import SimpleNamespace

    sources = notebook_sources()
    namespace = {
        "pd": pd, "people": [object(), object()], "population_size": 2,
        "results_extractor": SimpleNamespace(extract_results_from_agents=lambda people: results),
    }
    exec(next(s for s in sources if "def contar_respuestas(" in s), namespace)
    source = next(s for s in sources if "# Extraer resultados estructurados de cada agente" in s)
    with pytest.raises(ValueError, match="por persona"):
        exec(source, namespace)


@pytest.mark.core
def test_colombia_empty_plot_reports_no_data(capsys):
    namespace = {}
    exec(next(s for s in notebook_sources() if "def contar_respuestas(" in s), namespace)
    namespace["analizar_resultados_simulacion"](pd.DataFrame({"response": []}))
    assert "No hay respuestas para visualizar." in capsys.readouterr().out
