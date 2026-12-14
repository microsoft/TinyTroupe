# Installing and verifying the prerelease

**Use TinyTroupe as a Python library.** From the checkout you intend to use,
run `python -m pip install .` in your application's environment. Then import
`TinyPerson` or `TinyWorld` in your own program. Neither a notebook, a study
kit, Studio nor a host plugin is required. The `0.10.0rc1` distribution is
distinct from the earlier `0.9.0` release; these instructions do not assume
the candidate has been published. For development, use `python -m pip install
-e ".[test]"`. The content of a researcher's working directory, including
its `config.ini`, is not replaced by installing a library.

## A recording without the inference stack

In a **separate, empty virtual environment**, install only the wheel itself:

```sh
python -m pip install --no-deps /absolute/path/to/TinyTroupe
tinytroupe project init reading-room
cd reading-room
tinytroupe replay
tinytroupe context
tinytroupe export
```

The install argument can instead be the path to the built `.whl`. The
printed report path opens in an ordinary browser. `tinytroupe serve` opens
the same study as a local interactive reader. The commands above read a
packaged recording; they do not simulate a new participant response. The
dependency-light environment deliberately does **not** satisfy the inference
library's dependency metadata. Use a normal installation, not `--no-deps`,
for your Python application, model-backed operations or a general development
environment. See the [Studio guide](studio.md) for connected capabilities and
the [optional host plugins](plugins.md) for study and maintainer roles.

## Keeping a linked kit up to date

Kit `1.22` inventories every managed instruction, helper and host adapter.
The installed distribution supplies the initial kit in a normal environment
or a `--user` installation. `--source PATH` links future checks to a local
TinyTroupe checkout; linking the official repository checks a fixed upstream
commit. An unlinked kit never contacts an upstream.

Run `tinytroupe project check` from the study or project. Review additions,
changes **and removals**. Only apply the displayed inventory with
`tinytroupe project update --revision DIGEST`. A changed upstream, conflicting
local edit, unknown inventory format or downgrade blocks the update. Keep a
copy of local customizations, reconcile the named conflicts, and preview
again. Updating cannot retire `simulation.py`, `brief.md`, recordings, or
other study data. Older runtimes that cannot read the complete inventory
must upgrade the runtime before changing a kit.

## Release checks

`python -m build` produces an sdist and builds its wheel **from that sdist**.
For the release gate, install `build`, `wheel` and `setuptools` and use:

```sh
python tools/check_distribution.py --library-python /path/to/python-with-runtime-dependencies
python tools/generate_plugins.py --check
python -I -m unittest discover -s .github/community -p "test_*.py"
```

The distribution check stages clean sources and uses only already provisioned
dependencies, with pip indexes disabled. Give it a Python environment with
the library's dependencies available. The program imports the checked wheel,
not any editable installation in that environment. It compares every
library and portable kit resource byte for byte,
imports the installed engine from a separate application's directory, delivers
a stimulus to two participants, and checks replay, the local HTTP reader and the exported report
through both an isolated environment and a private user installation. Pass
`--dist-dir` with an empty directory to retain the two inspected artifacts.
The SHA-256 printed is for that wheel, not a reproducible-build claim.

The pull-request workflow provisions tools, then uses a network-disabled
container for these checks and targeted regression tests. No model credentials
or saved provider responses are required. The separate community workflow
contract check still reproduces its lockfiles. Native plugin lifecycle tests
are described in the [plugin guide](plugins.md); actual App permissions,
protected branches, spending controls, and promotion still require the
[administrator rehearsal](community-maintenance.md#verifying-changes-to-the-automation).
