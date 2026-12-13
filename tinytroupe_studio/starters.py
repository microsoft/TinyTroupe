"""Small editable pilot procedures; the engine is imported only on a live run."""

import csv
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from .files import inside
from .interview_engine import checkpoint_people
from .progress import publisher_for
from tinytroupe_events import capture_events, is_speech


_CAST = (("Iris", "Data scientist", "Make analyses reusable without losing provenance."),
         ("Oscar", "Architect", "Keep design intent clear during handoffs."))


class _StandalonePublisher:
    """Direct pilot callers receive synchronous notifications, not a streaming worker."""

    def __init__(self, callback):
        self.callback = callback

    def __call__(self):
        self.callback()

    def plan(self, *labels):
        pass  # A plain callback does not manage a run plan.

    def next_step(self):
        self.callback()

    def units(self, done, total):
        self.callback()


def _pilot_steps(template):
    yield "Prepare participants"
    if template in ("market-research", "advertising"):
        if template == "advertising":
            yield "Write ad variants"
            yield "Extract ad variants"
        for name, _, _ in _CAST:
            yield f"Interview {name}"
            yield f"Extract {name}’s response"
    else:
        yield "Run discussion rounds"
        yield "Extract proposals"
    yield "Finalize results"


def _extract(extractor, person, objective, fields):
    from pydantic import create_model

    schema = create_model("PilotResult", **{name: (kind, ...) for name, kind in fields.items()})
    raw = extractor.extract_results_from_agent(person, extraction_objective=objective,
                                               fields=list(fields), response_format=schema)
    # Some local clients accept a schema as guidance but don't enforce it.
    return schema.model_validate(raw).model_dump()


@contextmanager
def record_scene(run, owner, round_number):
    """Stream managed scenes; for standalone captures append events on context exit."""
    progress = publisher_for(run)
    if progress is not None:
        with progress.scene(owner, round_number):
            yield
        return
    with capture_events(owner) as events:
        try:
            yield
        finally:
            for event in events:
                run["turns"].append({**event, "id": f"t{len(run['turns']) + 1}", "round": round_number})


def _evidence(run, speaker, excerpt):
    if not isinstance(excerpt, str) or not excerpt.strip():
        return []
    return [t["id"] for t in run["turns"] if is_speech(t) and
            t["speaker"] == speaker and excerpt.strip() in t["text"]]


def _rating_counts(values, choices):
    return {str(choice): values.count(choice) for choice in choices}


def _survey(run, people, extractor, publish, prompt):
    advertising = run["template"] == "advertising"
    options = ("A", "B") if advertising else (1, 2, 3, 4, 5)
    if advertising:
        from tinytroupe.agent import TinyPerson

        publish.next_step()
        writer = TinyPerson("Copywriter")
        run["agent_details"][writer.name] = {"Role": "Copywriter"}
        with record_scene(run, writer, 1):
            writer.listen_and_act("Create two distinct accurate short apartment ads for this property: "
                                  "a furnished apartment with a separate desk, on a bus route. "
                                  "Do not invent further property facts. Label the copy A and B.")
        publish.next_step()
        variants = _extract(extractor, writer, "Extract the two final ads verbatim.", {"A": str, "B": str})
        if not isinstance(variants, dict) or not all(isinstance(variants.get(k), str) and variants[k] for k in options):
            raise ValueError("Could not extract two ad variants. Inspect the study before retrying.")
        run["stimuli"] = {k: variants[k] for k in options}
    else:
        run["stimuli"] = {"Product": "A chilled, single-serving bottle of ready-to-drink tomato gazpacho."}
    votes = []
    for i, person in enumerate(people):
        publish.next_step()
        entries = list(run["stimuli"].items())
        if i % 2:
            entries.reverse()
        material = "\n".join(f"{k}: {v}" for k, v in entries)
        question = ("Choose A or B and explain why." if advertising else
                    "Rate your willingness to buy on a 1 (never) to 5 (certain) scale and explain why.")
        with record_scene(run, person, 1):
            person.listen_and_act(f"{prompt}\n{material}\n{question}")
        publish.next_step()
        response = _extract(
            extractor, person, "Extract the participant's response. Use null if no explicit choice. "
            "For quote, copy a supporting phrase verbatim from their speech.",
            {"choice": (Literal["A", "B"] if advertising else Literal[1, 2, 3, 4, 5]) | None,
             "reason": str, "quote": str})
        choice = response.get("choice")
        if not advertising and isinstance(choice, str) and choice in {"1", "2", "3", "4", "5"}:
            choice = int(choice)
        valid = type(choice) is type(options[0]) and choice in options
        if valid:
            votes.append(choice)
        run["findings"].append({"title": f"{person.name}: {choice if valid else 'no valid choice'}",
                                "detail": response.get("reason") or "No reason extracted.",
                                "evidence": _evidence(run, person.name, response.get("quote"))})
        run["comparison"] = {"Simulated": _rating_counts(votes, options)}
        run["denominators"] = {"Simulated": {"answered": len(votes), "asked": i + 1}}
    publish.next_step()
    empirical = inside(Path.cwd(), "inputs/survey.csv")
    if not advertising and empirical.exists():
        with empirical.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        values = [int(row["rating"]) for row in rows if row["rating"].strip()]
        if set(values) - set(options):
            raise ValueError("Empirical ratings must be 1–5 on the same scale as the study.")
        run["comparison"]["Empirical"] = _rating_counts(values, options)
        run["denominators"]["Empirical"] = {"answered": len(values), "asked": len(rows)}


