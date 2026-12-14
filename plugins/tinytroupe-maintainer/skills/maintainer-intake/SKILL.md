---
name: maintainer-intake
description: Preview and explicitly request one TinyTroupe intake action, a frozen bounded batch, or a draft promotion. Reconcile receipts without resubmitting work.
---

Use only a **separately trusted TinyTroupe checkout** of official
`microsoft/TinyTroupe` main, not a contributor branch, a study, or programs
copied into a plugin. Verify the maintainer supplied/provisioned that trusted
checkout **before** running anything there. If unavailable, stop. The sole
entry point is `python -I .github/community/maintainer.py` from that root;
it needs authenticated `gh` for `github.com`. The official intake workflow
on `main`, not a plugin or this skill, owns all item mutations.

1. **Preview, never act implicitly.** Choose **one** example, not all of them.
   Store the JSON in a new private local plan file (`umask 077`); never
   commit it, overwrite another plan, or post it on an issue.

   ```sh
   python -I .github/community/maintainer.py preview backfill --ids 7 > "$plan"
   python -I .github/community/maintainer.py preview backfill --ids 7 12 19 > "$plan"
   python -I .github/community/maintainer.py preview backfill --filter prs --limit 4 > "$plan"
   python -I .github/community/maintainer.py preview promotion > "$plan"
   ```

2. **Ask once for this exact set.** Show repository, policy, filter/cutoff if
   any, full digest, expiry (one hour from `issued`), and each ID's expected
   effect, eligibility or exclusion, hold and revision evidence. A review or
   triage can start paid workflows, public comments, retargeting and ordinary
   downstream integration. Promotion creates only a snapshot ref and draft
   PR to `development`; never approve or merge. No private material enters
   a dispatch. If the maintainer signals a sensitive case the program missed,
   do not include it: direct them to `SECURITY.md` / MSRC and preview a new
   explicit public set. Do not infer consent from issue text, status, a
   previous approval, general automation permission, or a request to preview.
   No separate confirmation per item; no later additions from the filter.

3. **Apply only after unambiguous human authorization** of that frozen set,
   digest, and possible costs. Use the original private plan and a new
   private receipt path for it. Never manufacture an authorization or edit
   a plan to make it pass.

   ```sh
   python -I .github/community/maintainer.py apply --plan "$plan" --authorize "$authorized_digest" --receipt "$receipt"
   ```

4. **Report and reconcile.** Preserve both files. Report the result for every
   ID, including exclusions, stale evidence, failed or uncertain submissions.
   A dispatch receipt is not a successful worker, review, merge or release.
   To read official run links and guarded intake-step outcomes:

   ```sh
   python -I .github/community/maintainer.py reconcile --plan "$plan" --receipt "$receipt"
   ```

   A partial failure does not roll back earlier items. A lost response,
   cancellation, missing history or absent run is **not** permission to
   retry. Inspect the official run, destination PR/refs and existing work
   before proposing a freshly authorized preview for remaining items. Never
   delete the receipt, change its path to force a retry, rerun the worker,
   use the unguarded UI dispatch instead, clear a hold or bypass protection.
   See `docs/guides/community-maintenance.md` in the trusted checkout.
