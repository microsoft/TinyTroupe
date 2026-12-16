"""Model-free study fixtures. Scripted events are not results from simulated people."""

from copy import deepcopy

import pytest

from tinytroupe.events import emit_event
from tinytroupe.studio import starters
from tinytroupe.studio.blocks import comparison
from tinytroupe.studio.charts import ad_results
from tinytroupe.studio.cross_totals import pooled_results
from tinytroupe.studio.quality import single_quality
from tinytroupe.studio.runner import validate_result

pytestmark = pytest.mark.core


class FixtureParticipant:
    def __init__(self, name, events):
        self.name, self.events = name, events

    def listen_and_act(self, stimulus):
        emit_event(self, "stimulus", {"type": "CONVERSATION", "content": stimulus}, "Interviewer", self.name)
        for speaker, action, content in self.events:
            emit_event(self, "action", {"type": action, "content": content}, speaker)


class FixturePublisher:
    def next_step(self):
        pass


def _market():
    return {"id": "test-run", "number": 1, "question": "Would you buy it?", "status": "completed",
            "kind": "live", "template": "market-research", "turns": [], "findings": []}


def test_discussion_publishes_only_attributed_passages_in_speaking_order():
    """A proposal and a later objection need separate, inspectable sources."""
    from tinytroupe.studio.components import StudyComponents

    run = _market()
    run["turns"] = [
        dict(id="t5", speaker="A", round=1, text="Attach a note to the claim."),
        dict(id="t8", speaker="B", round=1, text="Assign someone to review it."),
        dict(id="t16", speaker="A", round=2, text="The reviewer may never respond."),
    ]
    finding = starters._discussion_finding(run, "A", [
        "The reviewer may never respond.", "Attach a note to the claim.",
    ])
    assert finding["evidence"] == ["t5", "t16"]
    assert finding["detail"] == "“Attach a note to the claim.”"
    assert finding["excerpts"] == {"t16": "The reviewer may never respond."}
    run["findings"] = [finding]
    validate_result(run)
    report = StudyComponents(run)
    insights = report.block("findings")
    transcript = report.block("conversation")
    for t in (run["turns"][0], run["turns"][2]):
        assert t["text"] in insights and f'href="#{t["id"]}"' in insights
        assert f'id="{t["id"]}"' in transcript and t["text"] in transcript
    assert "Assign someone" not in transcript


@pytest.mark.parametrize("quote", ["", "Other speaker", "Private", "Prompt", "Invented", "Ambiguous", "First point."])
def test_discussion_rejects_a_bad_second_passage(quote):
    """A good first quote must not smuggle in an unsupported second claim."""
    run = {"turns": [dict(id="a", speaker="A", text="First point. Ambiguous"),
                     dict(id="b", speaker="B", text="Other speaker"),
                     dict(id="c", speaker="A", text="Private", kind="action", type="THINK"),
                     dict(id="d", speaker="A", text="Prompt", kind="stimulus", type="CONVERSATION"),
                     dict(id="e", speaker="A", text="Ambiguous")]}
    with pytest.raises(ValueError, match="public"):
        starters._discussion_finding(run, "A", ["First point.", quote])


def test_discussion_with_no_selected_passage_does_not_claim_a_proposal():
    """An empty selection is an extraction outcome, not a participant's position."""
    finding = starters._discussion_finding({"turns": []}, "A", [])
    assert not finding["evidence"] and "No passage" in finding["detail"]


