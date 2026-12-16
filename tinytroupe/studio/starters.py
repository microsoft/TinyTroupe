"""Small editable pilot procedures; the engine is imported only on a live run."""

import csv
from contextlib import contextmanager
import re
from pathlib import Path
from typing import Literal

from .files import inside
from .interview_engine import checkpoint_people
from .progress import publisher_for
from tinytroupe.events import capture_events, is_speech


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


def _discussion_finding(run, speaker, quotes):
    """Publish only the participant's own words, with one source per selected passage."""
    selected = {}
    for quote in quotes:
        matches = _evidence(run, speaker, quote)
        if len(matches) != 1 or matches[0] in selected:
            raise ValueError(f"Each passage must identify a distinct, unambiguous public turn by {speaker}.")
        selected[matches[0]] = quote.strip()
    if not selected:
        return {"title": speaker, "detail": "No passage was selected from this participant’s public speech.",
                "evidence": []}
    passages = {t["id"]: selected[t["id"]] for t in run["turns"] if t["id"] in selected}
    lead, *responses = passages
    return {"title": speaker, "detail": f"“{passages[lead]}”", "evidence": list(passages),
            "excerpts": {tid: passages[tid] for tid in responses}}


def _rating_counts(values, choices):
    return {str(choice): values.count(choice) for choice in choices}


def _spoken_ballot(turns, speaker, choice, quote, advertising):
    """Verify the starter's explicit response form in this interview, not a mention of an option."""
    if choice is None or not isinstance(quote, str) or not quote.strip():
        return None
    prefix = (r"(?:choice\s*:\s*|my choice is |I(?: would|['’]d)? (?:choose|pick|vote for) )(?:ad )?"
              if advertising else r"(?:rating\s*:\s*|my (?:rating|propensity) is |"
              r"I(?: would|['’]d)? (?:rate|give) (?:it|this) (?:a )?)")
    suffix = "" if advertising else r"(?:\s*(?:/|out of)\s*5)?"
    pattern = re.compile(rf"(?:(?:actually|on second thought),? |but )?(?:{prefix})?"
                         rf"({'[AB]' if advertising else '[1-5]'}){suffix}", re.IGNORECASE)
    declarations = []
    for turn in turns:
        if not is_speech(turn) or turn["speaker"] != speaker:
            continue
        for part in re.finditer(r"\S[^\n]*?(?:[.!?](?=\s|$)|(?=\n|$))", turn["text"]):
            sentence = part.group()
            if sentence.endswith("?"):
                continue
            # Do not extract a substring of a negation, a hypothetical or reported speech.
            statement = re.split(r",?\s+because\s+", sentence.rstrip(".!"), maxsplit=1,
                                 flags=re.IGNORECASE)[0]
            match = pattern.fullmatch(statement)
            if match:
                declarations.append((match[1].upper(), turn, part.start(), statement))
    if {score for score, *_ in declarations} != {str(choice)}:
        return None
    quote = quote.strip()
    for score, turn, start, statement in declarations:
        if quote.startswith(statement) and turn["text"].startswith(quote, start):
            return {"score": score, "turn": turn["id"], "quote": quote}
    return None


