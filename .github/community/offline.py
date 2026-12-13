"""Verify the candidate in a disconnected, credential-free, disposable container."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def verify(source, root):
    """Run the same selection against a disposable copy, leaving the input unchanged."""
    shutil.copytree(source, root, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    os.chdir(root)
    paths = os.environ["TEST_PATHS"].split()
    if not all(re.fullmatch(r"tests/(?:unit|scenarios)/test_[A-Za-z0-9_]+\.py", p) and Path(p).is_file()
               for p in paths):
        raise ValueError("Invalid or missing test selection")
    subprocess.run([sys.executable, "-m", "compileall", "-q", "tinytroupe"], check=True)
    subprocess.run(["bandit", "-q", "-r", "tinytroupe", "-lll", "-iii"], check=True)
    selectors = list(dict.fromkeys(["tests/unit/test_utils.py::test_extract_json", *paths]))
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-o", "addopts=", *selectors], check=True)


if __name__ == "__main__":
    verify("/source", Path("/tmp/study"))
