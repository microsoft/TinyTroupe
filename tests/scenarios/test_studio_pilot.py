"""Explicitly opt in to provider-backed checks; opening the studio is always free."""

import os

import pytest

from tinytroupe.events import is_speech
from tinytroupe.studio.kit import initialize
from tinytroupe.studio.runner import execute


@pytest.mark.core
@pytest.mark.real_llm
@pytest.mark.slow
@pytest.mark.skipif(os.environ.get("TINY_TROUPE_RUN_LIVE_STUDIO") != "1",
                    reason="Requires a configured backend and explicit authorization for model calls")
def test_focus_group_publishes_model_generated_speech(tmp_path, monkeypatch):
    """Each authorized trial has its own allowance; retries are separate trials."""
    allowance = os.environ.get("TINY_TROUPE_PILOT_MAX_CALLS", "")
    if not allowance.isdecimal() or int(allowance) < 1:
        pytest.fail("Approve a positive per-trial TINY_TROUPE_PILOT_MAX_CALLS before running the pilot.")
    initialize(tmp_path, "focus-group", None, False)
    monkeypatch.chdir(tmp_path)
    result = execute(tmp_path, max_calls=int(allowance))
    assert result["status"] == "completed"
    assert result["model"] and result["population"] and result["turns"] and result["findings"]
    speech = {turn["id"]: turn for turn in result["turns"] if is_speech(turn)}
    assert speech, "The pilot did not demonstrate public speech."
    assert any(finding["evidence"] for finding in result["findings"]), "No cited passage was extracted."
    for finding in result["findings"]:
        for index, tid in enumerate(finding["evidence"]):
            passage = finding["excerpts"][tid] if index else finding["detail"].removeprefix("“").removesuffix("”")
            assert speech[tid]["speaker"] == finding["title"]
            assert passage and passage in speech[tid]["text"]
    if "usage" in result:
        assert result["usage"]["model_calls"] + result["usage"]["cached_calls"] > 0
