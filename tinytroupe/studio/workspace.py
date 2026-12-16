"""Coordinate chat and canvas edits; human-readable run records live in outputs/."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import socket
import sqlite3
from uuid import uuid4

from .files import ASSETS, inside, load, save
from .evidence import checked_record
from .kit import MARKER
from .recordings import matches_replay
from .components import BLOCKS


class Conflict(ValueError):
    """The view or request is no longer current."""


def _latest(state, rid):
    """Follow a logical request through all of its attempts."""
    seen = set()
    while rid in state["continuations"]:
        if rid in seen:
            raise Conflict("Circular continuation history.")
        seen.add(rid)
        rid = state["continuations"][rid]
    return rid


def _restore_continuations(root, state):
    """Recover the local index and legacy request pointers without changing saved evidence."""
    index = state["continuations"] = {}
    known = set(state["runs"])
    for rid in state["runs"]:
        parent = load(record_path(root, rid)).get("resumed_from")
        if parent in known:
            if parent in index:
                raise Conflict("Multiple continuations for one parent. Review the study history.")
            index[parent] = rid
    for item in state["requests"].values():
        if item.get("result") in index:
            latest = _latest(state, item["result"])
            item.update(result=latest, status=load(record_path(root, latest))["status"])


@contextmanager
def transaction(root):
    db = sqlite3.connect(inside(root, ".tinytroupe/workspace.sqlite"), timeout=10)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS workspace (id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
            row = db.execute("SELECT body FROM workspace WHERE id=1").fetchone()
            if row:
                state = json.loads(row[0])
            else:
                # Outputs travel with the study; the local selection database need not.
                records = []
                for candidate in inside(root, "outputs").glob("*/run.json"):
                    if re.fullmatch(r"[0-9a-f]{32}", candidate.parent.name):
                        record = load(record_path(root, candidate.parent.name))
                        if record["id"] == candidate.parent.name:
                            records.append((record["started"], record["id"]))
                runs = [run_id for _, run_id in sorted(records)]
                state = {"revision": 0, "active": runs[-1] if runs else None, "blocks": None,
                         "requests": {}, "runs": runs}
            rebuild = "continuations" not in state
            if rebuild:
                _restore_continuations(root, state)
            original = json.dumps(state)
            revision = state["revision"]
            # A worker's claim and first record commit together in SQLite. Materialize
            # the portable file before readers or recovery can observe the claim.
            admissions = state.pop("admissions", {})
            for rid, initial in admissions.items():
                path = record_path(root, rid)
                if not path.exists():
                    save(path, initial)
                elif load(path)["id"] != rid:
                    raise Conflict("The admitted run does not match its saved record.")
            recovered = state.get("workers") and _recover_runs(root, state)
            if admissions or recovered:
                state["revision"] += 1
            yield state
            if original != json.dumps(state) and state["revision"] == revision:
                state["revision"] += 1
            if not row or rebuild or original != json.dumps(state):
                db.execute("INSERT OR REPLACE INTO workspace VALUES (1, ?)", (json.dumps(state),))
    finally:
        db.close()


def record_path(root: Path, run_id: str):
    if not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ValueError("Invalid run ID.")
    return inside(root, f"outputs/{run_id}/run.json")


def report_record(root: Path, run_id: str):
    """Read a run with its optional editorial annotations without changing its evidence."""
    record = load(record_path(root, run_id))
    checks = inside(root, f"outputs/{run_id}/source-checks.json")
    if checks.is_file():
        record["source_checks"] = load(checks)
    return checked_record(record)


def block_rows(selection):
    """A name occupies a row; a list of names shares one responsive row."""
    if not isinstance(selection, (tuple, list)) or not selection:
        raise ValueError("The canvas needs at least one block.")
    rows = [[item] if isinstance(item, str) else item for item in selection]
    seen = set()
    for row in rows:
        if not isinstance(row, list) or not row:
            raise ValueError("Each canvas row needs at least one block.")
        for name in row:
            if not isinstance(name, str) or name not in BLOCKS or name in seen:
                raise ValueError("Choose unique blocks from " + ", ".join(BLOCKS))
            seen.add(name)
    return rows


def context(root: Path):
    from .bundles import resume_issue
    from .interviews import cast, recover_interviews

    with transaction(root) as state:
        recover_interviews(state)
        marker = load(inside(root, MARKER))
        brief = inside(root, "brief.md").read_text(encoding="utf-8")
        record = report_record(root, state["active"]) if state["active"] else None
        if record:
            notes = inside(root, f'outputs/{record["id"]}/progress-notes.json')
            if notes.is_file():
                record["progress_notes"] = load(notes)
            observations = inside(root, f'outputs/{record["id"]}/phase-observations.json')
            if observations.is_file():
                record["phase_observations"] = load(observations)
        supplement = inside(root, f'outputs/{record["id"]}/model-settings.json') if record else None
        quality = inside(root, f'outputs/{record["id"]}/quality-review.json') if record else None
        retrospective = (inside(root, f'outputs/{record["id"]}/editorial-review.json')
                         if record and record["status"] == "partial" else None)
        template = (record or {}).get("template", marker["template"])
        spec = load(ASSETS / "templates.json")[template]
        rows = block_rows(state["blocks"] or (record or {}).get("default_blocks", spec["blocks"]))
        public_state = {k: v for k, v in state.items() if k not in ("workers", "continuations")}
        latest = _latest(state, state["active"])
        reason = None
        if record and record["status"] in ("partial", "failed") and record.get("checkpoint_sha256"):
            reason = resume_issue(root, record)
        return {**public_state,
                "continued_by": latest if latest != state["active"] else None,
                "resume_issue": reason,
                "model_supplement": load(supplement) if supplement and supplement.exists() else None,
                "retrospective": load(retrospective) if retrospective and retrospective.is_file() else None,
                "quality_review": load(quality) if quality and quality.is_file() else (record or {}).get("quality_review"),
                "interview_cast": cast(root, record), "interviews": state.get("interviews", {}),
                "run": record, "brief": brief, "template": marker["template"],
                "blocks": [name for row in rows for name in row], "rows": rows, "catalog": list(BLOCKS)}


def expect(state, revision):
    if state["revision"] != revision:
        raise Conflict("The study changed. Read the current context before acting.")


def compose(root, blocks, revision):
    rows = block_rows(blocks)
    with transaction(root) as state:
        expect(state, revision)
        state["blocks"] = rows


def request(root, *, key, revision, run_id, turn_id, question):
    item, _ = save_request(root, key=key, revision=revision, run_id=run_id,
                           turn_id=turn_id, question=question)
    return item


def save_request(root, *, key, revision, run_id, turn_id, question, connection=None):
    """Claim delivery in the same transaction as creation; a retried POST never sends twice."""
    if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,64}", key):
        raise ValueError("Invalid request key.")
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
        raise ValueError("Write a question of at most 2,000 characters.")
    payload = {"id": key, "run_id": run_id, "turn_id": turn_id, "question": question.strip()}
    with transaction(root) as state:
        existing = state["requests"].get(key)
        if existing:
            if not all(existing[k] == v for k, v in payload.items()):
                raise Conflict("This request key has already been used.")
            if existing.get("connection") != connection:
                raise Conflict("This question belongs to a different conversation or delivery mode.")
            return existing, False
        expect(state, revision)
        if not run_id or state["active"] != run_id:
            raise Conflict("That run is no longer selected.")
        run = load(record_path(root, run_id))
        if turn_id is not None and turn_id not in {t["id"] for t in run["turns"]}:
            raise ValueError("Unknown source turn.")
        receipt = {**payload, "source_revision": revision, "status": "pending", "created": now()}
        if connection:
            receipt.update(connection=connection, delivery="unconfirmed")
        state["requests"][key] = receipt
        return receipt, True


def delivery(root, key, connection, outcome):
    """Record transport admission separately from an assistant's actual answer."""
    with transaction(root) as state:
        item = state["requests"].get(key)
        if not item or item.get("connection") != connection:
            raise Conflict("Request does not belong to this connection.")
        item["delivery"] = outcome
        return item


