"""Public, run-scoped model information for both the canvas and offline reports."""

from .theme import e


LABELS = {
    "temperature": "Temperature", "num_ctx": "Context window", "reasoning_effort": "Reasoning effort",
    "max_completion_tokens": "Output limit", "max_tokens": "Output limit", "top_p": "Top p",
    "reasoning_model": "Configured reasoning model", "presence_penalty": "Presence penalty",
    "frequency_penalty": "Frequency penalty", "timeout": "Request timeout",
    "max_attempts": "Max. attempts", "cache_api_calls": "Response caching",
}
PROVIDERS = {"openai": "OpenAI", "azure": "Azure OpenAI", "openrouter": "OpenRouter",
             "ollama": "Ollama", "copilot": "GitHub Copilot CLI"}


def configured_settings(config):
    """Snapshot public settings, excluding connection details and unrelated provider options."""
    if config.get("api_type") == "copilot":
        return {key: config.get(key) for key in ("reasoning_effort", "reasoning_model", "timeout", "cache_api_calls")
                if config.get(key) is not None}
    omitted = ({"reasoning_effort", "max_completion_tokens", "max_tokens"} if config.get("api_type") == "ollama"
               else {"num_ctx"})
    return {key: config.get(key) for key in LABELS if key not in omitted and config.get(key) is not None}


def _text(value, key=""):
    if type(value) is bool:
        return "On" if value else "Off"
    if type(value) in (int, float):
        value = format(int(value), ",") if value == int(value) else str(value)
    if key in ("max_completion_tokens", "max_tokens", "num_ctx"):
        return f"{value} tokens"
    if key == "timeout":
        return f"{value} s"
    return value


def _facts(rows, css):
    return (f'<dl class="{css}">' +
            "".join(f'<div><dt>{e(label)}</dt><dd>{e(value)}</dd></div>' for label, value in rows) + '</dl>')


def model_panel(run, supplement=None, *, details_id="model-details", compact=False):
    """Show only the selected run's recorded facts; never resolve today's engine configuration."""
    if run is None:
        return '<div class="model-panel model-pending">Model and settings appear when a run is recorded.</div>'
    meta = run.get("model_settings") or supplement or {}
    params = meta.get("parameters", {})
    model, provider = run.get("model") or meta.get("model"), run.get("backend") or meta.get("backend")
    none_used = meta.get("model_free") is True and not model
    identity = model or ("No model used" if none_used else "Not recorded")
    headline = [("Simulation model", identity)]
    if provider:
        headline.append(("Backend", PROVIDERS.get(provider, provider)))
    keys = [key for key in ("temperature", "num_ctx", "max_completion_tokens", "max_tokens", "reasoning_effort", "top_p")
            if key in params and params[key] is not None]
    # Preserve room for the study title; other recorded values remain one disclosure away.
    for key in keys[:2]:
        headline.append((LABELS[key], _text(params[key], key)))
    if not params and not none_used:
        headline.append(("Model parameters", "Not recorded"))
    details = [(label, _text(params[k], k)) for k, label in LABELS.items()
               if k not in keys[:2] and params.get(k) is not None]
    if meta.get("report_model"):
        details.insert(0, ("Report synthesis", meta["report_model"]))
    for use in run.get("model_uses", []):
        details.append((f'{use["component"]} · {use["operation"]}',
                        f'{use["profile"]}: {use["api_type"]} / {use["model"]}'))
    for key, label in (("rounds", "Configured rounds"), ("library", "TinyTroupe version"), ("kit", "Study kit")):
        if run.get(key) is not None:
            details.append((label, run[key]))
    usage = run.get("usage") or {}
    for key, label in (("model_calls", "Model calls"), ("cached_calls", "Cached calls"), ("total_tokens", "Total tokens")):
        if usage.get(key) is not None:
            details.append((label, _text(usage[key])))
    details.append(("Run ID", run["id"]))
    source = meta.get("source") or "Saved run record"
    note = ("These are configured settings, not a trace of every request." if params
            else "No inference settings apply to this run." if none_used
            else "No inference settings were preserved for this run.")
    if compact:
        return (f'<details class="run-settings" id="{e(details_id)}"><summary>Technical details</summary>'
                f'{_facts(headline + details, "model-spec")}<p>{e(source)}. {e(note)}</p></details>')
    return (f'<div class="model-panel">{_facts(headline, "model-facts")}'
            f'<details id="{e(details_id)}"><summary>Technical details</summary>'
            f'{_facts(details, "model-spec")}<p>{e(source)}. {e(note)}</p></details></div>')
