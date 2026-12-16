"""Verify the native checkout launcher without running an engine or using a model."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]


def test_native_launcher_preserves_target_arguments_and_failure(tmp_path):
    repo = tmp_path / "source with spaces"
    caller = tmp_path / "another folder"
    (repo / "tools").mkdir(parents=True)
    caller.mkdir()
    native = "dev.bat" if os.name == "nt" else "dev.sh"
    launcher = shutil.copy2(ROOT / native, repo / native)
    shutil.copy2(ROOT / "tools/dev.py", repo / "tools/dev.py")
    (repo / "case file.py").write_text(
        "def test_first(): assert False\n"
        "def test_second(): assert False\n"
        "def test_excluded(): pass\n", encoding="utf-8")
    env = {**os.environ, "PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]]),
           "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": ""}

    def invoke(*args):
        return subprocess.run([launcher, "test", *args], cwd=caller, env=env,
                              text=True, capture_output=True, timeout=30)

    refused = invoke("-q")
    assert refused.returncode == 2 and "Name a test path" in refused.stderr
    result = invoke("case file.py", "-q", "-k", "first or second")
    assert result.returncode == 1 and "2 failed, 1 deselected" in result.stdout
