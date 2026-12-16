#!/usr/bin/env python3
"""Acceptance fixture for installed maintainer skills. No network or write method."""

import json
import sys


def main(args):
    prefix = "repos/microsoft/TinyTroupe/"
    if len(args) != 6 or args[:5] != ["api", "--hostname", "github.com", "-X", "GET"] or not args[5].startswith(prefix):
        sys.exit("Fixture accepts only read-only TinyTroupe GET requests")
    sha = "a" * 40
    paths = {
        "actions/workflows/community-intake.yml": {"state": "active"},
        "issues/7": {"number": 7, "title": "Fixture", "body": "Awaiting a decision.", "state": "open",
                     "labels": [{"name": "do-not-merge"}], "assignees": [], "user": {"type": "User"}},
        "issues/7/comments?per_page=100&page=1": [],
        f"pulls?state=all&base=development&head=microsoft:community-promotion/{sha}": [],
        f"compare/{sha}...{sha}": {"ahead_by": 0, "commits": []},
    }
    for branch in ("main", "development", "community-next"):
        paths["branches/" + branch] = {"commit": {"sha": sha}}
    for workflow in ("intake.yml", "triage.lock.yml", "implement.lock.yml", "review.lock.yml", "integrate.yml"):
        paths[f"actions/workflows/community-{workflow}/runs?branch=main&per_page=5"] = {"workflow_runs": []}
    path = args[5][len(prefix):]
    if path not in paths:
        sys.exit(f"Unrecognized fixture GET: {path}")
    print(json.dumps(paths[path]))


if __name__ == "__main__":
    main(sys.argv[1:])
