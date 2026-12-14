"""A two-person handoff. Importing this example never starts a simulation."""

import re

from tinytroupe.events import is_speech
from tinytroupe_studio.starters import record_scene


DESK = "Cedar"
ROUNDS = 2


def study(run, publish):
    """Observe who first names the changed desk in public, without soliciting a vote."""
    from tinytroupe import config_manager
    from tinytroupe.agent import TinyPerson
    from tinytroupe.environment import TinyWorld

    publish.plan("Prepare the handoff", "Observe the shift change", "Trace public mentions")
    alex, sam = TinyPerson("Alex"), TinyPerson("Sam")
    alex.define("occupation", {"title": "Outgoing receiving coordinator"})
    sam.define("occupation", {"title": "Incoming receiving coordinator"})
    shift = TinyWorld("Receiving desk", [alex, sam])
    shift.make_everyone_accessible()
    actor = config_manager.resolve_model("text", alex)
    run.update(population=[alex.name, sam.name], model=actor.model, backend=actor.api_type,
               default_blocks=["findings", "conversation", "cast"], rounds=ROUNDS,
               limitations="One ordered exchange. A literal desk name can occur in a question or denial, "
                           "and a paraphrase will not match. Mentioning it does not prove understanding or pickup.")

    # Give the shared situation to both people, but the routing detail to Alex alone.
    with record_scene(run, shift, 0):
        shift.broadcast("A parcel is due after the change of shift. You are meeting for the handoff.")
        alex.listen(f"Dispatch update for the outgoing shift: pickup has moved to the {DESK} desk.")

    publish.next_step()
    publish.units(0, ROUNDS)
    for round_number in range(1, ROUNDS + 1):
        with record_scene(run, shift, round_number):
            shift.run(1, parallelize=False, randomize_agents_order=False)
        publish.units(round_number, ROUNDS)

    publish.next_step()
    named_desk = re.compile(rf"\b{re.escape(DESK)}\b", re.IGNORECASE)
    first_mentions = {}
    for turn in run["turns"]:
        if is_speech(turn) and named_desk.search(turn["text"]):
            first_mentions.setdefault(turn["speaker"], turn["id"])
    order = ", then ".join(first_mentions)
    run["findings"].append({
        "title": f"Who named the {DESK} desk?",
        "detail": f"First public mentions, in order: {order}." if order
                  else f"No participant said the word '{DESK}' in the recorded conversation.",
        "evidence": list(first_mentions.values()),
    })
    publish()
