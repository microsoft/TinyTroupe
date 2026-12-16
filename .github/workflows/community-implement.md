---
name: Community issue implementation
run-name: community-implement/${{ inputs.number }}/${{ inputs.revision }}
engine: copilot
permissions: {contents: read, issues: read, pull-requests: read, actions: read, copilot-requests: write}
on:
  workflow_dispatch:
    inputs:
      number:
        description: Eligible issue number
        required: true
      revision:
        description: Verified issue revision
        required: true
  roles: all
  permissions: {contents: read, issues: read, pull-requests: read}
  steps:
    - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262
      with:
        ref: ${{ github.sha }}
        persist-credentials: false
        sparse-checkout: .github/community
    - run: python -I .github/community/steward.py eligible
      env:
        GH_TOKEN: ${{ github.token }}
        ITEM: ${{ inputs.number }}
        REVISION: ${{ inputs.revision }}
if: github.repository == 'microsoft/TinyTroupe' && github.ref == 'refs/heads/main' && vars.COMMUNITY_ACTIVE == 'true'
imports: [.github/workflows/shared/community-policy.md, .github/maintainer-brief.md]
inlined-imports: true
concurrency:
  group: community-implement-${{ inputs.number }}
  job-discriminator: ${{ github.run_id }}
tools:
  bash: ["git status", "git diff", "ls", "cat", "rg", "python -m pytest"]
checkout:
  ref: community-next
max-turns: 50
safe-outputs:
  environment: community-automation
  github-app:
    client-id: ${{ vars.COMMUNITY_AUTHOR_CLIENT_ID }}
    private-key: ${{ secrets.COMMUNITY_AUTHOR_PRIVATE_KEY }}
  create-pull-request:
    staged: ${{ vars.COMMUNITY_ACTIVE != 'true' }}
    base-branch: community-next
    title-prefix: "[community] "
    branch-prefix: community-work/
    allowed-branches: ${{ format('community-work/issue-{0}', inputs.number) }}
    preserve-branch-name: true
    allowed-files: ["tinytroupe/utils/*.py", "tinytroupe/extraction/*.py", "tinytroupe/tools/*.py", "tests/unit/test_*.py", "tests/scenarios/test_*.py", "docs/**/*.md", "examples/**/*.md", "examples/**/*.ipynb", "studies/**/*.md"]
    protected-files: blocked
    max-patch-files: 20
    max-patch-size: 512
    draft: false
    stacked: false
    auto-close-issue: false
    github-token-for-extra-empty-commit: none
    fallback-as-issue: false
    exclude-lock-yml: false
    if-no-changes: error
  jobs:
    issue-blocked:
      if: vars.COMMUNITY_ACTIVE == 'true'
      description: Explain exactly why the selected issue cannot be implemented.
      runs-on: ubuntu-latest
      permissions: {contents: read, issues: write}
      inputs:
        reason:
          required: true
          type: string
          description: One non-sensitive plain-text next action.
      steps:
        - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262
          with: {ref: "${{ github.sha }}", persist-credentials: false}
        - run: python -I .github/community/steward.py blocked
          env:
            GH_TOKEN: ${{ github.token }}
            ITEM: ${{ inputs.number }}
---

Implement issue ${{ inputs.number }} on the checked-out community baseline.
Before editing, reread the issue and links, check for existing implementations,
assignees, or another open PR, and stop if facts no longer support proceeding.
Respect reserved decisions. Test the smallest complete change; do not invoke
paid inference. If blocked use issue_blocked and give a precise reason. Otherwise open
exactly one PR from `community-work/issue-${{ inputs.number }}`, with `Refs #${{ inputs.number }}` in its body, acceptance
evidence, tests and documentation. Do not claim release or close the issue.
