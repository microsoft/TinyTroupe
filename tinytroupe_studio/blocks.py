"""Study content blocks. Each renders a fragment, independent of the page layout."""

from tinytroupe.events import is_public_action, is_speech

from .distribution import choice_coverage, pending_control, rating_comparison
from .overview import highlight, spread, voice
from .source_checks import annotated_text, check_notes, checks_for
from .theme import e, sticker


def interview_exchanges(run, interactive):
    """Pair published interviewer questions with excerpts of attributed spoken answers."""
    items = [highlight(pair["question"], f'Interviewer · {pair["source"]}',
                       voice(run, pair["turn"], pair["excerpt"], f"exchange-{i}"))
             for i, pair in enumerate(run["exchanges"])]
    return spread(items, title="From the interview")


def excerpt_html(text, phrases):
    """Emphasize exact phrases in reading order without modifying the quoted text."""
    if not isinstance(phrases, list):
        raise ValueError("Excerpt emphasis must be a list of phrases.")
    parts = []
    start = 0
    for phrase in phrases:
        offset = text.find(phrase, start) if isinstance(phrase, str) and phrase.strip() else -1
        if offset < 0:
            raise ValueError("Each emphasis phrase must occur verbatim in the excerpt, in reading order.")
        parts.extend((e(text[start:offset]), f"<strong>{e(phrase)}</strong>"))
        start = offset + len(phrase)
    return "".join(parts) + e(text[start:])


def _brief_details(item, anchor, label, css=""):
    return (f'<details id="{anchor}" class="{css}"><summary>{label}</summary>'
            f'<p class="brief">{e(item["brief"])}</p><small>{e(item["brief_source"])}</small></details>')


def findings(run, interactive):
    turns = {t["id"]: t for t in run["turns"] if is_speech(t)}
    actions = {t["id"]: t for t in run["turns"] if is_public_action(t)}
    sample = run.get("sample", {})
    outcomes = {}
    for member in sample.get("members", []):
        if member["name"] in outcomes:
            raise ValueError("Sample member names must be unique to attribute outcomes to speakers.")
        outcomes[member["name"]] = member.get("outcome")

    def citation(tid, show_id=False):
        speaker = turns[tid]["speaker"]
        suffix = f" · {e(tid)}" if show_id else ""
        link = f'<a href="#{e(tid)}">{e(speaker)}{suffix} <span aria-hidden="true">↗</span></a>'
        outcome = outcomes.get(speaker)
        if outcome is None or not str(outcome).strip():
            return link
        label = e(sample.get("outcome_label", "Recorded outcome"))
        return (f'<span class="insight-citation">{link} '
                f'<span class="citation-outcome">{label}: <b>{e(outcome)}</b></span></span>')

    ideas = []
    checked_titles = {f["title"] for _, f in checks_for(run, "draft")} if run.get("draft") else set()
    for index, finding in enumerate(run["findings"], 1):
        refs = [citation(t, show_id=True)
                for t in finding.get("evidence", []) if t in turns and t not in finding.get("excerpts", {})]
        for tid in finding.get("event_evidence", []):
            if tid not in actions:
                raise ValueError("Action evidence must reference a recorded public action.")
            action = actions[tid]
            refs.append(f'<a href="#{e(tid)}">{e(action["speaker"])} · {e(action["type"])} · {e(tid)} ↗</a>')
        excerpts = []
        emphasis = finding.get("excerpt_emphasis", {})
        if not isinstance(emphasis, dict) or emphasis.keys() - finding.get("excerpts", {}).keys():
            raise ValueError("Excerpt emphasis must refer to this finding’s quoted excerpts.")
        for tid, text in finding.get("excerpts", {}).items():
            if tid not in finding.get("evidence", []) or tid not in turns or not text or text not in turns[tid]["text"]:
                raise ValueError("Finding excerpt must occur verbatim in a cited spoken turn.")
            quote = excerpt_html(text, emphasis.get(tid, []))
            excerpts.append(f'<figure><blockquote>“{quote}”</blockquote><figcaption>{citation(tid)}</figcaption></figure>')
        voices = f'<div class="insight-voices">{"".join(excerpts)}</div>' if excerpts else ""
        probe = (f'<p class="insight-probe"><b>Question to test</b> {e(finding["next_question"])}</p>'
                 if finding.get("next_question") else "")
        evidence = " ".join(refs) or ("" if voices else "No linked evidence.")
        brief = (_brief_details(run["draft"], f"finding-brief-{index}", "Compare with the original brief")
                 if finding["title"] in checked_titles else "")
        ideas.append(f'<article class="idea"><div><h3>{e(finding["title"])}</h3>'
                     f'<p>{e(finding["detail"])}</p>{brief}{voices}{probe}<div class="evidence">{evidence}</div></div></article>')
    bulb = sticker("bulb-lit" if ideas else "bulb-unlit")
    intro = ("<p>These are selected contrasts in simulated speech, not counts of how often a theme occurred. "
             "The follow-up questions are suggestions, not study results.</p>"
             if any(f.get("excerpts") for f in run["findings"]) else "")
    if any(any(f.get("excerpt_emphasis", {}).values()) for f in run["findings"]):
        intro += '<p class="note">Bold in quotations is editorial emphasis.</p>'
    return f'<h2 class="illustrated">{bulb}Insights</h2>{intro}' + ("".join(ideas) or "<p>No findings extracted yet.</p>")


