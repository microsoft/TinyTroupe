"""Offline integration of the worked example; scripted actions are test fixtures, not study evidence."""

from html import unescape
import shutil
import socket
from pathlib import Path

import pytest

from tinytroupe.studio import kit, workspace
from tinytroupe.studio.render import render
from tinytroupe.studio.runner import execute


@pytest.mark.core
@pytest.mark.parametrize("speakers", [(), ("Alex",), ("Alex", "Sam")])
def test_handoff_cites_only_participants_own_speech(tmp_path, monkeypatch, speakers):
    from tinytroupe import config_manager
    from tinytroupe.agent import TinyPerson
    from tinytroupe.agent.action_generator import ActionGenerator
    from tinytroupe.environment import TinyWorld

    def offline(*args):
        pytest.fail("No network is authorized for the handoff fixture")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    monkeypatch.setattr(TinyPerson, "all_agents", {})
    monkeypatch.setattr(TinyWorld, "all_environments", {})
    monkeypatch.setitem(config_manager._config, "model", "offline-fixture")
    monkeypatch.setitem(config_manager._config, "enable_memory_consolidation", False)
    seen = set()

    def fixture_actions(self, actor, messages):
        actions = []
        if actor.name not in seen:
            seen.add(actor.name)
            actions.append({"type": "THINK", "content": "Cedar: private fixture.", "target": ""})
            if actor.name in speakers:
                actions.append({"type": "TALK", "content": f"Cedar: {actor.name} fixture.",
                                "target": "Sam" if actor.name == "Alex" else "Alex"})
        elif actor.name in speakers:
            actions.append({"type": "TALK", "content": "Second distinct fixture message about CEDAR.",
                            "target": "Sam" if actor.name == "Alex" else "Alex"})
        actions.append({"type": "DONE", "content": "", "target": ""})
        return actions, "assistant", {}, []

    monkeypatch.setattr(ActionGenerator, "generate_next_actions", fixture_actions)
    root = tmp_path / "handoff"
    kit.initialize(root, "custom", None, False)
    source = Path(__file__).resolve().parents[2] / "examples/studio/shift_handoff"
    for filename in ("simulation.py", "brief.md"):
        shutil.copyfile(source / filename, root / filename)
    monkeypatch.chdir(root)
    run = execute(root)
    turns = run["turns"]
    initial = [t for t in turns if t["round"] == 0 and "Cedar" in t["text"]]
    assert [t["target"] for t in initial] == ["Alex"]
    assert any(t["type"] == "CONVERSATION" and t["speaker"] == "Alex" and t["target"] == "Sam"
               for t in turns) == ("Alex" in speakers)
    assert run["status"] == "completed" and run["steps"][1]["done"] == 2
    finding, = run["findings"]
    cited = [t for t in turns if t["id"] in finding["evidence"]]
    assert [(t["speaker"], t["type"], t["round"]) for t in cited] == [(name, "TALK", 1) for name in speakers]
    assert ("No participant said" in finding["detail"]) == (not speakers)
    page = unescape(render(workspace.context(root), interactive=False))
    assert finding["detail"] in page and "Dispatch update for the outgoing shift" not in page
    for turn in cited:
        assert f'href="#{turn["id"]}"' in page and turn["text"] in page
