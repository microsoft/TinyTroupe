"""Read a study across its saved runs, without selecting or starting a run."""

from collections import defaultdict

from tinytroupe.events import is_speech

from .blocks import excerpt_html
from .components import reading_band, report_header, stylesheet
from .cross_sections import diagnostic_sections, sampling, source_blocks
from .cross_totals import pooled_results
from .files import ASSETS, inside, load
from .model_settings import PROVIDERS
from .overview import highlight, spread, voice
from .theme import e, sticker
from .transcript import render_event
from .workspace import block_rows, report_record, transaction


JOINT = "cross-run"
DEBUG = "cross-run-debug"
REVIEW = "outputs/cross-run/analysis.json"


def _records(root):
    """Take a consistent, study-scoped snapshot; never read interview history."""
    with transaction(root) as state:
        if len(state["runs"]) < 2:
            raise ValueError("Cross-run analysis needs at least two saved runs.")
        runs = {}
        templates = load(ASSETS / "templates.json")
        for n, rid in enumerate(state["runs"], 1):
            run = report_record(root, rid)
            if run["id"] != rid:
                raise ValueError("Saved run identity does not match its folder.")
            supplement = inside(root, f"outputs/{rid}/model-settings.json")
            meta = run.get("model_settings") or (load(supplement) if supplement.is_file() else {})
            rows = block_rows(state["blocks"] or run.get("default_blocks") or templates[run["template"]]["blocks"])
            runs[rid] = {**run, "number": n, "model_settings": meta, "visible": {b for row in rows for b in row},
                         "identity": run.get("model") or meta.get("model") or
                         ("No model used" if meta.get("model_free") else "Model not recorded")}
    return runs


def _label(run):
    return f'Run {run["number"]} · {run["identity"]}'


def _read_review(root, runs):
    path = inside(root, REVIEW)
    if not path.is_file():
        return None
    review = load(path)
    sources = review.get("runs") if isinstance(review, dict) else None
    if not isinstance(sources, dict) or len(sources) < 2 or not sources.keys() <= runs.keys():
        raise ValueError(f"{REVIEW}: identify at least two saved runs by their full IDs.")
    if any(runs[rid]["status"] == "running" for rid in sources):
        raise ValueError("Review finished or interrupted records, not changing live evidence.")
    for key in ("headline", "summary", "limitations", "diagnosis", "next_test", "source"):
        if not isinstance(review.get(key), str) or not review[key].strip():
            raise ValueError(f"{REVIEW}: missing {key}.")
    if not isinstance(review.get("themes"), list) or not review["themes"]:
        raise ValueError(f"{REVIEW}: supply at least one joint theme.")
    measure = review.get("measure")
    if measure is not None and (not isinstance(measure, dict) or
            not all(isinstance(measure.get(k), str) and measure[k].strip() for k in ("label", "rule"))):
        raise ValueError(f"{REVIEW}: name the measure and its denominator rule.")
    for rid, entry in sources.items():
        if not isinstance(entry, dict) or not isinstance(entry.get("note"), str):
            raise ValueError(f"{REVIEW}: each reviewed run needs a diagnostic note.")
        if measure and entry.get("result") is not None:
            result = entry["result"]
            if not (isinstance(result, list) and len(result) == 2 and all(type(i) is int for i in result)
                    and 0 <= result[0] <= result[1] and result[1] > 0):
                raise ValueError("Use [valid, assessed] with a positive denominator, or omit the measurement.")
    return review


def _reviewed_joint(review, runs):
    sources, sections = {}, []
    spoken = {rid: {t["id"]: t for t in runs[rid].get("turns", []) if is_speech(t)}
              for rid in review["runs"]}
    for theme in review["themes"]:
        if not isinstance(theme, dict) or not all(isinstance(theme.get(k), str) for k in ("title", "detail")):
            raise ValueError(f"{REVIEW}: each theme needs a title and detail.")
        voices = []
        refs = theme.get("voices", [])
        if not isinstance(refs, list) or not all(isinstance(ref, dict) for ref in refs):
            raise ValueError(f"{REVIEW}: voices must be a list of run-scoped citations.")
        for ref in refs:
            rid, tid, quote = ref.get("run"), ref.get("turn"), ref.get("excerpt")
            turn = spoken.get(rid, {}).get(tid)
            if not turn or not isinstance(quote, str) or not quote.strip() or quote not in turn["text"]:
                raise ValueError("Cross-run excerpts must occur verbatim in a reviewed run’s public spoken turn.")
            run = runs[rid]
            anchor = f'{rid}--{tid}'
            sample = run.get("sample", {})
            choices = [m.get("outcome") for m in sample.get("members", []) if m["name"] == turn["speaker"]]
            outcome = (f' <span class="citation-outcome">{e(sample.get("outcome_label", "Recorded outcome"))}: '
                       f'<b>{e(choices[0])}</b></span>' if len(choices) == 1 and choices[0] not in (None, "") else "")
            voices.append(f'<figure><blockquote>“{excerpt_html(quote, ref.get("emphasis", []))}”</blockquote>'
                          f'<figcaption><a href="#{e(anchor)}">{e(turn["speaker"])} · {e(_label(run))} ↗</a>'
                          f'{outcome}</figcaption></figure>')
            sources[anchor] = (f'<div class="cross-source"><small>{e(_label(run))} · {e(rid)}</small>'
                               + render_event(turn, scope=rid) + '</div>')
        sections.append(f'<article class="cross-theme"><h3>{e(theme["title"])}</h3><p>{e(theme["detail"])}</p>'
                        f'<div class="insight-voices">{"".join(voices)}</div></article>')
    evidence = ('<details class="cross-sources"><summary>Read the cited public turns</summary>'
                + "".join(sources.values()) + '</details>') if sources else ""
    return '<h2>Insights across runs</h2>' + "".join(sections) + evidence


