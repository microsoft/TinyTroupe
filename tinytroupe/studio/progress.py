"""Live study milestones and batched publication of structured scene events."""

from contextlib import contextmanager
from copy import deepcopy
from threading import Event, Lock, Thread

from tinytroupe.events import EventBuffer
from .workspace import now


# A run may be passed to study workers; don't depend on thread-local capture state
# or put a non-serializable publisher into the public run dictionary.
_managed = {}


def publisher_for(run):
    return _managed.get(id(run))


def initial_steps(started):
    return [{"id": "study", "label": "Run study", "status": "running", "started": started}]


class Progress:
    """The callable supplied to study(run, publish). Only the runner finishes a plan."""

    def __init__(self, run, save, save_boundary=None):
        self._run = run
        self._save = save
        self._save_boundary = save_boundary
        self._index = next(i for i, step in enumerate(run["steps"]) if step["status"] == "running")
        self._lock = Lock()
        self._buffer = EventBuffer()
        self._snapshot = None
        self._dirty = False
        self._unmerged = []
        self._profile_steps = {m["name"]: m["step_id"] for m in run.get("sample", {}).get("members", [])
                               if "step_id" in m}
        self._stop = Event()
        self._worker = None
        self._open_scenes = 0
        self._error = None

    @property
    def _step(self):
        return self._run["steps"][self._index]

    def __enter__(self):
        _managed[id(self._run)] = self
        return self

    def __exit__(self, exc_type, exc, tb):
        del _managed[id(self._run)]
        self._stop.set()
        if self._worker is not None:
            self._worker.join()
        self._sync()
        self._tag_profiles()
        if exc is None and self._error is not None:
            raise self._error

    def _snapshot_run(self):
        self._snapshot = deepcopy(self._run)
        self._ids = {t["id"] for t in self._snapshot["turns"]}
        self._next_id = len(self._ids) + 1

    def _drain(self):
        for round_number, event in self._buffer.drain():
            turns = self._snapshot["turns"]
            while f"t{self._next_id}" in self._ids:
                self._next_id += 1
            turn = {**event, "id": f"t{self._next_id}", "round": round_number, "step_id": self._step["id"]}
            self._ids.add(turn["id"])
            turns.append(turn)
            self._unmerged.append(turn)
            self._dirty = True

    def _sync(self):
        """Merge each streamed event exactly once, then tag any study-authored turns."""
        self._drain()
        turns = self._run["turns"]
        if self._unmerged:
            # Preserve the streamed prefix even if study() appended turns since
            # the last snapshot. Do not expose the publisher's copy for editing.
            index = len(self._snapshot["turns"]) - len(self._unmerged)
            turns[index:index] = deepcopy(self._unmerged)
            self._unmerged.clear()
        for index, turn in enumerate(turns):
            if isinstance(turn, dict) and "step_id" not in turn:
                turns[index] = {**turn, "step_id": self._step["id"]}

    def _tag_profiles(self):
        """Keep the first publication stage even when a study rebuilds a member's profile."""
        for member in self._run.get("sample", {}).get("members", []):
            member["step_id"] = self._profile_steps.setdefault(member["name"], self._step["id"])

    def _publish(self):
        if self._error is not None:
            raise self._error
        self._tag_profiles()
        self._save(self._run)
        self._dirty = False
        if self._worker is not None:
            self._snapshot_run()

    def __call__(self):
        """Persist the current results without advancing the active stage."""
        with self._lock:
            self._sync()
            self._publish()

    def plan(self, *labels):
        """Declare ordered stage labels once, before recording turns or units."""
        if not labels or any(not isinstance(label, str) or not label.strip() for label in labels):
            raise ValueError("Supply at least one nonempty stage label.")
        with self._lock:
            self._sync()
            if self._run["turns"] or self._step["id"] != "study" or "done" in self._step:
                raise ValueError("Declare the plan once, before reporting work.")
            self._run["steps"] = [{"id": f"step-{i + 1}", "label": label,
                                   "status": "pending" if i else "running"} for i, label in enumerate(labels)]
            self._step["started"] = now()
            self._publish()

    def units(self, done, total):
        """Publish measured subwork within the current stage (no implicit advance)."""
        with self._lock:
            if (type(done) is not int or type(total) is not int or not 0 <= done <= total
                    or done < self._step.get("done", 0) or total != self._step.get("total", total)):
                raise ValueError("Use a nondecreasing count and a fixed integer total for this stage.")
            self._sync()
            self._step.update(done=done, total=total)
            self._publish()

    def substep(self, label, done=None, total=None, *, plan=None):
        """Start or update an activity. Supply its ordered plan with the first activity."""
        if not isinstance(label, str) or not label.strip():
            raise ValueError("A substep needs a label.")
        measured = done is not None or total is not None
        if measured and not (type(done) is int and type(total) is int and 0 <= done <= total):
            raise ValueError("Substep counts must be integers with 0 <= done <= total.")
        with self._lock:
            items = self._step.get("substeps", [])
            declared = self._step.get("substep_plan")
            if plan is not None:
                if (not isinstance(plan, (list, tuple)) or not plan
                        or any(not isinstance(s, str) or not s.strip() for s in plan)
                        or len(set(plan)) != len(plan)):
                    raise ValueError("Supply a nonempty ordered plan of unique substep labels.")
                if items and declared != list(plan):
                    raise ValueError("Declare a fixed substep plan with the first activity.")
                declared = list(plan)
            last = items[-1] if items else None
            if last and last["label"] == label:
                if total != last.get("total") or (measured and done < last["done"]):
                    raise ValueError("Use a fixed total and nondecreasing substep count.")
            else:
                if last and last.get("done") != last.get("total"):
                    raise ValueError("The current substep still has unfinished units.")
                if declared and (len(items) >= len(declared) or label != declared[len(items)]):
                    raise ValueError("Start the next declared substep in order.")
                at = now()
                if last:
                    last["finished"] = at
                last = {"label": label, "started": at}
                items.append(last)
                self._step["substeps"] = items
                if declared:
                    self._step["substep_plan"] = declared
            if measured:
                last.update(done=done, total=total)
            self._sync()
            self._publish()

    def _close_step(self, status, at):
        self._step.update(status=status, finished=at)
        if self._step.get("substeps"):
            self._step["substeps"][-1]["finished"] = at

    def _complete_step(self, at):
        if self._step.get("substep_plan") and len(self._step["substep_plan"]) != len(self._step["substeps"]):
            raise ValueError("The stage still has unstarted planned substeps.")
        last = self._step.get("substeps", [{}])[-1]
        if last.get("done") != last.get("total"):
            raise ValueError("The current substep still has unfinished units.")
        if self._step.get("done") != self._step.get("total"):
            raise ValueError("The current stage still has unfinished units.")
        self._close_step("completed", at)

    def next_step(self):
        """Complete the current stage and activate its immediate successor."""
        with self._lock:
            if self._index + 1 >= len(self._run["steps"]):
                raise ValueError("No next stage; return from study() to finish.")
            self._sync()
            self._tag_profiles()
            at = now()
            self._complete_step(at)
            self._index += 1
            self._step.update(status="running", started=at)
            self._publish()

    def finish(self, at):
        """Called after the study, result validation and participant checkpoints succeed."""
        if self._index + 1 != len(self._run["steps"]):
            raise ValueError("Study returned before reaching its final stage.")
        self._complete_step(at)

    @property
    def checkpointing(self):
        """Whether the researcher opted in to private snapshots for this invocation."""
        return self._save_boundary is not None

    def checkpoint(self, state):
        """Commit JSON state after a completed unit, outside a live scene."""
        if not self.checkpointing:
            return
        with self._lock:
            if self._open_scenes:
                raise ValueError("Finish the scene before saving a checkpoint.")
            self._sync()
            self._tag_profiles()
            self._save_boundary(state)
            self._publish()

    def _stream(self):
        # Never traverse a study's mutable result fields from a background thread.
        # Only a detached snapshot plus projected engine events may be published.
        try:
            while not self._stop.wait(0.2):
                with self._lock:
                    self._drain()
                    if self._dirty:
                        self._save(self._snapshot)
                        self._dirty = False
        except Exception as exc:
            self._error = exc

    @contextmanager
    def scene(self, owner, round_number):
        with self._lock:
            self._sync()
            self._snapshot_run()
            if self._worker is None:
                self._worker = Thread(target=self._stream, name="studio-scene-publisher")
                self._worker.start()
            self._open_scenes += 1
        try:
            with self._buffer.capture(owner, round_number):
                yield
        finally:
            with self._lock:
                self._open_scenes -= 1
                self._sync()
