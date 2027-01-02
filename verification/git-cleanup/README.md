# Git cleanup governance (#288): staged verification

## Scope and risk

L4 for deletion and race safety; L3 for decision and configuration drift; L1
for explanatory documentation. The owner-approved Phase 1 of
[#288](https://github.com/altsun/agent-ops/issues/288) is canonical merge-commit
governance, read-only dry-run evidence, inactive synthetic/disposable proof and
eligible consumer governance rollout. This is a **non-authorizing preview**
and disposable Git witness, not a production cleanup executor.
Retain all real candidate refs and worktrees under this workflow, even on
ELIGIBLE; no live apply, bulk cleanup, unconditional automatic branch deletion
or cleanup activation. Those operational requirements remain HOLD in
[#309 (Phase 2)](https://github.com/altsun/agent-ops/issues/309). Overall #288
remains open. Source Phase 1 acceptance never implies Phase 2 acceptance. No live branch or
worktree deletion is performed. External observations are an explicit trust
boundary; the read-only GH CLI adapter collects remote facts, but the declared CI
profile, session leases, ownership and exhaustive writer exclusion still
require trusted integration. Consequently production apply
and remote deletion remain HOLD. Do not turn submitted JSON or a preview
receipt into deletion authorization.

## Specification and oracle

For each candidate, define eleven independent predicates: scope and authority,
PR merged to target, applicable integrated-revision CI, fresh successful fetch,
original candidate ancestry, exact unchanged local and remote merged head,
clean repository/worktree, no session/lease conflicts, no dependency,
unprotected/owned identity, and revalidation/exclusion at mutation. Scope
known false is NOT_IN_SCOPE; unknown is HOLD. An eligible decision implies
all predicates. No excluded or unknown predicate can authorize mutation.
Freshness and ownership are external evidence, not deductions from branch names.

The bounded Boolean model in check.py enumerates every subset of the eleven
necessary predicates. The independent oracle is the full-set containment
criterion; one valid state witnesses non-vacuity. Removal of each predicate
is rejected by a known invalid state. Each single-predicate removal transition from every state is checked,
including transitions where the predicate is already absent. This proves the finite abstraction only, not
live Git/GitHub behavior or the completeness of external observations.

Real fixture expectations are fixed from constructed histories and known
injected facts, not derived from the decision code. Two original commits,
an independently advanced target and a two-parent merge are built in a
temporary bare origin, clone and linked worktree. Squash and replay give
equivalent file changes without original ancestry. Source mutants exercise
specific real decision guards separately from abstract omissions. The suite
also injects a late file, partial worktree removal and concurrent ref advance;
a compare-and-delete of the exact old SHA refuses a changed ref.
Index assume-unchanged/skip-worktree flags and replaced commit graphs are
explicitly refused. Wrong fixture roots/refs/worktree paths are rejected;
partial recovery requires a prior matching fixture receipt. All Git subprocesses
exclude inherited Git location/config overrides, tested against a sentinel
repository. The absence postcondition requires `git show-ref --exists` exit 2,
not verify/quiet exit 1 (also returned for a malformed ref). A failing lookup
or a malformed loose ref stays HOLD; unsupported Git stays HOLD. A cooperative
directory lock is held during fixture application. No remote deletion occurs.
Noncooperating worktree/session writers cannot be excluded with this lock alone:
this is a hard HOLD for a live application until a trusted coordinator exists.
The test-only apply witness is confined to test-created temporary repositories.

## Reproduce

From the repository root, run:

    python -B verification/git-cleanup/check.py
    python -B -O verification/git-cleanup/check.py

The standard client pytest matrix runs the same fixture command
(tests/test_git_cleanup.py). Record exact HEAD, OS, Git and Python versions,
exit status, model counts, implementation counts and mutation survivors for
each run. A successful fixture run must not be reported as L4 production PASS.
FP/FN are bounded by the named decision controls and are not estimates for
real-world inputs. The model, source mutations and real fixture runs are
distinct evidence. The preview returns a structured receipt including exact
observed tips and reasons; apply_authorized is always false.

## Phase 1 governance rollout and future Phase 2 recovery runbook

1. Phase 1: inventory adopted consumers and exact pins, manifest, lock and digest.
   Read repository settings, all applicable rulesets and branch protection.
   Inspect every merge automation and harness. Merge commit must be explicitly
   requested; squash/rebase and unconditional branch auto-delete must be off.
   If protections, private entitlement or deployment safety cannot be confirmed,
   retain the consumer on HOLD; never bypass or trigger production deployment.
2. Read-only dry-run: use authoritative PR metadata (merged, exact target and reviewed head,
   integration SHA) and current applicable post-merge checks. Refresh refs
   successfully; require each candidate tip to equal the merged head and pass
   ancestry against the fresh target. Enumerate open PRs including stacked
   references, all worktrees and sessions. Unknown observations HOLD.
3. Phase 2 only, after #309 is accepted and separately authorized: for any
   eventual live apply, require an audited coordinator covering every
   writer/session for the exact ref/worktree. Revalidate before each mutation.
   Compare-and-delete local refs at the expected SHA only; remote deletion
   needs independently verified unchanged-tip protection. No blind retries.
   Record successful steps and retained objects. If interrupted, preserve
   remaining resources and reacquire fresh evidence before further action;
   absence without a prior verified receipt is HOLD. No bulk cleanup.
4. LEGACY_NON_ANCESTOR: retain original head and all later refs in Phase 1. Record actual
   merged PR, original SHA, merge method and integration SHA, graph and later
   commits. Patch-id/tree comparison can inform owner review but is not
   safety proof. Preserve recoverable refs/backup where explicitly authorized;
   seek explicit disposition before any exceptional action. Never rewrite
   history, force-delete, or merge old commits to manufacture ancestry.
5. Adoption is separate from cleanup authority. Distribute canonical revision
   through the existing resolver/pinned consumer PR mechanism; attest current
   exact-head review and CI before merge. Verify actual integrated target and
   CI before considering cleanup. Record unsupported harnesses and drift.
   Roll back policy distribution through a normal reviewed revert, retaining
   every branch and all evidence; do not re-enable unsafe automatic deletion.

## Unaccepted scope

The Phase 1 source/governance scope does not establish actual rollout to
every consumer. Complete eligible-consumer inventory, pinned adoption,
native protection/entitlement, harness coverage and applicable post-merge CI
must be separately verified; deployment-triggering or unknown consumers
remain HOLD. Trusted real post-merge CI and lease/ownership integration,
whole-supervisor durable recovery, external writer exclusion, remote
expected-tip protection, operational apply and actual legacy reconciliation
remain Phase 2 (#309) HOLD. No live cleanup authority is established.

## Read-only GitHub remote observation

`remote_snapshot.py` uses authenticated GH CLI GET requests on github.com.
It binds repository, merged PR, original head, integration, current target
and candidate tips and applicable rules; enumerates open PR head/base
dependencies with pagination, and checks declared exact-integration push
workflow IDs, attempts and required jobs. Missing, skipped, pending, failed,
malformed, duplicate or ambiguous evidence is HOLD; a second observation
detects drift before returning. It never deletes or makes a GitHub write.

    python -B verification/git-cleanup/check_remote.py
    python -B -O verification/git-cleanup/check_remote.py

For a real authorized read-only observation, supply the exact repository,
PR, target, candidate, and declared workflow IDs/job names:

    python -B verification/git-cleanup/remote_snapshot.py --repository OWNER/REPO --pr 123 --target main --candidate topic --ci-job '42:client-linux'

A successful remote observation still returns HOLD (exit 1): the supplied
CI requirements are not themselves authoritative; local ancestry, ownership,
valuable data, session leases and all-writer exclusion are separate. The
adapter cannot prove absence of cross-repository dependencies or atomic
remote writer exclusion. No N/A or empty CI shortcut is supported.
Pagination was initially GH CLI slurp/Link traversal; the guarded
continuation now reconstructs explicit bounded sequential GETs and
validates status, headers, Link identity and primitive IDs without
following response URLs. See the continuation for transport limits.
Duplicate IDs, inconsistent totals, an ambiguous full final page
and over-bound results all fail closed.
The two reads detect observed drift, not an atomic server snapshot.
The bounded model is an eight-predicate observation abstraction; the
known-answer transport fixtures and source mutations apply to the actual
collector independently of the existing real Git suite. They are not live
GitHub evidence. No tokens, response bodies or private paths are printed.

## Guarded continuation

See [the synthetic guarded coordinator, exact receipt limits, bounded
remote transport and continuation evidence](GUARDED-CONTINUATION.md).
This does not grant apply authority, establish operational writer
coordination or resolve #290/#291. Existing acceptance remains HOLD.
