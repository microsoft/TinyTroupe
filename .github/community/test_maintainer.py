"""Fixture-only exercise of the maintainer CLI, transport failures and trusted Actions boundary."""

import contextlib
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import maintainer as m


NOW = 1800000000
POLICY, HEAD, TARGET, DEV = (c * 40 for c in "abcd")


def issue(n):
    return {"number": n, "title": f"Report {n}", "body": "The input is missing.", "state": "open",
            "user": {"id": 1, "type": "User", "login": "contributor"}, "assignees": [], "labels": []}


class FixtureGitHub:
    """Only these endpoints exist. A recorded POST is an in-memory operation, never a network call."""

    def __init__(self):
        self.issues = {n: issue(n) for n in (7, 8, 9, 10, 11)}
        self.issues[8]["body"] = "Suspected vulnerability. DO_NOT_REPEAT_THIS."
        self.issues[9]["assignees"] = [{"id": 5}]
        self.issues[10]["pull_request"] = {}
        self.issues[11]["labels"] = [{"name": "do-not-merge"}]
        self.pr = {"number": 10, "user": self.issues[10]["user"], "draft": False, "state": "open",
                   "base": {"ref": m.s.BASE, "sha": TARGET, "repo": {"full_name": m.s.REPO}},
                   "head": {"ref": "contribution", "sha": HEAD, "repo": {"full_name": "contributor/fork"}},
                   "author_association": "CONTRIBUTOR", "commits": 1, "changed_files": 1, "labels": []}
        self.branches = {"main": POLICY, m.s.BASE: TARGET, "development": DEV}
        self.comments = {}
        self.intake = []
        self.snapshots = []
        self.writes = []
        self.worker_runs = []
        self.enabled = True
        self.lose_response = None

    def api(self, path, method="GET", body=None, raw=False):
        if method != "GET":
            self.writes.append((method, path, body))
            if path == m.WORKFLOW + "/dispatches":
                inputs = body["inputs"]
                key = inputs.get("number", "promotion")
                n = len(self.intake) + 1
                self.intake.append({"id": 100 + n, "run_number": n, "status": "in_progress", "conclusion": None,
                                    "run_attempt": 1, "head_sha": POLICY, "head_branch": "main",
                                    "event": "workflow_dispatch", "head_repository": {"full_name": m.s.REPO},
                                    "display_title": m.run_title(inputs["authorization"], key)})
                if key == self.lose_response:
                    raise subprocess.CalledProcessError(1, ["fixture-gh"])
            elif path == "pulls/10" and method == "PATCH":
                self.pr["base"].update(ref=body["base"], sha=self.branches[m.s.BASE])
            elif path == "pulls":
                self.snapshots.append({"number": 99})
                return {"html_url": f"https://github.com/{m.s.REPO}/pull/99"}
            elif not (path.startswith(("issues/10/", "actions/workflows/community-"))
                      or path == "git/refs"):
                raise AssertionError(f"Unexpected write {path}")
            return None
        if path.startswith("branches/"):
            return {"commit": {"sha": self.branches[path.split("/")[-1]]}, "protected": True}
        if path.startswith("rules/branches/"):
            if path.endswith(m.s.BASE):
                return [{"type": "non_fast_forward"}, {"type": "pull_request",
                         "parameters": {"required_review_thread_resolution": True}}, {"type": "required_status_checks",
                         "parameters": {"strict_required_status_checks_policy": True, "required_status_checks": [
                             {"context": m.s.CLA[0], "integration_id": m.s.CLA[1]}, {"context": m.s.CI, "integration_id": 22}]}}]
            return [{"type": "update"}, {"type": "pull_request", "parameters": {
                "required_approving_review_count": 1, "dismiss_stale_reviews_on_push": True}}]
        if path == m.WORKFLOW:
            return {"state": "active" if self.enabled else "disabled_manually"}
        if path.startswith(m.WORKFLOW + "/runs?") and "created=" in path:
            return {"total_count": len(self.intake), "workflow_runs": deepcopy(self.intake)}
        if path.endswith("branch=main&per_page=5"):
            return {"workflow_runs": [{"id": 42, "status": "completed", "conclusion": "failure",
                                       "display_title": "DO_NOT_REPEAT_THIS"}]}
        if f"event=workflow_dispatch&head_sha={POLICY}&per_page=100&page=" in path:
            page = int(path.rsplit("=", 1)[1])
            return {"total_count": len(self.worker_runs), "workflow_runs": self.worker_runs[(page - 1) * 100:page * 100]}
        if "event=workflow_dispatch&per_page=100" in path:
            return {"workflow_runs": self.worker_runs}
        if path.startswith("actions/runs/") and "/jobs?" in path:
            return {"jobs": [{"steps": [{"name": "Apply frozen request", "conclusion": "success"}]}]}
        if path.startswith("issues?"):
            return list(self.issues.values())
        if path.startswith("issues/"):
            parts = path.split("/")
            n = int(parts[1])
            if len(parts) == 2:
                return deepcopy(self.issues[n])
            if parts[2].startswith("comments?"):
                return self.comments.get(n, [])
            if parts[2].startswith("timeline?"):
                return []
        if path == "pulls/10":
            return deepcopy(self.pr)
        if path.startswith("pulls/10/commits?"):
            return [{"sha": HEAD}]
        if path.startswith("pulls/10/files?"):
            return [{"filename": "docs/guide.md", "patch": "+new", "status": "modified"}]
        if path.startswith("git/matching-refs/"):
            return []
        if path.startswith("pulls?state=all&base=development"):
            return self.snapshots
        if path.startswith("compare/"):
            return {"ahead_by": 1, "commits": [{"sha": TARGET}]}
        if path == f"commits/{TARGET}/pulls":
            return []
        raise AssertionError(f"Unexpected read {path}")


