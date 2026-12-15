"""Exercise the trial policy through the pytest runner, including intentional failures."""

import json
import os
from pathlib import Path
from xml.etree import ElementTree

import pytest

pytest_plugins = ["pytester"]


@pytest.mark.core
def test_offline_selection_and_connection_guard(pytester, monkeypatch):
    """Explicit live cases are deselected; an accidental external connection fails before DNS."""
    tests_dir = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(map(str, (tests_dir, tests_dir.parent))),
                       prepend=os.pathsep)
    pytester.makeconftest((tests_dir / "conftest.py").read_text(encoding="utf-8"))
    pytester.makepyfile("""
        import sys
        import pytest

        @pytest.mark.real_llm
        def test_live():
            pytest.fail('live case selected')

        def test_local():
            sys.audit('socket.connect', None, ('127.0.0.1', 80))

        def test_missed_marker():
            sys.audit('socket.getaddrinfo', 'example.invalid', 443, 0, 0, 0)
    """)
    run = pytester.runpytest_subprocess("-q", "--offline", "--tb=short")
    run.assert_outcomes(passed=1, failed=1, deselected=1)
    run.stdout.fnmatch_lines(["*External connection attempted under --offline*"])


@pytest.mark.core
def test_llm_trial_lifecycle(pytester, monkeypatch):
    tests_dir = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(map(str, (tests_dir, tests_dir.parent))),
                       prepend=os.pathsep)
    pytester.makeconftest("""
        import llm_trials
        from llm_trials import addoption as pytest_addoption

        def pytest_configure(config):
            config.addinivalue_line("markers", "real_llm: exercises a real model")
            config.pluginmanager.register(llm_trials)
    """)
    pytester.makepyfile("""
        from concurrent.futures import ThreadPoolExecutor
        import json
        from pathlib import Path
        import pytest
        from tinytroupe.clients import OllamaClient

        calls = []

        @pytest.fixture
        def responder(monkeypatch, tmp_path):
            with open("fixture-paths", "a") as out:
                print(tmp_path, file=out)
            client = OllamaClient(cache_api_calls=True, cache_file_name="trial-cache.json")
            def respond(endpoint, method="POST", *, json, timeout):
                prompt = json["messages"][0]["content"]
                calls.append(prompt)
                return {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": prompt}}]}
            monkeypatch.setattr(client, "_make_request", respond)
            def ask(prompt):
                answer = client.send_message([{"role": "user", "content": prompt}], waiting_time=0)
                return answer["content"]
            return ask

        def test_seed(responder):
            for prompt in ("first", "last", "unrelated"):
                responder(prompt)
            cache = json.loads(Path("trial-cache.json").read_text())
            for key, value in cache.items():
                value["choices"][0]["message"]["content"] = "untouched" if "unrelated" in key else "stale"
            Path("trial-cache.json").write_text(json.dumps(cache))
            calls.clear()
            Path("fixture-paths").unlink()

        # Declare a model dependency here solely to exercise the retry policy
        # without sending a real request. The marker is not a usage receipt.
        @pytest.mark.real_llm
        def test_recover(responder):
            with ThreadPoolExecutor(1) as pool:
                replies = list(pool.map(responder, ("first", "last", "first")))
            assert replies == ["first", "last", "first"]
            assert calls == ["first", "last"]

        @pytest.mark.real_llm
        def test_exhausted():
            assert False, "exhausted"

        def test_ordinary_failure(responder):
            responder("unrelated")  # Traverses the provider API but hits an offline fixture/cache.
            with open("ordinary", "a") as out:
                print("once", file=out)
            assert False, "ordinary"

        @pytest.mark.real_llm
        def test_skipped():
            pytest.skip("not exercised")
    """)
    run = pytester.runpytest_subprocess("-q", "--tb=line", "--junitxml=report.xml")
    run.assert_outcomes(passed=2, failed=2, skipped=1)
    run.stdout.fnmatch_lines(["*Declared model-dependent test trials*", "*not counts of fresh responses or paid inference*",
                              "*pass@1: 0/2 *", "*pass@2: 1/2 *", "*pass@5: 1/2 *",
                              "*5 trials (failed): *test_exhausted", "*2 trials (passed): *test_recover",
                              "*5 rerun*"])
    cases = {case.get("name"): case for case in ElementTree.parse(pytester.path / "report.xml").iter("testcase")}
    assert cases["test_recover"].find("properties/property[@name='llm_trials']").get("value") == "2"
    assert cases["test_exhausted"].find("properties/property[@name='llm_trials']").get("value") == "5"
    assert cases["test_ordinary_failure"].find("properties/property[@name='llm_trials']") is None
    assert cases["test_seed"].find("properties/property[@name='llm_trials']") is None
    assert "inference not measured" in cases["test_recover"].find("properties/property[@name='llm_trial_basis']").get("value")
    assert (pytester.path / "ordinary").read_text().splitlines() == ["once"]
    assert len(set((pytester.path / "fixture-paths").read_text().splitlines())) == 3
    cache = json.loads((pytester.path / "trial-cache.json").read_text())
    assert sorted(value["choices"][0]["message"]["content"] for value in cache.values()) == [
        "first", "last", "untouched",
    ]
