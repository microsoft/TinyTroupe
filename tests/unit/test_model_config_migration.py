"""The migration is a portable, offline file operation, not engine startup."""

from configparser import ConfigParser
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
import venv

import pytest

from tinytroupe.model_profiles import ModelProfiles


pytestmark = pytest.mark.core
ROOT = Path(__file__).resolve().parents[2]
SKILL = Path(".agents/skills/migrate-model-config")
SCRIPT = SKILL / "scripts/migrate.py"


def run_helper(source, *args, check=True):
    return subprocess.run([sys.executable, "-I", "-S", ROOT / SCRIPT, source, *args],
                          capture_output=True, text=True, cwd=source.parent, check=check)


@pytest.mark.parametrize("provider", ["openai", "azure", "openrouter", "copilot", "ollama"])
def test_routes_and_request_limits_survive_without_new_operations(tmp_path, provider):
    legacy = tmp_path / "legacy.ini"
    untouched = "[ActionGenerator]\nMAX_ATTEMPTS=2\n[Custom]\n# keep me\nMySetting = 42\n"
    text = (f"[OpenAI]\nAPI_TYPE={provider}\nMODEL=original\nEMBEDDING_MODEL=original-embedding\n"
            "VISION_MODEL=original-vision\nREASONING_MODEL=retired-name\nREASONING_EFFORT=low\n"
            "MAX_ATTEMPTS=7\nTIMEOUT=56\nWAITING_TIME=2\nEXPONENTIAL_BACKOFF_FACTOR=3\n"
            "MAX_CONCURRENT_MODEL_CALLS=1\nCACHE_API_CALLS=True\nCACHE_FILE_NAME=private.json\n"
            "AZURE_EMBEDDING_MODEL_API_VERSION=2023-05-15\nMAX_CONTENT_DISPLAY_LENGTH=156\n" + untouched)
    legacy.write_text(text, encoding="utf-8")
    dest = tmp_path / "candidate.ini"
    assert "REASONING_MODEL retired" in run_helper(legacy).stdout
    assert list(tmp_path.iterdir()) == [legacy]
    run_helper(legacy, "--output", dest)
    candidate = dest.read_text(encoding="utf-8")
    assert untouched in candidate and "retired-name" not in candidate
    cfg = ConfigParser()
    cfg.read(ROOT / "tinytroupe/config.ini", encoding="utf-8")
    cfg.read_string(candidate)
    profiles = ModelProfiles(cfg)
    for role, expected in [("text", "original"), ("vision", "original-vision")]:
        profile = profiles.resolve(role)
        assert (profile.api_type, profile.model) == (provider, expected)
        assert profile.settings["reasoning_effort"] == "low"
        assert profile.settings["timeout"] == 56 and profile.settings["max_attempts"] == 7
        assert profile.settings["cache_api_calls"] and profile.settings["cache_file_name"] == "private.json"
    if provider in {"openai", "azure", "openrouter"}:
        embedding = profiles.resolve("embedding")
        assert (embedding.api_type, embedding.model) == (provider, "original-embedding")
    else:
        with pytest.raises(ValueError, match="EMBEDDING"):
            profiles.resolve("embedding")
    with pytest.raises(ValueError, match="IMAGE_GENERATION"):
        profiles.resolve("image_generation")
    assert cfg.getint("Models.Requests", "MAX_CONCURRENT_MODEL_CALLS") == 1
    assert cfg.getint("Simulation", "MAX_CONTENT_DISPLAY_LENGTH") == 156
    mtime = dest.stat().st_mtime_ns
    assert "already matches" in run_helper(legacy, "--output", dest).stdout
    assert "nothing migrated" in run_helper(dest).stdout
    assert dest.stat().st_mtime_ns == mtime and legacy.read_text(encoding="utf-8") == text