@pytest.mark.parametrize(("events", "quote", "count"), [
    ([], "Rating: 4", 0),  # capture alone cannot establish motive or a preference
    ([("Casey", "TALK", "Rating: 4")], "Rating: 4", 0),
    ([("Blair", "THINK", "Rating: 4")], "Rating: 4", 0),
    ([("Blair", "SHOW", "Rating: 4")], "Rating: 4", 0),  # not this instrument's speech declaration
    ([("Blair", "TALK", "My coworker said Rating: 4.")], "Rating: 4", 0),
    ([("Blair", "TALK", "I like the bottle.")], "I like the bottle.", 0),
    ([("Blair", "TALK", "Rating: 4."), ("Blair", "TALK", "Rating: 2.")], "Rating: 4", 0),
    ([("Blair", "TALK", "Rating: 4. Actually, my rating is 2.")], "Rating: 4", 0),
    ([("Blair", "TALK", "Rating: 4.7.")], "Rating: 4", 0),
    ([("Blair", "TALK", "I decline.")], "I decline.", 0),
    ([("Blair", "TALK", "Rating: 4? I don't know.")], "Rating: 4", 0),
    ([("Blair", "TALK", "My rating is 4. The single serving suits me.")], "My rating is 4.", 1),
    ([("Blair", "TALK", "I'd give it a 4 out of 5 because it is handy.")], "I'd give it a 4 out of 5", 1),
])
def test_starter_counts_only_its_respondents_supported_declarations(tmp_path, monkeypatch, events, quote, count):
    monkeypatch.chdir(tmp_path)
    run = _market()
    run["turns"].append({"id": "old", "round": 0, "speaker": "Blair", "text": "Rating: 4."})
    monkeypatch.setattr(starters, "_extract", lambda *args: {"choice": 4, "reason": "Convenient.", "quote": quote})
    starters._survey(run, [FixtureParticipant("Blair", events)], None, FixturePublisher(), "Fixture")
    validate_result(run)
    slot = run["fieldwork"][0]
    assert run["denominators"]["Simulated"] == {"answered": count, "asked": 1}
    assert sum(run["comparison"]["Simulated"].values()) == run["comparison"]["Simulated"]["4"] == count
    assert len(run["turns"]) == len(events) + 2 and "old" not in slot["turns"]
    if count:
        assert slot["ballot"] == {"score": "4", "turn": "t3", "quote": quote}
    else:
        assert "ballot" not in slot and slot["status"] == "No explicit choice established"
        assert run["findings"][0]["evidence"] == [] and "Convenient" not in run["findings"][0]["detail"]


@pytest.mark.parametrize("matched", [False, True])
def test_imported_ratings_need_a_declared_match(tmp_path, monkeypatch, matched):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "inputs").mkdir()
    (tmp_path / "inputs/survey.csv").write_text("rating\n2\n\n4\n", encoding="utf-8")
    run = _market()
    monkeypatch.setattr(starters, "_extract", lambda *args: {"choice": 4, "reason": "", "quote": "Rating: 4."})
    declaration = "Panel P; same product, target population, wording and scale." if matched else None
    starters._survey(run, [FixtureParticipant("Blair", [("Blair", "TALK", "Rating: 4.")])],
                     None, FixturePublisher(), "Fixture", declaration)
    assert run["denominators"]["Empirical"] == {"answered": 2, "asked": 3}
    assert ("rating_control" in run) == matched
    if matched:
        assert run["rating_control"] == "Empirical" and run["rating_reference"] == declaration
        assert "50.0% distribution mismatch" in single_quality(run)
    else:
        assert "match to this study has not been declared" in comparison(run, False)
        assert "No matched rating control recorded" in single_quality(run)