def cast(run, interactive):
    return '<h2>The cast</h2><ul class="cast">' + "".join(f"<li>{e(p)}</li>" for p in run["population"]) + "</ul>"


def comparison(run, interactive):
    groups = run.get("comparison", {})
    if not groups:
        return "<h2>Comparison</h2><p>No comparable responses yet.</p>"
    if "rating_control" in run and not pending_control(run):
        return rating_comparison(run)
    options = dict.fromkeys(option for group in groups.values() for option in group)
    def cell(group, choice, index):
        count = group.get(choice)
        total = sum(group.values())
        if count is None or not total:
            return f'<td>{e(count if count is not None else "—")}</td>'
        return (f'<td>{e(count)} <small>({count / total:.0%})</small>'
                f'<div class="survey-track series-{index % 2}" aria-hidden="true">'
                f'<i style="width:{100 * count / total:.5f}%"></i></div></td>')

    rows = "".join(f"<tr><th>{e(k)}</th>" + "".join(cell(group, k, i) for i, group in enumerate(groups.values()))
                   + "</tr>" for k in options)
    coverage = []
    for group, n in run.get("denominators", {}).items():
        if (run.get("rating_scale") or run.get("rating_control")) and group in groups:
            choice_coverage(run, group, groups[group])
        known = n.get("answered") is not None and n.get("asked") is not None
        coverage.append(f"{e(group)}: " + (f"{e(n['answered'])} of {e(n['asked'])} answered" if known else
                                           "response coverage unknown"))
    ns = " · ".join(coverage)
    summary = f'<p>{e(run["comparison_summary"])}</p>' if run.get("comparison_summary") else ""
    if pending_control(run):
        summary += '<p>Comparison incomplete: counts for both groups were not recorded.</p>'
    table = (f'<table class="survey-chart">'
            f'<caption>{e(run.get("comparison_caption", "Number of responses per choice"))}</caption><tr><th>Choice</th>' +
            "".join(f"<th>{e(k)}</th>" for k in groups) + f"</tr>{rows}</table><p>{ns}</p>")
    heading = f'<h2>{e(run.get("comparison_title", "Comparison"))}</h2>'
    return heading + summary + table


