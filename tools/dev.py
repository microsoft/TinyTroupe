"""Run repository tools with the active Python, from the checkout they belong to."""

import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, prog="dev",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Commands:
  test   Run the offline Studio regressions. To select other tests, name
         a pytest path first; use "tests" for the full, potentially billable suite.
  build  Build the sdist and wheel in dist/ (requires the build package).
  docs   Regenerate the Python API HTML in docs/api/ (requires pdoc3).

Examples (use dev.bat on Windows, ./dev.sh on macOS and Linux):
  dev test tests/unit/test_studio.py -k replay
  dev test tests --use_cache -m "core and not slow"
  dev build --outdir /path/to/distributions
  dev docs

Arguments after the command go to the underlying tool. Relative paths
are resolved from the checkout root. The tool's exit status is preserved.""")
    parser.add_argument("command", choices=["test", "build", "docs"])
    parser.add_argument("args", nargs=argparse.REMAINDER, help="underlying tool arguments")
    opts = parser.parse_args()
    if opts.command == "test":
        if opts.args and opts.args[0].startswith("-") and opts.args not in (["--help"], ["-h"]):
            parser.error("Name a test path before pytest options, e.g. test tests/unit/test_studio.py -q")
        args = ["pytest", *(opts.args or ["tests/unit/test_studio.py"])]
    elif opts.command == "build":
        args = ["build", *opts.args]
    else:
        args = ["pdoc", "--html", "--force", "--output-dir", "docs/api", "tinytroupe", *opts.args]
    return subprocess.call([sys.executable, "-m", *args], cwd=Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
