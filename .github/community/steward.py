"""Trusted GitHub Actions entry points for the TinyTroupe community branch."""

import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import quote
import zipfile


REPO = "microsoft/TinyTroupe"
BASE = "community-next"
CLA = ("license/cla", 95686)  # Microsoft GitHub Policy Service
CI = "TinyTroupe community verification"
HOLDS = {"community:needs-maintainer", "community:checking-base", "do-not-merge"}
RUN = "https://github.com/" + REPO + "/actions/runs/"
TEST = re.compile(r"tests/(?:unit|scenarios)/test_[A-Za-z0-9_]+\.py\Z")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def number(value):
    require(re.fullmatch(r"[1-9][0-9]{0,15}", str(value)), "Invalid GitHub item number")
    return int(value)


def sha(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{40}", value), "Invalid Git revision")
    return value


def api(path, method="GET", body=None, raw=False):
    """Keep the credential, host, and repository out of all agent-provided data."""
    args = ["gh", "api", "--hostname", "github.com", "-X", method, f"repos/{REPO}/{path}"]
    if body is not None:
        args += ["--input", "-"]
    result = subprocess.run(args, input=json.dumps(body).encode() if body is not None else None,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
    return result if raw else json.loads(result) if result.strip() else None


def pages(path):
    rows = []
    for page in range(1, 32):
        batch = api(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        rows.extend(batch)
        if len(batch) < 100:
            return rows
    raise ValueError("Incomplete GitHub listing; needs maintainer")


def current_branch(branch):
    return api(f"branches/{branch}")


def ready():
    require(os.environ["GITHUB_REPOSITORY"] == REPO and os.environ["GITHUB_REF"] == "refs/heads/main",
            "Community maintenance runs only from official main")
    require(current_branch("main")["commit"]["sha"] == os.environ["GITHUB_SHA"],
            "Policy revision changed; dispatch again from main")
    for branch in ("main", "development", BASE):
        require(current_branch(branch)["protected"], f"Administrator must protect {branch}")


def required_checks(app_id):
    """Require effective GitHub rules, not a local assertion that protection is configured."""
    for branch in ("main", "development"):
        rules = api(f"rules/branches/{branch}")
        require(any(r["type"] == "pull_request" and r["parameters"]["required_approving_review_count"] >= 1
                    and r["parameters"]["dismiss_stale_reviews_on_push"] for r in rules)
                and any(r["type"] == "update" for r in rules), f"{branch} needs maintainer-only update rules")
    rules = api(f"rules/branches/{BASE}")
    sets = [r["parameters"] for r in rules if r["type"] == "required_status_checks"]
    require(any(s["strict_required_status_checks_policy"] for s in sets)
            and any(r["type"] == "non_fast_forward" for r in rules)
            and any(r["type"] == "pull_request" and r["parameters"]["required_review_thread_resolution"]
                    for r in rules), "Missing strict integration, thread-resolution, or force-push rules")
    checks = {(c["context"], number(c["integration_id"])) for s in sets for c in s["required_status_checks"]}
    require({CLA, (CI, number(app_id))} <= checks, "Require community CI and CLA from their pinned Apps")
    return checks


def writes_enabled():
    require(api("actions/workflows/community-intake.yml")["state"] == "active", "Community writes are stopped")


class IncompleteRunHistory(ValueError):
    """Absence from a truncated or changing Actions listing is not evidence."""


def complete_runs(query):
    """Return all runs for a filtered workflow query or refuse an uncertain negative."""
    rows = []
    total = None
    for page in range(1, 11):
        response = api(f"{query}&per_page=100&page={page}")
        count, batch = response.get("total_count"), response.get("workflow_runs")
        # A saturated result can be GitHub's 1,000-result search ceiling.
        if (type(count) is not int or not 0 <= count < 1000 or total not in (None, count)
                or not isinstance(batch, list) or len(batch) != min(100, count - len(rows))):
            raise IncompleteRunHistory("Incomplete workflow history; inspect Actions")
        total = count
        rows.extend(batch)
        if len(rows) == total:
            ids = {r.get("id") for r in rows}
            if None not in ids and len(ids) == total:
                return rows
            break
    raise IncompleteRunHistory("Incomplete workflow history; inspect Actions")


def matching_worker(workflow, policy, *, complete=False, **inputs):
    filename = f"actions/workflows/community-{workflow}.lock.yml"
    title = "/".join([f"community-{workflow}", *(str(v) for v in inputs.values())])
    query = f"{filename}/runs?branch=main&event=workflow_dispatch"
    runs = (complete_runs(f"{query}&head_sha={sha(policy)}") if complete
            else api(f"{query}&per_page=100")["workflow_runs"])
    return next((r for r in runs if r["display_title"] == title and r["head_sha"] == policy
                 and (r["status"] != "completed" or r["conclusion"] == "success")), None)


def dispatch(workflow, force=False, complete=False, **inputs):
    if not force and matching_worker(workflow, os.environ["GITHUB_SHA"], complete=complete, **inputs):
        return "Worker already running or successful for this revision."
    api(f"actions/workflows/community-{workflow}.lock.yml/dispatches", "POST",
        {"ref": "main", "inputs": {k: str(v) for k, v in inputs.items()}})
    return f"Dispatched {workflow} on main."


def public_text(value):
    """Keep automated feedback plain text; never publish executable markup or mentions."""
    require(isinstance(value, str) and 8 <= len(value.strip()) <= 1800, "Invalid feedback length")
    require(not re.search(r"https?://|<|>|!?\[|@\w|[\x00-\x08\x0b-\x1f]", value),
            "Feedback contains a link, mention, markup or control character")
    return value.strip()


def comment(n, message):
    body = message + "\n\n[Community workflow run](" + RUN + str(number(os.environ["GITHUB_RUN_ID"])) + ")"
    prior = pages(f"issues/{n}/comments")
    if not any(c["user"]["type"] == "Bot" and c["body"].split("\n\n[Community workflow run](")[0] == message
               for c in prior):
        api(f"issues/{n}/comments", "POST", {"body": body})


def issue_revision(issue, comments=None):
    if comments is None:
        comments = pages(f"issues/{issue['number']}/comments")
    comments = [(c["id"], c["updated_at"], c["body"]) for c in comments
                if c["user"]["type"] != "Bot"]
    state = [issue["title"], issue["body"], issue["state"], sorted(a["id"] for a in issue["assignees"]), comments]
    return hashlib.sha256(json.dumps(state, ensure_ascii=True).encode()).hexdigest()


def existing_work(issue):
    if issue["assignees"]:
        return True
    for event in pages(f"issues/{issue['number']}/timeline"):
        source = (event.get("source") or {}).get("issue") or {}
        if source.get("pull_request") and source.get("state") == "open":
            return True
    return False


def eligible():
    issue = api(f"issues/{number(os.environ['ITEM'])}")
    require("pull_request" not in issue and issue["state"] == "open" and not existing_work(issue)
            and issue_revision(issue) == os.environ["REVISION"], "Issue changed or work already exists")
    require(not implementation_branch_exists(issue["number"]), "Implementation branch already exists; inspect it before retrying")


def implementation_branch_exists(n):
    ref = f"refs/heads/community-work/issue-{number(n)}"
    return any(r["ref"] == ref for r in api("git/matching-refs/" + ref.removeprefix("refs/")))


def live_pr(n, head=None, base=None):
    pr = api(f"pulls/{n}")
    require(pr["base"]["repo"]["full_name"] == REPO and pr["base"]["ref"] == BASE
            and pr["state"] == "open" and not pr["draft"], "PR is not open and ready against community-next")
    if head is not None:
        require(pr["head"]["sha"] == sha(head) and pr["base"]["sha"] == sha(base)
                and current_branch(BASE)["commit"]["sha"] == base,
                "Head or base moved; fresh review required")
    return pr


def diff_identity(pr):
    """Retargeting must not silently introduce other contributors' commits or change the patch."""
    if not (0 < pr["changed_files"] <= 20 and 0 < pr["commits"] <= 100):
        return None
    files = pages(f"pulls/{pr['number']}/files")
    commits = pages(f"pulls/{pr['number']}/commits")
    if len(files) != pr["changed_files"] or len(commits) != pr["commits"] or any(not f.get("patch") for f in files):
        return None
    patches = sorted((f["filename"], f.get("previous_filename"), f["status"], f["patch"]) for f in files)
    return ([c["sha"] for c in commits], patches)


def can_retarget(pr):
    if (pr["base"]["ref"] not in {"main", "development"} or pr["user"]["type"] != "User"
            or not pr["head"]["repo"] or pr["head"]["repo"]["full_name"] == REPO):
        return False
    if pr.get("author_association") in {"NONE", "CONTRIBUTOR", "FIRST_TIMER", "FIRST_TIME_CONTRIBUTOR"}:
        return True
    return api(f"collaborators/{quote(pr['user']['login'], safe='')}/permission")["permission"] in {"none", "read", "triage"}


def route():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    kind = os.environ["GITHUB_EVENT_NAME"]
    required_checks(os.environ["EXPECTED_APP"])
    if kind == "push":
        require(os.environ.get("COMMUNITY_ACTIVE") == "true", "Administrator has not enabled community intake")
        print("Official branches present and protected; public event routing active.")
        return
    if kind == "workflow_dispatch":
        n = number(event["inputs"]["number"])
    else:
        n = number((event.get("pull_request") or event["issue"])["number"])
    issue = api(f"issues/{n}")
    if issue["state"] != "open":
        return
    if kind == "issue_comment" and ("pull_request" in issue or event["comment"]["user"]["id"] != issue["user"]["id"]):
        return
    pr = api(f"pulls/{n}") if "pull_request" in issue else None
    route_item(issue, pr, retarget=event.get("action") == "opened" or kind == "workflow_dispatch",
               force=kind == "workflow_dispatch")


def route_item(issue, pr, *, retarget, force=False, revision=None, target=None):
    """Route observed metadata. A frozen request never silently selects a newer revision."""
    n = number(issue["number"])
    if pr is None:
        if issue["user"]["type"] != "Bot":
            return dispatch("triage", force=force, complete=revision is not None, number=n,
                            revision=revision or issue_revision(issue))
        return
    if pr["base"]["ref"] != BASE:
        if not retarget or not can_retarget(pr):
            return
        before = diff_identity(pr)
        if target is not None:
            latest = api(f"pulls/{n}")
            require(latest["state"] == "open" and not latest["draft"] and latest["base"]["ref"] == pr["base"]["ref"]
                    and latest["base"]["sha"] == pr["base"]["sha"] and latest["base"]["repo"]["full_name"] == REPO
                    and latest["head"]["sha"] == pr["head"]["sha"] and not any(l["name"] in HOLDS for l in latest["labels"])
                    and current_branch(BASE)["commit"]["sha"] == target, "Retarget revisions or holds changed; preview again")
        api(f"issues/{n}/labels", "POST", {"labels": ["community:checking-base"]})
        api(f"pulls/{n}", "PATCH", {"base": BASE})
        comment(n, "Community contributions integrate through `community-next`. I retargeted this PR"
                " and will review its full diff against the new base. Its commits and author are unchanged.")
        changed = api(f"pulls/{n}")
        if (before is None or changed["head"]["sha"] != pr["head"]["sha"] or diff_identity(changed) != before
                or (target is not None and changed["base"]["sha"] != target)):
            comment(n, "Changing the base changed the commit range or patch, or the comparison was incomplete. "
                    "Please rebase onto `community-next`; a maintainer must verify the intended diff "
                    "and clear `community:checking-base` before integration.")
            return "Retargeted with hold; maintainer verification required. No review dispatched."
        api(f"issues/{n}/labels/community%3Achecking-base", "DELETE")
    if not pr["draft"]:
        pr = live_pr(n, pr["head"]["sha"], target) if target is not None else live_pr(n)
        issue_branch = re.fullmatch(r"community-work/issue-([1-9]\d*)", pr["head"]["ref"])
        if (issue_branch and pr["head"]["repo"]["full_name"] == REPO
                and pr["user"]["login"] == os.environ["IMPLEMENTER_LOGIN"]):
            source = number(issue_branch[1])
            comment(source, f"Implementation PR: https://github.com/{REPO}/pull/{n}. It goes through community review.")
            if not re.search(rf"#{source}\b", pr["body"] or ""):
                comment(n, f"Implements issue https://github.com/{REPO}/issues/{source}.")
        return dispatch("review", force=force, complete=target is not None, number=n,
                        head=pr["head"]["sha"], base=pr["base"]["sha"])


def agent_result(kind):
    require(os.environ.get("GH_AW_DETECTION_CONCLUSION") == "success", "Threat detection did not clear output")
    items = json.loads(Path(os.environ["GH_AW_AGENT_OUTPUT"]).read_text())["items"]
    results = [i for i in items if i["type"] == kind]
    require(len(results) == 1, f"Expected exactly one {kind}")
    return results[0]


def triage():
    n = number(os.environ["ITEM"])
    issue = api(f"issues/{n}")
    require("pull_request" not in issue and issue["state"] == "open"
            and issue_revision(issue) == os.environ["REVISION"], "Issue changed; fresh triage required")
    result = agent_result("triage_result")
    disposition = result["disposition"]
    require(disposition in {"implement", "needs-information", "needs-maintainer", "support", "duplicate",
                            "private-report"}, "Unknown issue disposition")
    if disposition == "private-report":
        comment(n, "Please report suspected security issues privately through "
                "[MSRC](https://msrc.microsoft.com/create-report), not in this thread. See `SECURITY.md`.")
        return
    require(result["category"] in {"bug", "feature", "study", "other"}, "Unknown issue category")
    message = public_text(result["reason"])
    if disposition == "implement" and existing_work(issue):
        comment(n, "Work on this issue is already assigned or linked. I will not open a competing PR.")
        return
    label = "community:" + (result["category"] if disposition == "implement" else disposition)
    api(f"issues/{n}/labels", "POST", {"labels": [label]})
    comment(n, f"**{disposition.capitalize()}.** {message}")
    if disposition == "implement":
        require(result["category"] != "other", "Not an implementable issue type")
        dispatch("implement", number=n, revision=os.environ["REVISION"])


def blocked():
    n = number(os.environ["ITEM"])
    reason = public_text(agent_result("issue_blocked")["reason"])
    comment(n, "**Implementation blocked.** " + reason)


def review():
    n = number(os.environ["ITEM"])
    head, base = sha(os.environ["HEAD_SHA"]), sha(os.environ["BASE_SHA"])
    live_pr(n, head, base)
    result = agent_result("review_result")
    verdict = result["verdict"]
    scores = [result[k] for k in ("quality", "safety", "alignment")]
    require(all(s in ("2", "1", "0", "?") for s in scores)
            and verdict in {"integrate", "request-changes", "decline", "needs-maintainer"}, "Invalid review")
    evidence = public_text(result["evidence"])
    require(verdict != "integrate" or scores == ["2"] * 3, "Integrate requires three passing dimensions")
    tests = result.get("tests", "").split()
    require(len(tests) <= 8 and all(TEST.fullmatch(t) for t in tests), "Invalid offline test selection")
    decision = {"number": n, "head": head, "base": base, "policy": sha(os.environ["GITHUB_SHA"]),
                "run": number(os.environ["GITHUB_RUN_ID"]), "attempt": number(os.environ["GITHUB_RUN_ATTEMPT"]),
                "verdict": verdict, "scores": scores, "tests": tests, "evidence": evidence}
    comment(n, f"**{verdict.capitalize()}** at `{head[:12]}`. {evidence}")
    Path(os.environ["RUNNER_TEMP"], "community-decision.json").write_text(json.dumps(decision))


def reviewed_decision():
    """Read one bounded, inert JSON object from the completed trusted review attempt."""
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["workflow_run"]
    workflow = api("actions/workflows/community-review.lock.yml")
    require(event["workflow_id"] == workflow["id"] and event["path"] == ".github/workflows/community-review.lock.yml"
            and event["event"] == "workflow_dispatch" and event["conclusion"] == "success"
            and event["head_repository"]["full_name"] == REPO and event["head_branch"] == "main"
            and event["head_sha"] == os.environ["GITHUB_SHA"], "Untrusted or obsolete review run")
    run, attempt = number(event["id"]), number(event["run_attempt"])
    jobs = api(f"actions/runs/{run}/attempts/{attempt}/jobs?per_page=100")["jobs"]
    require(any(j["name"] == "review_result" and j["conclusion"] == "success" for j in jobs),
            "No completed trusted decision job")
    artifacts = api(f"actions/runs/{run}/artifacts?name=community-decision-{attempt}")
    require(artifacts["total_count"] == 1, "Missing or ambiguous review record")
    art, = artifacts["artifacts"]
    require(not art["expired"] and art["size_in_bytes"] <= 16384, "Expired or oversized review artifact")
    archive = zipfile.ZipFile(io.BytesIO(api(f"actions/artifacts/{number(art['id'])}/zip", raw=True)))
    with archive:
        entry, = archive.infolist()
        require(entry.filename == "community-decision.json" and entry.file_size <= 8192, "Invalid review artifact")
        record = json.loads(archive.read(entry))
    require(record["run"] == run and record["attempt"] == attempt and record["policy"] == event["head_sha"],
            "Review provenance mismatch")
    return record


def permitted_path(path):
    """Conservative unattended subset. Everything else remains eligible for human review."""
    if not re.fullmatch(r"(?:[A-Za-z0-9_ ()-]+/)*[A-Za-z0-9_ ().-]+", path):
        return False
    if any(p.startswith(".") or p.lower() in {"agents.md", "claude.md", "codeowners", "conftest.py"}
           for p in path.split("/")):
        return False
    return (path.startswith(("examples/", "studies/")) and path.endswith((".md", ".ipynb"))
            or path.startswith("docs/") and path.endswith(".md")
            or bool(TEST.fullmatch(path))
            or re.fullmatch(r"tinytroupe/(?:utils|extraction|tools)/[a-z][a-z0-9_]*\.py", path) is not None)


def verify_candidate(d):
    require(d["verdict"] == "integrate" and d["scores"] == ["2"] * 3, "Not approved for integration")
    n = number(d["number"])
    pr = live_pr(n, d["head"], d["base"])
    files = pages(f"pulls/{n}/files")
    require(0 < len(files) == pr["changed_files"] <= 20, "Incomplete or excessive diff")
    require(sum(f["changes"] for f in files) <= 1500, "Diff too large for unattended review")
    for f in files:
        require(permitted_path(f["filename"]) and permitted_path(f.get("previous_filename", f["filename"]))
                and f.get("patch") and f["changes"] <= 1500, "Reserved path or unreviewable diff")
        lines = f["patch"].splitlines()
        require(sum(line.startswith("+") for line in lines) == f["additions"]
                and sum(line.startswith("-") for line in lines) == f["deletions"], "Truncated file patch")
    tests = set(d["tests"])
    tests.update(f["filename"] for f in files if f["status"] != "removed" and TEST.fullmatch(f["filename"]))
    require(len(tests) <= 20 and all(TEST.fullmatch(t) for t in tests), "Invalid test paths")
    require(tests or not any(f["filename"].endswith(".py") for f in files), "No behavioral test identified")
    return pr, sorted(tests)


def output(key, value):
    require("\n" not in str(value), "Multiline Actions output is not permitted")
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print(f"{key}={value}", file=out)


def prepare():
    d = reviewed_decision()
    if d["verdict"] != "integrate":
        print("No merge requested.")
        return
    pr, tests = verify_candidate(d)
    for k in ("number", "head", "base"):
        output(k, d[k])
    output("merge", sha(pr["merge_commit_sha"]))
    output("tests", " ".join(tests))


def merge():
    d = reviewed_decision()
    pr, _ = verify_candidate(d)
    tested = sha(os.environ["TESTED_MERGE"])
    require(pr["merge_commit_sha"] == tested, "CI tested a different integration tree")
    tested_commit = api(f"git/commits/{tested}")
    require([p["sha"] for p in tested_commit["parents"]] == [d["base"], d["head"]], "CI parents changed")
    require(os.environ["TEST_RESULT"] in {"success", "failure", "cancelled"}, "No CI conclusion")
    required = required_checks(os.environ["EXPECTED_APP"])
    published = api("check-runs", "POST", {"name": CI, "head_sha": d["head"], "status": "completed",
        "conclusion": os.environ["TEST_RESULT"], "details_url": RUN + os.environ["GITHUB_RUN_ID"],
        "output": {"title": "Community integration tests", "summary": f"Tested merge {tested} against {d['base']}."}})
    require(os.environ["TEST_RESULT"] == "success", "Community CI did not pass")
    require(published["app"]["id"] == number(os.environ["EXPECTED_APP"]), "Unexpected CI publisher")
    for name, app in required:
        checks = api(f"commits/{d['head']}/check-runs?check_name={quote(name, safe='')}&filter=latest")
        matches = [c for c in checks["check_runs"] if (c["name"], c["app"]["id"]) == (name, app)]
        require(len(matches) == 1 and matches[0]["head_sha"] == d["head"] and matches[0]["conclusion"] == "success",
                f"Missing passing required check from its expected App: {name}")
    # GitHub enforces strict branch protection, required reviews and the non-bypass App at mutation time.
    for _ in range(5):
        pr = live_pr(d["number"], d["head"], d["base"])
        if pr["mergeable_state"] == "clean":
            break
        time.sleep(2)
    require(not any(l["name"] in HOLDS for l in pr["labels"]),
            "Maintainer hold blocks integration")
    query = """query($number:Int!){repository(owner:"microsoft",name:"TinyTroupe"){pullRequest(number:$number){
      reviewDecision reviewThreads(first:100){pageInfo{hasNextPage} nodes{isResolved}}}}}"""
    reviews = json.loads(subprocess.check_output(["gh", "api", "graphql", "-f", "query=" + query,
                                                  "-F", f"number={d['number']}"]))["data"]["repository"]["pullRequest"]
    threads = reviews["reviewThreads"]
    require(reviews["reviewDecision"] in (None, "APPROVED") and not threads["pageInfo"]["hasNextPage"]
            and all(t["isResolved"] for t in threads["nodes"]), "Required review or unresolved threads")
    latest = {}
    for r in pages(f"pulls/{d['number']}/reviews"):
        if r["state"] in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}:
            latest[r["user"]["id"]] = r["state"]
    require("CHANGES_REQUESTED" not in latest.values(), "A reviewer still requests changes")
    writes_enabled()
    live_pr(d["number"], d["head"], d["base"])
    require(pr["mergeable_state"] == "clean" and pr["mergeable"] is True, "PR is not currently clean")
    result = api(f"pulls/{d['number']}/merge", "PUT",
                 {"sha": d["head"], "merge_method": "squash"})
    require(result["merged"] is True, "GitHub refused integration")
    print(f"Integrated PR {d['number']} into {BASE}, not released.")


def snapshot():
    tip = sha(current_branch(BASE)["commit"]["sha"])
    development = sha(current_branch("development")["commit"]["sha"])
    ref = f"community-promotion/{tip}"
    existing = api(f"pulls?state=all&base=development&head=microsoft:{ref}")
    compare = api(f"compare/{development}...{tip}")
    return tip, development, existing, compare


def snapshot_blocker(existing, compare):
    if existing:
        return "Snapshot PR already exists (possibly closed); inspect it, do not reopen."
    ahead = compare["ahead_by"]
    if ahead == 0:
        return "No community changes to promote."
    if not 0 < ahead == len(compare["commits"]) <= 100:
        return "Incomplete or excessive snapshot; maintainer decision required."
    return None


def promote(expected=None):
    writes_enabled()
    tip, development, existing, compare = snapshot()
    require(expected is None or expected == (tip, development), "Snapshot or destination moved; preview again")
    ref = f"community-promotion/{tip}"
    if existing:
        return f"https://github.com/{REPO}/pull/{number(existing[0]['number'])}"
    blocker = snapshot_blocker(existing, compare)
    require(not blocker, blocker)
    entries = []
    for commit in compare["commits"]:
        revision = sha(commit["sha"])
        prs = [p for p in api(f"commits/{revision}/pulls") if p["merged_at"] and p["base"]["ref"] == BASE]
        if prs:
            entries.extend(f"- #{number(p['number'])}: [review and evidence]({p['html_url']}/checks)"
                           for p in prs)
        else:
            entries.append(f"- `{revision[:12]}`: no associated community PR; verify its provenance.")

    def revalidate():
        writes_enabled()
        require(sha(current_branch(BASE)["commit"]["sha"]) == tip
                and sha(current_branch("development")["commit"]["sha"]) == development,
                "Snapshot or destination moved; inspect refs before retrying")

    refs = api(f"git/matching-refs/heads/{ref}")
    revalidate()
    if not refs:
        api("git/refs", "POST", {"ref": f"refs/heads/{ref}", "sha": tip})
    else:
        require(len(refs) == 1 and refs[0]["ref"] == f"refs/heads/{ref}" and refs[0]["object"]["sha"] == tip,
                "Promotion snapshot changed")
    revalidate()
    result = api("pulls", "POST", {"title": f"Review community snapshot {tip[:12]}", "head": ref,
                 "base": "development", "draft": True, "body": f"Fixed community snapshot: `{tip}`.\n\n"
                 + "\n".join(dict.fromkeys(entries)) + "\n\n"
                 f"[Changes and associated commits](https://github.com/{REPO}/compare/{development}...{tip}). "
                 "Review the included PRs, their evidence and outstanding risks before approving this batch. "
                 "This workflow cannot merge the promotion."})
    return result["html_url"]


if __name__ == "__main__":
    ready()
    {"route": route, "triage": triage, "eligible": eligible, "blocked": blocked, "review": review, "prepare": prepare, "merge": merge,
     "promote": lambda: print(promote())}[sys.argv[1]]()
