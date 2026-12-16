"""Preview or create a separate TinyTroupe model-profile INI; no engine or network."""

import argparse
import configparser
import os
from pathlib import Path
import re
import sys
import tempfile


REQUEST = (
    "TIMEOUT", "MAX_ATTEMPTS", "WAITING_TIME", "EXPONENTIAL_BACKOFF_FACTOR",
    "CACHE_API_CALLS", "CACHE_FILE_NAME", "MAX_CONCURRENT_MODEL_CALLS",
)
PARAMETERS = (
    "BASE_URL", "AZURE_API_VERSION", "NUM_CTX", "MAX_COMPLETION_TOKENS",
    "TEMPERATURE", "TOP_P", "FREQ_PENALTY", "PRESENCE_PENALTY",
    "REASONING_EFFORT", "VISION_DETAIL",
)
DISPLAY = "MAX_CONTENT_DISPLAY_LENGTH"
KNOWN = {*REQUEST, *PARAMETERS, DISPLAY, "API_TYPE", "MODEL", "EMBEDDING_MODEL",
         "AZURE_EMBEDDING_MODEL_API_VERSION", "AZURE_CHAT_DEPLOYMENT", "VISION_MODEL", "REASONING_MODEL"}


def parse(text):
    ini = configparser.ConfigParser(interpolation=None)
    try:
        ini.read_string(text)
    except configparser.Error as exc:
        # ParsingError can include whole lines (including credentials).
        raise ValueError(f"Cannot safely read INI ({type(exc).__name__}); inspect it locally.") from None
    if ini.defaults():
        raise ValueError("Review [DEFAULT] inheritance manually before migration.")
    return ini


def profile_sections(legacy):
    unknown = legacy.keys() - KNOWN
    if unknown:
        raise ValueError("Unmapped [OpenAI] keys: " + ", ".join(sorted(unknown)) +
                         ". Reconcile them in a working copy; no settings were discarded.")
    if any("\n" in value or "%" in value for value in legacy.values()):
        raise ValueError("Review multiline or interpolated [OpenAI] values manually.")
    provider, model = legacy.get("API_TYPE"), legacy.get("MODEL")
    if not model or not provider:
        raise ValueError("Supply the effective legacy API_TYPE and MODEL (see --legacy-defaults).")
    if provider not in {"openai", "azure", "openrouter", "ollama", "copilot"}:
        raise ValueError("Custom or unrecognized provider: map its capabilities manually.")
    if legacy.get("BASE_URL") and provider != "ollama":
        raise ValueError("Review BASE_URL manually: an older hosted client may have ignored "
                         "it, while a profile can send requests and credentials there.")

    routes = {"TEXT": "main", "EMBEDDING": "", "IMAGE_GENERATION": ""}
    main = {"API_TYPE": provider, "MODEL": model,
            **{k: legacy[k] for k in PARAMETERS if k in legacy}}
    sections = {"Models": routes, "Model:main": main}
    notes = []
    if legacy.get("VISION_MODEL"):
        routes["VISION"] = "vision"
        sections["Model:vision"] = {**main, "MODEL": legacy["VISION_MODEL"]}
    if provider == "azure" and legacy.get("AZURE_CHAT_DEPLOYMENT"):
        main["AZURE_CHAT_DEPLOYMENT"] = legacy["AZURE_CHAT_DEPLOYMENT"]
        if legacy.get("VISION_MODEL") == model:
            sections["Model:vision"]["AZURE_CHAT_DEPLOYMENT"] = main["AZURE_CHAT_DEPLOYMENT"]
    embedding = legacy.get("EMBEDDING_MODEL")
    if embedding and provider in {"openai", "azure", "openrouter"}:
        routes["EMBEDDING"] = "embeddings"
        sections["Model:embeddings"] = {
            "API_TYPE": provider, "MODEL": embedding,
            **{k: legacy[k] for k in ("BASE_URL", "AZURE_EMBEDDING_MODEL_API_VERSION") if k in legacy},
        }
    else:
        notes.append("EMBEDDING disabled: no supported, explicit same-provider embedding model.")
    if "REASONING_MODEL" in legacy:
        notes.append("REASONING_MODEL retired; not assigned to analysis, extraction or verification.")
    requests = {k: legacy[k] for k in REQUEST if k in legacy}
    if requests:
        sections["Models.Requests"] = requests
    return sections, notes


