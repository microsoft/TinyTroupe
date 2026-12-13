"""Explicitly opt in to provider-backed checks; opening the studio is always free."""

import os

import pytest

from tinytroupe_studio.kit import initialize
from tinytroupe_studio.runner import execute


@pytest.mark.slow
@pytest.mark.skipif(os.environ.get("TINY_TROUPE_RUN_LIVE_STUDIO") != "1",
                    reason="Requires a configured backend and explicit authorization for model calls")
def test_focus_group_publishes_model_generated_speech(tmp_path, monkeypatch):
    initialize(tmp_path, "focus-group", None, False)
    monkeypatch.chdir(tmp_path)
    result = execute(tmp_path)
    assert result["status"] == "completed"
    assert result["model"] and result["population"] and result["turns"] and result["findings"]
    if "usage" in result:
        assert result["usage"]["model_calls"] + result["usage"]["cached_calls"] > 0
