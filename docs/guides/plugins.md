# Install TinyTroupe skills in your assistant

Plugins are an optional way to give your assistant TinyTroupe's skills, so it can
start a study project from any folder. You don't need one inside the TinyTroupe
checkout or an existing study project: both already include the skills. See
[Working with AI assistants](agentic-capabilities.md#where-the-skills-come-from)
for how skills, the `tinytroupe` CLI and the canvas fit together.

A plugin contains only skills. It doesn't install the Python package or its CLI,
connect the canvas to chat, grant permissions or call a model.

| Plugin | Skills it supplies |
|---|---|
| `tinytroupe-study` | `start-simulation-project`, `design-and-run-study`, `present-study-results`, `migrate-model-config` (including its offline Python helper) |
| `tinytroupe-maintainer` | `develop-tinytroupe`, `maintainer-status`, `maintainer-intake` |

## Install from GitHub

The `microsoft/TinyTroupe` repository doubles as a marketplace named
`tinytroupe`. You don't need to clone it yourself or find it in a public
plugin directory. Your assistant fetches the catalog from GitHub. Adding the
marketplace makes both plugins discoverable; it doesn't enable either one.

Choose **one** block below. The first command registers the marketplace in
that assistant's settings. The second installs the study skills. For library
development instead, substitute `tinytroupe-maintainer@tinytroupe`.
Start a new session after installation.

The GitHub commands require the catalogs on the repository's **default
branch**. If you're trying an unreleased branch, use its
[local checkout](#use-a-fork-or-local-checkout) instead.

### GitHub Copilot CLI (reference)

```sh
copilot plugin marketplace add microsoft/TinyTroupe
copilot plugin install tinytroupe-study@tinytroupe
copilot plugin list --json
copilot skill list --json
```

Look for **`enabled: true`** and the role's enabled skills with `source: "plugin"`.
You can also browse both roles with `copilot plugin marketplace browse tinytroupe --json`.
In a new session, a plugin skill is available as `/<plugin>:<skill>`, for example
`/tinytroupe-study:start-simulation-project`.

### Claude Code

```sh
claude plugin marketplace add microsoft/TinyTroupe
claude plugin install tinytroupe-study@tinytroupe
claude plugin list --json
claude plugin details tinytroupe-study@tinytroupe
```

Look in **installed**, not just available. `plugin details` lists the loaded skills by name. Claude records a versioned `installPath` and can also report `readFromFolder` for a local marketplace. Start a new session to use `/<plugin>:<skill>`.

### Codex CLI

```sh
codex plugin marketplace add microsoft/TinyTroupe
codex plugin add tinytroupe-study@tinytroupe --json
codex plugin list --marketplace tinytroupe --json
```

`plugin add` returns an **`installedPath`**. Confirm that the role is in the `installed` array with `installed: true` and `enabled: true`. A repo-local `.agents/plugins/marketplace.json` or an entry in `available` does **not** indicate installation. The regular CLI list is a plugin inventory, not a skill inventory. The verifier below also asks the local app-server for `skills/list` and checks the skill names, plugin IDs and paths in the installed cache. It never starts a conversation.

## Use a fork or local checkout

**Custom Python build, standard skills:** use the GitHub commands above. Keep
your environment active and ask your assistant to check that the Python package
and the Studio commands it will use come from your build. The plugin doesn't
replace the runtime. A fork that changes Studio's commands or study format may
need matching skills. Standalone INI migration needs only Python 3.10+ and the
study plugin.

**Custom skills:** replace `microsoft/TinyTroupe` in the first command with
your trusted fork's `owner/repo` or the absolute path to a reviewed checkout.
Use the repository root, not the `plugins/` subfolder. If the fork keeps the
catalog name `tinytroupe`, the second command stays the same. Don't register
two sources under that name; [remove the previous one](#update-or-remove)
before switching. If you maintain the fork, [regenerate its bundles](#verify-a-release)
after changing the canonical skills.

Keep a local checkout in place. Copilot uses its plugin folders directly;
`plugin list` can show a local role with `source: "live"` and `enabled: false`
before installation. Neither a checkout nor a marketplace listing alone means
the plugin is enabled.

## Try your role without inference

**Study:** with the runtime installed, ask the assistant to set up a separate study folder, replay the recorded focus group and export its report. To verify the same operations by hand, start outside the library checkout:

```sh
tinytroupe project init first-study --template focus-group --preview
# After reviewing the additions:
tinytroupe project init first-study --template focus-group
cd first-study
tinytroupe replay
tinytroupe export
```

Open the reported `report.html`. It contains recorded material, not new participant responses. For migration without a runtime, locate `skills/migrate-model-config/scripts/migrate.py` under the plugin root reported by your host. Run `python -I -S /path/to/migrate.py /path/to/old/config.ini --dry-run`. Do not assume the helper lives under the current project's `.agents`. Neither journey authorizes `tinytroupe run --allow-model-calls`.

**Maintainer:** use only the trusted TinyTroupe checkout and its [maintainer brief](../../.github/maintainer-brief.md), not a contributor's branch. The plugin supplies instructions; the trusted checkout supplies `.github/community/maintainer.py`. `status` and `preview` read GitHub data and require appropriate access for normal use. For example:

```sh
python -I .github/community/maintainer.py status
python -I .github/community/maintainer.py preview backfill --filter issues --limit 3
```

A preview is not permission to dispatch a workflow, push, merge, or promote. Use the verifier's frozen, read-only fixture to try both operations without credentials or network data.

The [Studio kit](studio.md#kit-installation-and-updates) and plugins are separate. A study folder's kit already makes the study skills visible without a plugin; `--plugin-dir`, remote marketplace browsing, and opening this checkout are also **not** marketplace installations. The study plugin does not replace the Copilot project extension, Claude's optional channel, or Codex's manual request handoff.

## Update or remove

Set `plugin=tinytroupe-study@tinytroupe` or `plugin=tinytroupe-maintainer@tinytroupe`
in your shell. For a local source, update the checkout yourself first. For a
Git source, the marketplace command below fetches the update.

| Host | Refresh the installed role | Remove the role; then remove the catalog if no longer used |
|---|---|---|
| Copilot | `copilot plugin marketplace update tinytroupe` then `copilot plugin update "$plugin"` | `copilot plugin uninstall "$plugin"`; `copilot plugin marketplace remove tinytroupe` |
| Claude | `claude plugin marketplace update tinytroupe` then `claude plugin update "$plugin"` | `claude plugin uninstall "$plugin"`; `claude plugin marketplace remove tinytroupe` |
| Codex | For Git sources, `codex plugin marketplace upgrade tinytroupe` first. Then `codex plugin add "$plugin" --json` for either source. | `codex plugin remove "$plugin"`; `codex plugin marketplace remove tinytroupe` |

For Copilot's **live** source, update can report “nothing to update”; a new session reads the new files. Uninstall disables the role, not the source folder. Claude updates its versioned installation; restart the session. None of these removal commands should delete your study or the source checkout.

## Verify a release

Edit skill **content only** under [`.agents/skills/`](../../.agents/skills/). [`generate_plugins.py`](../../tools/generate_plugins.py) defines the two role inventories and marketplace identity; it derives the plugin version from `[project].version` in `pyproject.toml`. It writes one self-contained bundle per role under `plugins/`, with a portable `plugin.json` for Copilot and Codex and `.claude-plugin/plugin.json` for Claude. It also writes the native catalogs: `.github/plugin/marketplace.json`, `.claude-plugin/marketplace.json` and `.agents/plugins/marketplace.json`. The bundled skill files are release copies, not a second authoring location.

```sh
python tools/generate_plugins.py           # rebuild from canonical files
python tools/generate_plugins.py --check   # read-only; nonzero on missing, stale or extra files
python tools/verify_plugin_hosts.py         # all three installed CLIs, no model calls
python tools/verify_plugin_hosts.py --host codex --tinytroupe /path/to/venv/bin/tinytroupe
```

The drift gate needs only the Python 3.10+ standard library, not Git or a host CLI. The host check runs on macOS/Linux and additionally needs Git, the selected host CLIs, and an installed `tinytroupe` executable. It stages **only** the released catalogs and plugin payloads in a disposable local marketplace. Each host gets a fresh home, cache and empty working repository; the host never installs from the real checkout. For each role independently it verifies discovery, enablement, exact skills, upgrade from a deliberately older fixture (including changed content), the installed journey, and removal. The study journey also exercises the installed migration helper. The maintainer journey uses a disposable copy of the trusted program and a fixture `gh` that accepts only known GET requests. Progress is on stderr; JSON evidence goes to stdout. Disposable directories are removed on success and on ordinary failures.

Validated command surfaces: Copilot CLI **1.0.126-2**, Claude Code **2.1.332**, Codex CLI **0.167.0**. This checks local native installs and procedures, **not** model-driven skill selection, permissions on GitHub, a hosted directory listing, or automatic Studio connectivity. If a host lacks one of the commands above, check its native `plugin --help` and upgrade the host before treating discovery as installation.
