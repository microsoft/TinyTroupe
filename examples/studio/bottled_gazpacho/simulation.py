"""A fresh survey, not a replay. Nothing runs on import."""

from collections import Counter
from datetime import datetime
import json
from math import isclose
from pathlib import Path
import re
from typing import Literal

from tinytroupe.events import is_speech
from tinytroupe.studio.starters import record_scene


INPUTS = Path(__file__).parent / "inputs"
SIZE = 50
SCALE = "12345"
CONTROL = "Survey respondents"


def planned_bands(spec, dimensions, directives, draws):
    """Check the joint weights and every directive before publishing the age-band draw."""
    rows, _ = json.JSONDecoder().raw_decode(spec[spec.index("["):])
    weights = {(r["Age Range"], r["Gender Identity"].lower()): r["count"] for r in rows}
    for dimension in dimensions:
        values = dimension.get("values")
        if not isinstance(values, dict) or len(values) != len(weights):
            continue
        labels = {}
        for label in values:
            text = label.lower().replace("–", "-").replace("_", " ")
            age = re.search(r"\b(?:25-34|35-44|45-54|55-64|65\+)", text)
            gender = re.search(r"\b(female|male|non[- ]?binary)\b", text)
            if age and gender:
                identity = "non-binary" if gender[0].startswith("non") else gender[0]
                labels[label] = (age[0], identity)
        if set(labels.values()) != set(weights):
            continue
        name = dimension["name"]
        if not all(isclose(values[k] / sum(values.values()), weights[v] / sum(weights.values()))
                   for k, v in labels.items()):
            raise ValueError("The generated demographic weights differ from the reference.")
        if not all(set(d["sampled_values"].get(name, [])) == set(labels) for d in directives):
            raise ValueError("A directive restricted the joint demographic draw.")
        return Counter(labels[d[name]][0] for d in draws)
    raise ValueError("Cannot verify the joint age and gender dimension. Inspect the saved sampling audit.")


def study(run, publish):
    """Draw a new population without access to prior responses or survey votes."""
    from tinytroupe import config_manager
    from tinytroupe.factory import TinyPersonFactory

    instrument = json.loads((INPUTS / "instrument.json").read_text(encoding="utf-8"))
    profile = config_manager.resolve_model("text", "TinyPerson")
    run.update(
        study_label="Bottled gazpacho · Fresh shopper survey", rounds=1,
        model=profile.model, backend=profile.api_type,
        source="Fresh simulation · Bottled Gazpacho Market Research.ipynb, cells 7–17 and 28–35 (zero-based)",
        default_blocks=["comparison", "population", "stimuli", "findings", "conversation"],
        limitations="Stated intent, not purchases. These are separate samples, not matched individuals. "
                    "Food preferences are modeled, not measured in the survey. Neither group represents "
                    "the US market. One run cannot isolate an effect of behavior correction.",
        sample={"frame": "American adult consumers", "target": SIZE, "ordered": True, "members": [],
                "group_label": "Age band", "outcome_label": "Purchase intent (1–5)",
                "method": "Joint age and gender weights guide random draws, not quotas. The tomato "
                          "and dietary allocations are sensitivity assumptions. Planned counts below "
                          "describe the actual pre-biography draw, not the original human sample.",
                "source": "inputs/sampling.txt · notebook cell 7; age and gender only from the survey."})
    publish.plan("Draw shopper profiles", "Generate shoppers", "Ask about bottled gazpacho",
                 "Check public ratings", "Compare with the survey")
    spec = (INPUTS / "sampling.txt").read_text(encoding="utf-8")
    factory = TinyPersonFactory(context=instrument["context"], sampling_space_description=spec,
                                total_population_size=SIZE)
    factory.initialize_sampling_plan(on_progress=lambda label, done, total:
                                     publish.substep(label, done, total, plan=factory.SAMPLING_SUBSTEPS))
    draws = factory.remaining_characteristics_sample
    run["sampling_audit"] = {"dimensions": factory.sampling_dimensions, "directives": factory.sampling_plan,
                             "draws": list(draws)}
    publish()
    if len(draws) != SIZE or len({d["name"] for d in draws}) != SIZE:
        raise ValueError("Expected 50 distinct shopper draws. Inspect the sampling audit.")
    dimensions = factory.sampling_dimensions["dimensions"]
    run["sample"]["dimensions"] = [d["name"] for d in dimensions]
    bands = planned_bands(spec, dimensions, factory.sampling_plan, draws)
    run["sample"]["plan"] = [{"label": band, "group": band, "count": n} for band, n in sorted(bands.items())]
    publish.next_step()
    if publish.checkpointing:
        publish.checkpoint({"factory": factory.encode_complete_state()})
    generate(run, publish, factory, instrument)