def _survey_reference(path, options):
    """Read the study's rating column, retaining unanswered rows in its denominator."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream)
        header = next(rows, [])
        if header.count("rating") != 1:
            raise ValueError("inputs/survey.csv needs exactly one rating column.")
        column = header.index("rating")
        allowed = {str(n) for n in options}
        values, asked = [], 0
        for asked, row in enumerate(rows, 1):
            if row and len(row) != len(header):
                raise ValueError(f"inputs/survey.csv: malformed row {asked + 1}.")
            value = row[column].strip() if row else ""
            if value:
                if value not in allowed:
                    raise ValueError(f"inputs/survey.csv: rating on row {asked + 1} must be 1–5 or blank.")
                values.append(int(value))
    return _rating_counts(values, options), {"answered": len(values), "asked": asked}


def _checkpoint(publish, people, *, world=None, writer=None):
    """Only serialize the built-in text pilot, at a quiescent boundary between units."""
    if not getattr(publish, "checkpointing", False):
        return
    if world is not None:
        publish.checkpoint({"world": world.encode_complete_state()})
    else:
        publish.checkpoint({"people": [person.encode_complete_state() for person in people],
                            "writer": writer.encode_complete_state() if writer else None})


def _survey(run, people, extractor, publish, prompt, survey_reference=None, resume_state=None):
    advertising = run["template"] == "advertising"
    options = ("A", "B") if advertising else (1, 2, 3, 4, 5)
    empirical = inside(Path.cwd(), "inputs/survey.csv")
    if survey_reference is not None and (not isinstance(survey_reference, str) or not survey_reference.strip()
                                         or advertising or not empirical.is_file()):
        raise ValueError("Declare the source and comparability of an existing market-research inputs/survey.csv.")
    reference = _survey_reference(empirical, options) if not advertising and empirical.is_file() else None
    if advertising and "stimuli" not in run:
        from tinytroupe.agent import TinyPerson

        if resume_state is None:
            _checkpoint(publish, people)
        writer = TinyPerson("Copywriter")
        if resume_state and resume_state["writer"]:
            writer.decode_complete_state(resume_state["writer"])
        else:
            publish.next_step()
            run["agent_details"][writer.name] = {"Role": "Copywriter"}
            with record_scene(run, writer, 1):
                writer.listen_and_act("Create two distinct accurate short apartment ads for this property: "
                                      "a furnished apartment with a separate desk, on a bus route. "
                                      "Do not invent further property facts. Label the copy A and B.")
            publish.next_step()
            _checkpoint(publish, people, writer=writer)
        variants = _extract(extractor, writer, "Extract the two final ads verbatim.", {"A": str, "B": str})
        if not isinstance(variants, dict) or not all(isinstance(variants.get(k), str) and variants[k] for k in options):
            raise ValueError("Could not extract two ad variants. Inspect the study before retrying.")
        run["stimuli"] = {k: variants[k] for k in options}
    elif not advertising:
        run["stimuli"] = {"Product": "A chilled, single-serving bottle of ready-to-drink tomato gazpacho."}
    question = ("Choose A or B and explain why." if advertising else
                "Rate your willingness to buy on a 1 (never) to 5 (certain) scale and explain why.")
    run["choice_question"] = f"{prompt}\n{question}"
    if not advertising:
        run["rating_scale"] = [str(v) for v in options]
    run.setdefault("fieldwork", [])
    counts = _rating_counts([], options)
    coverage = {"answered": 0, "asked": 0}
    counts = run.setdefault("comparison", {"Simulated": counts})["Simulated"]
    coverage = run.setdefault("denominators", {"Simulated": coverage})["Simulated"]
    if reference:
        run["comparison"]["Empirical"], run["denominators"]["Empirical"] = reference
        if survey_reference is not None:
            run.update(rating_control="Empirical", rating_reference=survey_reference.strip())
        else:
            run["comparison_summary"] = "Imported survey counts; a match to this study has not been declared."
    if not run["fieldwork"]:
        _checkpoint(publish, people)
    for i, person in enumerate(people):
        if i < len(run["findings"]):
            continue
        if i < len(run["fieldwork"]):
            slot = run["fieldwork"][i]
            scene = [t for t in run["turns"] if t["id"] in slot["turns"]]
        else:
            publish.next_step()
            slot, scene = _interview(run, person, i, prompt, question, coverage)
            publish.next_step()
            _checkpoint(publish, people)
        response = _extract(
            extractor, person, "Extract only this participant's own explicit choice for this interview. "
            "Use null for an absent, ambiguous, withdrawn or contradictory choice. "
            "For quote, copy the complete choice declaration verbatim from their speech.",
            {"choice": (Literal["A", "B"] if advertising else Literal[1, 2, 3, 4, 5]) | None,
             "reason": str, "quote": str})
        choice = response.get("choice")
        ballot = _spoken_ballot(scene, person.name, choice, response.get("quote"), advertising)
        if ballot:
            slot.update(ballot=ballot, status="Explicit choice established")
            counts[ballot["score"]] += 1
            coverage["answered"] += 1
            finding = {"title": f"{person.name}: {choice}",
                       "detail": f"Extracted reason: {response['reason']}" if response["reason"] else "No reason extracted.",
                       "evidence": [ballot["turn"]], "excerpts": {ballot["turn"]: ballot["quote"]}}
        else:
            slot["status"] = "No explicit choice established"
            finding = {"title": f"{person.name}: no explicit choice established", "evidence": [],
                       "detail": "Not counted. The captured interview remains in the transcript."}
        run["findings"].append(finding)
        _checkpoint(publish, people)
    publish.next_step()


def _interview(run, person, i, prompt, question, coverage):
    """Keep the delivery record separate from subsequent extraction."""
    entries = list(run["stimuli"].items())
    if i % 2:
        entries.reverse()
    material = "\n".join(f"{k}: {v}" for k, v in entries)
    stimulus = f"{prompt}\n{material}\n{question}"
    slot = {"name": person.name, "question": question, "order": [k for k, _ in entries],
            "status": "Interview started; delivery unconfirmed"}
    run["fieldwork"].append(slot)
    start = len(run["turns"])
    delivered = False
    try:
        with record_scene(run, person, 1):
            person.listen_and_act(stimulus)
            delivered = True
    finally:
        scene = run["turns"][start:]
        slot["turns"] = [t["id"] for t in scene]
        if delivered or any(t.get("kind") in ("stimulus", "stimuli") and t.get("type") == "CONVERSATION"
                            and t.get("target") == person.name and t["text"] == stimulus for t in scene):
            coverage["asked"] += 1
            slot["status"] = "Asked; extraction incomplete"
        else:
            coverage["asked"] = None  # The interrupted delivery cannot establish the denominator.
    return slot, scene


def run_pilot(run, publish, rounds=2, *, survey_reference=None, resume_state=None):
    """Run a bounded pilot with contrasting personas, not a representative sample."""
    if run["template"] == "custom":
        raise ValueError("Replace study() in simulation.py with your own procedure before running.")
    if not hasattr(publish, "plan"):
        publish = _StandalonePublisher(publish)
    if resume_state is None:
        publish.plan(*_pilot_steps(run["template"]))
    from tinytroupe import config_manager
    from tinytroupe.agent import TinyPerson
    from tinytroupe.clients import client
    from tinytroupe.environment import TinyWorld
    from tinytroupe.extraction import ResultsExtractor

    people = [TinyPerson(name) for name, _, _ in _CAST]
    run.setdefault("agent_details", {})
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
        if resume_state is not None:
            for person, saved in zip(people, resume_state["people"], strict=True):
                person.decode_complete_state(saved)
        _survey(run, people, extractor, publish, prompt, survey_reference, resume_state)
    else:
        world = TinyWorld("Product workshop", people)
        world.make_everyone_accessible()
        if resume_state is None:
            publish.next_step()
            publish.units(0, rounds)
            _checkpoint(publish, people, world=world)
        else:
            world.decode_complete_state(resume_state["world"])
        completed = run["steps"][1]["done"] if resume_state is not None else 0
        for step in range(completed + 1, rounds + 1):
            with record_scene(run, world, step):
                if step == 1:
                    world.broadcast(prompt)
                elif step == 2:
                    world.broadcast("Continue with the second round of the brief. Respond to the discussion so far.")
                completed, = world.run(1, return_actions=True)
            # A successful participant can be silent. Failed parallel workers have no entry.
            missing = [person.name for person in people if person.name not in completed]
            if missing:
                raise RuntimeError(f"Round {step} did not complete for: {', '.join(missing)}")
            publish.units(step, rounds)
            _checkpoint(publish, people, world=world)
        if resume_state is None or run["steps"][1]["status"] == "running":
            publish.next_step()
            publish.units(0, len(people))
        objective = (Path(__file__).parent / "prompts/focus_group.mustache").read_text(
            encoding="utf-8", errors="replace")
        for i, person in enumerate(people, start=1):
            if i <= len(run["findings"]):
                continue
            selection = _extract(extractor, person, objective, {"quotes": list[str]})
            run["findings"].append(_discussion_finding(run, person.name, selection["quotes"]))
            publish.units(i, len(people))
            _checkpoint(publish, people, world=world)
        publish.next_step()
    checkpoint_people(Path.cwd(), run, people)
    # A local or custom client may not provide token accounting.
    get_usage = getattr(client(), "get_cost_stats", None)
    if get_usage is not None:
        run["usage"] = get_usage()