def creative_lineup(run, interactive):
    creatives = []
    for i, (key, copy) in enumerate(run.get("stimuli", {}).items()):
        title, _, rest = copy.partition("\n")
        label = run.get("choice_labels", {}).get(key, f"Ad {key}")
        copy_html = (f'<details id="creative-{i}"><summary>Read original copy</summary><p>{e(rest)}</p></details>'
                     if rest.strip() else "")
        creatives.append(f'<article class="creative shade-{i % 4}"><span class="creative-label">{e(label)}</span>'
                         f'<h3>{e(title)}</h3>{copy_html}</article>')
    return '<h2>The creative lineup</h2>' + (f'<div class="creative-grid">{"".join(creatives)}</div>'
                                            if creatives else '<p>No creatives recorded yet.</p>')


def stimuli(run, interactive):
    return "<h2>Materials shown</h2>" + ("".join(f"<article><h3>{e(k)}</h3><p>{e(v)}</p></article>"
            for k, v in run.get("stimuli", {}).items()) or "<p>No stimuli recorded yet.</p>")


def _fit_matrix(data):
    """Keep every recorded check, including repeats, separate from untested pairs."""
    checks = data["verdicts"]
    cells = {}
    for i, check in enumerate(checks):
        score = check["score"]
        link = (f'<a class="fit-score" href="#check-body-{i}" aria-label="{e(check["person"])}, '
                f'{e(check["rubric"])} expectations, {e(score)} out of 1: read verdict"><b>{e(score)}</b>'
                f'<span class="fit-track" aria-hidden="true"><i style="width:{100 * float(score):.4f}%"></i></span></a>')
        cells.setdefault((check["person"], check["rubric"]), []).append(link)
    heads = "".join(f'<th scope="col">{e(r)}</th>' for r in data["rubrics"])
    rows = []
    for person in data["profiles"]:
        scores = "".join('<td>' + "".join(cells.get((person, r), ['<span class="untested">Not tested</span>']))
                         + '</td>' for r in data["rubrics"])
        settings = {c["includes_profile"] for c in checks if c["person"] == person}
        context = {frozenset([True]): "Profile shown", frozenset([False]): "Profile withheld"}
        hint = context.get(frozenset(settings))
        note = f'<small>{hint}</small>' if hint else ""
        rows.append(f'<tr><th scope="row">{e(person)}{note}</th>{scores}</tr>')
    return (f'<div class="fit-table-scroll"><table class="fit-matrix"><caption>Fit to each brief · scored out of 1</caption>'
            f'<thead><tr><th scope="col">Persona</th>{heads}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')


def _fit_overview(run, data):
    """Lead with a same-person contrast when two distinct briefs were checked on equal terms."""
    by_person = {}
    for v in data["verdicts"]:
        by_person.setdefault((v["person"], v["includes_profile"]), []).append(v)
    title = "Fit to the brief"
    text = "A higher score means closer agreement with the stated expectations, not a more realistic person."
    quote = ""
    for (person, _), checks in by_person.items():
        if len(checks) != 2 or checks[0]["rubric"] == checks[1]["rubric"]:
            continue
        first, second = checks
        title = "Same persona, two briefs"
        text = (f'{e(person)} scored <strong>{e(first["score"])} against the '
                f'{e(first["rubric"])} brief</strong> and <strong>{e(second["score"])} against the '
                f'{e(second["rubric"])} brief</strong>. The score measures fit to the brief, not realism.')
        excerpt = next((t for t in reversed(run["turns"]) if t["speaker"] == person and is_speech(t)), None)
        if excerpt:
            quote = (f'<figure class="fit-voice"><blockquote>“{e(excerpt["text"])}”</blockquote>'
                     f'<figcaption>{e(person)} · simulated interview<br>'
                     f'<small>{e(excerpt.get("source", ""))}</small></figcaption></figure>')
        break
    return (f'<h2>{title}</h2><p class="fit-takeaway">{text}</p><div class="fit-overview">'
            f'{_fit_matrix(data)}{quote}</div>')