@pytest.mark.parametrize(("options", "message"), [
    ("CUSTOM_SERVICE_TOKEN=unknown-private-value", "CUSTOM_SERVICE_TOKEN"),
    ("[ResultsExtractor.Models]\nTEXT=main", "Mixed legacy"),
    ("MODEL=duplicate", "DuplicateOptionError"),
    ("BASE_URL=https://unreviewed.example", "Review BASE_URL"),
    ("MAX_CONTENT_DISPLAY_LENGTH=1\n[Simulation]\nMAX_CONTENT_DISPLAY_LENGTH=2", "Conflicting"),
])
def test_ambiguous_input_never_writes_or_prints_values(tmp_path, options, message):
    source, dest = tmp_path / "old.ini", tmp_path / "new.ini"
    source.write_text("[OpenAI]\nAPI_TYPE=copilot\nMODEL=original\n" + options, encoding="utf-8")
    before = source.read_bytes()
    refused = run_helper(source, "--output", dest, check=False)
    assert refused.returncode == 2 and message in refused.stderr
    assert "unknown-private-value" not in refused.stderr + refused.stdout
    assert not dest.exists() and source.read_bytes() == before


@pytest.mark.parametrize("vision", ["luna", "other"])
def test_azure_deployment_alias_only_migrates_with_its_model(tmp_path, vision):
    source, dest = tmp_path / "old.ini", tmp_path / "new.ini"
    source.write_text("[OpenAI]\nAPI_TYPE=azure\nMODEL=luna\nAZURE_CHAT_DEPLOYMENT=custom\n"
                      f"VISION_MODEL={vision}\nEMBEDDING_MODEL=vectors\n", encoding="utf-8")
    run_helper(source, "--output", dest)
    cfg = ConfigParser()
    cfg.read(dest)
    profiles = ModelProfiles(cfg)
    assert profiles.resolve("text").settings["azure_chat_deployment"] == "custom"
    assert profiles.resolve("vision").settings["azure_chat_deployment"] == ("custom" if vision == "luna" else None)
    assert profiles.resolve("embedding").settings["azure_chat_deployment"] is None


def test_local_endpoint_and_disabled_embeddings_do_not_change_an_archived_study(tmp_path):
    archive = tmp_path / "published"
    archive.mkdir()
    source = archive / "settings.ini"
    source.write_text("[OpenAI]\nAPI_TYPE=ollama\nMODEL=local-id\n"
                      "BASE_URL=http://localhost:1234/v1\n", encoding="utf-8")
    assert run_helper(source, "--output", archive / "config.ini", check=False).returncode == 2
    assert not (archive / "config.ini").exists()
    dest = tmp_path / "config.ini"
    run_helper(source, "--output", dest)
    cfg = ConfigParser()
    cfg.read(dest)
    p = ModelProfiles(cfg)
    assert p.resolve("vision").settings["base_url"] == "http://localhost:1234/v1"
    assert not cfg["Models"]["EMBEDDING"]


def test_partial_override_uses_only_confirmed_legacy_provider(tmp_path):
    source, defaults, dest = (tmp_path / name for name in ("old.ini", "defaults.ini", "new.ini"))
    source.write_text("[OpenAI]\nTIMEOUT=17\n", encoding="utf-8")
    assert run_helper(source, check=False).returncode == 2
    defaults.write_text("[OpenAI]\nAPI_TYPE=azure\nMODEL=deployment\nEMBEDDING_MODEL=embedding-deploy\n",
                        encoding="utf-8")
    run_helper(source, "--legacy-defaults", defaults, "--output", dest)
    previous = dest.read_bytes()
    source.write_text("[OpenAI]\nAPI_TYPE=openrouter\nMODEL=vendor/chat\n", encoding="utf-8")
    assert "Confirm EMBEDDING_MODEL" in run_helper(source, "--legacy-defaults", defaults,
                                                    check=False).stderr
    assert run_helper(source, "--output", dest, check=False).returncode == 2
    assert run_helper(source, "--output", source, check=False).returncode == 2
    assert dest.read_bytes() == previous