def _recorded_joint(runs):
    """Group identical published observations, not votes or independently replicated effects."""
    findings = defaultdict(list)
    for r in runs.values():
        for finding in r.get("findings", []) if "findings" in r["visible"] else []:
            key = (finding["title"], finding["detail"])
            if r["number"] not in findings[key]:
                findings[key].append(r["number"])
    parts = []
    for (title, detail), numbers in sorted(findings.items(), key=lambda item: -len(item[1])):
        byline = ", ".join(str(n) for n in numbers)
        parts.append(f'<article class="cross-theme"><h3>{e(title)}</h3><p>{e(detail)}</p>'
                     f'<small>Published in {"runs" if len(numbers) > 1 else "run"} {byline}</small></article>')
    if not parts:
        return ""
    return ('<h2>Findings across the records</h2><p>Identical published findings are shown once with their '
            'source runs. These are the individual reports’ readings, not an independently reviewed synthesis.</p>'
            + "".join(parts)
            + '<p class="note">For a thematic synthesis, ask your assistant to review these runs together. '
            'Opening this view never starts a model call.</p>')


def _joint_sections(runs, review, offline):
    included = set()
    pooled = pooled_results(runs, review, included=included)
    originals = source_blocks(runs, ("ranking", "comparison"), exclude=included)
    if review:
        runs = {rid: r for rid, r in runs.items() if rid in review["runs"]}
    overview = (f'<div class="study-takeaway"><h2>{e(review["headline"])}</h2><p>{e(review["summary"])}</p></div>' if review else
                '<h2>The study across runs</h2><p>Read results on their original scales. Repeated records '
                'of one source are not independent evidence.</p>')
    results = (pooled + ('<p>Run-specific results. These measures or materials have not been established '
                         'as comparable for pooling.</p>' + originals if originals else '')
               + source_blocks(runs, ("exchanges", "rank-comparison", "validation", "draft", "concepts")))
    overview = results + overview if pooled else overview + results
    population = sampling(runs, (review or {}).get("sampling_note"))
    materials = source_blocks(runs, ("creatives", "stimuli"))
    insights = _reviewed_joint(review, runs) if review else _recorded_joint(runs)
    limit = 1 if results else 3
    def more(section):
        target = f'{JOINT}-{section.lower()}'
        text = f'Explore {section.lower()} →'
        return (f'<label for="read-{target}">{text}</label>' if offline else f'<a href="#{target}">{text}</a>')
    items = []
    if review:
        represented = set()
        for theme in review["themes"][:limit]:
            refs = theme.get("voices", [])
            ref = next((v for v in refs if v["run"] not in represented), refs[0] if refs else None)
            example = ""
            if ref:
                r = runs[ref["run"]]
                example = voice(r, ref["turn"], ref["excerpt"], len(items), byline=_label(r))
                represented.add(ref["run"])
            items.append(highlight(theme["title"], theme.get("overview", theme["detail"]), example))
    elif insights:
        seen = set()
        for r in runs.values():
            if "findings" not in r["visible"]:
                continue
            for f in r["findings"]:
                if (f["title"], f["detail"]) not in seen:
                    seen.add((f["title"], f["detail"]))
                    items.append(highlight(f'{f["title"]} · Run {r["number"]}', f["detail"]))
                    break
            if len(items) == limit:
                break
    overview += spread(items, more("Insights") if insights else "",
                       title="Findings in focus" if review else "From the individual reports")
    if population and (review or {}).get("sampling_note"):
        overview += (f'<aside class="overview-sample"><strong>Who took part</strong>'
                     f'<span>{e(review["sampling_note"])}</span>{more("Sampling")}</aside>')
    if review:
        overview += f'<aside class="limits"><b>Scope</b> {e(review["limitations"])}</aside>'
    if not insights and not offline:
        for r in runs.values():
            if "conversation" in r["visible"]:
                spoken = [t for t in r["turns"] if is_speech(t)]
                if spoken:
                    insights += (f'<details><summary>{e(_label(r))} · {len(spoken)} public turns</summary>' +
                                 "".join(render_event(t, scope=r["id"]) for t in spoken) + '</details>')
    return {key: value for key, value in (("Overview", overview), ("Sampling", population),
            ("Materials", materials), ("Insights", insights)) if value}


