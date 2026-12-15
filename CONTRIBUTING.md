# Contributing to TinyTroupe

We welcome bug fixes, bounded improvements, examples, studies, and extensions
that complement what is already here. See [what and how to contribute](#what-and-how-to-contribute)
and the [maintainer brief](.github/maintainer-brief.md) for the criteria applied
to both human and Copilot contributions. Report suspected security
vulnerabilities **privately** as described in [SECURITY.md](SECURITY.md).

When community maintenance is active, target **`community-next`**. New external
PRs opened against `main` or `development` are retargeted there with notice.
An actionable issue can produce an implementation PR; that PR still needs the
same independent review, tests and CLA check as any other contribution.
Integration is not a release. Only maintainers can promote a reviewed batch to
`development`. Maintainers: see the [installation and operations guide](docs/guides/community-maintenance.md).
The optional [maintainer plugin](docs/guides/plugins.md) provides status and
intake workflows; it does not grant GitHub permissions or activate automation.

This project welcomes contributions and suggestions.  Most contributions require you to agree to a
Contributor License Agreement (CLA) declaring that you have the right to, and actually do, grant us
the rights to use your contribution. For details, visit https://cla.opensource.microsoft.com.

When you submit a pull request, a CLA bot will automatically determine whether you need to provide
a CLA and decorate the PR appropriately (e.g., status check, comment). Simply follow the instructions
provided by the bot. You will only need to do this once across all repos using our CLA.

This project has adopted the [Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/).
For more information see the [Code of Conduct FAQ](https://opensource.microsoft.com/codeofconduct/faq/) or
contact [opencode@microsoft.com](mailto:opencode@microsoft.com) with any additional questions or comments.

## Develop with an AI assistant

The recommended way to work on TinyTroupe is with an AI assistant, such as
GitHub Copilot, Claude Code or Codex, guided by you. Open this repository in
the assistant and describe the change. It reads [AGENTS.md](AGENTS.md), which
defines how to work here:

- **Development Mode** for changes to the library, Studio, the Studio kit or
  the shared skills. The assistant announces when it enters this mode and
  follows the [development skill](.agents/skills/develop-tinytroupe/SKILL.md):
  read the [architecture guide](docs/guides/architecture.md) and the nearby
  code, tests and notebooks first, keep engine behavior in `tinytroupe/`, and
  validate the real behavior.
- **User Mode** for simulations. If you ask for a study, the assistant offers
  to create it in a separate folder rather than inside the library.

You remain responsible for the result: review the diff, run the tests and
check the behavior before opening a pull request. Edit skills in
[`.agents/skills/`](.agents/skills/); the [plugin bundles](docs/guides/plugins.md#verify-a-release)
are generated from them.

## Working in the checkout

Use an activated Python 3.10+ environment. Install editable sources and test
dependencies with `python -m pip install -e ".[test]"`. For building distributions or regenerating the API
reference, install the development tools with `python -m pip install build pdoc3`.
The launchers do not install dependencies, clear caches or change environments.

| Task | macOS / Linux | Windows |
|---|---|---|
| Offline Studio tests | `./dev.sh test` | `dev.bat test` |
| Run a specific test | `./dev.sh test tests/unit/test_utils.py::test_extract_json` | `dev.bat test tests/unit/test_utils.py::test_extract_json` |
| Build an sdist and a wheel in `dist/` | `./dev.sh build` | `dev.bat build` |
| Regenerate the Python API HTML in `docs/api/` | `./dev.sh docs` | `dev.bat docs` |
| Check the API reference without rewriting it | `./dev.sh docs --check` | `dev.bat docs --check` |

Use `--help` for examples. The shell and batch entry points delegate to the
same `tools/dev.py`; change task behavior there, not in two launchers.
The community automation in `.github/community/` keeps its tests beside it,
because it runs as a separate, trusted program in its own container.
The [test guide](tests/README.md#running-tests) lists cached, full and
model-specific commands. To test a distribution, install the **exact wheel**
from `dist/` into a fresh environment with `python -m pip install <wheel-path>`;
installing `.` builds from source instead. To remove an installation, use
`python -m pip uninstall tinytroupe`.

## What and How to Contribute
We need all sorts of things, but we are looking mainly for new interesting use cases demonstrations, or even just domain-specific application ideas. If you are a domain expert in some area that could benefit from TinyTroupe, we'd love to hear from you.

Beyond that, many other aspects can be improved, such as:
  - Memory mechanisms.
  - Data grounding mechanisms.
  - Reasoning mechanisms.
  - New environment types.
  - Interfacing with the external world.
  - ... and more ...

Please note that anything that you contribute might be released as open-source (under MIT license).

If you would like to make a contribution, please try to follow these general guidelines:
  - **Tiny naming convention**: If you are implementing a experimenter-facing simulated element (e.g., an agent or environment type) or closely related (e.g., agent factories, or content enrichers), and it sounds good, call your new *XYZ* as *TinyXYZ* :-) On the other hand, auxiliary and infrastructural mechanisms should not start with the "Tiny" prefix. The idea is to emphasize the simulated nature of the elements that are part of the simulation itself.
  - **Tests:** If you are writing some new mechanism, please also create at least a unit test `tests/unit/`, and if you can a functional scenario test (`tests/scenarios/`).
  - **Demonstrations:** Choose the [format](./examples/) that best explains your example. Use [apps](./examples/apps/) for a working integration, [notebooks](./examples/notebooks/) for a cell-by-cell experiment, or [Studio studies](./examples/studio/) for a brief, procedure and evidence-linked report. Distinguish saved results from a fresh run.
  - **Microsoft:** If you are implementing anything that is Microsoft-specific and non-confidential, please put it under a `.../microsoft/` folder.
