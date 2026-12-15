"""Public, run-scoped model information for both the canvas and offline reports."""

from tinytroupe.model_profiles import DISPATCH_FAILURES, MODEL_FAILURES, configured_parameters as configured_settings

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


_ACTOR_SOURCE = "Bound participant text profiles"


def update_model_settings(run, uses):
    """Derive a single headline only if the actors agree. Never infer settings from a model label."""
    if uses:
        run["model_uses"] = uses
    meta = run.get("model_settings", {})
    if meta and meta.get("source") != _ACTOR_SOURCE:
        return  # Keep deliberately supplied study metadata.
    actors = [(u["api_type"], u["model"], u["parameters"]) for u in uses if u.get("participant_text")]
    if not actors:
        actors = [(v["backend"], v["model"], v["parameters"]) for v in run.get("participant_models", {}).values()
                  if "parameters" in v]
    if actors and all(a == actors[0] for a in actors) and actors[0][:2] == (run.get("backend"), run.get("model")):
        run["model_settings"] = {"source": _ACTOR_SOURCE, "parameters": actors[0][2]}
    elif meta.get("source") == _ACTOR_SOURCE:
        del run["model_settings"]


def public_error(error):
    """A saved exception can contain a request body or URL. Only publish known categories."""
    categories = MODEL_FAILURES | {"ValueError", "RuntimeError", "TypeError", "TimeoutError", "ConnectionError",
                                  "OSError", "KeyboardInterrupt", "SystemExit", "PermissionError", "Interrupted"}
    return error if isinstance(error, str) and error in categories else "Failure details withheld"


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
    per_profile = any("parameters" in v for v in run.get("participant_models", {}).values()) or any(
        "parameters" in u for u in run.get("model_uses", []))
    if not params and not none_used:
        headline.append(("Model parameters", "See individual profiles" if per_profile else "Not recorded"))
    details = [(label, _text(params[k], k)) for k, label in LABELS.items()
               if k not in keys[:2] and params.get(k) is not None]
    if meta.get("report_model"):
        details.insert(0, ("Report synthesis", meta["report_model"]))
    configured = set()
    for participant in run.get("participant_models", {}).values():
        if "parameters" in participant:
            configured.add(_profile_description(participant["profile"], participant["backend"],
                                                participant["model"], participant["parameters"]))
    details.extend(("Configured participant text", value) for value in sorted(configured))
    for use in run.get("model_uses", []):
        model = ("Deployment withheld" if use["api_type"] == "azure" and use["operation"] == "embedding"
                 else use["model"])
        value = _profile_description(use["profile"], use["api_type"], model, use.get("parameters", {}))
        if "dispatched" in use:
            value += f' · {use["dispatched"]} dispatched, {use["completed"]} completed'
            for category in sorted(DISPATCH_FAILURES):
                if count := use.get("failures", {}).get(category):
                    value += f" · {category}: {count}"
        else:
            value += " · Dispatch recorded; completion not recorded"
        details.append((f'{use["component"]} · {use["operation"]}', value))
    for key, label in (("rounds", "Configured rounds"), ("library", "TinyTroupe version"), ("kit", "Study kit")):
        if run.get(key) is not None:
            details.append((label, run[key]))
    usage = run.get("usage") or {}
    for key, label in (("model_calls", "Model calls"), ("cached_calls", "Cached calls"), ("total_tokens", "Total tokens")):
        if usage.get(key) is not None:
            details.append((label, _text(usage[key])))
    details.append(("Run ID", run["id"]))
    if run.get("resumed_from"):
        details.append(("Continued from", run["resumed_from"]))
    if run.get("recovered_at"):
        if run.get("last_published_at"):
            details.append(("Last saved progress", run["last_published_at"]))
        details.append(("Interruption detected", run["recovered_at"]))
    limits = run.get("model_limits", {})
    for key, label in (("max_calls", "API attempt limit"), ("max_output_tokens", "Requested output token limit")):
        if limits.get(key) is not None:
            details.append((label, limits[key]))
    source = meta.get("source") or "Saved run record"
    note = ("Parameters are profile settings; dispatch and completion count transport calls, not wire attempts."
            if per_profile else
            "These are configured settings, not a trace of every request." if params
            else "No inference settings apply to this run." if none_used
            else "No inference settings were preserved for this run.")
    if compact:
        return (f'<details class="run-settings" id="{e(details_id)}"><summary>Technical details</summary>'
                f'{_facts(headline + details, "model-spec")}<p>{e(source)}. {e(note)}</p></details>')
    return (f'<div class="model-panel">{_facts(headline, "model-facts")}'
            f'<details id="{e(details_id)}"><summary>Technical details</summary>'
            f'{_facts(details, "model-spec")}<p>{e(source)}. {e(note)}</p></details></div>')


def _profile_description(profile, provider, model, parameters):
    entries = [f"{label}: {_text(parameters[key], key)}" for key, label in LABELS.items()
               if parameters.get(key) is not None]
    return " · ".join([f"{profile}: {provider} / {model}", *entries])
