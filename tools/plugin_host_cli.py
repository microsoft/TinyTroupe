"""Model-free inventory and installation operations for the three native CLIs."""

import json
import re
import subprocess
from pathlib import Path
from threading import Timer

from generate_plugins import MARKETPLACE, ROLES


def require(condition, message):
    if not condition:
        raise ValueError(message)


class Host:
    def __init__(self, name, cwd, env):
        self.name, self.cwd, self.env = name, cwd, env

    def run(self, *args, cwd=None, env=None):
        result = subprocess.run(
            args, cwd=cwd or self.cwd, env=self.env if env is None else env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=90,
        )
        if result.returncode:
            raise ValueError(f"{' '.join(map(str, args))} exited {result.returncode}:\n{result.stderr}{result.stdout}")
        return result.stdout.strip()

    def plugin(self, *args):
        return self.run(self.name, "plugin", *args)

    def marketplaces(self):
        entries = json.loads(self.plugin("marketplace", "list", "--json"))
        if self.name == "codex":
            entries = entries["marketplaces"]
        return {entry["name"] for entry in entries}

    def available(self):
        if self.name == "copilot":
            entries = json.loads(self.plugin("marketplace", "browse", MARKETPLACE, "--json"))
        else:
            entries = json.loads(self.plugin("list", "--available", "--json"))["available"]
            entries = [e for e in entries if e["marketplaceName"] == MARKETPLACE]
        return {entry["name"] for entry in entries}

    def entries(self):
        """Normalize role inventory: Copilot also lists disabled local folders."""
        entries = json.loads(self.plugin("list", "--json"))
        if self.name == "codex":
            entries = entries["installed"]
        if self.name == "claude":
            return {e["id"].split("@")[0]: e for e in entries if e["id"].endswith("@" + MARKETPLACE)}
        marketplace_key = "marketplace" if self.name == "copilot" else "marketplaceName"
        return {e["name"]: e for e in entries if e[marketplace_key] == MARKETPLACE}

    def enabled(self):
        return {name: entry for name, entry in self.entries().items() if entry["enabled"]}

    def install(self, name, update=False):
        selector = f"{name}@{MARKETPLACE}"
        if self.name == "codex":
            # `marketplace upgrade` is Git-only; `add` refreshes a versioned local install.
            return Path(json.loads(self.plugin("add", selector, "--json"))["installedPath"])
        if update:
            self.plugin("marketplace", "update", MARKETPLACE)
        self.plugin("update" if update else "install", selector)
        entry = self.enabled()[name]
        return Path(entry["rootPath" if self.name == "copilot" else "installPath"])

    def uninstall(self, name):
        self.plugin("remove" if self.name == "codex" else "uninstall", f"{name}@{MARKETPLACE}")

    def skills(self, name, root):
        """Check the host's component inventory, not just files in a checkout."""
        if self.name == "claude":
            output = self.plugin("details", f"{name}@{MARKETPLACE}")
            line = re.search(r"^\s*Skills \(\d+\)\s+([^\n]+)", output, re.MULTILINE)
            require(line, f"No skills in Claude component inventory:\n{output}")
            return set(line[1].strip().split(", "))
        if self.name == "codex":
            entries = self.codex_skills()
            return {e["name"].removeprefix(name + ":") for e in entries
                    if e.get("pluginId") == f"{name}@{MARKETPLACE}" and e["enabled"]
                    and Path(e["path"]).is_relative_to(root / "skills")}
        entries = json.loads(self.run("copilot", "skill", "list", "--json"))
        return {e["name"] for e in entries if e["source"] == "plugin" and e["enabled"]
                and Path(e["path"]).is_relative_to(root / "skills")}

    def codex_skills(self):
        """Query the local host over stdio. No account, thread, prompt or turn is created."""
        with subprocess.Popen(["codex", "app-server", "--stdio"], cwd=self.cwd, env=self.env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as server:
            timer = Timer(45, server.kill)
            timer.start()

            def send(message):
                server.stdin.write(json.dumps(message) + "\n")
                server.stdin.flush()

            def response(request_id):
                for line in server.stdout:
                    message = json.loads(line)
                    if message.get("id") == request_id:
                        require("result" in message, f"Codex inventory error: {message}")
                        return message["result"]
                raise ValueError("Codex closed its inventory connection without a reply")

            try:
                send({"id": 1, "method": "initialize", "params": {
                    "clientInfo": {"name": "tinytroupe-plugin-check", "version": "1"},
                    "capabilities": {"experimentalApi": True}}})
                response(1)
                send({"method": "initialized"})
                send({"id": 2, "method": "skills/list", "params": {"cwds": [str(self.cwd)], "forceReload": True}})
                row, = response(2)["data"]
                require(not row["errors"], f"Codex skill errors: {row['errors']}")
                return row["skills"]
            finally:
                try:
                    server.stdin.close()
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                finally:
                    timer.cancel()

    def check_installation(self, name, root, version, sandbox):
        enabled = self.enabled()
        require(set(enabled) == {name}, f"Expected only {name} enabled; found {list(enabled)}")
        require(enabled[name]["version"] == version, f"{name} has unexpected installed version: {enabled[name]}")
        require(root.is_absolute() and root.resolve().is_relative_to(sandbox), f"Install outside fixture: {root}")
        require(json.loads((root / "plugin.json").read_text())["version"] == version, "Stale plugin manifest")
        expected = set(ROLES[name][1])
        require(self.skills(name, root) == expected, f"{self.name} did not discover exactly {sorted(expected)}")