def test_interrupted_extraction_keeps_the_asked_slot_and_events(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    run = _market()
    def fail(*args):
        raise RuntimeError("fixture failure")
    monkeypatch.setattr(starters, "_extract", fail)
    with pytest.raises(RuntimeError, match="fixture failure"):
        starters._survey(run, [FixtureParticipant("Blair", [("Blair", "TALK", "Rating: 4.")])],
                         None, FixturePublisher(), "Fixture")
    assert run["denominators"]["Simulated"] == {"answered": 0, "asked": 1}
    assert run["fieldwork"][0]["status"] == "Asked; extraction incomplete" and run["turns"][-1]["text"] == "Rating: 4."


def test_interrupted_delivery_is_not_observed_silence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    class Interrupted:
        name = "Blair"

        def listen_and_act(self, stimulus):
            raise RuntimeError("before delivery")

    run = _market()
    with pytest.raises(RuntimeError, match="before delivery"):
        starters._survey(run, [Interrupted()], None, FixturePublisher(), "Fixture")
    assert run["denominators"]["Simulated"] == {"answered": 0, "asked": None}
    assert run["fieldwork"][0]["turns"] == [] and "delivery unconfirmed" in run["fieldwork"][0]["status"]
    assert "coverage unknown" in comparison(run, False) and "missing unknown" in single_quality(run)


def _ad_run(number, material, a, b, asked=None):
    return dict(id=str(number), number=number, status="partial", kind="live", question="Which ad?",
                stimuli=material, default_blocks=["ranking"], comparison={"Simulated": {"A": a, "B": b}},
                denominators={"Simulated": {"asked": asked, "answered": a+b}})


def test_pools_measured_choices_not_reused_display_labels():
    first = _ad_run(1, {"A": "Short commute", "B": "Space for a desk"}, 3, 0, 5)
    second = _ad_run(2, {"A": "Near the station", "B": "A dedicated office"}, 1, 1, 4)
    unknown = _ad_run(3, {}, 1, 1)
    def report(*runs):
        return pooled_results({r["id"]: r for r in runs})
    assert not report(first, second, unknown)
    assert not report(unknown, dict(unknown, id="4", number=4))
    comparable = dict(second, stimuli=first["stimuli"])
    html = report(first, comparable)
    assert "4 of 5 valid first choices" in html and "9 asked · 5 valid · 4 missing" in html
    assert "leads so far" in html and " wins" not in html and "incomplete runs" in html
    assert "total asked and missing unknown" in report(first, dict(comparable, denominators={}))
    measure = {"label": "Message strategy", "categories": {"A": "Travel time", "B": "Working space"}}
    html = report(dict(first, first_choice_measure=measure), dict(second, first_choice_measure=measure))
    assert "Pooled first choices · Message strategy" in html and "Travel time leads so far" in html
    assert "Ad A leads" not in html


def test_ad_declaration_must_identify_the_chosen_copy_not_merely_mention_it():
    turns = [dict(id="t", speaker="Blair", text="I choose ad B because it names the street.")]
    assert starters._spoken_ballot(turns, "Blair", "B", "I choose ad B", True)["turn"] == "t"
    assert not starters._spoken_ballot(turns, "Blair", "A", "I choose ad B", True)
    turns.append(dict(id="t2", speaker="Blair", text="Actually, I pick A."))
    assert not starters._spoken_ballot(turns, "Blair", "B", "I choose ad B", True)


def test_partial_rating_record_keeps_available_counts_without_imputing_a_control():
    run = {**_market(), "status": "partial", "comparison": {"Simulated": {"1": 1, "2": 1}},
           "rating_control": "Panel"}
    assert "Comparison incomplete" in comparison(run, False)
    assert "Counts for both groups were not recorded" in single_quality(run)
    assert not pooled_results({"first": run, "second": dict(run, id="second", number=2)})


def test_impossible_denominators_are_rejected_only_for_single_choice_measures():
    ad = _ad_run(1, {"A": "A desk", "B": "A balcony"}, 3, 0, 2)
    with pytest.raises(ValueError, match="asked"):
        ad_results(ad)
    ranked = dict(ad, turns=[], findings=[], limitations="")
    with pytest.raises(ValueError, match="asked"):
        single_quality(ranked)
    rating = dict(ad, rating_control="Reference", comparison={"Simulated": {"1": 3}, "Reference": {"1": 2}})
    with pytest.raises(ValueError, match="asked"):
        comparison(rating, False)
    valid = dict(ad, denominators={"Simulated": {"asked": 4, "answered": 2}})
    with pytest.raises(ValueError, match="answered"):
        ad_results(valid)
    custom = dict(ranked, default_blocks=[], denominators={"task": {"attempts": 3, "participants": 2}})
    validate_result(custom)
    assert "Simulation quality" in single_quality(custom)


def test_custom_study_interruption_revision_and_artifact_are_distinct_evidence(tmp_path):
    """Two analysis questions can read the same scripted interaction without a universal ballot."""
    from tinytroupe.studio.components import StudyComponents
    from tinytroupe.studio.starters import record_scene

    owner = FixtureParticipant("Blair", [])
    run = dict(turns=[], findings=[])
    with record_scene(run, owner, 1):
        emit_event(owner, "action", {"type": "TALK", "content": "Blair, is the revision ready?"}, "Alex", "Blair")
        emit_event(owner, "action", {"type": "TALK", "content": "I think it is."}, "Casey", "Alex")
        emit_event(owner, "action", {"type": "TALK", "content": "It is ready."}, "Blair", "Alex")
        emit_event(owner, "action", {"type": "TALK", "content": "I was wrong; it needs the date."}, "Blair", "Alex")
        emit_event(owner, "action", {"type": "THINK", "content": "Private speculation."}, "Blair")
        artifact = tmp_path / "revision.txt"
        artifact.write_text("Due Friday.", encoding="utf-8")
        emit_event(owner, "action", {"type": "SAVE_REVISION", "content": artifact.read_text(encoding="utf-8")}, "Blair")
    sequence = deepcopy(run["turns"])
    readings = [{"title": "Turn-taking", "detail": "Casey answered before Blair.", "evidence": ["t1", "t2", "t3"]},
                {"title": "Blair's revision", "detail": "Blair qualified the initial answer.", "evidence": ["t3", "t4"]},
                {"title": "Saved revision", "detail": "The artifact contains a deadline.", "event_evidence": ["t6"]}]
    for finding in readings:
        run["findings"] = [finding]
        validate_result(run)
        report = StudyComponents(run).sources()
        assert 'id="t5"' not in report and "Private speculation" not in report and run["turns"] == sequence
        ids = finding.get("evidence", finding.get("event_evidence"))
        for t in sequence:
            assert (f'id="{t["id"]}"' in report) == (t["id"] in ids)
    assert "Due Friday." in report and "<blockquote" not in report
    assert "SAVE_REVISION" in StudyComponents(run).block("findings")
    run["findings"][0]["event_evidence"] = ["t5"]
    with pytest.raises(ValueError, match="public action"):
        validate_result(run)


def test_joint_discussion_compares_sequence_without_pooling(tmp_path):
    """Editorial contrast of labeled fixture records, not an experiment proving an effect."""
    from tinytroupe.studio import kit, workspace
    from tinytroupe.studio.cross_run import REVIEW, render_cross_run
    from tinytroupe.studio.files import save

    kit.initialize(tmp_path, "custom", None, False)
    objection = ("Casey", "A lost connection could erase the draft.")
    proposal = ("Blair", "I propose a shared draft.")
    def discussion(turns):
        return workspace.start(tmp_path, dict(template="custom", kind="recorded", status="completed",
            question="How did the team revise its proposal?", limitations="Scripted test fixture.",
            population=["Blair", "Casey"], findings=[], turns=[
                dict(id=f"t{n}", round=1, speaker=speaker, text=text) for n, (speaker, text) in enumerate(turns, 1)]))
    a = discussion([objection, proposal, ("Blair", "Let's keep a local copy too.")])
    b = discussion([proposal, objection])
    saved = [workspace.record_path(tmp_path, r["id"]).read_bytes() for r in (a, b)]
    review = dict(headline="An objection preceded a revision in one record", summary="Compare the observed sequence.",
                  limitations="The second recording ends at the objection; a later revision is unknown.",
                  diagnosis="Timing differs.", next_test="Observe a longer window.", source="Scripted test fixtures.",
                  runs={r["id"]: {"note": "Recorded sequence."} for r in (a, b)},
                  themes=[dict(title="Proposal revision", detail="Only the first record contains a subsequent revision.",
                               voices=[dict(run=r["id"], turn=t["id"], excerpt=t["text"])
                                       for r, t in ((a, a["turns"][2]), (b, b["turns"][1]))])])
    save(tmp_path / REVIEW, review)
    report = render_cross_run(tmp_path, offline=True)
    assert "later revision is unknown" in report and f'{a["id"]}--t3' in report and f'{b["id"]}--t2' in report
    assert "Pooled first choices" not in report and "Pooled rating distribution" not in report
    assert [workspace.record_path(tmp_path, r["id"]).read_bytes() for r in (a, b)] == saved
