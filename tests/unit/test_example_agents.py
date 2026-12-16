"""The notebooks load agent specifications from ``examples/agents``; the built-in
``create_*`` helpers load the same people from ``tinytroupe/examples/agents``.
Shared people must stay identical in both places."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGED = ROOT / "tinytroupe" / "examples" / "agents"
EXAMPLES = ROOT / "examples" / "agents"


@pytest.mark.parametrize("name", sorted(p.name for p in PACKAGED.glob("*.agent.json")))
def test_example_agent_matches_packaged_definition(name):
    assert (EXAMPLES / name).read_bytes() == (PACKAGED / name).read_bytes(), (
        f"examples/agents/{name} differs from the packaged definition; update both copies together."
    )