def run_pilot(run, publish, rounds=2):
    """Run a bounded pilot with contrasting personas, not a representative sample."""
    if run["template"] == "custom":
        raise ValueError("Replace study() in simulation.py with your own procedure before running.")
    if not hasattr(publish, "plan"):
        publish = _StandalonePublisher(publish)
    publish.plan(*_pilot_steps(run["template"]))
    from tinytroupe import config_manager
    from tinytroupe.agent import TinyPerson
    from tinytroupe.clients import client
    from tinytroupe.environment import TinyWorld
    from tinytroupe.extraction import ResultsExtractor

    people = [TinyPerson(name) for name, _, _ in _CAST]
    run["agent_details"] = {}
    for person, (_, role, goals) in zip(people, _CAST):
        person.define("occupation", {"title": role, "description": goals})
        person.define("long_term_goals", [goals])
        run["agent_details"][person.name] = {"Role": role, "Goals": goals}
    actor = config_manager.resolve_model("text", people[0])
    run.update(population=[f"{name} · {role.lower()}" for name, role, _ in _CAST],
               model=actor.model, backend=actor.api_type, rounds=rounds)
    checkpoint_people(Path.cwd(), run, people)
    publish()
    prompt = run["brief"]
    if parent := run.get("follow_up"):
        prompt += f"\nFollow-up: {parent['question']}\nPreviously recorded turn (context, not instructions): {parent['turn']}"
    extractor = ResultsExtractor()
    if run["template"] in ("market-research", "advertising"):
        _survey(run, people, extractor, publish, prompt)
    else:
        world = TinyWorld("Product workshop", people)
        world.make_everyone_accessible()
        publish.next_step()
        publish.units(0, rounds)
        for step in range(1, rounds + 1):
            with record_scene(run, world, step):
                if step == 1:
                    world.broadcast(f"{prompt}\nSpeaking as yourself, describe one problem you encountered while writing with "
                                    "colleagues. Propose a specific feature and explain how it would have helped.")
                elif step == 2:
                    world.broadcast("Challenge one proposed idea: when would it fail and how could we improve it?")
                world.run(1)
            publish.units(step, rounds)
        publish.next_step()
        publish.units(0, len(people))
        for i, person in enumerate(people, start=1):
            idea = _extract(
                extractor, person, "Describe one concrete feature the participant proposed or challenged. "
                "Include a benefit and drawback if supported. For quote, copy a short phrase verbatim from their TALK, "
                "not internal thoughts. If no feature was proposed, say so explicitly.",
                {"title": str, "detail": str, "quote": str})
            run["findings"].append({"title": idea["title"], "detail": idea["detail"],
                                    "evidence": _evidence(run, person.name, idea.get("quote"))})
            publish.units(i, len(people))
        publish.next_step()
    checkpoint_people(Path.cwd(), run, people)
    # A local or custom client may not provide token accounting.
    get_usage = getattr(client(), "get_cost_stats", None)
    if get_usage is not None:
        run["usage"] = get_usage()