def generate(run, publish, factory, instrument):
    """Record profiles in the order the factory finishes constructing the people."""
    def register(person):
        """Enable the notebook's correction settings and record only public profile fields."""
        generator = person.action_generator
        generator.enable_reasoning_step = generator.enable_quality_checks = True
        generator.enable_action_sampling = generator.enable_regeneration = True
        generator.enable_distribution_checks = generator.enable_grounding_checks = True
        generator.max_attempts = 5
        generator.quality_threshold = 5
        age = int(person.get("age"))
        if age < 18:
            raise ValueError("Non-adult biography: inspect the saved draw before proceeding.")
        band = next((f"{a}-{a+9}" for a in (25, 35, 45, 55) if a <= age < a+10),
                    "65+" if age >= 65 else "18-24")
        run["population"].append(person.name)
        run["sample"]["members"].append({"name": person.name, "group": band,
                                         "at": datetime.now().astimezone().isoformat(),
                                         "bio": person.minibio(extended=False), "note": str(person.get("gender"))})
        publish.units(len(run["population"]), SIZE)

    publish.units(0, SIZE)
    people = factory.generate_people(SIZE, post_processing_func=register, parallelize=True)
    if len(people) != SIZE or len(set(run["population"])) != SIZE:
        raise ValueError("Incomplete or duplicate cast. Do not replace shoppers.")
    publish.next_step()
    checkpoint(publish, people, "interview")
    interview(run, publish, people, instrument)


def interview(run, publish, people, instrument):
    """Deliver both prompts and the private cue before the single parallel round."""
    from tinytroupe.environment import TinyWorld

    market = TinyWorld("Target audience (American)", people, broadcast_if_no_target=False)
    intro, question = instrument["interviewer_introduction"], instrument["interviewer_main_question"]
    run.update(stimuli={"Introduction": intro, "Purchase question": question}, choice_question=question,
               rating_scale=list(SCALE), rating_control=CONTROL, fieldwork=[])
    phases = ["Deliver the survey", "Run one parallel round"]
    publish.substep(phases[0], 0, 3, plan=phases)
    with record_scene(run, market, 0):
        market.broadcast(intro)
        publish.substep(phases[0], 1, 3)
        market.broadcast(question)
        publish.substep(phases[0], 2, 3)
        market.broadcast_thought(instrument["inner_monologue"])
    publish.substep(phases[0], 3, 3)
    publish.substep(phases[1], 0, 1)
    with record_scene(run, market, 1):
        completed, = market.run(1, return_actions=True, parallelize=True)
    for person in people:
        speech = [t["id"] for t in run["turns"] if is_speech(t) and t["speaker"] == person.name]
        status = "Awaiting extraction" if person.name in completed else "Technical failure"
        run["fieldwork"].append({"name": person.name, "turns": speech, "status": status})
    publish.substep(phases[1], 1, 1)
    if not completed:
        raise RuntimeError("No shopper completed the round. Inspect the worker log.")
    publish.next_step()
    checkpoint(publish, people, "extract")
    extract(run, publish, people, instrument)


def extract(run, publish, people, instrument):
    """Retain extracted results, but publish a ballot only with its speaker's words."""
    from pydantic import BaseModel
    from tinytroupe.extraction import ResultsExtractor

    class Answer(BaseModel):
        """A recorded selection plus one contiguous public quotation, not a sentiment score."""
        name: str
        response: Literal["1", "2", "3", "4", "5", "N/A"]
        justification: str
        quote: str

    options = instrument["extraction"]
    extractor = ResultsExtractor(
        extraction_objective=options["extraction_objective"] +
        " Use only this speaker's explicit final TALK rating. Ignore private thoughts and stimuli. "
        "Use N/A for no precise public rating, a withdrawal or an unresolved contradiction.",
        situation=options["situation"], fields=[*options["fields"], "quote"],
        fields_hints={**options["fields_hints"], "quote": "Copy the exact continuous passage of TALK "
                      "containing the rating and its reason, including qualifications. Empty for N/A."})
    turns = {t["id"]: t for t in run["turns"]}
    members = {m["name"]: m for m in run["sample"]["members"]}
    publish.units(sum("outcome" in m for m in members.values()), SIZE)
    for i, (person, slot) in enumerate(zip(people, run["fieldwork"], strict=True), 1):
        member = members[person.name]
        if "outcome" in member:
            continue
        if slot["name"] != person.name:
            raise ValueError("Participant order changed; cannot attribute an answer.")
        if slot["status"] != "Technical failure":
            raw = extractor.extract_results_from_agent(person, response_format=Answer)
            slot["extraction"] = raw
            answer = Answer.model_validate(raw)
            quote = answer.quote.strip()
            replies = [turns[tid] for tid in slot["turns"]]
            if answer.response == "N/A":
                slot["status"] = "No clear public rating"
            elif answer.name == person.name and (ballot := public_rating(replies, person.name, quote, answer.response)):
                slot.update(status="Public rating", ballot=ballot)
            else:
                slot["status"] = "Unsupported extraction"
        member["outcome"] = slot["ballot"]["score"] if "ballot" in slot else slot["status"]
        publish.units(i, SIZE)
        if i % 5 == 0:
            checkpoint(publish, people, "extract")
    publish.next_step()
    compare(run)
    publish.units(1, 1)


