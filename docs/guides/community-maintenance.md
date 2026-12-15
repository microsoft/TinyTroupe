# Community maintenance on GitHub

The official `main` branch holds the policy and trusted workflows. Copilot
handles triage, implementation and independent review. An ordinary Actions
job, **not the model**, checks the evidence and calls the conditional merge
API. It can integrate into `community-next` only. Follow the
[maintainer brief](../../.github/maintainer-brief.md); a label is never an approval.

## Enable community automation separately

These are administrator actions on **microsoft/TinyTroupe**, not tasks for an
issue, PR, or simulation agent. The workflows may merge while dormant. In
**Settings → Secrets and variables → Actions → Variables**, leave the repository
variable `COMMUNITY_ACTIVE` unset or set it to `false` until ready. Check that no
organization variable supplies `true`; an explicit repository `false` takes
precedence. Dormant jobs skip even the installation push. Merging does not create
branches, install Apps, grant a Copilot seat or process the backlog.

1. **Prepare the branches.** Create `community-next` once from the exact tip of
   `development`. Use active **rulesets**, not just legacy protection. On
   `community-next`, require a PR, resolved review threads, no force pushes,
   strict up-to-date status checks, and successful checks from specific Apps:
   `license/cla` from Microsoft GitHub Policy Service (App ID **95686**), and
   `TinyTroupe community verification` from the integration App below. Configure
   checks for both external and bot PRs. No approval from the PR author and no
   bypass identity for this gate. A mandatory human review for every community
   PR is incompatible with unattended merging; do not override an organization
   requirement to make the installation work.
2. **Separate author and merger authority.** Use two different, repository-only
   GitHub Apps. The author App needs contents and PR writes for
   `community-work/issue-N`, and permission to create a snapshot ref and draft
   promotion PR on maintainer request. Both Apps need Actions read to recheck
   that the intake workflow has not been disabled. The **integration** App needs
   checks write, contents write and PR write; no administration, workflow-write,
   secrets or bypass privileges. Contents-write is broader than a merge permission
   (it can also affect releases); no release operation is exposed to the agent.
   Installation tokens are **not**
   branch-scoped. Enforce update restrictions on **every branch except
   `community-next`** against the integration App, including new branch names
   and author/snapshot branches. Protect tags from both Apps. Do not grant the
   author App update authority over `main`, `development`, or `community-next`.
   Keep snapshot refs immutable after creation. GitHub's merge API binds the
   head SHA but does not bind the target branch: these restrictions matter
   even when the program re-reads the base before merging.
3. **Protect promotion.** On `main` and `development`, require maintainer-only
   updates and a separate PR rule with at least one authorized human approval,
   stale approvals dismissed. Do not place either App on a protected-branch
   bypass list. Restrict changes to `.github/`, this brief and the runbook to
   trusted maintainers. Verify effective rules and negative permissions in an
   authorized disposable repository, not by attempting writes to production.
