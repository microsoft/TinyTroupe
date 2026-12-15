"""A temporary studio owned by one assistant connection; no session discovery or polling."""

from contextlib import contextmanager
from dataclasses import dataclass, field
import json
import secrets
import sys
from threading import Lock, Thread
from typing import Callable
from uuid import uuid4

from .server import server
from .workspace import delivery


@dataclass
class ChatLink:
    provider: str
    send: Callable[[dict], None]
    ready: bool = True
    id: str = field(default_factory=lambda: uuid4().hex)
    prefix: str = field(default_factory=lambda: "/" + secrets.token_urlsafe(32) + "/")
    origins: dict = field(default_factory=dict, repr=False)

    def forward(self, root, item):
        # Request IDs are study-local; never infer a delayed reply's target from the current page.
        ticket = uuid4().hex
        self.origins[ticket] = (root, item["id"])
        self.send({**item, "study": str(root), "ticket": ticket})

    def origin(self, ticket):
        if ticket not in self.origins:
            raise ValueError("Unknown request on this Studio connection.")
        return self.origins[ticket]


@contextmanager
def connected_studio(root, link):
    with server(root, link=link) as http:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{http.server_port}{link.prefix}"
        finally:
            http.shutdown()
            thread.join()


def copilot_stdio(root):
    """The extension owns stdin. EOF closes its URL, even after an unexpected host exit."""
    lock = Lock()

    def emit(message):
        with lock:
            print(json.dumps(message, ensure_ascii=True), flush=True)

    link = ChatLink("GitHub Copilot", lambda item: emit({"request": item}))
    with connected_studio(root, link) as url:
        emit({"url": url})
        for line in sys.stdin:
            ack = json.loads(line)
            if ack["delivery"] not in ("queued", "unconfirmed"):
                raise ValueError("Unknown Copilot delivery result.")
            study, key = link.origin(ack["ticket"])
            delivery(study, key, link.id, ack["delivery"])
            del link.origins[ack["ticket"]]
