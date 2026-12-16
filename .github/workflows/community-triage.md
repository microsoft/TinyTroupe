---
name: Community issue triage
run-name: community-triage/${{ inputs.number }}/${{ inputs.revision }}
engine: copilot
permissions: {contents: read, issues: read, pull-requests: read, actions: read, copilot-requests: write}
on:
  workflow_dispatch:
    inputs:
      number:
        description: Issue number
        required: true
      revision:
        description: Intake revision of issue and conversation
        required: true
  roles: all
if: github.repository == 'microsoft/TinyTroupe' && github.ref == 'refs/heads/main' && vars.COMMUNITY_ACTIVE == 'true'
imports: [.github/workflows/shared/community-policy.md, .github/maintainer-brief.md]
inlined-imports: true
concurrency:
  group: community-triage-${{ inputs.number }}
  job-discriminator: ${{ github.run_id }}
tools:
  bash: false
  cli-proxy: false
safe-outputs:
  jobs:
    triage-result:
      if: vars.COMMUNITY_ACTIVE == 'true'
      description: Route this issue with one disposition and one public next action.
      runs-on: ubuntu-latest
      permissions:
        actions: write
        contents: read
        issues: write
        pull-requests: read
      inputs:
        disposition:
          type: choice
          required: true
          options: [implement, needs-information, needs-maintainer, support, duplicate, private-report]
        category:
          type: choice
          required: true
          options: [bug, feature, study, other]
        reason:
          type: string
          required: true
          description: A concise, non-sensitive public next action citing the decisive rule.
      steps:
        - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262
          with:
            persist-credentials: false
        - run: python -I .github/community/steward.py triage
          env:
            GH_TOKEN: ${{ github.token }}
            ITEM: ${{ inputs.number }}
            REVISION: ${{ inputs.revision }}
---

Read issue ${{ inputs.number }}, its conversation, and related work. Apply
R21–R31. Submit one `triage_result`. Choose implement only when the ask is
within delegated scope, unowned, nonduplicative, and verifiable without
secrets. If it is a suspected vulnerability, choose private-report and do
not repeat any of its details. Do not close the issue.
