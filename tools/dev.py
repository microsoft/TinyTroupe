"""Run repository tools with the active Python, from the checkout they belong to."""

import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def documentation(root, options):
    """Build portable pdoc pages; check the full inventory without changing the checkout."""
    destination = root / "docs/api"
    check = "--check" in options
    with TemporaryDirectory() as directory:
        output = Path(directory)
        result = subprocess.call([sys.executable, "-m", "pdoc", "--html", "--force", "--output-dir",
                                  str(output), "tinytroupe", *(o for o in options if o != "--check")], cwd=root)
        if result:
            return result
        pages = {p.relative_to(output) for p in output.rglob("*.html")}
        stale = {p.relative_to(destination) for p in destination.rglob("*.html")} - pages
        for relative in sorted(pages):
            text = (output / relative).read_text(encoding="utf-8").replace(str(root) + "/", "")
            content = ("\n".join(line.rstrip() for line in text.splitlines()) + "\n").encode()
            target = destination / relative
            if not target.exists() or target.read_bytes() != content:
                if check:
                    stale.add(relative)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
        if stale:
            print("Review stale API pages:", *sorted(stale), sep="\n", file=sys.stderr)
            return 1
    return 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, prog="dev",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Commands:
  test   Run the offline Studio regressions. To select other tests, name
         a pytest path first; use "tests" for the full, potentially billable suite.
  build  Build the sdist and wheel in dist/ (requires the build package).
  docs   Regenerate the Python API HTML in docs/api/ (requires pdoc3); --check reports drift.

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
        return documentation(Path(__file__).resolve().parents[1], opts.args)
    return subprocess.call([sys.executable, "-m", *args], cwd=Path(__file__).resolve().parents[1])


if __name__ == "__main__":
    raise SystemExit(main())
