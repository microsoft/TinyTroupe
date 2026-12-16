import ast
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import nbformat
import pytest
from nbconvert.preprocessors import ExecutePreprocessor

sys.path.insert(
    0, "../../tinytroupe/"
)  # ensures that the package is imported from the parent directory, not the Python installation
sys.path.insert(
    0, "../../"
)  # ensures that the package is imported from the parent directory, not the Python installation
sys.path.insert(
    0, ".."
)  # ensures that the package is imported from the parent directory, not the Python installation

import time

import conftest
from notebook_sources import NOTEBOOKS

# Set a timeout for long-running notebooks
TIMEOUT = 6000

KERNEL_NAME = "python3"  # "py310"


@pytest.mark.core
@pytest.mark.parametrize("after_reveal", [True, False])
def test_dnd_requires_a_response_after_the_final_reveal(after_reveal):
    """Receiving every image is not enough if the notebook ends before a reaction."""
    notebook = nbformat.read(
        NOTEBOOKS / "DnD Adventure with Vision.ipynb", as_version=4,
    )
    source = next(c.source for c in notebook.cells if "expected_images =" in c.source)
    guard = "expected_images =" + source.split("expected_images =", 1)[1]
    reaction = {"content": {"action": {"type": "THINK", "content": "I watch the lizard."}}}
    reveal = {"content": {"stimuli": [{
        "type": "VISUAL", "source": "Greg",
        "image_refs": {str(i): name for i, name in enumerate([
            "world_map.jpeg", "dungeon_map.jpeg", "knight_npc.jpeg",
            "cleric_npc.jpeg", "enemy_lizard.jpeg",
        ])},
    }]}}
    memories = [reveal, reaction] if after_reveal else [reaction, reveal]
    player = SimpleNamespace(
        name="Player", episodic_memory=SimpleNamespace(retrieve_all=lambda: memories),
    )
    namespace = {"Path": Path, "greg": SimpleNamespace(name="Greg"), "talia": player, "jordan": player}
    if after_reveal:
        exec(guard, namespace)
    else:
        with pytest.raises(AssertionError, match="no response turn"):
            exec(guard, namespace)


def get_notebooks():
    """Discover maintained examples, not local runs, archives or provider variants."""
    return [str(path) for path in sorted(NOTEBOOKS.glob("*.ipynb"))
            if not any(tag in path.name for tag in (".executed.", ".local.", ".archival.", ".final."))]


@pytest.mark.core
@pytest.mark.parametrize("path", [*map(Path, get_notebooks()), NOTEBOOKS / "ollama/Simple Chat.ipynb"])
def test_notebook_inputs_resolve_from_kernel_directory(path):
    """Check relative inputs, including Markdown images, without executing model-backed cells."""
    notebook = nbformat.read(path, as_version=4)
    assert (path.parent / "config.ini").is_file()
    for cell in notebook.cells:
        if cell.cell_type == "markdown":
            for link in re.findall(r"\]\(([^)]+)\)", cell.source):
                if "://" not in link:
                    assert (path.parent / link.partition("#")[0]).exists(), link
        elif cell.cell_type == "code":
            for node in ast.walk(ast.parse(cell.source)):
                if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                    continue
                if node.value.startswith(("./", "../")) and "extractions" not in Path(node.value).parts:
                    assert (path.parent / node.value).exists(), node.value


@pytest.mark.core
@pytest.mark.parametrize("notebook_path", get_notebooks())
def test_notebook_imports(monkeypatch, notebook_path):
    """Every active example imports successfully with the current public API."""
    notebook = nbformat.read(notebook_path, as_version=4)
    import_cell = next(cell for cell in notebook.cells if cell.cell_type == "code")
    monkeypatch.chdir(NOTEBOOKS)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    exec(compile(import_cell.source, notebook_path, "exec"), {})


@pytest.mark.core
@pytest.mark.parametrize("notebook_path", get_notebooks())
def test_notebook_factory_configuration(notebook_path):
    """Factory population descriptions require a size; standalone context uses context=."""
    notebook = nbformat.read(notebook_path, as_version=4)
    for cell in notebook.cells:
        if cell.cell_type != "code":
            continue
        for node in ast.walk(ast.parse(cell.source)):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "TinyPersonFactory"
            ):
                continue
            keywords = {keyword.arg for keyword in node.keywords}
            has_description = bool(node.args) or "sampling_space_description" in keywords
            has_population_size = len(node.args) > 1 or "total_population_size" in keywords
            assert not has_description or has_population_size, (
                f"{notebook_path}: a standalone factory context must use context=; "
                "sampling_space_description is only used with total_population_size."
            )


@pytest.mark.slow
@pytest.mark.examples
@pytest.mark.notebooks
@pytest.mark.real_llm
@pytest.mark.parametrize("notebook_path", get_notebooks())
def test_notebook_execution(notebook_path, request):
    """Execute a Jupyter notebook and assert that no exceptions occur, printing execution time with emojis."""

    with open(notebook_path, "r", encoding="utf-8") as nb_file:
        notebook = nbformat.read(nb_file, as_version=4)

        # save a backup of the original notebook
        backup_path = notebook_path.replace(".ipynb", ".backup.local.ipynb")
        with open(backup_path, "w", encoding="utf-8") as backup_file:
            nbformat.write(notebook, backup_file)

        # Execute the notebook
        print(f"🚀 Executing notebook: {notebook_path} with kernel: {KERNEL_NAME}")
        ep = ExecutePreprocessor(timeout=TIMEOUT, kernel_name=KERNEL_NAME)
        if request.node.execution_count > 1:
            # The notebook runs in a separate interpreter; do not save retry
            # instrumentation as a cell in the example.
            tests_dir = str(Path(__file__).resolve().parents[1])
            startup = (f"import sys; sys.path.insert(0, {tests_dir!r}); import pytest; "
                       "from llm_trials import refresh_trial_cache; refresh_trial_cache(pytest.MonkeyPatch())")
            ep.extra_arguments = [f"--IPKernelApp.exec_lines={startup}"]

        start_time = time.time()
        try:
            ep.preprocess(notebook, {"metadata": {"path": str(NOTEBOOKS)}})
            elapsed = time.time() - start_time
            print(
                f"✅ Notebook {notebook_path} executed successfully in {elapsed:.2f} seconds. ⏱️"
            )

            # save the executed notebook in its original location
            with open(notebook_path, "w", encoding="utf-8") as out_file:
                nbformat.write(notebook, out_file)

        except Exception as e:
            elapsed = time.time() - start_time
            print(f"❌ Notebook {notebook_path} failed after {elapsed:.2f} seconds. ⚠️")
            pytest.fail(f"Notebook {notebook_path} raised an exception: {e}")

        finally:
            print(f"💾 Executed notebook saved as: {notebook_path}")
