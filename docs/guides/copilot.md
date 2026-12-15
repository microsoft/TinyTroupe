# GitHub Copilot CLI as the model backend

TinyTroupe can use GitHub Copilot for text generation without Studio, an
OpenAI API key, or an Azure deployment. Install the official `copilot` CLI
on `PATH`. You need a Copilot account with access to the requested model and
non-interactive authentication (for example, a CLI-supported token in
`COPILOT_GITHUB_TOKEN` or `GH_TOKEN`). Never put tokens in `config.ini`.
Use a CLI version with stdin prompts, JSONL model attribution and the
`--available-tools`, `--sync-session=off` and `--reasoning-effort` options
(exercised with 1.0.114).

Put this in your **simulation's working directory** before starting Python:

```ini
[Models]
TEXT=copilot-chat
VISION=
EMBEDDING=

[Model:copilot-chat]
API_TYPE=copilot
MODEL=gpt-6-luna
REASONING_EFFORT=medium
TIMEOUT=240
```

The blank assignments disable vision (otherwise inherited from the text
profile) and the packaged OpenAI embedding route.
Replace `MODEL` with an explicit ID available to your account; `auto` is not
accepted. Choose a reasoning effort supported by that model. Auxiliary
reasoning uses the text profile unless the component has another assignment.
No `register_client()` call, special environment switch or UI is needed:

```python
from tinytroupe.agent import TinyPerson

parent = TinyPerson("Morgan")
parent.define("occupation", {"title": "Preschool teacher"})
parent.listen_and_act("What makes a story enjoyable to read aloud?")
```

Each uncached request starts a new CLI process in an empty temporary working
directory with a temporary `COPILOT_HOME`; it does not reuse your interactive
Copilot session or its stored login settings. TinyTroupe sends the ordered
conversation over stdin as one prompt. The CLI runs with no available tools,
built-in MCP servers disabled, and no project instructions. TinyTroupe checks
the CLI-reported model before accepting the reply. Copilot's own instructions
still apply: this is **not identical to direct API inference**. Conversation
content goes to GitHub Copilot and calls can consume Copilot credits.

Plain text, JSON objects, and Pydantic response models are supported.
Structured responses are validated locally, not enforced by an API schema.
CLI errors and timeouts are surfaced without automatic transport retries
(`MAX_ATTEMPTS` does not replay a CLI invocation). Higher-level simulation
retry policies remain separate. Configure concurrency, caching and cache paths
under `[Models.Requests]`. All but concurrency can be overridden in the
profile. If you enable caching, use a dedicated private
cache file; responses may contain participant information. Usage statistics
reflect reported tokens, not billing estimates.

The CLI does not expose OpenAI sampling or output-token controls; settings
such as `MAX_COMPLETION_TOKENS` are not forwarded. This backend does not
support vision or embeddings and does not fall back to OpenAI for them.
If you need vector-based document memory, deliberately configure an
embedding-capable [profile](model-profiles.md) and review its provider and
cost first. Selecting Copilot for text is not consent to send documents elsewhere.