def test_wheel_installs_portable_offline_kit_and_upgrades_existing_project(tmp_path):
    # Build a clean source tree: no editable install, build/ leftovers, network or engine deps.
    source = tmp_path / "source"
    source.mkdir()
    for name in ("pyproject.toml", "README.md", "MANIFEST.in", "LICENSE", "tinytroupe",
                 ".agents/skills", ".github/extensions/tinytroupe-studio"):
        if (ROOT / name).is_dir():
            shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(ROOT / name, source / name)
    env = {**os.environ, "PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1",
           "PIP_NO_CACHE_DIR": "1", "TMPDIR": str(tmp_path)}
    def run(*command, cwd=tmp_path):
        result = subprocess.run(command, env=env, cwd=cwd, capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    run(sys.executable, "-Im", "pip", "wheel", "--no-build-isolation", "--no-deps", str(source))
    wheel, = tmp_path.glob("tinytroupe-*.whl")
    environment = tmp_path / "isolated"
    venv.create(environment, with_pip=False)
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    run(sys.executable, "-Im", "pip", "--python", python, "install", "--no-deps", wheel)
    cli = [python, "-Im", "tinytroupe.studio.cli"]
    project = tmp_path / "new-study"
    run(*cli, "project", "init", project, "--source", source)
    # A fresh starter must load from the wheel alone, without starting the engine.
    run(python, "-Ic", "import runpy, sys; runpy.run_path('simulation.py'); "
        "assert 'tinytroupe.clients' not in sys.modules", cwd=project)
    for entry in ("AGENTS.md", ".github/copilot-instructions.md", ".claude/skills/troupe/SKILL.md"):
        assert "migrate-model-config" in (project / entry).read_text(encoding="utf-8")
    assert (project / SCRIPT).read_bytes() == (source / SCRIPT).read_bytes()

    # Old marker: neither the skill nor its helper was managed before kit 1.19.
    marker_path = project / ".tinytroupe/kit.json"
    marker = json.loads(marker_path.read_bytes())
    marker["kit"] = "1.18"
    for name in (SKILL / "SKILL.md", SCRIPT):
        del marker["managed"][name.as_posix()]
        (project / name).unlink()
    marker_path.write_text(json.dumps(marker), encoding="utf-8")
    legacy = project / "config.ini"
    original = b"[OpenAI]\nAPI_TYPE=copilot\nMODEL=existing\n"
    legacy.write_bytes(original)
    review = json.loads(run(*cli, "project", "check", cwd=project))
    assert review["status"] == "available" and SCRIPT.as_posix() in review["changes"]
    assert not (project / SCRIPT).exists()
    run(*cli, "project", "update", "--revision", review["revision"], cwd=project)
    assert json.loads(run(*cli, "project", "check", cwd=project))["status"] == "current"
    candidate = tmp_path / "review.ini"
    run(python, "-I", "-S", project / SCRIPT, legacy, "--output", candidate, cwd=project)
    assert legacy.read_bytes() == original
    run(python, "-Ic",
        "import sys; from configparser import ConfigParser; from tinytroupe.model_profiles import ModelProfiles; "
        "c=ConfigParser(); c.read(sys.argv[1]); p=ModelProfiles(c); "
        "assert p.resolve('vision').api_type == 'copilot' and not c['Models']['EMBEDDING']; "
        "assert 'tinytroupe.utils' not in sys.modules", candidate)

    # The same wheel carries notebook recordings, components and editable procedures,
    # even with no checkout, notebook kernel or provider dependencies available.
    run(*cli, "project", "examples")
    shelf = json.loads(run(*cli, "home"))
    featured = {"focus-group", "customer-interview", "advertising", "market-research", "storytelling-devices"}
    exported = set()
    for item in shelf["studies"]:
        directory = Path(item["directory"])
        key = json.loads((directory / ".tinytroupe/kit.json").read_bytes())["example"]
        if key in featured:
            assert item["runs"] == 1
            report = Path(json.loads(run(*cli, "export", cwd=directory))["report"]).read_text(encoding="utf-8")
            assert "Recorded excerpt" in report and "<script" not in report
            # A wheel with no inference dependencies can still execute these
            # five trusted, model-free study programs against their own inputs.
            rid = json.loads(run(*cli, "run", "--allow-model-calls", cwd=directory))["run"]
            reading = json.loads((directory / "outputs" / rid / "run.json").read_bytes())
            assert reading["model_settings"]["model_free"] and reading["kind"] == "recorded"
            assert reading["status"] == "completed" and not reading.get("model_uses")
            exported.add(key)
    assert exported == featured