class MaintainerTests(unittest.TestCase):
    def setUp(self):
        self.gh = FixtureGitHub()
        self.files = Path(self.enter(tempfile.TemporaryDirectory(dir=Path(__file__).parent)))
        self.receipt = self.files / "receipt.jsonl"
        self.planfile = self.files / "plan.json"
        self.eventfile = self.files / "event.json"
        self.enter(patch.object(m.s, "api", side_effect=self.gh.api))
        self.enter(patch.object(m.time, "time", return_value=NOW))
        self.enter(patch.dict(os.environ, GITHUB_EVENT_PATH=str(self.eventfile), GITHUB_SHA=POLICY,
                              GITHUB_REF="refs/heads/main", GITHUB_REPOSITORY=m.s.REPO,
                              GITHUB_EVENT_NAME="workflow_dispatch", COMMUNITY_ACTIVE="true", EXPECTED_APP="22",
                              GITHUB_RUN_NUMBER="1", GITHUB_RUN_ID="101", GITHUB_RUN_ATTEMPT="1",
                              GITHUB_STEP_SUMMARY=str(self.files / "summary"), IMPLEMENTER_LOGIN="author[bot]"))

    def enter(self, context):
        result = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        return result

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = m.main(args)
        return status, json.loads(out.getvalue())

    def submit(self, plan):
        self.planfile.write_text(json.dumps(plan))
        return self.cli("apply", "--plan", str(self.planfile), "--receipt", str(self.receipt),
                        "--authorize", plan["digest"])

    def receive(self, index=0):
        body = [body for _, path, body in self.gh.writes if path == m.WORKFLOW + "/dispatches"][index]
        run = self.gh.intake[index]
        os.environ.update(GITHUB_RUN_NUMBER=str(run["run_number"]), GITHUB_RUN_ID=str(run["id"]))
        self.eventfile.write_text(json.dumps(body))
        with contextlib.redirect_stdout(io.StringIO()):
            m.guarded()

    def test_frozen_preview_cli(self):
        _, exact = self.cli("preview", "backfill", "--ids", "9", "8", "7")
        _, filtered = self.cli("preview", "backfill", "--filter", "issues", "--limit", "3")
        self.assertEqual(exact["items"], filtered["items"])
        self.assertEqual([(i["id"], i["effect"]) for i in exact["items"]], [(7, "triage"), (8, None), (9, None)])
        self.assertEqual(filtered["selection"], {"filter": "issues", "limit": 3, "matched": 4})
        _, status = self.cli("status", "--ids", "7", "8", "9")
        self.assertEqual(status["items"], exact["items"])
        self.assertEqual(status["recent_attention"]["intake.yml"][0]["run"], m.s.RUN + "42")
        self.assertEqual(status["snapshot"]["effect"], "draft-promotion")
        self.assertNotIn("DO_NOT_REPEAT", json.dumps([exact, filtered, status]))
        self.assertIn("MSRC", exact["items"][1]["reason"])
        self.assertEqual(exact["items"][1]["evidence"], {})
        self.assertEqual(self.cli("status", "--limit", "1")[1]["items"][0]["id"], 11)
        self.assertFalse(self.gh.writes)

    def test_frozen_filter_partial_staleness_and_private_exclusion(self):
        plan = m.preview("backfill", filter_name="all", limit=5)
        self.gh.issues[1] = issue(1)  # Would sort first in a new filter evaluation.
        self.gh.issues[7]["labels"].append({"name": "community:needs-maintainer"})
        status, result = self.submit(plan)
        self.assertEqual(status, 1)
        self.assertEqual([i["state"] for i in result["items"]], ["stale", "excluded", "excluded", "submitted", "excluded"])
        (method, path, body), = self.gh.writes
        self.assertEqual((method, path, body["ref"]), ("POST", m.WORKFLOW + "/dispatches", "main"))
        self.assertEqual(body["inputs"]["number"], "10")
        self.assertNotIn("DO_NOT_REPEAT", json.dumps(body))
        self.receive()
        self.assertEqual(self.gh.writes[-1][2], {"ref": "main", "inputs": {"number": "10", "head": HEAD, "base": TARGET}})

    def test_planned_worker_deduplication_reaches_a_matching_second_page_at_apply_time(self):
        plan = m.preview("backfill", [7])
        self.submit(plan)
        revision = plan["items"][0]["evidence"]["revision"]
        row = {"head_sha": POLICY, "status": "completed", "conclusion": "success", "display_title": "other"}
        self.gh.worker_runs = [dict(row, id=n) for n in range(1, 101)]
        self.gh.worker_runs.append(dict(row, id=101, display_title=f"community-triage/7/{revision}"))
        with self.assertRaisesRegex(ValueError, "Ineligible"):
            self.receive()
        newer = m.preview("backfill", [7])["items"][0]
        self.assertFalse(newer["eligible"])
        self.assertEqual(newer["evidence"]["worker_run"], 101)
        self.assertEqual(len(self.gh.writes), 1)  # Only the original intake dispatch, not another worker.

    def test_incomplete_worker_history_blocks_planned_work_not_ordinary_events(self):
        def partial(path, *args):
            if "head_sha=" in path:
                return {"total_count": 101, "workflow_runs": []}
            return self.gh.api(path, *args)
        with patch.object(m.s, "api", side_effect=partial):
            plan = m.preview("backfill", [7, 10])
            self.assertTrue(all(not r["eligible"] and "complete worker history" in r["reason"] for r in plan["items"]))
            self.assertEqual([r["state"] for r in self.submit(plan)[1]["items"]], ["excluded", "excluded"])
            self.assertFalse(self.gh.writes)
            m.s.route_item(self.gh.issues[7], None, retarget=False)
            self.assertEqual(self.gh.writes[-1][1], "actions/workflows/community-triage.lock.yml/dispatches")

    def test_status_preserves_readable_items_and_explains_unprovisioned_or_unreadable_sections(self):
        def unprovisioned(path):
            if (path == "branches/community-next" or path.startswith(m.WORKFLOW) or path.startswith("issues?")):
                raise subprocess.CalledProcessError(1, ["fixture-gh"], stderr=b"DO_NOT_REPEAT_THIS")
            return self.gh.api(path)
        with patch.object(m.s, "api", side_effect=unprovisioned):
            status, report = self.cli("status", "--ids", "9", "11")
            self.assertEqual(status, 1)
            self.assertEqual([r["id"] for r in report["items"]], [9, 11])
            self.assertEqual(report["items"][1]["evidence"]["holds"], ["do-not-merge"])
            self.assertEqual(report["workflow_state"], "unknown")
            self.assertIsNone(report["snapshot"])
            self.assertIsNone(report["recent_attention"]["intake.yml"])
            self.assertTrue(report["recent_attention"]["review.lock.yml"])
            self.assertIn("community-next", report["admin_gate"])
            self.assertIn("read access", report["admin_gate"])
            self.assertNotIn("DO_NOT_REPEAT", json.dumps(report))
            self.assertIsNone(self.cli("status")[1]["items"])  # Unreadable listing is not an empty queue.
            self.assertFalse(self.gh.writes)

    def test_tampering_wrong_authorization_bounds_expiry_and_stop(self):
        with self.assertRaises(ValueError):
            m.preview("backfill", [7, 7])
        for limit in (0, 11):
            with self.assertRaises(ValueError):
                m.preview("backfill", filter_name="all", limit=limit)
        plan = m.preview("backfill", [7])
        with self.assertRaisesRegex(ValueError, "exact preview"):
            m.request(plan, self.receipt, "0" * 64)
        changed = deepcopy(plan)
        changed["items"][0]["id"] = 10
        self.planfile.write_text(json.dumps(changed))
        with self.assertRaisesRegex(ValueError, "Invalid frozen"):
            m.validated_plan(self.planfile)
        with patch.object(m.time, "time", return_value=NOW + m.LIFETIME + 1), self.assertRaisesRegex(ValueError, "expired"):
            m.request(plan, self.receipt, plan["digest"])
        self.gh.enabled = False
        with self.assertRaisesRegex(ValueError, "stopped"):
            m.request(plan, self.files / "other", plan["digest"])
        self.assertFalse(self.gh.writes)

    def test_action_authorization_binds_policy_time_members_and_each_item(self):
        plan = m.preview("backfill", [7, 8, 10])
        self.submit(plan)
        inputs = self.gh.writes[0][2]["inputs"]
        bound = json.loads(inputs["proof"])
        self.assertEqual(len(bound["members"]), 2)  # No fingerprint or identifier for the private item.
        original = dict(inputs)
        for change in ({"issued": str(NOW - 1)}, {"authorization": "0" * 64}, {"expected": "0" * 64},
                       {"proof": json.dumps({**bound, "members": bound["members"][:1]})}):
            with self.subTest(change=change):
                inputs.update(change)
                with self.assertRaisesRegex(ValueError, "Not a member"):
                    self.receive()
                inputs.update(original)
        # A real fingerprint for another authorized item still cannot substitute that item's evidence.
        inputs["expected"] = bound["members"][1]
        with self.assertRaisesRegex(ValueError, "Ineligible or changed"):
            self.receive()
        self.assertEqual(len(self.gh.writes), 2)

    def test_lost_dispatch_response_partial_batch_reconciles_without_resubmission(self):
        plan = m.preview("backfill", [7, 10])
        self.gh.lose_response = "7"
        status, result = self.submit(plan)
        self.assertEqual(status, 1)
        self.assertEqual([r["state"] for r in result["items"]], ["uncertain", "submitted"])
        self.assertEqual(self.receipt.stat().st_mode & 0o777, 0o600)
        submitted = deepcopy(self.gh.writes)
        # A successful run alone (e.g. skipped jobs while paused) is not evidence that intake ran.
        self.gh.intake[0].update(status="completed", conclusion="success")
        self.gh.intake[1].update(status="completed", conclusion="failure")
        result = self.submit(plan)[1]  # Existing receipt is read-only.
        self.assertEqual([r["state"] for r in result["items"]], ["intake-finished", "not-confirmed"])
        self.assertEqual(result["items"][0]["runs"], [m.s.RUN + "101"])
        with patch.object(m.s, "api", side_effect=lambda path: {"jobs": []} if "/jobs?" in path else self.gh.api(path)):
            self.assertEqual(m.reconcile(plan, self.receipt)["items"][0]["state"], "not-confirmed")
        self.gh.intake.clear()  # No longer visible: absence must never be treated as permission to retry.
        result = self.submit(plan)[1]
        self.assertEqual([r["state"] for r in result["items"]], ["unconfirmed-do-not-repeat"] * 2)
        self.assertEqual(self.gh.writes, submitted)

    def test_interrupted_journal_does_not_authorize_unrecorded_items(self):
        plan = m.preview("backfill", [7, 10])
        self.receipt.write_text(json.dumps(m.journal_header(plan)) + '\n{"id":7,"sta', encoding="utf-8")
        status, result = self.submit(plan)
        self.assertEqual(status, 1)
        self.assertEqual([r["state"] for r in result["items"]], ["unconfirmed-do-not-repeat"] * 2)
        self.assertFalse(self.gh.writes)

    def test_trusted_worker_rechecks_content_privacy_ownership_and_policy(self):
        plan = m.preview("backfill", [7])
        self.submit(plan)
        for changes in ({"body": "Amended scope"}, {"labels": [{"name": "security"}]},
                        {"assignees": [{"id": 51}]}, {"state": "closed"}):
            with self.subTest(changes=changes):
                self.gh.issues[7] = issue(7) | changes
                with self.assertRaisesRegex(ValueError, "Ineligible or changed"):
                    self.receive()
        self.gh.issues[7] = issue(7)
        self.gh.branches["main"] = DEV
        with self.assertRaisesRegex(ValueError, "Policy revision changed"):
            self.receive()
        self.gh.branches["main"] = POLICY
        self.assertEqual(len(self.gh.writes), 1)
        self.receive()
        self.assertEqual(self.gh.writes[-1][1], "actions/workflows/community-triage.lock.yml/dispatches")
        self.assertEqual(self.gh.writes[-1][2]["inputs"]["revision"], plan["items"][0]["evidence"]["revision"])

    def test_workflow_replays_partial_history_and_remote_duplicates_do_not_route_again(self):
        plan = m.preview("backfill", [7])
        self.submit(plan)
        with patch.dict(os.environ, GITHUB_RUN_ATTEMPT="2"), self.assertRaisesRegex(ValueError, "Do not rerun"):
            self.receive()
        with patch.object(m, "intake_runs", return_value=[]), self.assertRaisesRegex(ValueError, "not visible"):
            self.receive()
        with patch.object(m.s, "api", return_value={"total_count": 101, "workflow_runs": []}), \
                self.assertRaisesRegex(ValueError, "Incomplete"):
            m.intake_runs(NOW)
        self.gh.intake.append(dict(self.gh.intake[0], id=99, run_number=1))
        self.gh.intake[0]["run_number"] = 2
        with self.assertRaisesRegex(ValueError, "Earlier request"):
            self.receive()
        self.assertEqual(len(self.gh.writes), 1)

    def test_guarded_external_retarget_and_snapshot_never_select_a_new_revision(self):
        self.gh.pr["base"].update(ref="main", sha=POLICY)
        plan = m.preview("backfill", [10])
        self.assertEqual(plan["items"][0]["effect"], "retarget-review")
        self.submit(plan)
        self.gh.branches[m.s.BASE] = DEV
        with self.assertRaisesRegex(ValueError, "changed"):
            self.receive()
        self.assertEqual(len(self.gh.writes), 1)
        self.gh.branches[m.s.BASE] = TARGET
        self.receive()
        self.assertIn(("PATCH", "pulls/10", {"base": m.s.BASE}), self.gh.writes)
        self.assertEqual(self.gh.writes[-1][2]["inputs"], {"number": "10", "head": HEAD, "base": TARGET})
        self.receipt = self.files / "snapshot.jsonl"
        plan = m.preview("promotion")
        self.submit(plan)
        before = len(self.gh.writes)
        self.gh.branches["development"] = HEAD
        with self.assertRaisesRegex(ValueError, "changed"):
            self.receive(1)
        self.assertEqual(len(self.gh.writes), before)
        self.gh.branches["development"] = DEV
        self.receive(1)
        self.assertEqual(self.gh.writes[-2][2], {"ref": f"refs/heads/community-promotion/{TARGET}", "sha": TARGET})
        self.assertTrue(self.gh.writes[-1][2]["draft"])
        self.assertEqual(self.gh.writes[-1][2]["base"], "development")
        self.assertFalse(m.promotion()["eligible"])
