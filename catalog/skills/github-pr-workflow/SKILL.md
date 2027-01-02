---
name: github-pr-workflow
description: >-
  Evidence-driven GitHub repository maintenance from investigation through a minimal patch, offline regression tests, pull request updates, CI and review verification, and merge-readiness assessment. Use for bug fixes, failing GitHub Actions jobs, security and data-integrity fixes, dependency or workflow changes, opening agent-created issues, opening or updating PRs, resolving review comments, requesting Codex re-review, and questions about whether a PR is ready to merge. Accept a repository, issue, PR, commit, workflow log, review link, or an existing task in conversation. Prefer the connected GitHub tools for repository evidence and authorized writes, and a local checkout or isolated execution environment for tests when available. Never infer permission to merge or deploy from a request to review, fix, or create a PR.
---

# GitHub PR Workflow

## 1. Resolve the task and boundaries

- Read the request and preceding turns. Resolve short follow-ups (create PR, fix CI, fix comments, ask Codex to review again, ready to merge) against the exact existing repository, PR, and task. Do not ask again for information already supplied.
- Determine the requested mode: investigate/read-only review; prepare a patch; create an issue; create PR; update existing PR; request review; merge-readiness assessment; or explicitly authorized merge. Treat these as separate permissions. A patch request alone does not authorize a remote write. A request to create or update a PR authorizes the ordinary branch/commit/PR operations needed for that request, subject to explicit restrictions.
- Preserve all constraints across follow-ups. By default, do not merge, deploy, modify production data, send real notifications, call paid/live application APIs, bypass protection, or use production credentials. Never force-push; there is no approval override for this operation. If the user explicitly authorizes an operation, respect any other remaining constraints. Before a push or PR write, inspect relevant workflow/deployment triggers where possible; stop before a prohibited side effect if it cannot be safely avoided. Distinguish normal CI from production or preview deployment, especially when the user forbids deployments.
- Use the connected GitHub tools for repository reads and authorized writes; inspect tool capabilities before relying on them. Use a local checkout, temporary database, mocks, or isolated execution tools for tests when available. Do not invent access, credentials, or command results. If the repository is inaccessible, report the blocker and deliver only work supported by available evidence.

## 2. Establish evidence

- Identify the base branch, latest base SHA, target branch and HEAD SHA; inspect relevant PR state, diff, commits, review threads, workflow definitions, Actions runs and job logs. Re-fetch current state before remote writes or a merge recommendation. Read repository instructions (including applicable AGENTS.md), dependency manifests, and existing tests before editing.
- Tie every failure to an exact commit, run/job, file or observed behavior; distinguish current evidence from a historical report. Do not treat a passing old CI run or stale review as current. Do not infer production state from logs or tests.
- Identify the root cause, affected entrypoints, compatibility contracts, and minimal regression scenario. Separate confirmed defects, plausible risks, and unverified claims. Look for existing fixes or open PRs to avoid duplicate work.
- For read-only investigations, finish with findings and evidence; do not make remote changes or post comments without authorization.

## 3. Build a focused patch

- Make the smallest coherent fix consistent with repository conventions. Preserve public interfaces, data contracts, migrations, permissions, and unrelated behavior unless the user explicitly requests a change. Avoid drive-by refactoring and unrelated dependency upgrades.
- Work on a dedicated branch or the existing PR branch as appropriate; never directly commit to the default branch unless specifically authorized. Before updating an existing PR, check its current HEAD and avoid overwriting unrelated concurrent changes.
- Add a regression test that fails without the fix when practical. Test normal, boundary, missing/error, and relevant retry/concurrency cases. Choose targeted cases based on the defect rather than mechanically testing every category. For data/security changes, follow [references/verification.md](references/verification.md).
- For fixes to review comments, retrieve the actual unresolved thread and its referenced code at the current HEAD. Evaluate whether the concern is valid, fix the root cause, and avoid marking it resolved or replying unless authorized. When updating a PR, include new tests for the reported gap.

## 4. Verify locally or offline

- Reproduce the failing scenario before the fix where practical. Run the targeted regression tests and appropriate existing suites, lint/type checks, builds, or migration tests. Follow repository-specific commands and respect its lockfiles. Never claim a test passed if it was only written, inspected, or scheduled.
- Mock application HTTP calls, mail, external storage, and other services. Use an isolated disposable database with synthetic records for database tests. Prevent accidental access to live endpoints or production secrets. If safe test isolation cannot be established, do not execute those tests; explain the limitation.
- Record exact commands, exit codes, pass/fail/skip counts when available, and limitations. Separate local results from remote CI and code review. If tools do not permit execution, provide the unexecuted commands and explicitly label tests not run.
- Inspect the final diff, check for secret leakage, unrelated changes, and accidental production paths. For migration or operational fixes, document compatibility, safe rollout prerequisites and rollback limits without performing deployment.

## 5. Create or update the PR only as authorized

