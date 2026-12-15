"""Exercise events and authority boundaries without GitHub credentials or model calls."""

import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import steward as s


HEAD, BASE, POLICY, TREE = (ch * 40 for ch in "abcd")


class StewardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.eventfile = Path(tmp.name, "event.json")
        self.resultfile = Path(tmp.name, "result.json")
        env = patch.dict(os.environ, GITHUB_EVENT_PATH=str(self.eventfile), GITHUB_SHA=POLICY, COMMUNITY_ACTIVE="true",
                         GITHUB_REPOSITORY=s.REPO, GITHUB_REF="refs/heads/main", GITHUB_RUN_ID="11",
                         GITHUB_RUN_ATTEMPT="1", RUNNER_TEMP=tmp.name, ITEM="7", GH_AW_DETECTION_CONCLUSION="success",
                         GH_AW_AGENT_OUTPUT=str(self.resultfile), HEAD_SHA=HEAD, BASE_SHA=BASE,
                         EXPECTED_APP="22", IMPLEMENTER_LOGIN="author[bot]", TESTED_MERGE=TREE, TEST_RESULT="success")
        env.start()
        self.addCleanup(env.stop)
        self.issue = {"state": "open", "number": 7, "title": "Incorrect total", "body": "Zero is not missing.",
                      "user": {"id": 9, "login": "contributor", "type": "User"}, "assignees": []}
        self.pr = {"state": "open", "number": 7, "draft": False, "base": {"ref": s.BASE, "sha": BASE,
                   "repo": {"full_name": s.REPO}}, "head": {"ref": "fix", "sha": HEAD, "repo": {"full_name": "contributor/TinyTroupe"}},
                   "user": self.issue["user"], "changed_files": 1, "commits": 1, "mergeable": True, "mergeable_state": "clean",
                   "merge_commit_sha": TREE, "labels": []}
        self.decision = {"number": 7, "head": HEAD, "base": BASE, "policy": POLICY, "run": 11, "attempt": 1,
                         "scores": ["2"] * 3, "tests": [], "verdict": "integrate"}
        self.calls = []
        transport = patch.object(s, "api", side_effect=self.api)
        transport.start()
        self.addCleanup(transport.stop)

    def api(self, path, method="GET", body=None, raw=False):
        self.calls.append((path, method, body))
        if method == "PATCH" and path == "pulls/7":
            self.pr["base"]["ref"] = body["base"]
            return self.pr
        if method == "POST":
            return {"app": {"id": 22}} if path == "check-runs" else {}
        if path.startswith("branches/"):
            return {"protected": True, "commit": {"sha": BASE if path == f"branches/{s.BASE}" else POLICY}}
        if path == "actions/workflows/community-intake.yml":
            return {"state": "active"}
        if path.startswith("rules/branches/") and not path.endswith(s.BASE):
            return [{"type": "update"}, {"type": "pull_request", "parameters": {
                "required_approving_review_count": 1, "dismiss_stale_reviews_on_push": True}}]
        if path == f"rules/branches/{s.BASE}":
            return [{"type": "non_fast_forward"}, {"type": "pull_request",
                    "parameters": {"required_review_thread_resolution": True}}, {"type": "required_status_checks",
                    "parameters": {"strict_required_status_checks_policy": True, "required_status_checks": [
                        {"context": s.CLA[0], "integration_id": s.CLA[1]}, {"context": s.CI, "integration_id": 22}]}}]
        if path == "issues/7":
            return self.issue
        if path == "pulls/7":
            return self.pr
        if path.startswith("pulls/7/commits?"):
            return [{"sha": HEAD}]
        if path.startswith("pulls/7/reviews?"):
            return []
        if path == "issues/7/labels/community%3Achecking-base" and method == "DELETE":
            return []
        if path.startswith("pulls/7/files?"):
            return [{"filename": "docs/guides/results.md", "patch": "@@ -1 +1 @@\n-old\n+new",
                     "additions": 1, "deletions": 1, "changes": 2, "status": "modified"}]
        if path.startswith(("issues/7/comments?", "issues/7/timeline?", "git/matching-refs/")):
            return []
        if path.startswith("collaborators/"):
            return {"permission": "read"}
        if "event=workflow_dispatch" in path:
            return {"workflow_runs": []}
        if path == f"git/commits/{TREE}":
            return {"parents": [{"sha": BASE}, {"sha": HEAD}]}
        if "check-runs?" in path:
            name, app = s.CLA if "license" in path else (s.CI, 22)
            return {"check_runs": [{"name": name, "app": {"id": app}, "head_sha": HEAD, "conclusion": "success"}]}
        if path == "pulls/7/merge" and method == "PUT":
            return {"merged": True}
        self.fail(f"Unexpected API operation {method} {path}")

    def event(self, kind, value):
        self.eventfile.write_text(json.dumps(value))
        os.environ["GITHUB_EVENT_NAME"] = kind

    def test_actionable_public_issue_dispatches_a_linked_implementation(self):
        self.event("issues", {"action": "opened", "issue": self.issue})
        s.route()
        path, method, payload = self.calls[-1]
        self.assertEqual((path, method, payload["ref"]), ("actions/workflows/community-triage.lock.yml/dispatches", "POST", "main"))
        os.environ["REVISION"] = payload["inputs"]["revision"]
        self.resultfile.write_text(json.dumps({"items": [{"type": "triage_result", "disposition": "implement",
                                   "category": "bug", "reason": "R04: preserve the recorded zero."}]}))
        s.triage()
        self.assertEqual(self.calls[-1][0], "actions/workflows/community-implement.lock.yml/dispatches")
        s.eligible()
        self.issue["body"] = "The reporter changed the scope."
        with self.assertRaisesRegex(ValueError, "changed"):
            s.eligible()

    def test_new_fork_is_retargeted_and_fresh_review_uses_new_base(self):
        self.issue["pull_request"] = {}
        self.pr["base"]["ref"] = "main"
        self.event("pull_request_target", {"action": "opened", "pull_request": self.pr})
        s.route()
        self.assertIn(("pulls/7", "PATCH", {"base": s.BASE}), self.calls)
        self.assertEqual(self.calls[-1][2]["inputs"], {"number": "7", "head": HEAD, "base": BASE})

    def test_old_activity_and_release_branches_are_not_retargeted(self):
        self.issue["pull_request"] = {}
        self.pr["base"]["ref"] = "development"
        self.event("pull_request_target", {"action": "synchronize", "pull_request": self.pr})
        s.route()
        self.pr["head"]["repo"]["full_name"] = s.REPO
        self.event("pull_request_target", {"action": "opened", "pull_request": self.pr})
        s.route()
        self.assertFalse(any(method != "GET" for _, method, _ in self.calls))

    def test_base_change_with_extra_commits_leaves_the_hold_in_place(self):
        self.issue["pull_request"] = {}
        self.pr["base"]["ref"] = "main"
        self.event("pull_request_target", {"action": "opened", "pull_request": self.pr})
        with patch.object(s, "diff_identity", side_effect=[([HEAD], []), ([BASE, HEAD], [])]):
            s.route()
        self.assertIn(("issues/7/labels", "POST", {"labels": ["community:checking-base"]}), self.calls)
        self.assertFalse(any(m == "DELETE" or p.endswith("/dispatches") for p, m, _ in self.calls))

    def test_review_requires_clean_detection_and_distinct_passing_dimensions(self):
        result = {"type": "review_result", "verdict": "integrate", "quality": "2", "alignment": "2", "safety": "?",
                  "evidence": "R11: test preserves a recorded zero."}
        self.resultfile.write_text(json.dumps({"items": [result]}))
        with self.assertRaisesRegex(ValueError, "three passing"):
            s.review()
        os.environ["GH_AW_DETECTION_CONCLUSION"] = "warning"
        with self.assertRaisesRegex(ValueError, "Threat detection"):
            s.review()
        self.assertFalse(any(method != "GET" for _, method, _ in self.calls))

    def test_gate_requires_exact_revisions_complete_diff_and_both_rename_paths(self):
        self.assertEqual(s.verify_candidate(self.decision)[1], [])
        self.pr["base"]["sha"] = HEAD
        with self.assertRaisesRegex(ValueError, "moved"):
            s.verify_candidate(self.decision)
        self.pr["base"]["sha"] = BASE
        file = self.api("pulls/7/files?", "GET")[0]
        for extra in ({"previous_filename": ".github/workflows/ci.yml"}, {"additions": 10}):
            with self.subTest(extra=extra), patch.object(s, "pages", return_value=[dict(file, **extra)]):
                with self.assertRaises(ValueError):
                    s.verify_candidate(self.decision)

    def test_conditional_merge_only_after_current_independent_checks(self):
        reviews = {"data": {"repository": {"pullRequest": {"reviewDecision": None, "reviewThreads": {
            "pageInfo": {"hasNextPage": False}, "nodes": []}}}}}
        with patch.object(s, "reviewed_decision", return_value=self.decision), \
             patch.object(s.subprocess, "check_output", return_value=json.dumps(reviews).encode()):
            s.merge()
            self.assertEqual(self.calls[-1], ("pulls/7/merge", "PUT", {"sha": HEAD, "merge_method": "squash"}))
            self.calls.clear()
            os.environ["TEST_RESULT"] = "failure"
            with self.assertRaisesRegex(ValueError, "CI did not pass"):
                s.merge()
            self.assertFalse(any(m == "PUT" for _, m, _ in self.calls))
            self.calls.clear()
            os.environ["TEST_RESULT"] = "success"
            with patch.object(s, "writes_enabled", side_effect=ValueError("Community writes are stopped")):
                with self.assertRaisesRegex(ValueError, "writes are stopped"):
                    s.merge()
            self.assertFalse(any(m == "PUT" for _, m, _ in self.calls))

    def test_same_check_name_from_another_app_cannot_authorize_merge(self):
        def wrong_app(path, *args, **kwargs):
            value = self.api(path, *args, **kwargs)
            if "license%2Fcla" in path:
                value["check_runs"][0]["app"]["id"] = 1
            return value

        with patch.object(s, "reviewed_decision", return_value=self.decision), patch.object(s, "api", side_effect=wrong_app):
            with self.assertRaisesRegex(ValueError, "expected App"):
                s.merge()
        self.assertFalse(any(m == "PUT" for _, m, _ in self.calls))

    def test_suspected_vulnerability_never_echoes_report_or_dispatches_work(self):
        os.environ["REVISION"] = s.issue_revision(self.issue)
        self.resultfile.write_text(json.dumps({"items": [{"type": "triage_result", "disposition": "private-report",
                                    "reason": "Sensitive report details", "category": "bug"}]}))
        s.triage()
        messages = [str(body) for _, method, body in self.calls if method != "GET"]
        self.assertEqual(len(messages), 1)
        self.assertIn("msrc.microsoft.com", messages[0])
        self.assertNotIn("Sensitive report details", messages[0])

    def test_missing_protection_or_stop_state_prevents_activation(self):
        self.event("push", {})
        with patch.dict(os.environ, COMMUNITY_ACTIVE="false"), self.assertRaisesRegex(ValueError, "not enabled"):
            s.route()
        with patch.object(s, "current_branch", return_value={"protected": False, "commit": {"sha": POLICY}}):
            with self.assertRaisesRegex(ValueError, "protect main"):
                s.ready()
        self.assertFalse(any(m != "GET" for _, m, _ in self.calls))

    def test_disabled_intake_stops_before_reading_or_routing_an_issue(self):
        """A dormant installation must not dispatch or contact GitHub on new issues."""
        self.event("issues", {"issue": self.issue})
        for value in ("", "false"):
            with patch.dict(os.environ, COMMUNITY_ACTIVE=value), self.assertRaisesRegex(ValueError, "not enabled"):
                s.route()
        self.assertEqual(self.calls, [])

    def test_decision_is_read_only_from_current_official_run_and_exact_job(self):
        archive = io.BytesIO()
        with ZipFile(archive, "w") as z:
            z.writestr("community-decision.json", json.dumps(self.decision))
        event = {"workflow_id": 3, "path": ".github/workflows/community-review.lock.yml", "event": "workflow_dispatch",
                 "head_repository": {"full_name": s.REPO}, "conclusion": "success", "head_branch": "main",
                 "head_sha": POLICY, "id": 11, "run_attempt": 1}
        self.event("workflow_run", {"workflow_run": event})
        replies = {"actions/workflows/community-review.lock.yml": {"id": 3}, "actions/runs/11/attempts/1/jobs?per_page=100":
                   {"jobs": [{"name": "review_result", "conclusion": "success"}]}, "actions/runs/11/artifacts?name=community-decision-1":
                   {"total_count": 1, "artifacts": [{"id": 4, "expired": False, "size_in_bytes": 1000}]},
                   "actions/artifacts/4/zip": archive.getvalue()}
        with patch.object(s, "api", side_effect=lambda path, **kw: replies[path]):
            self.assertEqual(s.reviewed_decision(), self.decision)
            event["event"] = "pull_request"
            self.event("workflow_run", {"workflow_run": event})
            with self.assertRaisesRegex(ValueError, "Untrusted"):
                s.reviewed_decision()