def _reader(route, label, pages):
    """Native radio controls keep both the switch and the sections usable in a script-free export."""
    items = []
    for i, (name, content) in enumerate(pages.items()):
        pid = f"{route}-{name.lower()}"
        items.append(f'<input class="reader-choice" type="radio" name="{route}-section" id="read-{pid}" '
                     f'aria-controls="{pid}"{" checked" if not i else ""}><label for="read-{pid}">{name}</label>'
                     f'<section class="cross-pane" id="{pid}" aria-label="{name}">{content}</section>')
    return (f'<div class="cross-perspective" id="{route}" aria-label="{label}">'
            f'<div class="cross-sections" role="group" aria-label="{label} sections">{"".join(items)}</div></div>')


def render_cross_run(root, perspective=JOINT, *, offline=False):
    """Render either live route, or both perspectives in a standalone export."""
    runs = _records(root)
    review = _read_review(root, runs)
    count, reviewed = len(runs), len(review["runs"]) if review else 0
    questions = {r["question"] for r in runs.values()}
    title = next(iter(questions)) if len(questions) == 1 else "Studies with different research questions"
    style = stylesheet() + (ASSETS / "cross-run.css").read_text(encoding="utf-8")
    header = report_header("Cross-run report" if offline else "Back to study", href="" if offline else "./",
                           utility=f'<span class="source-count">{count} source runs</span>')
    conditions = []
    for r in runs.values():
        meta = r["model_settings"]
        backend = r.get("backend") or meta.get("backend") or "Backend not recorded"
        backend = PROVIDERS.get(backend, backend)
        params = meta.get("parameters", {})
        setting = ", ".join(f'{label}: {params[k]}' for k, label in
                            (("reasoning_effort", "reasoning"), ("num_ctx", "context"), ("temperature", "temperature"))
                            if params.get(k) is not None)
        conditions.append(f'<div><dt>Run {r["number"]}</dt><dd>{e(r["identity"])}</dd>'
                          f'<small>{e(backend)}{f" · {e(setting)}" if setting else ""}</small></div>')
    scope = (f'Editorial review covers {reviewed} of {count} runs. The remaining runs appear in diagnostics, '
             'and contribute compatible ballots to the pool, but are not in the editorial synthesis.'
             if review and reviewed != count else "")
    if len(questions) > 1:
        scope += " The saved questions differ; check each run’s wording before comparing results."
    for run in runs.values():
        if run.get("evidence_issues"):
            scope += f' Run {run["number"]}: ' + " ".join(run["evidence_issues"])
    modes = ((JOINT, "Joint findings"), (DEBUG, "Run diagnostics"))
    band = reading_band(modes, perspective)
    joint = _reader(JOINT, "Joint findings", _joint_sections(runs, review, offline))
    diagnostics = _reader(DEBUG, "Run diagnostics", diagnostic_sections(runs, review))
    script = '' if offline else '<script defer src="cross-run.js"></script>'
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>Cross-run analysis · {e(title)} · TinyTroupe</title><style>{style}</style>{script}<main class="cross-reader">'
            f'{header}<div class="report-cover">'
            f'<div class="mast cross-mast"><div class="mast-copy"><h1>{e(title)}</h1>'
            f'<p class="joint-copy">Joint findings from {reviewed or count} saved runs.</p>'
            f'<p class="diagnostic-copy">Run diagnostics · Compare the evidence, realism and execution of {count} runs.</p><div class="run-meta">'
            f'<strong class="cross-seal">Cross-run analysis</strong><small>Saved evidence · no new simulation</small>'
            f'<details class="run-settings" id="source-settings"><summary>Source models and settings</summary>'
            f'<dl class="model-spec">{"".join(conditions)}</dl></details>'
            f'</div></div><div class="scene joint-copy" aria-hidden="true">{sticker("presenter-comparing")}</div>'
            f'<div class="scene diagnostic-copy" aria-hidden="true">{sticker("investigator-looking")}</div>'
            f'</div>{band}</div>'
            f'{f"<p class=limits>{e(scope.strip())}</p>" if scope else ""}{joint}{diagnostics}'
            f'<footer>{e(review["source"] if review else "Source: published run records in this study.")}</footer></main></html>')
