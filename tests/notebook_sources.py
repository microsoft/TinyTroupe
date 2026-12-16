"""Locate maintained notebooks and verify the source of a recorded Studio edition."""

import hashlib
import json
from pathlib import Path
import re


NOTEBOOKS = Path(__file__).resolve().parents[1] / "examples" / "notebooks"

# Recorded Git blob -> reviewed file after rebasing relative paths. The recordings
# retain the original citation, so a directory move cannot create a new observation.
RELOCATED = {
    "57632baf62b6a3bb5130216d98daee9ae6073dba": "4abb331e5bc3c86b0f5d34e94f0f594387cd7bab",
    "42273eb97e18efc1f44439bb94247e302b0dfaa8": "820d60db09e435a590307d60193563fe8fee5a91",
    "672126363ed0cc5c8c71b749980455322c3e130b": "32ddb213a978cceb283de8fc209da29de6237549",
    "d630a582e849860b1290722fbfc16a51042815a6": "be5b8f83458fc1826bccfadb1c738b90def47b8c",
    "c265cec58439a50eb5d025438609604b5bd6fed3": "4ee3b12af42c30cd03f366e024a34836b8c418d5",
    "a16a92b1c28467b7788e63ddb88ca1096d950341": "f7f26896d48e94ac6efa369455459e71e4489a4c",
    "0e5d5ebdf041817368a025d52e58fb295037c022": "feba4433e5db59991b5c733f9cc4840b1c5076f8",
}


def recorded_cells(record, filename=None, *, revision=None):
    """Verify the whole maintained file, not just the selected cells in the replay."""
    citation = re.match(r"^examples/(notebooks/)?([^/]+\.ipynb) · Git blob ([0-9a-f]{40})\b", record["source"])
    assert citation, "Cite the notebook path and its Git blob."
    directory, name, blob = citation.groups()
    if filename is not None:
        assert name == filename
    if revision is not None:
        assert record["source"].startswith(f"{citation[0]} at revision {revision}")
    path = NOTEBOOKS / name
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    current = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    expected = blob if directory else RELOCATED[blob]
    assert current == expected, f"{name} changed. Review the saved outputs and refresh the packaged edition."
    return json.loads(raw)["cells"]
