"""Pytest policy for whole-test retries with fresh TinyTroupe model responses."""

from pathlib import Path
from threading import Lock

import pytest

from tinytroupe.clients import LLMCacheBase
from tinytroupe.control import Simulation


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
        # A provider-shaped fixture, loopback HTTP reply, cached response and
        # actual inference can all traverse the very same client method.
        if item.get_closest_marker("real_llm"):
            item.add_marker(pytest.mark.flaky(reruns=retries))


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
    if item.get_closest_marker("real_llm") and getattr(item, "execution_count", 1) > 1:
        item.stash[_patch] = pytest.MonkeyPatch()
        refresh_trial_cache(item.stash[_patch])


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_teardown(item):
    try:
        return (yield)
    finally:
        if _patch in item.stash:
            item.stash[_patch].undo()
            del item.stash[_patch]


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if item.get_closest_marker("real_llm"):
        report.user_properties.append(("llm_trial_basis", "declared test dependency; inference not measured"))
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
    terminalreporter.write_sep("=", "Declared model-dependent test trials")
    terminalreporter.write_line("Test outcomes, not counts of fresh responses or paid inference.")
    eligible = [(s, n) for s, n in outcomes.values() if s in ("passed", "failed", "error")]
    if eligible:
        for k in range(1, config.getoption("--llm-attempts") + 1):
            passed = sum(s == "passed" and n <= k for s, n in eligible)
            terminalreporter.write_line(f"pass@{k}: {passed}/{len(eligible)} ({passed / len(eligible):.1%})")
    for nodeid, (status, trials) in sorted(outcomes.items()):
        if trials > 1:
            terminalreporter.write_line(f"{trials} trials ({status}): {nodeid}")