- For a patch-only request, return the patch or changed files when feasible, plus verification results. Do not push merely because the user often asks for PRs later.
- For a new PR request, check for duplicate PRs; create a suitable branch, commit the focused change, push and open the PR against the correct base if supported and allowed. Use a draft when explicitly requested or when a PR is clearly experimental or incomplete, and report that decision. Do not change ready/draft status without a reason and authorization.
- For an existing PR update, use its current head branch with a normal commit; do not create a second PR by default. If Git rejects a non-fast-forward update, fetch and integrate the remote tip before a normal push; never force-push. Report the new HEAD and PR URL after verifying them.
- For a new agent-created PR, apply the repository's adopted core Git rule for agent/model/harness
  GitHub attribution labels when authorized. Use only the original primary creator's observed
  public identity, explicit unknown when unavailable, and re-read the actual labels. Report
  conflicts, unavailable definitions/permissions or incomplete writes; never delete unrelated
  labels, infer a reviewer as author, relabel historical/human/bot PRs, or treat labels as evidence
  of identity, billing, review or merge permission.
- For a newly agent-created issue, apply the adopted core Git issue attribution rule in addition to ordinary issue governance. Use the same exact agent/model/harness GitHub labels as for PRs; preserve task labels, use observed primary creator identity or explicit unknown, never guess or relabel historical/human issues. Read the exact issue and complete labels before authorized missing-only attachment and after any write. Verify every prior unrelated label remains in the complete current post-action snapshot; allow additions, HOLD on loss. Report HOLD for incomplete attribution, missing definitions/permissions or ambiguous writes; do not duplicate an issue, silently remove conflicts, or infer authorization from the requested policy.
- Write a PR body with summary, root cause, changes, test commands/results, unresolved limitations, and rollout/rollback notes when relevant. Cite the issue/run/review evidence. Never claim a write, push, or PR succeeded until confirmed by the tool.
- When explicitly asked to request Codex re-review, use the repository's verified review mechanism or an available supported action; do not invent a bot command or claim that a comment itself proves review completion. Check that the request targets the new HEAD. Report whether it was requested, completed, or unavailable.

## 6. Assess merge readiness

- Re-fetch PR state, base and head SHA, latest base changes, conflicts, branch protections and required checks where accessible. Inspect individual jobs, not only the overall status; identify failed, cancelled, pending and skipped jobs and whether skips are expected.
- Verify review coverage for the current HEAD. If review was on an older commit, compare the commits and explain the risk; do not call it a fresh review. Check blocking review threads and approvals where accessible. Do not assume that a review bot's completion message equals approval.
- Apply the canonical non-blocking findings policy in `core/verification`. Before merge, enumerate every finding and confirm its disposition. Blocking findings must be resolved under the existing gates; never downgrade severity to make them non-blocking. Every non-blocking finding must be fixed, be tracked by a linked follow-up issue or PR whose scope covers it, or be recorded as rejected/invalid/duplicate with a rationale. A ledger entry, review comment, TODO or report alone is not tracking. Create and link follow-ups before the original PR merges; one follow-up may cover several related findings. Verify the follow-up issue's label, finding description, source review, severity and acceptance criteria actually exist. A follow-up PR that raises new non-blocking findings follows the same rule; track them and merge once mandatory gates pass and all findings are tracked, without an unbounded fix loop.
- When the repository enables the Agent Ops merge-gate findings policy, include the `findings` array in the exact-HEAD attestation marker as required by the review attestation schema, and reference only real follow-up issues/PRs with the linked follow-up marker. Missing or incomplete tracking evidence is HOLD/BLOCK, not a pass. Do not merge while findings tracking is unverified.
- Check migration ordering, permissions, compatibility, rollback, and rollout prerequisites when applicable. Distinguish merge readiness from deployment readiness.
- Give one verdict: ready to merge; not ready; or cannot confirm. State conditions and evidence. A green CI alone is insufficient. If the user asks only whether merge is safe, do not merge. If explicitly authorized to merge after conditions are met, recheck the expected HEAD and conditions immediately before the merge, obey protections, and report the verified result; otherwise stop.

## 7. Report

Answer in the user's language (usually Vietnamese); retain exact file names, commands, commit SHAs, and PR links. Be concise and evidence-driven. Follow this structure as relevant, omitting inapplicable sections:

- **Status:** confirmed fix, patch prepared, PR updated, ready/not ready/cannot confirm, or blocked.
- **Evidence and root cause:** observed facts, links, affected code, and uncertainty.
- **Changes:** changed files and behavior, compatibility and scope.
- **Verification:** actual commands and outcomes; separate local tests, remote CI and review, with exact HEAD when applicable.
- **PR / next action:** verified PR link and commit, or explicit reason not created; remaining risks, blockers, rollout/rollback, and operations not performed.

Do not promise background monitoring or later work unless a supported scheduling mechanism has actually been configured at the user's request. Do not create recurring tasks merely because a PR is pending.