def validation(run, interactive):
    """Show comparable results before the verbatim rubrics, reasons and profiles."""
    data = run.get("validation")
    if not data or not data["verdicts"]:
        return "<h2>Persona checks</h2><p>No validation results recorded.</p>"
    rows = []
    for i, v in enumerate(data["verdicts"]):
        name, rubric = e(v["person"]), e(v["rubric"])
        setting = "included" if v["includes_profile"] else "not included"
        rows.append(f'<details class="check-row" id="check-{i}"><summary>{name} · {rubric} expectations'
                    f' <strong>{e(v["score"])} / 1</strong></summary><div class="check-columns" id="check-body-{i}">'
                    f'<div><h4>Expectations used</h4><p class="brief">{e(data["rubrics"][v["rubric"]])}</p></div>'
                    f'<div><h4>Validator’s explanation</h4><p>{e(v["reason"])}</p>'
                    f'<small>Persona specification {setting} in the check · {e(v["source"])}</small></div></div></details>')
    profiles = []
    for i, (name, profile) in enumerate(data["profiles"].items()):
        profiles.append(f'<details class="profile-note" id="profile-{i}"><summary>{e(name)}</summary>'
                        f'<h3>Creation brief</h3><p>{e(profile["setting"])} {e(profile["brief"])}</p>'
                        f'<h3>Generated profile</h3><p>{e(profile["bio"])}</p><small>{e(profile["source"])}</small></details>')
    return (_fit_overview(run, data) + '<h3 class="subhead">Behind the scores</h3>' + "".join(rows)
            + '<h3 class="subhead">Creation briefs and profiles</h3>' + "".join(profiles))


def draft(run, interactive):
    """Keep a generated artifact distinct from the material that informed it."""
    item = run.get("draft")
    if not item:
        return "<h2>Draft</h2><p>No extracted draft recorded.</p>"
    checks = checks_for(run, "draft")
    inline = _brief_details(item, "inline-original-brief", "Check against the brief", "inline-brief")
    original = _brief_details(item, "original-brief", "Read the original brief")
    return (f'<div class="draft-spread"><article class="draft-sheet"><h2>{e(item["title"])}</h2>{inline}'
            f'<p>{annotated_text(item["text"], checks)}</p>'
            f'<details class="draft-origin"><summary>Draft source</summary><small>{e(item["source"])}</small></details></article>'
            f'<aside class="draft-brief"><div class="brief-reference"><h3>Source brief</h3><p>{e(item["brief_summary"])}</p>'
            f'{original}</div>'
            f'{check_notes(run, "draft", checks)}</aside></div>')


def concepts(run, interactive):
    """Lay out proposed workflows and trade-offs in source order, not rank order."""
    book = run["concepts"]
    lead = book.get("lead")
    opening = (f'<div class="concept-lead"><h2>{e(lead["title"])}</h2><div><p>{e(lead["text"])}</p>'
               f'<small>{e(lead["source"])}</small></div></div>' if lead else "")
    entries = []
    for n, item in enumerate(book["items"], 1):
        source = item.get("original")
        wording = (f'<details class="concept-source" id="concept-source-{n}"><summary>Read source wording'
                   f'<span class="sr-only"> for {e(item["title"])}</span></summary>'
                   f'<div><h4>{e(source["title"])}</h4><p>{e(source["workflow"])}</p>'
                   f'<p><b>Trade-off:</b> {e(source["tradeoff"])}</p></div></details>' if source else "")
        entries.append(f'<li id="concept-{n}"><article><div class="concept-name">'
                       f'<span aria-hidden="true">{n:02}</span><h3>{e(item["title"])}</h3></div>'
                       f'<dl><div><dt>Proposed workflow</dt><dd>{e(item["workflow"])}</dd></div>'
                       f'<div><dt>Trade-off</dt><dd>{e(item["tradeoff"])}</dd></div></dl>{wording}</article></li>')
    return (opening + f'<div class="concept-intro"><h2>{e(book["title"])}</h2><p>{e(book["summary"])}</p>'
            f'<small>{e(book["source"])}</small></div><ol class="concept-list">{"".join(entries)}</ol>')