def migrate(text, defaults=None):
    ini = parse(text)
    if "OpenAI" not in ini:
        if any(name.casefold() == "openai" for name in ini):
            raise ValueError("Ambiguous legacy section spelling; expected [OpenAI].")
        return None, ["No legacy [OpenAI] section; nothing migrated (not a validation)."]
    if any(s.casefold() in {"models", "models.requests"} or s.casefold().startswith("model:")
           or s.casefold().endswith(".models") for s in ini):
        raise ValueError("Mixed legacy and profile configuration; reconcile the routes manually.")
    legacy = {}
    if defaults is not None:
        old = parse(defaults)
        if "OpenAI" not in old:
            raise ValueError("--legacy-defaults must contain the original [OpenAI] section.")
        legacy.update(old["OpenAI"])
        project = ini["OpenAI"]
        if "api_type" in project and project["api_type"] != legacy.get("api_type"):
            if not project.get("model"):
                raise ValueError("Confirm MODEL explicitly for the project's different provider.")
            for key in ("base_url", "vision_model", "embedding_model"):
                if legacy.get(key) and key not in project:
                    if key == "embedding_model" and project["api_type"] in {"ollama", "copilot"}:
                        continue  # Always disabled for these legacy backends.
                    raise ValueError(f"Confirm {key.upper()} (or explicitly leave it blank) in a "
                                     "working copy; the legacy defaults name a different provider.")
    legacy.update(ini["OpenAI"])
    legacy = {k.upper(): v for k, v in legacy.items()}
    sections, notes = profile_sections(legacy)

    # Keep unrelated sections, comments, case-sensitive custom keys and ordering intact.
    headers = list(re.finditer(r"(?m)^\[([^\]\r\n]+)\][ \t]*(?:[#;][^\n]*)?(?:\n|$)", text))
    if [h[1] for h in headers] != ini.sections():
        raise ValueError("Nonstandard section layout; migrate a working copy manually.")
    pieces = [text[:headers[0].start()]]
    display = legacy.get(DISPLAY)
    for i, h in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        if h[1] == "OpenAI":
            pieces.extend(f"[{s}]\n" + "".join(f"{k} = {v}\n" for k, v in opts.items()) + "\n"
                          for s, opts in sections.items())
        elif h[1] == "Simulation" and display is not None and DISPLAY not in ini["Simulation"]:
            pieces.append(f"{h[0].rstrip()}\n{DISPLAY} = {display}\n" + text[h.end():end])
        else:
            pieces.append(text[h.start():end])
    if display is not None:
        if "Simulation" not in ini:
            pieces.append(f"\n[Simulation]\n{DISPLAY} = {display}\n")
        elif ini["Simulation"].get(DISPLAY, display) != display:
            raise ValueError(f"Conflicting {DISPLAY} settings; choose one explicitly.")
    result = "".join(pieces)
    # Reparse before offering a file. Only the legacy model section and display setting move.
    parse(result)
    routes = sections["Models"]
    summary = [f"{operation}: {profile or 'disabled'}" for operation, profile in routes.items()]
    if "VISION" not in routes:
        summary.append("VISION: inherits TEXT")
    return result, [f"Provider: {legacy['API_TYPE']}; " + "; ".join(summary), *notes]


def read_ini(path):
    if path.suffix.lower() != ".ini" or not path.is_file():
        raise ValueError("Input must name one existing .ini file (never a directory or notebook).")
    return path.read_text(encoding="utf-8-sig")


def publish(dest, candidate):
    """Expose only a complete candidate; never replace a file, even after a concurrent edit."""
    payload = candidate.encode("utf-8")
    if dest.is_file():
        if dest.read_bytes() != payload:
            raise ValueError("Destination differs; choose a new .ini. No files replaced.")
        print("Candidate already matches; no files written.")
        return
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as temp:
        staged = Path(temp.name)
        try:
            temp.write(payload)
            temp.flush()
            os.fsync(temp.fileno())
            temp.close()
            os.link(staged, dest)
        finally:
            staged.unlink(missing_ok=True)
    print(f"Created {dest}. Review locally before use; original unchanged.")


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=(
        "Examples: migrate.py old/config.ini --dry-run; "
        "migrate.py old/config.ini --output new-project/config.ini"))
    cli.add_argument("input", type=Path, help="one legacy project INI (read-only)")
    cli.add_argument("--legacy-defaults", type=Path,
                     help="read the original installation's [OpenAI] settings before project overrides")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print the route plan only (default)")
    mode.add_argument("--output", type=Path, help="create one new .ini in an existing working folder")
    args = cli.parse_args()
    try:
        candidate, notes = migrate(read_ini(args.input),
                                   read_ini(args.legacy_defaults) if args.legacy_defaults else None)
        print("\n".join(notes))
        dest = args.output
        if candidate is None:
            return 0
        if dest is None:
            print("Dry run: no files written.")
        elif dest.suffix.lower() != ".ini" or dest.is_symlink() or dest.resolve() == args.input.resolve():
            raise ValueError("Choose a separate, new .ini file in your working folder.")
        elif dest.name.lower() == "config.ini" and args.input.resolve().parent in dest.resolve().parents:
            raise ValueError("Do not activate a config inside the source study; choose a new working folder.")
        else:
            publish(dest, candidate)
    except (ValueError, OSError) as exc:
        cli.exit(2, f"Migration stopped: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
