"""Pytest policy for whole-test retries with fresh TinyTroupe model responses."""

from functools import wraps
from pathlib import Path
from threading import Event, Lock

import pytest

from tinytroupe.clients import CopilotClient, LLMCacheBase, OllamaClient, OpenAIClient
from tinytroupe.control import Simulation


_uses_model = pytest.StashKey[Event]()
_patch = pytest.StashKey[pytest.MonkeyPatch]()


def addoption(parser):
    parser.addoption("--llm-attempts", type=int, default=5, metavar="N",
                     help="Maximum total trials of a failing real-LLM test (default: 5; 1 disables retries).")


def pytest_configure(config):
    if config.getoption("--llm-attempts") < 1:
        raise pytest.UsageError("--llm-attempts must be at least 1")


def pytest_collection_modifyitems(config, items):
    retries = config.getoption("--llm-attempts") - 1
    for item in items:
        used = item.stash[_uses_model] = Event()
        if item.get_closest_marker("real_llm"):
            used.set()
        item.add_marker(pytest.mark.flaky(reruns=retries, condition=used.is_set))


def _observe(method, used):
    @wraps(method)
    def observed(*args, **kwargs):
        used.set()
        return method(*args, **kwargs)
    return observed


def refresh_trial_cache(patch):
    """Ignore old entries on first use; writes and same-trial cache hits still work."""
    seen = set()
    lock = Lock()
    lookup = LLMCacheBase._cached_payload

    def fresh_lookup(client, key):
        if client.cache_api_calls:
            with lock:
                identity = (client, key)
                if identity not in seen:
                    seen.add(identity)
                    client.api_cache.pop(key, None)
        return lookup(client, key)

    patch.setattr(LLMCacheBase, "_cached_payload", fresh_lookup)

    # A replayed simulation can bypass the model client altogether. Allow
    # checkpoints written during this trial, not traces left by an earlier trial.
    written = set()
    load, save = Simulation._load_cache_file, Simulation._save_cache_file

    def load_fresh(simulation, path):
        if Path(path).resolve() in written:
            return load(simulation, path)
        simulation.cached_trace = []

    def save_fresh(simulation, path):
        save(simulation, path)
        written.add(Path(path).resolve())

    patch.setattr(Simulation, "_load_cache_file", load_fresh)
    patch.setattr(Simulation, "_save_cache_file", save_fresh)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    patch = item.stash[_patch] = pytest.MonkeyPatch()
    used = item.stash[_uses_model]
    # At this boundary a test using a stubbed send_message never qualifies.
    # Observe provider setup too: even a cache hit or connection failure counts.
    for cls, method in ((OpenAIClient, "_setup_from_config"), (OpenAIClient, "_raw_embedding_model_call"),
                        (OllamaClient, "send_message"), (OllamaClient, "get_embedding"),
                        (CopilotClient, "send_message")):
        patch.setattr(cls, method, _observe(getattr(cls, method), used))
    if getattr(item, "execution_count", 1) > 1:
        refresh_trial_cache(patch)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_teardown(item):
    try:
        return (yield)
    finally:
        item.stash[_patch].undo()


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if item.stash[_uses_model].is_set():
        report.user_properties.append(("llm_trials", getattr(item, "execution_count", 1)))
    return report


def pytest_terminal_summary(terminalreporter, config):
    """Report empirical first success by trial k, counting each parameter case once."""
    outcomes = {}
    for status in ("passed", "failed", "error", "skipped", "xfailed", "xpassed"):
        for report in terminalreporter.stats.get(status, []):
            trials = dict(report.user_properties).get("llm_trials")
            if trials:
                outcomes[report.nodeid] = (status, trials)
    if not outcomes:
        return
    terminalreporter.write_sep("=", "Real-LLM test trials")
    eligible = [(s, n) for s, n in outcomes.values() if s in ("passed", "failed", "error")]
    if eligible:
        for k in range(1, config.getoption("--llm-attempts") + 1):
            passed = sum(s == "passed" and n <= k for s, n in eligible)
            terminalreporter.write_line(f"pass@{k}: {passed}/{len(eligible)} ({passed / len(eligible):.1%})")
    for nodeid, (status, trials) in sorted(outcomes.items()):
        if trials > 1:
            terminalreporter.write_line(f"{trials} trials ({status}): {nodeid}")
