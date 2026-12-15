"""The project shelf: navigation and creation, never simulation execution."""

from .files import ASSETS, load
from .render import STUDY_LABELS
from .theme import artwork, e, sticker


def render_home(ctx):
    studies = ctx["studies"]
    count = len(studies)
    project_options = "".join(
        f'<option value="{e(p["id"])}"{" selected" if p["id"] == ctx["project"] else ""}>{e(p["title"])}</option>'
        for p in ctx["projects"])
    templates = "".join(f'<option value="{e(t)}">{e(STUDY_LABELS[t])}</option>' for t in load(ASSETS / "templates.json"))
    rows = []
    props = {"focus-group": "bulb-lit", "market-research": "calculation-console",
             "advertising": "typewriter-draft", "custom": "reference-shelf"}
    for s in studies:
        kind = s["label"] or STUDY_LABELS[s["template"]]
        status = "Recorded excerpt" if s["kind"] == "recorded" else (s["status"] or "Planning").capitalize()
        if "current_example_selected" in s:
            status = "Current notebook replay" if s["current_example_selected"] else "Saved selection · not the current replay"
        runs = f'{s["runs"]} run{"s" if s["runs"] != 1 else ""}'
        analysis = (f'<a class="shelf-cross" href="s/{e(s["study"])}/cross-run" '
                    f'aria-label="Cross-run analysis for {e(s["title"])}">Cross-run analysis ↗</a>'
                    if s["runs"] > 1 else "")
        rows.append(f'<li><a class="study-entry" href="s/{e(s["study"])}/">{sticker(props[s["template"]])}<div>'
                    f'<span class="study-label">{e(kind)}</span><h3>{e(s["title"])}</h3>'
                    f'<p>{e(s["question"])}</p></div><div class="entry-meta"><span>{e(status)}</span>'
                    f'<small>{runs}</small></div><span class="arrow" aria-hidden="true">→</span></a>{analysis}</li>')
    shared = "".join(f'<li>{e(name)}</li>' for name in ctx["shared"])
    previous = "".join(f'<li><a href="s/{e(s["study"])}/">{e(s["title"])}</a></li>'
                       for s in ctx.get("previous_example_folders", []))
    archive = (f'<details><summary>Previously installed example folders</summary>'
               f'<p>These local folders and their saved runs are preserved, not additional current examples.</p>'
               f'<ul>{previous}</ul></details>' if previous else "")
    subtitle = "Open a study to explore its question, participants and evidence." if count else "Start with a question. Your studies will live here."
    style = (ASSETS / "studio.css").read_text(encoding="utf-8") + (ASSETS / "home.css").read_text(encoding="utf-8")
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(ctx["title"])} · Studio Home</title><style>{style}</style><script defer src="home.js"></script></head>
<body><main class="home"><header><div class="brand"><img src="{artwork("cast-logo.webp")}" alt="TinyTroupe"><span>Studio Home</span></div>
<details class="projects"><summary>Projects</summary><div class="project-menu">
<form data-action="switch"><label>Switch project<select name="project">{project_options}</select></label><button>Open project</button></form>
<form data-action="create-project"><label>New project<input name="title" required maxlength="100" placeholder="Project name"></label>
<button>Create project</button></form></div></details></header>
<div class="mast home-mast"><div class="mast-copy"><h1>{e(ctx["title"])}</h1><p>{subtitle}</p></div><div class="scene" aria-hidden="true">{sticker("case-open")}</div></div>
<section aria-labelledby="shelf-title"><div class="shelf-head"><h2 id="shelf-title">Studies <small>{count}</small></h2>
<details class="add-study"><summary>New study</summary><form data-action="create-study">
<label>Study name<input name="title" required maxlength="100"></label><label>Starting point<select name="template">{templates}</select></label>
<button>Create study</button></form></details></div>
<ul class="shelf">{"".join(rows)}</ul>{"" if count else '<p class="quiet">No studies yet. Create one here or ask your assistant to start one.</p>'}{archive}</section>
<section class="shared"><h2>Shared resources</h2><p>Keep reusable personas, materials and extractors in this project’s <b>shared/</b> folder.
{"Study memories and chats stay separate." if shared else "No resources added yet."}</p>{f"<ul>{shared}</ul>" if shared else ""}</section>
<p id="home-error" role="alert"></p></main></body></html>'''
