"""Model-free acceptance journeys using files identified by native plugin inventory."""

import configparser
from html import escape
import json
import os
from pathlib import Path
import shutil
import sys

from generate_plugins import ROOT
from plugin_host_cli import require


def study_journey(host, skills, tinytroupe):
    """Run the installed migration helper and the companion runtime's recorded-study procedure."""
    old, candidate = host.cwd / "original.ini", host.cwd / "candidate.ini"
    original = b"[OpenAI]\nAPI_TYPE = ollama\nMODEL = offline-fixture\n"
    old.write_bytes(original)
    command = (sys.executable, "-I", "-S", skills / "migrate-model-config/scripts/migrate.py", old)
    preview = host.run(*command, "--dry-run")
    require("Provider: ollama" in preview and not candidate.exists(), "Migration preview did not preserve input")
    host.run(*command, "--output", candidate)
    ini = configparser.ConfigParser()
    ini.read(candidate, encoding="utf-8")
    main = ini["Model:" + ini["Models"]["TEXT"]]
    require((main["API_TYPE"], main["MODEL"], ini["Models"]["EMBEDDING"]) == ("ollama", "offline-fixture", "")
            and old.read_bytes() == original, "Migration changed provider, model, embedding route or input")

    study = host.cwd / "new-study"
    init = (tinytroupe, "project", "init", study, "--template", "focus-group")
    proposal = json.loads(host.run(*init, "--preview"))
    require(not proposal["conflicts"] and not study.exists(), "Project preview wrote files or reported a conflict")
    host.run(*init)
    run_id = json.loads(host.run(tinytroupe, "replay", cwd=study))["recorded_run"]
    output = study / "outputs" / run_id
    require(output.resolve().parent == study / "outputs", "Replay returned an unexpected run path")
    run = json.loads((output / "run.json").read_bytes())
    report = Path(json.loads(host.run(tinytroupe, "export", cwd=study))["report"])
    require(run["kind"] == "recorded" and run["status"] == "completed" and run["id"] == run_id
            and run["turns"] and report.resolve() == output / "report.html", "No completed recording and HTML export")
    html = report.read_text(encoding="utf-8")
    require(escape(run["question"]) in html and escape(run["findings"][0]["title"]) in html
            and escape(run["turns"][0]["speaker"]) in html, "The export did not include recorded evidence")
    return {"migration": "preserved ollama; embeddings disabled", "run_kind": run["kind"],
            "recorded_turns": len(run["turns"]), "export": report.name}


def maintainer_journey(host, skills):
    """Use installed instructions with a trusted helper; only frozen GET responses are available."""
    entry = Path(".github/community/maintainer.py")
    for skill in ("maintainer-status", "maintainer-intake"):
        require(entry.as_posix() in (skills / skill / "SKILL.md").read_text(encoding="utf-8"),
                f"The installed {skill} does not name the trusted program")
    trusted = host.cwd / "trusted"
    (trusted / entry.parent).mkdir(parents=True)
    for filename in ("maintainer.py", "steward.py"):
        shutil.copyfile(ROOT / entry.parent / filename, trusted / entry.parent / filename)
    fixture = host.cwd / "fixture-bin"
    fixture.mkdir()
    fake = fixture / "gh"
    shutil.copyfile(ROOT / "tools/fixtures/plugin_gh.py", fake)
    fake.chmod(0o700)
    env = {**host.env, "PATH": str(fixture) + os.pathsep + host.env["PATH"]}
    require(shutil.which("gh", path=env["PATH"]) == str(fake), "Frozen fixture did not replace gh")
    command = (sys.executable, "-I", "-B", trusted / entry)
    status = json.loads(host.run(*command, "status", "--ids", "7", cwd=trusted, env=env))
    plan = json.loads(host.run(*command, "preview", "backfill", "--ids", "7", cwd=trusted, env=env))
    item, = plan["items"]
    require(status["items"] == [item] and item["id"] == 7 and item["eligible"] is False
            and item["evidence"]["holds"] == ["do-not-merge"] and plan["selection"] == {"ids": [7]}
            and len(plan["digest"]) == 64, "Status and frozen intake preview did not preserve the hold")
    return {"status": "held issue 7", "backfill_preview": "excluded", "dispatches": 0}
