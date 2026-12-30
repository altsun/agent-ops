# Contributor README reader P2 (L3, offline only)

Exact base: signed 8781c2f7bff358784ec204924d5cc4b8ba16be80 (#201).
This stage adds the documented matching-reference check and bounded
synthetic child-supervisor seam; the existing V2 planner and P1 transport
proofs are preserved, with minimal shared read-only interface extensions.
No active workflow, consumer checkout, schedule, token source, real reader,
writer, provider call, registration, permission change, or credential access.

## Matching refs and honest coverage

Primary source [GitHub REST list matching references](https://docs.github.com/en/rest/git/refs#list-matching-references)
documents prefix-matching arrays, Contents read permission, 200/409 statuses
and no pagination parameters. The exact single-reference GET 404 is ambiguous
when permission is unverified. P2 uses fixed GET paths
/git/matching-refs/heads/main and
/git/matching-refs/heads/automation/contributors-readme under the already
validated selected repository. It never follows a supplied URL or link.

Check literal exact full ref names against the desired branch, not prefix
siblings: target-next is not target. A descendant path target/child is
a separate ref namespace conflict, conservatively HOLD. Validate every row's
name, stable opaque node ID, commit type/SHA, repository-scoped exact ref and
object URLs; disallow duplicate name/ID, foreign rows and malformed values.
Unknown Git ref encoding or escaping is HOLD. Require the exact known-present
default branch at base SHA to establish a nonempty positive control, then
two identical normalized bounded target censuses and a stable repeated
default census. Require at most 99 rows and no Link header: the documented
endpoint does not expose page parameters. A Link, oversized result, 404,
conflict, error, wrong repository, unknown/stale identity or changed census
is HOLD; do not guess completeness, follow links or waive the gate.
Actual live response completeness, URL normalization and authenticated
permissions are NOT RUN; matching-ref 200 behavior must be accepted against
actual provider with a separately approved read-only trial. The known-present
control does not prove token restrictions: public repository reads can be
unauthenticated. No atomic snapshot, no hard CAS, no writer authority.

The shared core's pre-existing competing open PR scope checks and branch
absence run only when an intended README change exists. In a no-change
receipt both fields explicitly NOT_RUN; connectivity-only is true. A
changed synthetic proposal has separate evidence fields SYNTHETIC_VERIFIED.
No-change live connectivity is not acceptance of the changed branch,
competing PR/file census, branch absence or future writer.

## Dormant manual one-repository caller design

Proposed first repository: Dependency Updater (one README, prior preliminary
scope observed no open PR, not a current claim). Reverify owner approval,
exact stable repository ID 1385635242, owner ID 23631165, public/unarchived/
non-fork default main and current event SHA immediately before a trial.
Choose another of the four allowed repos only with fresh exact approval.
Exclude Agent Ops while #156 overlaps README. No consumer changes here.

Review a future versioned caller outside the active workflow namespace first.
Use workflow_dispatch only, fixed repo identity and ref matching runner
context, no fork/pull_request_target/arbitrary input, exact current signed
central revision and all actions pinned by full commit SHA. Permissions:
contents: read and pull-requests: read; all others none. Verify actual
effective job settings and token repository scope independently. No secrets
inherit, PAT, app key, create/approve PR setting or credential acquisition.
The future approved runner passes the existing short-lived job token
explicitly to a trusted child via private in-memory pipe, not command-line
arguments, logs, files, shared artifacts or job outputs. It must isolate the
child environment from unrelated secrets and never dump environment, response
bodies, author IDs, README text or raw exception strings. Enforce fixed
origin/GET-only typed routes and V2/P1/P2 budget limits; do not retry.
This profile is design text, not an installed caller or runnable live worker.

The actual offline supervisor seam uses multiprocessing spawn, an explicitly
trusted synthetic worker, daemon child/no allowed descendants, elapsed
deadline <=125 seconds, a bounded 2 KiB one-message receipt, no read before
child exit and sender close, kill/join on timeout and explicit refusal if
termination cannot be verified. Reject missing, oversized, malformed,
duplicate, extra and unexpected-field receipts. Child code is trusted, not a
sandbox; process start itself and platform cancellation can fail. Outer
hosted job timeout (proposed 3 minutes) and actual provider child/credential
transport are not installed or verified. The verifier exercises actual
spawn/exit and forced timeout kill of a sleeping synthetic child, no private
token, no shell, no network. Initial Windows positive exposed a named-pipe
PeekNamedPipe end-of-file BrokenPipeError; corrected to directly confirm EOF
after child exit and sender close, retaining the duplicate-message control.

Only after the offline PR/review/CI, ask owner approval for one manual
read-only public repo trial, prove actual caller/token scope, TLS and receipt
privacy, exact known-present default census, and actual matching-ref behavior.
If no README change, explicitly report connectivity only and leave changed
path HOLD; an owner-approved synthetic-only changed path rehearsal or later
real change is separate. Do not synthesize actual contributor changes or
create a PR solely to force the path. After independently verified live
read-only acceptance, consider weekly staggered schedules and job budgets
under new approval. Writer remains separate future selected-repository App
with short-lived token and explicitly authorized scope, independent
revalidation of exact base/scope/hash/branch and no automatic merge.
Write permission cannot enforce create-only/CAS. No writer registration,
settings/permissions, credential federation, scheduled workflow, dispatch,
new test repository, deployment or repository mutation authorized now.

## Bounded evidence and commands

64 literal README planner worlds preserve exact expected marker bytes via
candidate SHA, including no-change NOT_RUN coverage. Separate independent
64 reference worlds (known-present, exact target, prefix sibling, foreign
object, drift and descendant namespace): two admitted, FP/FN 0. Additional
28 concrete negatives; eight actual source mutants killed including
omitted duplicate-receipt and branch/ref scope guards, zero survivors.
One actual spawned positive and one timed-out/killed synthetic sleeping
child. No actual provider calls. Native Windows Python 3.12.0 and WSL Python
3.10.12 normal/optimized all four exit 0 identical. Native P1 normal/optimized
128 worlds/120 negatives/8 mutants and V2 64 worlds/41 negatives/7 mutants
with CLI controls remain PASS. Bounded finite-state evidence, not a theorem
of all transport/process/concurrency/permission behavior. Hosted CI NOT RUN.

    python -B verification/contributors-reader-p2/check.py
    python -O -B verification/contributors-reader-p2/check.py
    python -B verification/contributors-transport/check.py
    python -O -B verification/contributors-transport/check.py
    python -B verification/contributors-planner/check.py
    python -O -B verification/contributors-planner/check.py

See evidence.json for exact scope and source hashes.

## V2 independent-review correction

Prior staged tree 778728dbdec858cb783d46973fb582099f75f7b5 retained.
Ref validation now refuses every component starting with a dot or ending
with .lock. Two independent malformed sibling witnesses previously admitted
as complete synthetic absence are refused: the target-next.lock sibling
and target-next/.hidden sibling. Valid target-next still admits exact
branch absence. Actual native Windows Git and WSL Git check-ref-format
returned exit 0, 1, 1 respectively for valid -next, invalid .lock and
invalid .hidden. Actual omission mutant admits both invalid witnesses.
No real refs changed. Exact target absence is not proof that a parent
namespace is free or a ref can be created: a future separately approved
writer must independently verify ancestor/descendant and other conflict
constraints and actual create-time behavior. No writer authority transferred.
All prior controls unchanged: four Windows/WSL normal/optimized P2 runs
exit 0 identically, 128 worlds FP/FN 0, 28 negatives, eight mutants killed,
actual child positive and timeout-kill; P1 and V2 native regressions again
pass. Original 26-negative/seven-mutant receipt retained historically.
