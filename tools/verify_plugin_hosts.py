"""Verify local marketplace discovery, install, upgrade, role journeys, and removal."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

from generate_plugins import CATALOGS, MARKETPLACE, ROLES, ROOT, json_bytes, plugin_version, synchronize
from plugin_host_cli import Host, require
from plugin_journeys import maintainer_journey, study_journey


HOSTS = ("copilot", "claude", "codex")
OLD = "0.0.0-fixture.1"
VERSION = plugin_version(ROOT)


def environment(root):
    """Allowlist, don't redact: no inherited auth, agent sockets, Python paths or Git config."""
    home = root / "home"
    directories = {
        "HOME": home, "TMPDIR": root / "scratch", "CLAUDE_CONFIG_DIR": home / ".claude",
        "CODEX_HOME": home / ".codex", "COPILOT_HOME": home / ".copilot",
        "COPILOT_CACHE_HOME": home / ".cache/copilot", "XDG_DATA_HOME": home / ".local/share",
        "XDG_CONFIG_HOME": home / ".config", "XDG_CACHE_HOME": home / ".cache",
        "XDG_STATE_HOME": home / ".local/state", "GH_CONFIG_DIR": home / ".config/gh",
    }
    for path in directories.values():
        path.mkdir(parents=True, exist_ok=True)
    (directories["CODEX_HOME"] / "config.toml").write_text('cli_auth_credentials_store = "file"\n')
    return {
        **{key: str(path) for key, path in directories.items()},
        "PATH": os.environ["PATH"], "LC_ALL": "C", "CI": "1", "NO_COLOR": "1",
        "COPILOT_OFFLINE": "true", "COPILOT_AUTO_UPDATE": "false", "COPILOT_TELEMETRY_DISABLED": "true",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1", "DO_NOT_TRACK": "1",
        "GIT_CEILING_DIRECTORIES": str(root.parent), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "file", "PYTHONDONTWRITEBYTECODE": "1",
        **{key: "http://127.0.0.1:9" for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")},
    }


def stage(market, role, *, old):
    """Stage shipped files, not canonical discovery directories; modify ONLY the fixture's old edition."""
    bundle = market / "plugins" / role
    shutil.copytree(ROOT / "plugins" / role, bundle, dirs_exist_ok=True)
    version = OLD if old else VERSION
    if old:
        for manifest in (bundle / "plugin.json", bundle / ".claude-plugin/plugin.json"):
            metadata = json.loads(manifest.read_bytes())
            metadata["version"] = version
            manifest.write_text(json.dumps(metadata), encoding="utf-8")
        # A changed byte in the selected skill proves that content and not just the index was refreshed.
        with (bundle / "skills" / ROLES[role][1][0] / "SKILL.md").open("a", encoding="utf-8") as file:
            file.write("\nOld, disposable verification fixture.\n")
    for catalog in CATALOGS:
        path = market / catalog
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / catalog, path)
        if catalog != CATALOGS[2]:  # Codex reads its version from the plugin manifest.
            data = json.loads(path.read_bytes())
            next(entry for entry in data["plugins"] if entry["name"] == role)["version"] = version
            path.write_bytes(json_bytes(data))


def verify(name, root, tinytroupe):
    work, market = root / "work", root / "marketplace"
    work.mkdir(parents=True)
    host = Host(name, work, environment(root))
    # A real, empty *nested* repository prevents ancestor project skills/config from participating.
    host.run("git", "init", "--quiet", "--template=", str(root))
    for role in ROLES:
        stage(market, role, old=True)
    version = host.run(name, "--version").splitlines()[0]
    print(f"{version}: registering local marketplace", file=sys.stderr, flush=True)
    if name == "claude":
        host.plugin("validate", str(market / CATALOGS[1]), "--strict")
    host.plugin("marketplace", "add", str(market))
    require(MARKETPLACE in host.marketplaces() and host.available() == set(ROLES), "Incomplete marketplace")
    require(not host.enabled(), "Adding a marketplace must not enable either role")
    evidence = {}
    for role in ROLES:
        print(f"  {role}: install → upgrade → journey → uninstall", file=sys.stderr, flush=True)
        installed = host.install(role)
        host.check_installation(role, installed, OLD, root)
        anchor = Path("skills", ROLES[role][1][0], "SKILL.md")
        old_content = (installed / anchor).read_bytes()
        stage(market, role, old=False)
        if name == "claude":
            host.plugin("validate", str(market / "plugins" / role), "--strict")
        installed = host.install(role, update=True)
        host.check_installation(role, installed, VERSION, root)
        require((installed / anchor).read_bytes() != old_content, "Host kept the previous skill content")
        for source in (ROOT / "plugins" / role).rglob("*"):
            if source.is_file():
                target = installed / source.relative_to(ROOT / "plugins" / role)
                require(target.read_bytes() == source.read_bytes(), f"Stale installed file: {target}")
        if role == "tinytroupe-study":
            result = study_journey(host, installed / "skills", tinytroupe)
        else:
            result = maintainer_journey(host, installed / "skills")
        host.uninstall(role)
        if name == "copilot":
            require(not host.enabled() and installed.exists(), "Local uninstall must disable, not delete the source")
        else:
            require(role not in host.entries(), f"{role} still installed after uninstall")
            if name == "codex":
                require(not installed.exists(), f"Codex kept its uninstalled cache: {installed}")
        evidence[role] = {"skills": list(ROLES[role][1]), "journey": result}
    host.plugin("marketplace", "remove", MARKETPLACE)
    require(MARKETPLACE not in host.marketplaces() and not host.entries(), "Marketplace or plugin survived removal")
    return {"host": version, "version_transition": [OLD, VERSION], "roles": evidence, "marketplace_removed": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Needs Git, an installed TinyTroupe CLI, and the selected host CLIs on PATH. No credentials "
        "or inference. Uses and removes private fixture directories under the checkout. Progress goes "
        "to stderr; success evidence is JSON on stdout. Examples: python tools/verify_plugin_hosts.py; "
        "python tools/verify_plugin_hosts.py --host copilot --tinytroupe /path/to/venv/bin/tinytroupe"
    ))
    parser.add_argument("--host", choices=HOSTS, action="append", help="verify this host (repeatable; default: all)")
    parser.add_argument("--tinytroupe", default="tinytroupe", help="installed TinyTroupe executable (default: PATH)")
    args = parser.parse_args()
    hosts = list(dict.fromkeys(args.host or HOSTS))
    scratch = ROOT / (".plugin-verification-" + uuid.uuid4().hex)
    try:
        require(os.name == "posix", "Use a macOS/Linux environment for isolated host lifecycle verification")
        require(synchronize(ROOT, check=True), "Regenerate release files before verifying hosts")
        for executable in ("git", args.tinytroupe, *hosts):
            require(shutil.which(executable), f"Required executable not found: {executable}")
        tinytroupe = Path(shutil.which(args.tinytroupe)).absolute()
        scratch.mkdir(mode=0o700)
        try:
            results = [verify(name, scratch / name, tinytroupe) for name in hosts]
        finally:
            shutil.rmtree(scratch)
        print(json.dumps(results, indent=2))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Plugin verification failed: {exc}\n")


if __name__ == "__main__":
    main()