RATING = re.compile(
    r"(?:^|(?<=[.!?])\s+)[ \t]*(?:actually,\s*)?"
    r"(?:(?:for (?:ready-to-drink )?bottled gazpacho,\s*)?"
    r"(?:gazpacho:\s*|rating:\s*|my rating is |I(?: would|['’]d)? (?:say |(?:rate|give) (?:it|the idea) (?:a )?))"
    r"|\A|(?<=\n\n))"
    r"(?:\*\*)?([1-5])(?:\s*(?:/|out of)\s*5)?(?:\*\*)?(?=\s*(?:$|[.:!](?!\d)|[—–]|because\b))",
    re.IGNORECASE | re.MULTILINE,
)


def public_rating(replies, speaker, quote, score):
    """Match a complete rating declaration, not a quantity or the upper end of the scale."""
    spoken = [t for t in replies if is_speech(t) and t["speaker"] == speaker]
    matches = [t for t in spoken if quote and quote in t["text"]]
    if len(matches) != 1:
        return None
    # The introduction may include a numbered list of interests. Only a standalone
    # answer paragraph or an explicit rating phrase can declare a score.
    declarations = [(t, m) for t in spoken for m in RATING.finditer(t["text"])
                    if not re.match(r"1\. [^\n]*\n2\. ", t["text"][m.start(1):])]
    if {m[1] for _, m in declarations} != {score}:
        return None
    turn = matches[0]
    start = turn["text"].index(quote)
    if any(t is turn and start <= m.start(1) and m.end() <= start + len(quote) for t, m in declarations):
        return {"score": score, "turn": turn["id"], "quote": quote}
    return None


def compare(run):
    """Open only aggregate human counts, after all new simulated ballots are frozen."""
    from tinytroupe.clients import client

    reference = json.loads((INPUTS / "survey.json").read_text(encoding="utf-8"))
    control = reference["counts"]
    if set(control) != set(SCALE) or sum(control.values()) != reference["asked"]:
        raise ValueError("The reference must cover all five categories and every survey vote.")
    ballots = [slot["ballot"] for slot in run["fieldwork"] if "ballot" in slot]
    counts = Counter(b["score"] for b in ballots)
    excluded = Counter(s["status"] for s in run["fieldwork"] if "ballot" not in s)
    valid = len(ballots)
    lead = "No supported simulated ratings; no comparison is possible."
    if valid:
        positive = counts["4"] + counts["5"]
        negative = counts["1"] + counts["2"]
        survey_positive = (control["4"] + control["5"]) / reference["asked"]
        screen = "met" if positive / SIZE > .1 and negative / SIZE < .5 else "not met"
        lead = (f"{positive} of {valid} valid simulated ratings were likely or certain (4–5): "
                f"{positive/valid:.1%} vs {survey_positive:.1%} in the survey. "
                f"{counts['3']} were unsure and {negative} unlikely or opposed. "
                f"Notebook screen among {SIZE} asked: {screen}. This is not a sales forecast.")
    if excluded:
        lead += " Excluded: " + "; ".join(f"{reason}: {n}" for reason, n in excluded.items()) + "."
    run.update(comparison={"Simulated": {k: counts[k] for k in SCALE}, CONTROL: control},
               denominators={"Simulated": {"answered": valid, "asked": SIZE},
                             CONTROL: {"answered": sum(control.values()), "asked": reference["asked"]}},
               rating_reference=f"{reference['source']} · Vote totals only · Git blob {reference['git_blob']}",
               comparison_title="Would shoppers buy bottled gazpacho?", comparison_summary=lead,
               comparison_caption="Purchase intent · 1 never, 3 unsure, 5 certain", usage=client().get_cost_stats())
    for scores, label in [("45", "Likely or certain"), ("3", "Undecided"), ("12", "Unlikely or opposed")]:
        group = [b for b in ballots if b["score"] in scores]
        if not group:
            continue
        examples = []
        for score in scores:
            candidates = sorted((b for b in group if b["score"] == score), key=lambda b: len(b["quote"]))
            if candidates:
                examples.append(candidates[len(candidates)//2])
        excerpts = {b["turn"]: b["quote"] for b in examples}
        run["findings"].append({"title": label, "detail": f"{len(group)} of {valid} valid ratings. "
                                "Examples are selected by middle quotation length within each score, not by sentiment.",
                                "evidence": list(excerpts), "excerpts": excerpts})


def checkpoint(publish, people, stage):
    """Only snapshot between complete stages or completed extraction batches."""
    if publish.checkpointing:
        publish.checkpoint({"stage": stage, "people": [p.encode_complete_state() for p in people]})


def resume(run, publish, state):
    """Restore an approved boundary, never a new sample or a reconstructed conversation."""
    from tinytroupe.agent import TinyPerson
    from tinytroupe.factory import TinyPersonFactory

    instrument = json.loads((INPUTS / "instrument.json").read_text(encoding="utf-8"))
    if "factory" in state:
        factory = TinyPersonFactory().decode_complete_state(state["factory"])
        generate(run, publish, factory, instrument)
        return
    people = [TinyPerson(saved["name"]) for saved in state["people"]]
    for person, saved in zip(people, state["people"], strict=True):
        person.decode_complete_state(saved)
    stage = {"interview": interview, "extract": extract}[state["stage"]]
    stage(run, publish, people, instrument)
