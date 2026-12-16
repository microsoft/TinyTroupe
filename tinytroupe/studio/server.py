"""Loopback-only canvas. Only a session-owned URL can forward a saved question."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re

from .catalog import ID, locate
from .cross_run import DEBUG, JOINT, render_cross_run
from .files import ASSETS, load
from .home import render_home
from .interviews import configuration, erase_chat, recover_interviews, send_turn
from .render import render
from .workspace import Conflict, context, delivery, record_path, save_request, select, transaction


def server(root, port=0, link=None):
    prefix = link.prefix if link else "/"
    catalog, initial_project, initial_study = locate(root)

    class Handler(BaseHTTPRequestHandler):
        def log_request(self, *args):
            if not link:  # Never log a session capability URL.
                super().log_request(*args)

        def send(self, status, content, mime="application/json"):
            raw = content.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'self'; "
                             "style-src 'unsafe-inline'; img-src data:; connect-src 'self'; form-action 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(raw)

        def valid_host(self):
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def route(self):
            if not self.path.startswith(prefix):
                raise LookupError
            path = self.path[len(prefix):]
            if match := re.fullmatch(rf"p/({ID})/(?:s/({ID})/)?([a-z.-]*)", path):
                pid, sid, action = match.groups()
                return pid, sid, action
            if not re.fullmatch("[a-z.-]*", path):
                raise LookupError
            return initial_project, initial_study, path

        def handle_request(self, method):
            if not self.valid_host():
                return self.send(403, '{"error":"Invalid host"}')
            try:
                pid, sid, action = self.route()
                if not sid and self.path == prefix and method == "GET":
                    pid = catalog.selected() if root == catalog.repo else pid
                    self.send_response(302)
                    self.send_header("Location", prefix + catalog.address(pid)["route"])
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    return
                target = catalog.study(pid, sid) if sid else catalog.project(pid)
                if method == "POST":
                    if self.headers.get("Origin") != f"http://127.0.0.1:{self.server.server_port}":
                        return self.send(403, '{"error":"Open Studio at its local address"}')
                    if self.headers.get_content_type() != "application/json":
                        raise ValueError("Expected a JSON request.")
                    length = int(self.headers.get("Content-Length", "-1"))
                    if not 0 < length <= 16384:
                        raise ValueError("Invalid request length.")
                    value = json.loads(self.rfile.read(length))
                    if not isinstance(value, dict):
                        raise ValueError("Expected a JSON object.")
                    if sid:
                        return self.study_post(target, action, value)
                    if action == "switch" and set(value) == {"project"}:
                        result = catalog.switch(value["project"])
                    elif action == "create-project" and set(value) == {"title"}:
                        result = catalog.create_project(value["title"])
                    elif action == "create-study" and set(value) == {"template", "title"}:
                        result = catalog.create_study(pid, value["title"], value["template"])
                    else:
                        raise ValueError("Unknown Home action or fields.")
                    return self.send(200, json.dumps({"url": prefix + result["route"]}))
                if sid:
                    return self.study_get(target, action, prefix + catalog.address(pid)["route"])
                if not action:
                    return self.send(200, render_home(catalog.home(pid)), "text/html")
                if action == "home.js":
                    return self.send(200, (ASSETS / action).read_text(encoding="utf-8"), "text/javascript")
                raise LookupError
            except Conflict as exc:
                self.send(409, json.dumps({"error": str(exc)}))
            except FileExistsError:
                self.send(409, '{"error":"That folder already exists. Choose a different name."}')
            except (ValueError, TypeError) as exc:
                self.send(400, json.dumps({"error": str(exc)}))
            except LookupError:
                self.send(404, '{"error":"Not found"}')

        def do_GET(self):
            self.handle_request("GET")

        def do_POST(self):
            self.handle_request("POST")

        def study_get(self, root, action, home_url):
            if not action:
                page = render(context(root), chat=link.provider if link and link.ready else "",
                              home_url=home_url, study_ref=str(root))
                self.send(200, page, "text/html")
            elif action in (JOINT, DEBUG):
                self.send(200, render_cross_run(root, action), "text/html")
            elif action in ("studio.js", "interviews.js", "population.js", "cross-run.js"):
                self.send(200, (ASSETS / action).read_text(encoding="utf-8"), "text/javascript")
            elif action == "interview-config":
                try:
                    with transaction(root) as state:
                        run_id = state["active"]
                        run = load(record_path(root, run_id)) if run_id else None
                    if run and run.get("participant_models"):
                        participants = {}
                        for name in run["participant_models"]:
                            try:
                                participants[name] = configuration(root, run, name)
                            except ValueError as exc:
                                participants[name] = {"error": str(exc)}
                        self.send(200, json.dumps({"run_id": run_id, "participants": participants}))
                    else:
                        self.send(200, json.dumps({"run_id": run_id, **configuration(root, run)}))
                except ValueError as exc:
                    self.send(400, json.dumps({"error": str(exc)}))
            elif action == "revision":
                with transaction(root) as state:
                    recover_interviews(state)
                    revision = state["revision"]
                self.send(200, json.dumps({"revision": revision, "chat": link.provider if link and link.ready else ""}))
            else:
                self.send(404, '{"error":"Not found"}')

        def study_post(self, root, action, value):
            forward = action == "send"
            if action == "select-run" and set(value) == {"run_id", "revision"}:
                select(root, value["run_id"], value["revision"])
                return self.send(200, '{"selected":true}')
            if forward and not (link and link.ready):
                return self.send(409, '{"error":"No chat connection. Review the study before submitting."}')
            if action == "erase-interview" and set(value) == {"run_id", "thread_id", "after"}:
                return self.send(200, json.dumps(erase_chat(root, **value)))
            if action == "interview-turn" and set(value) == {
                    "run_id", "person", "mode", "thread_id", "key", "after", "question",
                    "allow_model_calls", "backend", "model"}:
                return self.send(200, json.dumps(send_turn(root, **value)))
            if action not in ("request", "send") or set(value) != {"key", "revision", "run_id", "turn_id", "question"}:
                raise ValueError("Invalid study request fields.")
            item, fresh = save_request(root, **value, connection=link.id if forward else None)
            if fresh and forward:
                try:
                    link.forward(root, item)
                except (OSError, TimeoutError, RuntimeError) as exc:
                    item = delivery(root, item["id"], link.id, "unconfirmed")
                    self.log_error("Chat transport unavailable (%s)", type(exc).__name__)
            self.send(200, json.dumps(item))

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
