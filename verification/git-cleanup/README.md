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

## Synthetic fixture startup experiment (offline only)

Scope: L3 evidence integrity for the test fixture constructor. The cleanup
policy, decision logic, live authority, CI configuration and existing control
expectations are unchanged. The old cold graph construction is retained for
the direct positive, inherited-environment witness, squash and rebase cases,
and one process-owned local seed. Every other merge case starts a new bare
origin, local object transfer, `--no-local` repository and linked worktree.
There is no shared mutable repository, ref, worktree, alternates or hardlinked
object file; object and ref identity checks remain separate per fixture. The
seed is not an external repository or an operational source of authority.

Independent added witnesses in `check.py` derive the expected graph from the
cold fixture: topic has 3 commits, integration 5 and its second parent is the
topic tip; tree OIDs match the independently constructed cold graph. Two fresh
cases and the seed have distinct real object-directory identities, and a
synthetic advance in one case must leave the other, both origins and the seed
unchanged. Fake non-Git object-storage negatives reject an alternate marker
and a hardlink; both corresponding actual source omission mutants admit the
negative, so both are killed. No actual Git call reads either fake marker.
The original named cases, mutation witnesses and failure/recovery checks are
retained. The seed is an ordinary process-owned temporary graph, not a proof
against an untrusted same-user writer or a power-loss receipt.

### Reproduce and measure

In disposable exact-source checkouts with fresh private home/temp, no user Git
configuration/credentials, no external remotes or network, existing pinned
Windows Python 3.12.0 and Git 2.45.2.windows.1, run each verifier once:

```sh
python -B verification/git-cleanup/profile_fixture.py check
python -B verification/git-cleanup/profile_fixture.py check_guarded
python -B verification/git-cleanup/profile_fixture.py check_durable
```

The profiler wraps the original `subprocess.run` and fixture constructor, with
unchanged arguments, return values and exceptions. It reports only aggregate
call counts and elapsed seconds; no command arguments, paths or private data.
Counts concern parent Python calls (not Git-internal children or spawned worker
processes). Timing includes the verifier body; process shutdown/seed finalizer
is included in the separately measured candidate outer times. The observer
bytes are identical to the isolated copy used in the measured runs, SHA256
`a4bb11178fd4abb57de46437a3f5327e28742c199629ea420b7be239f3b0a312`.

One serial run per version, exact base `ce25ce66df27369a477fd5fa8f56a33475840bf5`,
locked dependency file SHA256 `e7abc9253edefbf9c4cb1304e41a42ebc0a4d5b19cc12730e23ab3349e39f861`;
candidate tested working-source `check.py` SHA256
`d5eaf0b05a4b99291dd1bb2bcf47e92d21cb692ec1bbd080c28987b3018c9842`
(Windows raw working bytes). All six executions exited 0, stderr empty and
private temp roots empty after exit. Measured elapsed seconds and Git-child
counts, baseline → candidate:

| Entry | Total body (s) | Fixture setup (s) | Setup Git calls | Other Git calls |
| --- | ---: | ---: | ---: | ---: |
| check | 119.323 → 114.200 | 52.931 → 38.600 | 484 → 421 | 1387 → 1410 |
| check_guarded | 92.980 → 94.728 | 30.863 → 21.148 | 294 → 231 | 1365 → 1365 |
| check_durable | 113.382 → 87.000 | 40.642 → 21.853 | 336 → 261 | 1260 → 1260 |
| total | 325.685 → 295.928 | 124.436 → 81.601 | 1114 → 913 | 4012 → 4035 |

Candidate outer wall time including shutdown: 114.425 + 94.969 + 87.214 =
296.608 seconds. The observed total body reduction is 29.757 s (9.14%),
setup 42.835 s (34.42%) and 201 fewer setup calls (18.04%), despite 55 vs 53
outer case constructors (two new isolation cases and internal cold seed per
process). Nonfixture wall times varied even at identical call counts, so one
paired run is not a confidence interval or proof of hosted Windows/Linux speedup;
no CI time claim or performance threshold is used to waive any evidence.

Original proof outputs preserved: `check` 2,048 bounded worlds, 22,528
transitions, 11 abstract and 7/7 source mutants, 47 named real synthetic Git
controls; `check_guarded` 64 authority worlds, 512 transition worlds, 24 actual
fixture controls, 6+4 mutants and 12 typed negatives; `check_durable` 240
journal worlds, 22 actual controls, 10 literal invalid, 4+3 mutants. All their
reported FP/FN remain 0/0. New literal fixture graph/ref/storage witness and
2/2 storage omission mutants passed. Actual historical hosted CI and a live
cleanup are NOT RUN. WSL existing Git 2.34.1 does not implement `show-ref
--exists`; real fixture profiling there is NOT RUN (no installation or weaker
control path). No production activation, real branch cleanup, provider or
external call is authorized by these receipts.
