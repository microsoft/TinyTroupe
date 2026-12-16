"""Shelf Test: inspect a recorded market study, then optionally interview one new shopper."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets

from tinytroupe.model_profiles import ModelProfiles, read_model_config
from tinytroupe.studio.recordings import recording
from tinytroupe.studio.runner import effective_limits, studio_settings


def interview(question, limits):
    """Ask one fresh TinyTroupe persona and return only what she said aloud."""
    from tinytroupe.clients import model_limits
    from tinytroupe.events import capture_events, is_speech
    from tinytroupe.examples import create_lisa_the_data_scientist

    with model_limits(**limits):
        shopper = create_lisa_the_data_scientist()
        with capture_events(shopper) as events:
            shopper.listen_and_act(question, communication_display=False)
    return [event["text"] for event in events if is_speech(event)]


def experiment():
    """Prepare reviewable questions and the model routes without starting the engine."""
    path = Path("config.ini")
    config, overrides = read_model_config(path if path.is_file() else None)
    profiles = ModelProfiles(config)
    limits = effective_limits(studio_settings(config), max_calls=12, max_output_tokens=None)
    preview = profiles.preview(overrides)
    routes = [r for r in preview["routes"] if r["operation"] in ("text", "embedding") and r["profile"]]
    choices = []
    for label in ("Lunch on the go", "A taste of Spain"):
        for price in ("$3.50", "$5.00"):
            question = (
                f'At a grocery store you see a 300 mL bottle of chilled gazpacho for {price} USD. '
                f'The front says “{label}”. It contains tomatoes, cucumber, peppers and olive oil. '
                'Would you consider buying it? What, if anything, gives you pause?'
            )
            choices.append(dict(label=label, price=price, question=question))
    blocked = any(r["status"] != "configured" or r["provider"] not in
                  {"openai", "azure", "ollama", "openrouter"} for r in routes)
    reason = "These routes cannot support a bounded interview." if blocked else ""
    if 0 in limits.values():
        reason = "Your study limits do not allow new model requests."
    return dict(choices=choices, limits=limits, reason=reason,
                routes=sorted({f'{r["operation"]}: {r["provider"]} / {r["model"] or r["profile"]}' for r in routes}))


def make_server():
    """Keep the demo local. Each launch permits at most one confirmed simulation."""
    plan = experiment()
    saved = recording("market-research")
    ticket = secrets.token_urlsafe()
    result = None

    class ShelfTest(BaseHTTPRequestHandler):
        """Serve the controls, recorded counts and a separate, one-use interview."""

        def reply(self, data, status=200):
            """Return either the page or a JSON response, never participant memory."""
            page = isinstance(data, bytes)
            body = data if page else json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8" if page else "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            """Reading the app never starts a model."""
            if self.headers.get("Host") != host:
                return self.send_error(403)
            if self.path == "/":
                return self.reply(Path(__file__).with_name("index.html").read_bytes())
            if self.path == "/study":
                return self.reply(dict(**plan, counts=saved["comparison"], ticket=ticket, result=result))
            self.send_error(404)

        def do_POST(self):
            """Consume approval before dispatch, so a retry cannot repeat a paid request."""
            nonlocal ticket, result
            if (self.path != "/interview" or self.headers.get("Host") != host
                    or self.headers.get("Origin") != f"http://{host}"
                    or not ticket or self.headers.get("X-Approval") != ticket):
                return self.reply({"error": "No current approval. Reload to check the result."}, 409)
            if self.headers.get("Content-Length") != "1" or plan["reason"] or experiment() != plan:
                return self.reply({"error": "Review the model settings and restart the demo."}, 400)
            key = self.rfile.read(1)
            if not key.isdigit() or int(key) >= len(plan["choices"]):
                return self.reply({"error": "Choose a label and price."}, 400)
            ticket = None
            choice = plan["choices"][int(key)]
            result = {"choice": choice, "error": "The interview stopped. No reply was confirmed. Check your provider before retrying."}
            try:
                from openai import OpenAIError
            except ImportError:
                result["error"] = "Install the full TinyTroupe package before starting an interview."
                return self.reply(result, 502)
            try:
                answers = interview(choice["question"], plan["limits"])
            except (ImportError, ValueError, RuntimeError, OSError, OpenAIError) as exc:
                self.log_error("Interview failed: %s", type(exc).__name__)
                return self.reply(result, 502)
            result = {"choice": choice, "answers": answers}
            self.reply(result)

    server = HTTPServer(("127.0.0.1", 0), ShelfTest)
    host = f"127.0.0.1:{server.server_port}"
    return server


if __name__ == "__main__":
    with make_server() as server:
        print(f"Shelf Test: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