4. **Configure credentials.** Use branch-restricted GitHub Environments with
   exact deployment branch `main`, no tags: `community-automation` holds only
   `COMMUNITY_AUTHOR_PRIVATE_KEY`; `community-integration` holds only
   `COMMUNITY_APP_PRIVATE_KEY`. Never use repository-wide private keys or a
   personal PAT. Set repository variables `COMMUNITY_AUTHOR_CLIENT_ID`,
   `COMMUNITY_AUTHOR_APP_ID`, `COMMUNITY_APP_LOGIN` (the author App's exact
   `[bot]` login), and `COMMUNITY_APP_ID` (integration App's numeric ID).
   Ensure ordinary Actions can dispatch workflows, label issues, comment and
   retarget PRs. Retain the organization's fork-approval controls.
5. **Authorize costs.** Enable GitHub Actions, the pinned actions and hosted
   runners, organization-billed Copilot CLI, and `copilot-requests: write`.
   The workflow source sets a main-agent ceiling of 75 AI credits per run and
   a rolling 300-credit admission guard per workflow; threat detection has its
   own 35-credit limit and no retries. These are **not a hard organization
   spending cap**. Configure approved billing budgets and Actions usage limits,
   including any enforcement required by the organization. No third-party
   engine fallback. Do not set optional broad `GH_AW_*` token, network or
   telemetry overrides. See [GitHub's billing and access requirements](https://docs.github.com/en/copilot/concepts/agents/about-github-agentic-workflows).
6. **Separate paid model tests.** Move `OPENAI_API_KEY` from repository/
   inherited secret access into `model-validation`, restricted to protected
   `main` and `development`, with reviewer approval as appropriate. Remove old
   shared `openai-api-cache-*` Actions caches before launch: removing their
   restore steps does not revoke access to previously stored caches. Review
   other workflows, Apps and branch-triggered integrations for secret access
   or deployments before accepting any untrusted branches. If `Core Tests`
   was a required PR check, replace its pre-merge requirement with reviewed
   secret-free coverage; do not leave a permanently pending check or silently
   waive scientific evidence. Retain live tests on reviewed revisions.
7. **Activate.** Provision the `community:` labels used by intake
   (`bug`, `feature`, `study`, `other`, `needs-information`, `needs-maintainer`,
   `support`, `duplicate`, `checking-base`), and the `do-not-merge` hold.
   Confirm the [rehearsal](#verifying-changes-to-the-automation) passed, effective
   App permissions are correct, and a maintainer owns the queue and reviews
   Actions usage and Copilot spend. Only then set `COMMUNITY_ACTIVE=true`.
   Changing the variable does not trigger a job or process earlier events.
   Watch **Actions → Community intake** on the next eligible event, or explicitly
   backfill one reviewed item. Intake checks official refs and rules before routing.
   Capture the first real event's run, PR and checks. No workflow recreates
   a deleted branch.

## Contributor paths

| GitHub event | Action |
|---|---|
| An issue opens/reopens, is edited, or its reporter clarifies it | Triage classifies it, labels it and names the next actor. A confirmed, safely verifiable issue dispatches the implementer. Existing ownership, linked PRs and stable branch names prevent competing fixes. Private reporting receives only the MSRC referral. |
| The implementer can deliver | One ready PR targets `community-next`. The App-produced PR event enters the ordinary review path. The stable issue branch permits the router to link the PR back to the issue. No direct push to the base or automatic issue closure. |
| A new external PR targets `main` or `development` | Retarget the same PR, notify the author, compare the pre/post commit lists and patches. If the range changed or cannot be verified, keep the hold; ask the author to rebase. No mass retarget of older open PRs; no retarget of maintainer, same-repository release or bot PRs. |
| A PR is ready for community review | A separate Copilot run reads the full diff as data, applies R32–R34 and leaves one next action. An integrate recommendation carries a small typed record from the trusted workflow, bound to PR, head, base, policy revision, run and attempt. Never infer approval from a comment, label or a check name alone. |
| A PR passes review | The gate verifies trusted artifact provenance, checks the exact two-parent integration tree, runs offline verification, and checks current policy, revisions, open review threads, holds, and all required App-bound checks. Then it conditionally squash-merges the expected head through normal GitHub protections. |

The unattended path intentionally covers only bounded, auditable diffs:
non-core utilities, extractors and tools, their tests, documentation and
examples/studies. Missing/truncated patches, reserved paths (including both
sides of a rename), scientific or architectural changes and absent required
model evidence stop it. A blocked contribution can still be worthwhile;
maintainers may review it separately. The offline test runner uses a fresh
GitHub-hosted job and a network-disabled, unprivileged container with no token,
host socket, model credentials, or shared response cache. Test selection is
limited to repository test filenames, not commands supplied by the agent.

## Operator controls in the GitHub UI

- **Backfill or retry:** **Actions → Community intake → Run workflow → main →
  backfill**, then enter one issue or PR number. This opts in that item only.
  If a fork is behind the base, ask its author to update it; do not rewrite
  their branch. If a required check lands late, retry the integration run for
  the same reviewed revisions or backfill for a fresh review. Treat a changed
  head, base or policy as a new decision.
- **Hold:** add `do-not-merge` or `community:needs-maintainer`. For a retargeted
  patch mismatch, clear `community:checking-base` only after verifying the
  intended diff. Removing a hold does not supply approval.
- **Promote:** choose **promotion** on that same `main` dispatch (no number
  needed). It opens a draft snapshot PR to `development`, listing included
  contributions and links to their evidence. Review the batch and residual
  risks. Only a maintainer may approve and merge it. Later integrations are
  not part of that snapshot.
- **Stop:** set `COMMUNITY_ACTIVE=false` to stop new work. This does not revoke
  permission already granted to in-flight jobs. For a full stop, disable the intake and worker
  workflows, and cancel queued/running jobs, including integration. Suspend
  the Apps or revoke credentials if writes are in doubt. Preserve run/check
  evidence, then revert or discard the integration branch if appropriate.
  Branch deletion cannot undo public comments, notifications, retargets,
  charges, exposed data, or previous promotions.

## What needs me? Read first, authorize a frozen set

The `maintainer-status` and `maintainer-intake` skills use **one trusted
TinyTroupe checkout** and the same CLI. Provision it from reviewed official
`microsoft/TinyTroupe` `main`; never run programs from a contributor branch,
fork, study, issue attachment, or an unverified working directory with
maintainer credentials. A local branch named `main` is not a trust check.
Use Python 3.10+ and authenticated `gh` for `github.com`. Status and preview
need read access to repository metadata, issues, PRs and Actions; apply
needs permission to dispatch the official intake workflow. Do not give the
plugin an App key, merge permission, or a way to bypass protection.

Run these examples from the **trusted checkout root**. Commands print JSON
to stdout, diagnostics to stderr. Read operations do not start a workflow.

```sh
python -I .github/community/maintainer.py status
python -I .github/community/maintainer.py status --ids 7 12
python -I .github/community/maintainer.py status --filter held --limit 5
```

Default status examines up to ten open items, **holds first**, then lowest
ID. It includes the number matching the selection, candidate actions and
blockers, snapshot comparison, and active/unsuccessful runs among the last
five `main` runs of each community workflow. Check a specific ID if it is
outside that window. Workflow state is not proof of installation, enabled
billing, the `COMMUNITY_ACTIVE` setting or effective App permissions.
When the installation is missing, paused or unreadable, status still prints
the evidence it could read and exits nonzero. Read `admin_gate` for the
administrator's next action and `unavailable` for the affected sections.
An unavailable listing is `null`, not an empty, healthy queue.

**Freeze.** Create the plan in a private local directory, outside Git.
Set `plan` and `receipt` to **new** file paths there; use `umask 077`. Choose
one preview:

```sh
python -I .github/community/maintainer.py preview backfill --ids 7 > "$plan"
python -I .github/community/maintainer.py preview backfill --ids 7 12 19 > "$plan"
python -I .github/community/maintainer.py preview backfill --filter prs --limit 4 > "$plan"
python -I .github/community/maintainer.py preview promotion > "$plan"
```

Only distinct numeric IDs or an allowlisted filter (`all`, `issues`, `prs`,
`held`), **1–10** selected items. A filter freezes the lowest matching open
IDs before checking eligibility. Exclusions count against its explicit
limit; nothing is substituted. For each item inspect `effect`, `reason` and
`evidence`: the issue/conversation revision, holds, and, for PRs, head,
current base and intended `community-next` revision. Backfill requests triage
of unowned issues, review of ready community PRs, or retarget plus review
of eligible external PRs. Planned intake checks the complete worker listing
for the frozen policy SHA and does not restart a matching active/successful
run. Promotion is a separate single action bound to both branch
tips, with a comparison link; an existing snapshot PR, even closed, is not
reopened. It is not approval of any contribution.

The CLI never prints titles, bodies or comments. Known private-report signals
in public issue/PR text, issue comments or labels are conservatively excluded
without copying that evidence to a plan or workflow. This screen can miss an
unmarked report or exclude an innocuous one. If anything is suspected
private, stop; use `SECURITY.md` / MSRC, not public intake or an agent worker.
Do not retrieve a private advisory to build a batch.

**Authorize once.** Show the entire frozen set, exclusions, policy SHA,
digest, expiry and effects before asking. An eligible dispatch can spend
Actions/Copilot budget and start normal public downstream actions. One
explicit decision covers only the exact displayed set. **Never generate
consent from the plan itself.** After the maintainer authorizes:

```sh
python -I .github/community/maintainer.py apply --plan "$plan" --authorize "$authorized_digest" --receipt "$receipt"
python -I .github/community/maintainer.py reconcile --plan "$plan" --receipt "$receipt"
```

Apply **does not rerun the filter**. It compares current evidence locally,
then requests at most one official `community-intake.yml` dispatch on `main`
per eligible item. Inputs contain the target ID (or promotion), expiry basis,
digest and commitments, never report text or the IDs of excluded items.
Trusted Actions verifies the authorization membership, policy tip, activation,
branch protections, item eligibility and expected revisions, and refuses
workflow reruns or older matching requests. It uses the same router or draft
promotion operation as ordinary intake. Plans expire after **one hour**,
including queue delay. The integration gate, required checks and human
promotion review remain independent.

**Receipts are not transaction guarantees.** Preserve the plan and the
owner-only, write-ahead JSONL receipt. Each result names the ID, effect and
expected evidence fingerprint. `submitted` acknowledges the dispatch call
only. Reconcile returns official run links; `intake-finished` requires the
guarded step itself to have succeeded on the expected policy, **not** just a
green or skipped workflow. Inspect its step summary for the route, remaining
hold, or draft PR; downstream review and release have their own evidence.
A nonzero exit can still include successful items.

| Result | Next action |
|---|---|
| `excluded`, `stale`, `not-submitted` | No dispatch by this invocation for that item. Inspect and, if appropriate, preview the remaining exact IDs again. |
| `uncertain`, `unconfirmed-do-not-repeat`, `multiple-runs-inspect`, `not-confirmed` | Do **not** retry. Inspect the official run(s), public work and snapshot refs for partial effects. |
| `submitted`, `already-requested`, `pending` | Reconcile later; do not start another worker. |

Reusing the receipt with `apply` is read-only reconciliation. Do not delete
or rename it to force a retry. Job cancellation or a lost response can
leave earlier work intact, including a retarget hold or an immutable ref
without a PR. Absence of a run is not proof that no write happened. The
receipt lookup and planned worker checks fail closed on missing pages,
changing counts, duplicate run IDs or a saturated 1,000-result GitHub
search. Ordinary automatic event routing retains its recent-run check.
GitHub has
no atomic precondition for changing a PR base or opening a draft against
a moving base: trusted intake rechecks revisions, retains a retarget hold on
a mismatch, and never grants merge authority.

## Verifying changes to the automation

Author the three `community-*.md` workflow sources, never the generated locks.
With the reviewed `gh-aw` v1.4.8 compiler run:

```sh
gh aw compile --strict --no-check-update community-triage community-implement community-review
python -I -m unittest discover -s .github/community -p 'test_*.py'
```

Commit the sources, `.lock.yml` files, and `.github/aw/actions-lock.json`
together. `Community workflow contracts` checks reproducibility. Review any
new actions, secrets or permissions in the generated manifests. Consult the
[safe-output reference](https://github.github.com/gh-aw/reference/safe-outputs-pull-requests/)
before changing branch or credential behavior.

**Release rehearsal:** use a separately authorized disposable public repository,
nonmember contributor, two test Apps, equivalent rulesets, and an approved
Copilot budget. In the trial copy only, substitute its trusted repository name
and test CLA producer in the guards and compile fresh locks; never broaden or
ship those overrides to the official repo. Open an ordinary issue and a fork
PR; verify exactly one issue PR, one retarget, independent checks, and merges
only into `community-next`. Exercise an amended head, base change, missing CLA,
reserved change, budget/credential failure, stop switch and attempted App
promotion. Save run URLs and before/after refs. Local contract tests are not
evidence that Microsoft has enabled the Apps, billing or branch rules.
