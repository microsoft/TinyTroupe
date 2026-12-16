"""TinyTroupe studio's portable command interface."""

import argparse
import configparser
import json
import os
from pathlib import Path
import signal
import sys

from . import kit, workspace
from .catalog import locate
from .cross_run import render_cross_run
from .examples import general_examples
from .files import ASSETS, inside, load, write
from .render import render
from .recordings import EDITIONS
from .runner import Terminated, effective_limits, execute, replay, studio_settings
from .server import server


def _allowance(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("must be nonnegative")
    return number


def _limit_options(command):
    """Share the per-invocation overrides between preview and execution."""
    command.add_argument("--max-model-calls", type=_allowance, help="Cap uncached model attempts, including retries")
    command.add_argument("--max-output-tokens", type=_allowance, help="Cap requested output tokens, reserved per attempt")


def parser():
    cli = argparse.ArgumentParser(prog="tinytroupe", description="Design, run and inspect TinyTroupe simulation studies.",
                                  epilog="Start: tinytroupe project init my-study. In it: tinytroupe replay; tinytroupe serve.")
    commands = cli.add_subparsers(dest="command", required=True)
    preview = commands.add_parser(
        "preflight", help="Preview effective model routes as JSON, without credentials or network",
        description="Print configured routes and their source as JSON on stdout. No engine import, credentials or network.",
        epilog="Examples: tinytroupe preflight; tinytroupe preflight --config candidate.ini --local-only",
    )
    preview.add_argument("--config", type=Path, help="Override file to overlay on packaged defaults (default: ./config.ini)")
    _limit_options(preview)
    preview.add_argument("--local-only", action="store_true", help="Exit 1 if any enabled route is not loopback Ollama")
    preview.add_argument("--show-destinations", action="store_true", help="Include private hosts, ports and Azure deployments; do not share")
    projects = commands.add_parser("project", help="Initialize or maintain a portable study kit").add_subparsers(
        dest="operation", required=True)
    init = projects.add_parser("init", help="Set up a new study without overwriting existing files")
    init.add_argument("path", type=Path)
    starter = init.add_mutually_exclusive_group()
    starter.add_argument("--template", choices=load(ASSETS / "templates.json"), default="focus-group")
    starter.add_argument("--example", choices=EDITIONS, help="Materialize a specific notebook edition and its study brief")
    init.add_argument("--source", help=f"Optional local TinyTroupe clone or {kit.GITHUB}")
    init.add_argument("--preview", action="store_true", help="List additions and conflicts without writing")
    create = projects.add_parser("create", help="Start a named multi-study project in this repository")
    create.add_argument("name")
    create.add_argument("--source", help="Optional local TinyTroupe clone or official repository for kit updates")
    switch = projects.add_parser("switch", help="Choose the repository's default project Home")
    switch.add_argument("id")
    projects.add_parser("examples", help="Add or select the latest saved notebook editions; preserve local study files and run history")
    home = commands.add_parser("home", help="List project studies, shared resources and Studio navigation paths")
    home.add_argument("--project", help="Project ID (default: enclosing project or repository selection)")
    home.add_argument("--study", help="Return one study's address instead of its project's Home")
    studies = commands.add_parser("study", help="Manage a project's studies").add_subparsers(dest="operation", required=True)
    new = studies.add_parser("create", help="Create a study in the selected project")
    new.add_argument("name")
    new.add_argument("--project", help="Project ID, as listed by home")
    new.add_argument("--template", choices=load(ASSETS / "templates.json"), default="focus-group")
    projects.add_parser("check", help="Show the differences from a linked upstream kit")
    update = projects.add_parser("update", help="Apply a reviewed kit revision")
    update.add_argument("--revision", required=True)
    commands.add_parser("context", help="Read current study, requests, revision, and available canvas blocks as JSON")
    demo = commands.add_parser("replay", help="Open a recorded notebook example without model calls")
    demo.add_argument("--example", choices=EDITIONS, help="Defaults to the project’s matching example, otherwise focus-group")
    run = commands.add_parser("run", help="Execute the project's trusted simulation.py from the project root",
                              description="Print the completed run ID as JSON on stdout; study output goes to stderr. "
                              "Explicit limits always apply and can only tighten enforced [Studio] limits.",
                              epilog="Examples: tinytroupe run --allow-model-calls; "
                              "tinytroupe run --resume RUN_ID --allow-model-calls --max-model-calls 12")
    run.add_argument("--allow-model-calls", action="store_true", required=True)
    run.add_argument("--local-only", action="store_true", help="Refuse nonlocal model routes at dispatch")
    _limit_options(run)
    run.add_argument("--checkpoint", metavar="SHA256", help="With --resume, explicitly use this retained checkpoint instead of the latest")
    origin = run.add_mutually_exclusive_group()
    origin.add_argument("--request", help="Run a pending follow-up from its selected parent turn")
    origin.add_argument("--resume", metavar="RUN_ID", help="Continue an interrupted study from its private checkpoint in a new run")
    select = commands.add_parser("select", help="Select a saved run")
    select.add_argument("id")
    compose = commands.add_parser("compose", help="Select and order standard canvas blocks")
    compose.add_argument("blocks", metavar="BLOCK[+BLOCK]", nargs="+",
                         help="One row per argument; join blocks with + to share a row. Choices: " + ", ".join(workspace.BLOCKS))
    answer = commands.add_parser("answer", help="Answer a saved canvas request without running a simulation")
    answer.add_argument("id")
    answer.add_argument("text")
    for mutation in (select, compose, answer):
        mutation.add_argument("--revision", required=True, type=int, help="Revision returned by context")
    serve = commands.add_parser("serve", help="Print a local canvas URL; keep running until interrupted")
    serve.add_argument("--port", type=int, default=0)
    commands.add_parser("copilot-bridge", help="Session-owned studio transport (started by the Copilot extension)")
    commands.add_parser("claude-channel", help="Run the optional Claude Code channel over MCP stdio")
    export = commands.add_parser("export", help="Write a standalone study report")
    export.add_argument("--cross-run", action="store_true", help="Export joint findings and run diagnostics together")
    return cli


def dispatch(args):
    if args.command == "preflight":
        from tinytroupe.model_profiles import ModelProfiles, read_model_config

        config_file = args.config
        if config_file is None:
            catalog, pid, sid = locate(Path.cwd(), allow_empty=True)
            root = catalog.study(pid, sid) if sid else Path.cwd()
            project = inside(root, "config.ini") if sid else root / "config.ini"
            config_file = project if project.exists() else None
        try:
            config, overrides = read_model_config(config_file)
            preview = ModelProfiles(config).preview(overrides, local_only=args.local_only, show_destinations=args.show_destinations)
            preview["studio"] = studio_settings(config)
            limits = effective_limits(preview["studio"], args.max_model_calls, args.max_output_tokens)
            preview["effective_limits"] = limits
            if any(value is not None for value in limits.values()):
                for route in preview["routes"]:
                    if route["status"] != "configured":
                        continue
                    if route["provider"] not in {"openai", "azure", "openrouter", "ollama"}:
                        route["reason"] = "Internal attempts cannot be bounded for this transport."
                    elif route["operation"] == "image_generation" and limits["max_output_tokens"] is not None:
                        route["reason"] = "Image generation cannot reserve output tokens."
                    else:
                        continue
                    route["status"] = "blocked"
                    preview["ok"] = False
            return preview
        except configparser.Error:
            raise ValueError("Invalid INI configuration; check section names and setting syntax.") from None
    if args.command == "project" and args.operation == "init":
        return kit.initialize(args.path.resolve(), args.template, args.source, args.preview, example=args.example)
    here = Path.cwd()
    creating = args.command == "project" and args.operation in ("create", "examples")
    catalog, pid, sid = locate(here, allow_empty=creating)
    if creating:
        return general_examples(catalog) if args.operation == "examples" else catalog.create_project(args.name, source=args.source)
    if args.command == "home":
        target = args.project or pid
        return catalog.address(target, args.study) if args.study else catalog.home(target)
    if args.command == "study":
        return catalog.create_study(args.project or pid, args.name, args.template)
    if args.command == "project" and args.operation == "switch":
        return catalog.switch(args.id)
    root = catalog.study(pid, sid) if sid else catalog.project(pid)
    if args.command == "serve":
        with server(here, args.port) as http:
            print(f"http://127.0.0.1:{http.server_port}/", flush=True)
            http.serve_forever()
        return
    if args.command in {"copilot-bridge", "claude-channel"}:
        if here not in (root, catalog.repo):
            raise ValueError("Open the Studio repository, project or study directory.")
        if args.command == "copilot-bridge":
            from .chat import copilot_stdio
            copilot_stdio(here)
        else:
            try:
                from .claude_channel import serve
            except ModuleNotFoundError as exc:
                if exc.name != "mcp":
                    raise
                raise ValueError("Install TinyTroupe with the 'claude-channel' extra first.") from exc
            serve(here)
        return
    if args.command == "project":
        return kit.update(root, getattr(args, "revision", None))
    if not sid:
        raise ValueError("Choose a study with 'tinytroupe home', then run this command in its directory.")
    if args.command == "context":
        return workspace.context(root)
    if args.command == "replay":
        return {"recorded_run": replay(root, args.example)["id"]}
    if args.command == "run":
        os.chdir(root)
        sys.path.insert(0, str(root))
        return {"run": execute(root, args.request, resume=args.resume, checkpoint_id=args.checkpoint, local_only=args.local_only,
                               max_calls=args.max_model_calls, max_output_tokens=args.max_output_tokens)["id"]}
    if args.command == "compose":
        workspace.compose(root, [row.split("+") for row in args.blocks], args.revision)
    elif args.command == "answer":
        workspace.answer(root, args.id, args.text, args.revision)
    elif args.command == "select":
        workspace.select(root, args.id, args.revision)
    elif args.command == "export":
        if args.cross_run:
            dest = inside(root, "outputs/cross-run/report.html")
            write(dest, render_cross_run(root, offline=True).encode())
            return {"report": str(dest)}
        ctx = workspace.context(root)
        if not ctx["run"]:
            raise ValueError("Run or replay a study before exporting it.")
        dest = inside(root, f"outputs/{ctx['active']}/report.html")
        write(dest, render(ctx, interactive=False).encode())
        return {"report": str(dest)}
    return {"revision": workspace.context(root)["revision"]}


def _run_process():
    """Reserve a private result descriptor until process exit, including atexit handlers."""
    def terminate(signum, frame):
        raise Terminated()

    signal.signal(signal.SIGTERM, terminate)
    sys.stdout.flush()
    result = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    return result


def main():
    args = parser().parse_args()
    output = _run_process() if args.command == "run" else sys.stdout
    try:
        result = dispatch(args)
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, indent=2), file=output)
            if args.command == "preflight" and not result["ok"]:
                return 1
    except (ValueError, OSError, configparser.Error) as exc:
        print(f"tinytroupe: {exc}", file=sys.stderr)
        return 1
    except Terminated:
        print("tinytroupe: run terminated; inspect the saved record before resuming.", file=sys.stderr)
        return 143
    except SystemExit as exc:
        print("tinytroupe: study exited before completion.", file=sys.stderr)
        return exc.code if isinstance(exc.code, int) and 0 < exc.code < 256 else 1
    except KeyboardInterrupt:
        return 130
    finally:
        if args.command == "run":
            output.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
