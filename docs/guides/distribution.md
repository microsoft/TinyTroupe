# Installing and verifying TinyTroupe 0.10

**Use TinyTroupe as a Python library.** From the checkout you intend to use,
run `python -m pip install .` in your application's environment. Then import
`TinyPerson` or `TinyWorld` in your own program. Neither a notebook, a study
kit, Studio nor a host plugin is required. For development, use `python -m pip install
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

Kit `1.25` inventories every managed instruction, helper and host adapter.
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

## Support and verification

| Surface | Supported path | What the release checks establish |
|---|---|---|
| Python 3.10+ | Library, notebooks, Studio CLI | Linux distribution job; Ubuntu and Windows 3.10 launcher checks. Run the installed checks below on macOS as well. Launcher success alone is not a full platform result. |
| Offline Studio | Recordings, canvas, HTML export | Fresh isolated wheel and user installation, without provider credentials. |
| Copilot | Project extension with connected chat | Native plugin lifecycle on macOS/Linux; actual chat delivery needs separate acceptance. |
| Claude Code | Optional preview channel, subject to host policy | Native lifecycle; verify the connection before promising delivery. |
| Codex / unconnected browser | Save a request, copy the reference into chat | Manual handoff, not a connected bridge. |
| OpenAI, Azure, Ollama, OpenRouter | [Named profiles](model-profiles.md); operation support varies | Offline transport and policy tests, not evidence of account or model availability. Built-in transports can count attempts. |
| Copilot CLI as provider, custom transports | Unbounded requests only | Cannot account for internal attempts; not interchangeable with choosing an assistant host. |

## Release checks

`python -m build` produces an sdist and builds its wheel **from that sdist**.
For the release gate, install `build`, `wheel` and `setuptools` and use:

```sh
python tools/check_distribution.py --library-python /path/to/python-with-runtime-dependencies
python tools/generate_plugins.py --check
python -I -m unittest discover -s .github/community -p "test_*.py"
./dev.sh docs --check
./dev.sh test tests/browser/studio.py
```

Use `pdoc3` 0.10.0 for the checked-in reference. `./dev.sh docs` regenerates
it; `--check` compares a temporary build, including added and stale pages.
The separate browser check needs Python Playwright and Chromium (or set
`PLAYWRIGHT_CHANNEL=chrome` for an installed Chrome). Neither belongs to the
runtime. Run the [assistant acceptance gate](../../agentic-tests/README.md)
before asserting end-to-end host support. A skip or missing authorization is
not a pass.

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

The pull-request workflow provisions tools and tokenizer tables before running
the targeted release tests and the offline, non-slow core selection in a
network-disabled container. No model credentials
or saved provider responses are required. The separate community workflow
contract check still reproduces its lockfiles. Native plugin lifecycle tests
are described in the [plugin guide](plugins.md); actual App permissions,
protected branches, spending controls, and promotion still require the
[administrator rehearsal](community-maintenance.md#verifying-changes-to-the-automation).

### Release sign-off

Use a clean checkout of the candidate revision, not an editable working tree
with untracked package files. Record the revision, wheel hash and each result
below. Missing results are blockers unless a maintainer records a named,
scoped exception and limits the release claim accordingly.

| Gate | Required evidence |
|---|---|
| Offline CI | Distribution and installed CLI, plugin drift, community contracts, offline core and launcher jobs |
| Reference and browser | Fresh `docs --check`; real desktop and phone browser journeys |
| Native hosts | Isolated install, upgrade, procedure and removal using the candidate wheel |
| Live acceptance | Separately approved pilot and supervised study journey per supported host; record refusals and handoff route |
| Community activation only | Administrator rehearsal and stop procedure before setting `COMMUNITY_ACTIVE=true` |