def answer(root, key, text, revision=None, *, connection=None):
    with transaction(root) as state:
        if connection is None:
            expect(state, revision)
        item = state["requests"].get(key)
        if connection and (not item or connection != item.get("connection")):
            raise Conflict("This question was not sent by this studio connection.")
        if not item or item["status"] != "pending" or not text.strip():
            raise ValueError("A pending request and a nonempty answer are required.")
        item.update(status="answered", answer=text, answered=now())


def select(root, run_id, revision):
    with transaction(root) as state:
        expect(state, revision)
        if run_id not in state["runs"]:
            raise ValueError("Unknown run.")
        state["active"] = run_id


def now():
    return datetime.now(timezone.utc).isoformat()


def _append_run(root, state, data, *, request_id=None, started=None, run_id=None):
    run_id = run_id or uuid4().hex
    record = {**data, "id": run_id, "started": started or now(), "request_id": request_id}
    if run_id in state.get("workers", {}):
        record["last_published_at"] = now()
        state.setdefault("admissions", {})[run_id] = record
    else:
        save(record_path(root, run_id), record)
    if parent_id := record.get("resumed_from"):
        state.setdefault("continuations", {})[parent_id] = run_id
    state["active"] = run_id
    state["runs"].append(run_id)
    return record


def select_packaged_replay(root, data):
    """Select the exact published edition or append it; do not edit a saved run to update it."""
    with transaction(root) as state:
        active = state["active"]
        if active and load(record_path(root, active))["status"] == "running":
            return {"status": "running study preserved", "run": active}
        for rid in dict.fromkeys([active, *reversed(state["runs"])]):
            if not rid:
                continue
            saved = load(record_path(root, rid))
            if matches_replay(saved, data):
                state["active"] = rid
                return {"status": "current" if rid == active else "selected current replay", "run": rid}
        record = _append_run(root, state, {**data, "kind": "recorded", "status": "completed"})
        return {"status": "added current replay", "run": record["id"]}


