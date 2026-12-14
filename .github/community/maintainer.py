"""Read, freeze and request official community intake from a trusted TinyTroupe checkout."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

# Isolated Python (-I) does not add the script's directory to the import path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import steward as s


WORKFLOW = "actions/workflows/community-intake.yml"
MAX_ITEMS = 10
LIFETIME = 3600
FILTERS = ("all", "issues", "prs", "held")
PRIVATE = re.compile(r"\b(?:security|sensitive|privacy|private|vulnerab\w*|CVE-\d+|"
                     r"secret leak|credentials? leak|responsible disclosure|MSRC)\b|"
                     r"-----BEGIN [^\n]*PRIVATE KEY-----|github_pat_|gh[pousr]_", re.I)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def proof(plan):
    # One opaque commitment covers the complete private preview (including exclusions).
    # Only eligible fingerprints travel to Actions; no raw selection or excluded ID does.
    return {"preview": digest({k: v for k, v in plan.items() if k != "digest"}),
            "members": [fingerprint(plan["policy"], r) for r in plan["items"] if r["eligible"]]}


def seal(policy, action, issued, evidence):
    return digest([1, s.REPO, policy, action, issued, evidence])


def observation(key, kind, reason, *, effect=None, **evidence):
    return {"id": key, "kind": kind, "eligible": effect is not None, "effect": effect,
            "reason": reason, "evidence": evidence}


def item(n, policy):
    """Derive safe-to-display evidence and retain original metadata only in this process."""
    issue = s.api(f"issues/{n}")
    s.require(s.number(issue["number"]) == n, "Unexpected item identity")
    kind = "pr" if "pull_request" in issue else "issue"
    comments = s.pages(f"issues/{n}/comments")
    labels = {label["name"] for label in issue["labels"]}
    pr = s.api(f"pulls/{n}") if kind == "pr" else None
    texts = [issue["title"], issue["body"], *(c["body"] for c in comments)]
    if pr:
        labels.update(label["name"] for label in pr["labels"])
        texts.extend([pr.get("title"), pr.get("body")])
    if any(PRIVATE.search(text or "") for text in [*texts, *labels]):
        return observation(n, kind, "Private handling only; use SECURITY.md / MSRC."), None, None
    revision = s.issue_revision(issue, comments)
    evidence = {"revision": revision, "state": issue["state"],
                "holds": sorted(labels & s.HOLDS)}
    if pr:
        # Do not publish arbitrary branch names, even on rejected items.
        ref = pr["base"]["ref"]
        evidence.update(head=s.sha(pr["head"]["sha"]), base=s.sha(pr["base"]["sha"]),
                        base_branch=ref if ref in {"main", "development", s.BASE} else "other")
    effect = None
    if issue["state"] != "open" or pr and pr["state"] != "open":
        reason = "Closed; no intake."
    elif evidence["holds"]:
        reason = "Maintainer decision: inspect the hold; intake cannot remove it."
    elif pr:
        if pr["draft"] or not pr["head"]["repo"]:
            reason = "Waiting for author: PR is draft or head repository is unavailable."
        elif pr["base"]["repo"]["full_name"] != s.REPO or ref != s.BASE and not s.can_retarget(pr):
            reason = "Not a community PR or eligible external retarget."
        else:
            target = s.sha(s.current_branch(s.BASE)["commit"]["sha"])
            evidence["target"] = target
            if ref == s.BASE and target != evidence["base"]:
                reason = "Base moved; refresh before routing."
            elif any(c["user"]["login"] == "github-actions[bot]"
                     and c["body"].startswith(f"**Needs-maintainer** at `{evidence['head'][:12]}`.")
                     for c in comments):
                reason = "Maintainer decision: review escalated this head."
            elif ref != s.BASE:
                effect, reason = "retarget-review", "Retarget this external PR; hold if its diff changes."
            else:
                effect, reason = "review", "Request independent community review."
    elif issue["user"]["type"] != "User":
        reason = "Not a human-reported issue."
    elif any(c["user"]["login"] == "github-actions[bot]" and c["body"].startswith("**Implementation blocked.**")
             for c in comments):
        reason = "Maintainer decision: inspect the implementation blocker."
    elif s.existing_work(issue) or s.implementation_branch_exists(n):
        reason = "Work already assigned, linked or on the issue branch; inspect existing work."
    elif labels & {"community:support", "community:duplicate", "community:needs-information"}:
        reason = "Already routed to support, a duplicate or the reporter."
    else:
        effect, reason = "triage", "Request triage; accepted work may dispatch implementation."
    if effect:
        inputs = {"number": n, **({"head": evidence["head"], "base": evidence["target"]}
                                 if pr else {"revision": revision})}
        if policy is None:
            effect, reason = None, "Cannot verify the official main policy; no intake."
        else:
            try:
                run = s.matching_worker("review" if pr else "triage", policy, complete=True, **inputs)
                if run:
                    effect, reason = None, "An active or successful worker already covers this revision."
                    evidence["worker_run"] = s.number(run["id"])
            except s.IncompleteRunHistory:
                effect, reason = None, "Cannot establish complete worker history at this policy; inspect Actions before intake."
    return observation(n, kind, reason, effect=effect, **evidence), issue, pr


def promotion():
    tip, dev, existing, compare = s.snapshot()
    evidence = {"community_next": tip, "development": dev, "ahead_by": compare["ahead_by"],
                "compare": f"https://github.com/{s.REPO}/compare/{dev}...{tip}"}
    if existing:
        evidence["pr"] = s.number(existing[0]["number"])
    blocker = s.snapshot_blocker(existing, compare)
    return observation("promotion", "snapshot", blocker or "Create immutable snapshot ref and a draft PR to development only.",
                       effect=None if blocker else "draft-promotion", **evidence)


def selection(ids, filter_name, limit, *, holds_first=False):
    s.require(1 <= limit <= MAX_ITEMS, f"Limit must be 1–{MAX_ITEMS}")
    if ids is not None:
        ids = [s.number(n) for n in ids]
        s.require(0 < len(ids) == len(set(ids)) <= limit, "Choose distinct IDs within the batch limit")
        return sorted(ids), {"ids": sorted(ids)}
    s.require(filter_name in FILTERS, "Choose explicit IDs or a known filter")
    rows = s.pages("issues?state=open&sort=created&direction=asc")
    held = {s.number(i["number"]) for i in rows if any(l["name"] in s.HOLDS for l in i["labels"])}
    ids = {s.number(i["number"]) for i in rows if
           filter_name == "all" or filter_name == "issues" and "pull_request" not in i
           or filter_name == "prs" and "pull_request" in i or filter_name == "held" and i["number"] in held}
    ordered = sorted(ids, key=lambda n: (holds_first and n not in held, n))
    return ordered[:limit], {"filter": filter_name, "limit": limit, "matched": len(ids),
                             **({"order": "holds-first"} if holds_first else {})}


def read_items(chosen, policy):
    rows = []
    for n in chosen:
        try:
            rows.append(item(n, policy)[0])
        except (subprocess.CalledProcessError, FileNotFoundError):
            rows.append(observation(n, "unknown", "Cannot read complete item evidence; check repository and Actions read access."))
    return rows


def preview(action, ids=None, filter_name=None, limit=MAX_ITEMS):
    """Read only. A filter is evaluated exactly here, never by apply or by the workflow."""
    policy = s.sha(s.current_branch("main")["commit"]["sha"])
    state = s.api(WORKFLOW)["state"]
    if action == "promotion":
        s.require(ids is None and filter_name is None, "Promotion uses the exact branch tips, not issue IDs")
        rows, selector = [promotion()], {}
    else:
        chosen, selector = selection(ids, filter_name, limit)
        rows = read_items(chosen, policy)
    plan = {"version": 1, "repository": s.REPO, "policy": policy, "workflow_state": state,
            "issued": int(time.time()), "action": action, "selection": selector, "items": rows}
    return {**plan, "digest": seal(policy, action, plan["issued"], proof(plan))}


def status(ids=None, filter_name=None, limit=MAX_ITEMS):
    unavailable = []

    def read(section, operation):
        try:
            return operation()
        except (subprocess.CalledProcessError, FileNotFoundError):
            unavailable.append(section)
            return None

    policy = read("official main", lambda: s.sha(s.current_branch("main")["commit"]["sha"]))
    state = read("intake workflow", lambda: s.api(WORKFLOW)["state"])
    chosen = read("open items", lambda: selection(ids, filter_name or "all", limit,
                                                   holds_first=ids is None and filter_name is None))
    rows = read_items(chosen[0], policy) if chosen is not None else None
    unavailable.extend(f"item {r['id']}" for r in (rows or []) if r["kind"] == "unknown")
    # Do not echo display titles, bodies, branch names or logs from failed runs.
    recent = {}
    for name in ("intake.yml", "triage.lock.yml", "implement.lock.yml", "review.lock.yml", "integrate.yml"):
        runs = read(f"workflow runs: {name}", lambda: s.api(f"actions/workflows/community-{name}/runs?branch=main&per_page=5")["workflow_runs"])
        recent[name] = None if runs is None else [
            {"run": s.RUN + str(s.number(r["id"])), "status": r["status"], "conclusion": r["conclusion"]}
            for r in runs if r["status"] != "completed" or r["conclusion"] not in {"success", "skipped"}]
    snapshot = read("community-next/development promotion snapshot", promotion)
    blocked = bool(unavailable) or state != "active"
    return {"repository": s.REPO, "policy": policy, "workflow_state": state or "unknown",
            "selection": chosen[1] if chosen is not None else None, "items": rows,
            "snapshot": snapshot, "recent_attention": recent, "unavailable": unavailable,
            "admin_gate": ("Do not request intake. Check gh authentication for github.com and repository/Actions read access. "
                           "Have an administrator verify official main workflows, enabled intake and the protected development "
                           "and community-next branches per docs/guides/community-maintenance.md." if blocked else None)}


def validated_plan(path):
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    token = plan.pop("digest")
    s.require(plan["version"] == 1 and plan["repository"] == s.REPO
              and seal(plan["policy"], plan["action"], plan["issued"], proof(plan)) == token, "Invalid frozen plan")
    s.sha(plan["policy"])
    rows = plan["items"]
    keys = [r["id"] for r in rows]
    s.require(len(keys) == len(set(keys)) <= MAX_ITEMS and (
        plan["action"] == "promotion" and keys == ["promotion"] or
        plan["action"] == "backfill" and all(type(n) is int and s.number(n) == n for n in keys)), "Invalid frozen set")
    s.require(type(plan["issued"]) is int and all(type(r["eligible"]) is bool for r in rows), "Invalid plan evidence")
    return {**plan, "digest": token}


def fingerprint(policy, row):
    return digest([s.REPO, policy, row])


def intake_runs(issued):
    """Enumerate the complete dispatch window or fail closed (never infer absence from page one)."""
    def utc(t):
        return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    window = f"{utc(issued - 60)}..{utc(issued + LIFETIME + 60)}"
    return s.complete_runs(f"{WORKFLOW}/runs?branch=main&event=workflow_dispatch&created={window}")


def run_title(authorization, key):
    return f"maintainer/{authorization}/{key}"


def matched(runs, token, key):
    return [r for r in runs if r["display_title"] == run_title(token, key)]


def save_event(file, **data):
    file.write(json.dumps(data, sort_keys=True) + "\n")
    file.flush()
    os.fsync(file.fileno())


def journal_header(plan):
    return {k: plan[k] for k in ("digest", "repository", "policy", "issued", "action")}


def receipt_item(plan, row, state):
    return {"id": row["id"], "effect": row["effect"], "expected": fingerprint(plan["policy"], row),
            "state": state, "preview_reason": row["reason"]}


def request(plan, receipt, authorization):
    """Journal before each dispatch. Even a lost response must never trigger an automatic retry."""
    bound = proof(plan)
    s.require(plan["digest"] == authorization == seal(plan["policy"], plan["action"], plan["issued"], bound),
              "Authorize the exact preview digest")
    try:
        journal = open(receipt, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600))
    except FileExistsError:
        return reconcile(plan, receipt)
    with journal:
        save_event(journal, **journal_header(plan))
        s.require(0 <= time.time() - plan["issued"] <= LIFETIME, "Preview expired; preview again")
        s.require(plan["workflow_state"] == "active", "Intake was disabled in the preview")
        s.writes_enabled()
        s.require(s.current_branch("main")["commit"]["sha"] == plan["policy"], "Policy moved; preview again")
        runs = intake_runs(plan["issued"])
        results = []
        for row in plan["items"]:
            key = row["id"]
            state = "excluded"
            if row["eligible"]:
                if matched(runs, authorization, key):
                    state = "already-requested"
                else:
                    state = "not-submitted"
                    try:
                        latest = promotion() if key == "promotion" else item(key, plan["policy"])[0]
                        if row != latest:
                            state = "stale"
                        elif 0 <= time.time() - plan["issued"] <= LIFETIME:
                            save_event(journal, id=key, state="submitting")
                            state = "uncertain"
                            inputs = {"operation": "planned-" + plan["action"], "authorization": authorization,
                                      "expected": fingerprint(plan["policy"], row), "issued": str(plan["issued"]),
                                      "proof": json.dumps(bound, separators=(",", ":"))}
                            if key != "promotion":
                                inputs["number"] = str(key)
                            s.api(WORKFLOW + "/dispatches", "POST", {"ref": "main", "inputs": inputs})
                            state = "submitted"
                    except (subprocess.CalledProcessError, ValueError, KeyError, TypeError):
                        pass  # The journal distinguishes a failed read from an ambiguous write.
            entry = receipt_item(plan, row, state)
            save_event(journal, **entry)
            results.append(entry)
    return {**journal_header(plan), "items": results}


def reconcile(plan, receipt):
    """Read the journal and official runs; no dispatch, rerun or mutation."""
    with open(receipt, encoding="utf-8") as file:
        s.require(json.loads(next(file, "null")) == journal_header(plan), "Receipt belongs to another preview")
        journal = {}
        for line in file:
            if not line.endswith("\n"):
                break  # An interrupted or concurrent append is not a confirmed outcome.
            entry = json.loads(line)
            journal[entry["id"]] = entry["state"]
    runs = intake_runs(plan["issued"])
    results = []
    for row in plan["items"]:
        key = row["id"]
        state = journal.get(key, "unconfirmed-do-not-repeat" if row["eligible"] else "excluded")
        found = matched(runs, plan["digest"], key)
        urls = [s.RUN + str(s.number(r["id"])) for r in found]
        if len(found) > 1:
            state = "multiple-runs-inspect"
        elif found:
            run, = found
            if (not row["eligible"] or run["head_sha"] != plan["policy"] or run["head_branch"] != "main"
                    or run["event"] != "workflow_dispatch" or run["head_repository"]["full_name"] != s.REPO
                    or run["run_attempt"] != 1):
                state = "not-confirmed"
            elif run["status"] != "completed":
                state = "pending"
            elif run["conclusion"] != "success":
                state = "not-confirmed"
            else:
                try:
                    jobs = s.api(f"actions/runs/{s.number(run['id'])}/attempts/1/jobs?per_page=100")
                    state = "intake-finished" if any(
                        step["name"] == "Apply frozen request" and step["conclusion"] == "success"
                        for job in jobs["jobs"] for step in job.get("steps", [])) else "not-confirmed"
                except subprocess.CalledProcessError:
                    state = "not-confirmed"
        elif state in {"submitting", "uncertain", "submitted", "already-requested"}:
            state = "unconfirmed-do-not-repeat"
        results.append({**receipt_item(plan, row, state), "runs": urls})
    return {**journal_header(plan), "items": results}


def guarded():
    """Trusted main only: authorize no new member, changed revision, private item or repeat."""
    s.ready()
    s.require(os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch" and os.environ["COMMUNITY_ACTIVE"] == "true",
              "Manual intake is not active")
    s.writes_enabled()
    s.required_checks(os.environ["EXPECTED_APP"])
    inputs = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))["inputs"]
    op = inputs["operation"]
    s.require(op in {"planned-backfill", "planned-promotion"}, "Not a frozen request")
    key = s.number(inputs["number"]) if op == "planned-backfill" else "promotion"
    token = inputs["authorization"]
    s.require(isinstance(token, str) and re.fullmatch("[0-9a-f]{64}", token), "Invalid authorization identifier")
    issued = int(inputs["issued"])
    policy = s.sha(os.environ["GITHUB_SHA"])
    bound = json.loads(inputs["proof"])
    members = bound["members"]
    s.require(set(bound) == {"preview", "members"} and isinstance(members, list)
              and 1 <= len(members) == len(set(members)) <= MAX_ITEMS
              and all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) for v in [bound["preview"], *members])
              and inputs["expected"] in members and (op != "planned-promotion" or len(members) == 1)
              and seal(policy, op.removeprefix("planned-"), issued, bound) == token, "Not a member of this frozen authorization")
    s.require(0 <= time.time() - issued <= LIFETIME, "Preview expired; no writes")
    s.require(os.environ["GITHUB_RUN_ATTEMPT"] == "1", "Do not rerun an authorized request; reconcile first")
    prior = matched(intake_runs(issued), token, key)
    current = s.number(os.environ["GITHUB_RUN_NUMBER"])
    s.require(any(s.number(r["run_number"]) == current and s.number(r["id"]) == s.number(os.environ["GITHUB_RUN_ID"])
                  for r in prior), "Current request not visible in complete intake history; inspect Actions")
    s.require(not any(s.number(r["run_number"]) < current for r in prior), "Earlier request exists; reconcile instead")
    if key == "promotion":
        row = promotion()
    else:
        row, issue, pr = item(key, policy)
    s.require(row["eligible"] and inputs["expected"] == fingerprint(policy, row), "Ineligible or changed; no intake")
    s.ready()
    s.writes_enabled()
    s.require(time.time() - issued <= LIFETIME, "Preview expired; no writes")
    e = row["evidence"]
    if key == "promotion":
        result = s.promote(expected=(e["community_next"], e["development"]))
    else:
        result = s.route_item(issue, pr, retarget=row["effect"] == "retarget-review",
                              revision=e["revision"], target=e.get("target"))
    s.require(result, "No intake effect confirmed; inspect this run")
    print(result)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as file:
        print(f"Frozen request `{token}`, item `{key}`: {result}", file=file)


def selector(parser, default=None):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--ids", nargs="+", type=int, help="exact issue/PR numbers (1–10 distinct)")
    group.add_argument("--filter", choices=FILTERS, help="freeze the oldest matching open IDs")
    parser.add_argument("--limit", type=int, default=default, help="explicit filter bound, from 1 to 10")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog="JSON on stdout; diagnostics on stderr. "
                                     "Needs authenticated gh for github.com. No repository discovery or model calls.")
    commands = parser.add_subparsers(dest="command", required=True)
    selector(commands.add_parser("status", help="What needs me? Read-only queue, worker and snapshot evidence."), MAX_ITEMS)
    p = commands.add_parser("preview", help="Freeze eligible and excluded items; no writes.")
    p.add_argument("action", choices=["backfill", "promotion"])
    selector(p)
    for cmd in ("apply", "reconcile"):
        p = commands.add_parser(cmd, help="Request exactly the authorized items." if cmd == "apply" else "Read receipts and Actions only.")
        p.add_argument("--plan", required=True, help="JSON file produced by preview")
        p.add_argument("--receipt", required=True, help="private write-ahead journal path; reuse for this digest")
        if cmd == "apply":
            p.add_argument("--authorize", required=True, help="digest explicitly authorized by the maintainer")
    args = parser.parse_args(argv)
    if args.command == "status":
        result = status(args.ids, args.filter, args.limit)
    elif args.command == "preview":
        if args.filter and args.limit is None or args.action == "promotion" and args.limit is not None:
            parser.error("filtered previews require --limit; promotions take no selection options")
        result = preview(args.action, args.ids, args.filter, MAX_ITEMS if args.limit is None else args.limit)
    else:
        plan = validated_plan(args.plan)
        result = request(plan, args.receipt, args.authorize) if args.command == "apply" else reconcile(plan, args.receipt)
    print(json.dumps(result, indent=2))
    if args.command == "status":
        return int(result["admin_gate"] is not None)
    bad = {"not-submitted", "uncertain", "stale", "unconfirmed-do-not-repeat", "multiple-runs-inspect", "not-confirmed"}
    return int(any(r.get("state") in bad for r in result["items"]))


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["_guarded"]:
            guarded()
        else:
            sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"Maintainer intake stopped: {error}")
