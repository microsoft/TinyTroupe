---
name: migrate-model-config
description: Migrate a TinyTroupe legacy [OpenAI] config.ini to named model profiles offline, preserving providers and saved studies.
---

Use this for a configuration upgrade, not to run a study. It works in a kit
project with Python 3.10+ and the adjacent `scripts/migrate.py`; no TinyTroupe
import, credentials, package installation, model download or network is needed.

1. Identify **one** active project INI and the desired migration destination.
   Prefer a new working folder when the original must remain reproducible.
   Never recursively rewrite files or modify recordings, caches, publication
   inputs or archival notebooks. Keep the original configuration for rollback.
   Check which working directory supplied overrides; inspect startup cells and
   programmatic model/provider selections without executing them.
2. Locate `scripts/migrate.py` **beside this loaded skill**. A host plugin
   installs it in the plugin's own skills directory, not necessarily in the
   current project. Use its absolute path for both commands below; a project
   kit also has the checkout-relative path shown here. Preview without writes:

   ```shell
   python -I -S .agents/skills/migrate-model-config/scripts/migrate.py ../old-study/config.ini --dry-run
   ```

   For a partial override, add `--legacy-defaults PATH` to read the **old
   installation's** `[OpenAI]` section first; this does not copy unrelated
   package defaults. Do not guess an inherited provider, model ID or deployment.
   If the defaults are unavailable, confirm the effective settings with the
   owner and prepare an explicit input copy. A missing `[OpenAI]` is a no-op,
   not proof that a config is valid.
3. Review the route plan. Text, including ordinary reasoning, keeps the same
   `API_TYPE` and `MODEL`. An explicit `VISION_MODEL` becomes a same-provider
   vision profile; otherwise vision follows text. On Azure, a custom
   `AZURE_CHAT_DEPLOYMENT` stays with its original model, not a distinct vision
   or embedding deployment. A supported explicit
   `EMBEDDING_MODEL` keeps its provider. Missing embeddings or legacy
   Copilot/Ollama embeddings become `EMBEDDING =` (disabled): do not replace
   them with an OpenAI service. Image **generation** stays unassigned even if
   the text model can see images. `REASONING_MODEL` is retired, **not** an
   extractor or checker override. Never introduce a new use or provider on
   the researcher's behalf.
4. After agreement, use a separate destination in an existing folder:

   ```shell
   python -I -S .agents/skills/migrate-model-config/scripts/migrate.py ../old-study/config.ini --output ../new-study/config.ini
   ```

   Use the same `--legacy-defaults` as in the preview. The helper never
   overwrites; an identical candidate is a no-op. Exit status 2 means stop
   and inspect the diagnostic. Unknown legacy model keys, custom providers,
   duplicate settings, hosted `BASE_URL` overrides (some old clients ignored
   them), conflicting display limits or mixed schemas require
   manual reconciliation. Preserve custom settings and identify their actual
   consumer; **do not delete keys to make validation pass**. Other sections
   are copied; keep the original for comments in the replaced section.
5. Compare the two files **locally**; do not paste secrets, endpoint URLs or
   whole INIs into chat. Check deployment/catalog IDs, endpoint, credentials
   source, text/vision parameters, Azure API versions, concurrency, timeout,
   retries and cache policy/path. Check relative paths against the *new*
   working directory. Keep the old cache private and unchanged. Embeddings
   and optional requests must not silently switch providers. Confirm
   `[Simulation] MAX_CONTENT_DISPLAY_LENGTH` and that `[ActionGenerator]`
   retry/quality controls did not become provider request settings.
6. If the new library is installed, the following optional **offline** check
   reads packaged defaults and overlays the reviewed candidate. Run it with
   `config.ini` in the **new** working directory. It uses only the shared
   parser, not the engine or a model client:

   ```python
   from configparser import ConfigParser
   from importlib.util import find_spec
   from pathlib import Path
   from tinytroupe.model_profiles import ModelProfiles

   config = ConfigParser()
   package_ini = Path(find_spec("tinytroupe").origin).with_name("config.ini")
   for path in (package_ini, Path("config.ini")):
       with path.open(encoding="utf-8") as f:
           config.read_file(f)
   profiles = ModelProfiles(config)
   for operation in ("text", "embedding", "vision", "image_generation"):
       try:
           p = profiles.resolve(operation)
       except ValueError as error:
           print(operation, error)  # Expected only for deliberately unassigned routes.
       else:
           print(operation, p.name, p.api_type, p.model)
   ```

   Repeat for relevant components, e.g. `profiles.resolve("text", "ResultsExtractor")`.
   Check the printed assignments against the approved ones. Parsing does not
   test provider availability, charges or model capabilities. Restart the
   kernel/process for future work. A valid config **does not authorize**
   inference, embedding a document, generating an image, sending an interview
   message or replaying a notebook. No live validation is necessary.
7. If the user requested an upgrade **in the active project**, perform the
   cutover after the candidate is validated: stage the candidate next to the
   original, verify the original has not changed since preview, preserve a
   private byte-for-byte backup without overwriting an existing backup, and
   atomically replace just the requested `config.ini`. Preserve its permissions.
   Report the backup path and how to restore it. For a preview or an archived
   project, stop with the separate candidate; never replace the original.