def check_parent(state, parent_id):
    """Check before preparing a continuation and again when claiming it, in case of a race."""
    if parent_id not in state["runs"]:
        raise Conflict("Unknown run. Check the run ID in this study.")
    if parent_id in state["continuations"]:
        raise Conflict("Run already continued. Inspect its latest continuation.")


def start(root, data, request_id=None, *, started=None, worker=None, prepare=None):
    """Append a run, claiming a follow-up or checkpoint once, under the workspace lock."""
    run_id = worker or uuid4().hex
    with transaction(root) as state:
        if worker:
            state.setdefault("workers", {})[worker] = socket.gethostname()
        if parent_id := data.get("resumed_from"):
            check_parent(state, parent_id)
            for key, item in state["requests"].items():
                if item.get("result") == parent_id:
                    request_id = key
                    item.update(status="running", result=run_id)
                    break
        elif request_id is not None:
            item = state["requests"].get(request_id)
            if not item or item["status"] != "pending" or state["active"] != item["run_id"]:
                raise Conflict("The request is not pending for the active run.")
            parent = load(record_path(root, item["run_id"]))
            selected = next((t for t in parent["turns"] if t["id"] == item["turn_id"]), None)
            data["follow_up"] = {"parent": parent["id"], "question": item["question"], "turn": selected}
            item.update(status="running", result=run_id)
        if prepare:
            prepare(data, run_id, request_id)
        record = _append_run(root, state, data, request_id=request_id, started=started, run_id=run_id)
    if worker:
        with transaction(root) as state:
            if run_id not in state["workers"]:
                raise Conflict("The run is no longer owned by this worker.")
    return record


def publish(root, record):
    with transaction(root) as state:
        path = record_path(root, record["id"])
        if load(path)["status"] != "running":
            raise Conflict("A finished run cannot be changed.")
        if record["id"] in state.get("workers", {}):
            record["last_published_at"] = now()
        save(path, record)
        _record_status(state, record)


def _record_status(state, record):
    """Keep the request and local ownership index in step with the durable record."""
    state["last_event"] = uuid4().hex
    if record["status"] != "running":
        state.get("workers", {}).pop(record["id"], None)
        item = state["requests"].get(record.get("request_id"))
        if item and item.get("result") == record["id"]:
            item["status"] = record["status"]


def interrupt(record, error, *, recovered=False):
    """Close an incomplete run without treating a technical failure as a nonresponse."""
    at = now()
    for step in record["steps"]:
        if step["status"] == "running":
            step["status"] = "interrupted"
            if not recovered:
                step["finished"] = at
                if step.get("substeps"):
                    step["substeps"][-1].setdefault("finished", at)
    evidence = any(record.get(k) for k in ("turns", "findings", "draft", "concepts", "validation",
                                           "fieldwork", "comparison"))
    record.update(status="partial" if evidence else "failed", finished=at, error=error)
    if recovered:
        # 'finished' closes the run in the registry, not a measured end of work.
        record.update(recovered=True, recovered_at=at)


@contextmanager
def run_owner(root):
    """An OS-held SQLite write lock survives long model calls, but not a dead process."""
    rid = uuid4().hex
    path = inside(root, f".tinytroupe/workspace.sqlite-{rid}")
    try:
        with closing(sqlite3.connect(path, timeout=0)) as lease:
            lease.execute("BEGIN IMMEDIATE")
            yield rid
    finally:
        path.unlink(missing_ok=True)


def _recover_runs(root, state):
    """Reconcile only locally tracked workers. Never infer death from idle time or a copied run."""
    changed = False
    for rid, host in list(state.get("workers", {}).items()):
        if host != socket.gethostname():
            continue
        path = inside(root, f".tinytroupe/workspace.sqlite-{rid}")
        with closing(sqlite3.connect(path, timeout=0)) as lease:
            try:
                lease.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as exc:
                if str(exc) != "database is locked":
                    raise
                continue
            record = load(record_path(root, rid))
            if record["status"] == "running":
                interrupt(record, "Interrupted", recovered=True)
                save(record_path(root, rid), record)
            _record_status(state, record)
            changed = True
        path.unlink(missing_ok=True)
    return changed
