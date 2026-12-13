"""Rebuild the public simulated-population fixture from saved notebook outputs, offline."""

import ast
from collections import Counter
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK = ROOT / "examples/archive/Bottled Gazpacho Market Research 5.ipynb"
BANDS = [(0, 14, "0–14"), (15, 24, "15–24"), (25, 54, "25–54"), (55, 64, "55–64"), (65, 100, "65+")]


def age_band(low, high):
    return next(label for a, b, label in BANDS if a <= low <= high <= b)


def sample_from_notebook():
    cells = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]

    def literal(cell):
        return ast.literal_eval("".join(cells[cell]["outputs"][0]["data"]["text/plain"]))

    strata = literal(18)
    plan = [{"label": row["subpopulation_description"], "group": age_band(*row["sampled_values"]["age"]),
             "count": row["quantity"]} for row in strata]
    log = "".join(cells[16]["outputs"][0]["text"])
    # The log and plan render punctuation differently. Match the full set of generation constraints, not age or row order.
    def signature(values):
        return re.sub(r"[\s\x14—–-]+", " ", json.dumps(values, ensure_ascii=False, sort_keys=True).replace("\\u0014", " "))

    by_constraints = {signature(row["sampled_values"]): row["subpopulation_description"] for row in strata}
    assignments = {}
    for raw in re.findall(r"- Name, demographics and other characteristics:\s+(\{.*?\n\})", log, re.S):
        values = json.loads(raw)
        name = values.pop("name").strip('"')
        assert name not in assignments
        assignments[name] = by_constraints[signature(values)]
    bios = {b.partition(" is a ")[0]: b for b in literal(21)}
    responses = {}
    for line in "".join(cells[34]["outputs"][0]["text"]).splitlines():
        if line.startswith("Extraction raw result message: "):
            result = json.loads(ast.literal_eval(line.partition(": ")[2])["content"])
            assert result["name"] not in responses
            responses[result["name"]] = result
    generated = re.findall(r"(?m)^([\d-]+ [\d:,]+) - tinytroupe - INFO - Generated person \d+/50: (.*?) is a (\d+) year old ",
                           log)
    members = []
    for stamp, name, years in generated:
        response, bio = responses[name], bios[name]
        members.append({"name": name, "group": age_band(int(years), int(years)), "at": stamp.split()[1][:8],
                        "stratum": assignments[name], "bio": bio, "outcome": response["response"], "note": response["justification"]})
    assert len(members) == len(bios) == len(responses) == len({m["name"] for m in members}) == 50
    counts = Counter(m["outcome"] for m in members)
    assert counts == {key: int(n) for key, n in re.findall(r"^([1-5])\s+(\d+)$", "".join(
        cells[37]["outputs"][0]["data"]["text/plain"]), re.M)}
    return {"target": 50, "frame": "American population specification",
            "dimensions": [d["name"].replace("_", " ") for d in literal(17)["dimensions"]],
            "group_label": "Age band", "outcome_label": "Purchase intent (1–5)",
            "plan": plan, "ordered": True, "members": members,
            "method": "The factory used usa.json and additional criteria including culinary tastes, shopping habits and health consciousness. "
                      "The model proposed 12 groups, then generated the simulated shoppers. Actual age bands come from their generated profiles, not the quotas.",
            "source": "Baseline notebook · specification: cells 7 & 15 · generation log: 16 · dimensions & plan: 17–18 · minibios: 21 · extracted ratings and reasons: 34."}


def speech_from_notebook():
    """Import only publicly displayed TALK outputs, in scene order, keeping notebook truncation."""
    cells = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    turns = []
    for i, output in enumerate(cells[30]["outputs"]):
        raw = "".join(output.get("data", {}).get("text/plain", []))
        lines = re.sub(r"\x1b\[[0-9;]*m", "", raw).strip().splitlines()
        match = re.fullmatch(r"(.+?) acts: \[TALK\]\s*", lines[0]) if lines else None
        if match:
            assert all(line.lstrip().startswith(">") for line in lines[1:] if line.strip())
            text = " ".join(word for line in lines[1:] for word in line.lstrip()[1:].split())
            turns.append({"id": {8: "t1", 16: "t2"}.get(i, f"g{i}"), "speaker": match[1], "round": 1,
                          "text": text, "source": f"Simulated shopper · cell 30, output {i}"})
    assert len({t["speaker"] for t in turns}) == len(turns) == 50
    return turns


if __name__ == "__main__":
    dest = ROOT / "tinytroupe_studio/assets/gazpacho-sample.json"
    dest.write_text(json.dumps(sample_from_notebook(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    recording = dest.with_name("gazpacho-recording.json")
    data = json.loads(recording.read_text(encoding="utf-8"))
    data["turns"] = speech_from_notebook()
    recording.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
