# Guarded cleanup continuation — synthetic-only L4 reference

Continues #288 / Draft #289; **not completion or live apply authorization**.
The inherited source is exact PR HEAD
`5c3ffe245cc8bdbad1923ac78494d64de1c06cbc`, tree
`e27da55f3b9fef55fb1305ee80a5d5e3943ce959` on the previous PR base
`1c92dbcb025986416bc31d7ef8d607403f10ea66`. The existing canonical
merge-commit/cleanup rule, local decision, remote observation, fixtures
and evidence are retained. Historical PR commits are not rewritten or
re-signed. This continuation adds bounded read-only transport controls
and an independent guarded synthetic executor, not an operational hook.

## Trusted observation boundary

A Git path/name, submitted JSON, branch label, declared CI configuration,
bool saying "owned", or matching prior receipt is not authority. The
original decision remains non-authorizing; even its ELIGIBLE verdict has
apply_authorized=false. The collector still returns HOLD even when all
its remote observations pass. Actual session/harness inventory, trusted
owner authorization, all-writer exclusion, complete CI policy, dependency
census and remote coordination must be established separately.

The inherited fixture now registers its exact freshly-created resources
in process: exclusive new case directory; repo, origin, linked worktree
and common Git directory; directory device/inode identities with
symlink/reparse/unknown identity refused; exact Observation object.
Preexisting arbitrary paths and forged or copied equal prior receipts
do not qualify. Fixture partial receipts are immutable and confirmed
by identity of the same creation registry, not caller booleans.
This is a test capability only, not authentication against arbitrary
Python code, malicious local administrators or path substitution races.

The new FixtureWorld has no arbitrary repo/path/ref/command/receipt
parameter. Construction creates a new TemporaryDirectory and reuses
the existing known synthetic Git graph. It issues an in-process
authority/CI/session snapshot from its fixture only. The fixed
synthetic CI policy binds exact repo ID, PR, target, integration,
policy identifier, workflow, run, attempt, required job names, positive
strict integer job IDs and every success conclusion; an equal-valued
bool or float is not an ID. No applicability shortcut. Evidence changes
invalidate an old issuance epoch even if a value is restored. A
synthetic logical clock bounds issue/use, rejecting rollback or expiry;
it is not a real monotonic provider time or durable session grant.

## Read-only GitHub observation hardening

The previous GH CLI slurp pagination could only bound pages after
collection. The new bounded_remote.py explicitly reconstructs one GET
at a time, with no --paginate or --slurp. Each page must provide one
well-formed HTTP 200 header block. Duplicate/malformed Link, wrong
host/path/query, duplicate relation/parameter, unexpected next index,
unknown cursor or numeric repository alias, full terminal page,
ambiguous total or stable ID collision all HOLD. Link URLs are never
followed; the next request is reconstructed from the original
repository endpoint and verified sequential integer page. A short
terminal page and no next Link are necessary, not a claim of an atomic
or globally complete census. Re-observation remains drift detection.

Bounds: at most 20 subprocess invocations per page collection, at most
1 MiB captured stdout per invocation (one bounded over-limit witness),
4 MiB accepted response bytes per collection, 128 invocations and 16
MiB accepted captured bytes per adapter observation, eight declared CI
workflows and 32 required job names per workflow. Stdout is read through
a bounded pipe; stderr/stdin are not collected. A 30-second read timeout
and bounded direct-child termination return HOLD, with no retry and no
raw error rendered. This does NOT bound GH CLI internal HTTP requests,
redirects/retries, physical provider traffic or descendants that retain
pipes. Actual live GH response representation, including numeric Link
aliases, and complete provider/writer cooperation remain UNVERIFIED.
No live request was made by this continuation.

Merged PR number/repository IDs, dependency numbers, workflow repository/
workflow IDs, run and attempt IDs and job binding check primitive types
before equality. Duplicate PR numbers and run/job IDs across workflows
HOLD. Re-observation checks exact booleans, not 0/1 coercion.

## Guarded synthetic state machine

A repository-level exclusive mkdir lease with an in-process marker and
directory identity covers cooperating fixture writers. An existing or
ambiguous lock is never taken over, including stale locks. A missing,
changed or unconfirmed lock is HOLD; do not remove another marker.
This does not exclude noncooperating writers, external user sessions,
other processes or machine administrators; a live coordinator must
prove complete exclusion, not infer it from a lock.

Dry-run produces an immutable same-instance issued Plan, bound to exact
target/head/phase, evidence epoch and logical expiry. Apply consumes a
plan at most once; even a failed attempt needs fresh discovery.
A copied equal-valued or stale plan is refused. Before each mutation:
verify same minted fixture, journal, lease marker, clock, unchanged
epoch, exact synthetic authorization/owner/session/dependency/CI, fresh
real-Git ancestry/tips and worktree state via existing decision.

* PENDING -> WORKTREE_REMOVED only after ordinary non-forced worktree
  removal and verified absent path/census. The immutable internal
  receipt binds this fixture capability, original head and worktree.
* WORKTREE_REMOVED -> COMPLETE only after another fresh revalidation,
  exactly `git update-ref -d <local-ref> <expected-old-tip>`, and actual
  `git show-ref --exists` exit 2, absent worktree and exact unchanged
  bare fixture origin refs. Compare-and-delete guards the local ref
  update only; it is not atomic with worktree removal, other refs,
  remote providers or noncooperative filesystems/writers. No remote
  deletion path.
* Any ambiguous action/lookup records verified prior steps only,
  UNCERTAIN/HOLD, no automatic retry. Known verified worktree-only
  interruption can be continued by a new plan after fresh evidence;
  an unreceipted absence or fabricated phase lacks the minted step
  and is HOLD. Verified terminal completion is re-read and idempotent
  without new mutation; an unknown retained lock or drift is HOLD.
  Neither receipts nor state are durable/authenticated across process
  restart. A real recovery journal and secure storage/authority remain
  required before live adoption.

The fixture explicitly injects a late valuable file, a stale/newly
invalid CI/session, lease loss, noncooperating local ref advance,
ambiguous absence and interruptions. The non-forced worktree command
must preserve the file, the Git CAS must preserve the new commit, and
the journal must never upgrade ambiguous absence or permit blind
replay. Selected actual source mutants that omit post-remove
revalidation/lease or expected tip use an inert command interception
to observe the prohibited deletion attempt and refuse it before any
unsafe mutant deletion executes. No actual user branch/worktree or
external remote is accessed.

## Verification method and limits

L4 invariants: every local mutation requires verified identity,
integration, exact fresh candidate, authorized trusted evidence,
applicable successful exact integrated CI, no dependencies/sessions,
clean worktree, cooperative exclusion, and fresh revalidation;
worktree-before-local ordering; atomic expected-old ref comparison;
no blind retries or forged recovery; remote unchanged. Unknown
evidence always HOLD. The independent literal authority oracle checks
the complete six-predicate Boolean cross product (64 states); a
512-state phase/necessary-set transition abstraction proves the
specified finite admission model only. Actual real-Git fixture
known answers and fault injections supplement the model. Source
mutations use exact control selectors and concrete counterexamples,
not unrelated crashes. All expected outcomes are literal or derived
from independent full-set inclusion, not the implementation output.

The prior decision model (2,048 states, 22,528 transitions), legacy
ancestry cases, old 44 fixture controls and 57 remote controls remain
distinct evidence, with additional same-fixture registry/prior refusal.
The new remote and guarded suites run through the existing pytest
wrapper. Their synthetic status is never a security clearance or
proof of live GH, actual harness, session authority or external
writer exclusion. Windows/Linux support differences must be reported
per actual command; older Git without exact absence semantics is
HOLD before mutation, not a successful apply test.

#290 designated-review runtime observability and #291 private native
protection entitlement remain separate unresolved scope. Actual
repo settings, canonical merge, all consumer/harness adoption,
live cleanup, remote CAS and durable recovery are not established
by the present source. Preserve all real branches/worktrees; no
force, hook bypass, scheduling, paid service, deployment or release.

## Actual exact-source continuation receipts (prior PR HEAD)

Source tree prior to continuation: exact PR HEAD
5c3ffe245cc8bdbad1923ac78494d64de1c06cbc; no remote write.

Source SHA-256 identities used by all following executions:

- tests/test_git_cleanup.py: c9f5d4cbaa5fb31f4559e6be81580efa845f716960b0f0a5d33489a245cc051c
- check.py: 11e2ddea399fb79b6b87c3fa26a548f693f92fb78a1aadc5b32532feea4311a4
- decision.py (unchanged): 42a18536b1192dded1adc3b198f140fa6156e4ebd4cbd04eff9a9b7cd6634bd0
- check_remote.py (unchanged): 6453c7264dcf30f6cd4d2763381c6fd0d566c94ccfe5ee92edd43225116f4d54
- remote_snapshot.py: 254a084a0387bd35e1944cf8547d33a590e43d5a5b963b0a716384d40c912968
- bounded_remote.py: 042aeba64addb2509616141de0e194268e56ec3eb451fce6164daf50ce3939f6
- check_remote_bounds.py: 68ec464022b3ebeac4b35ef33df91cdfe1bb2d388ee95f4da9709cad72c8c4a9
- guarded_cleanup.py: e55264086e6e542287b91a3db0e54cfa9e70a1c936b6c6afa86620d91f8e67c6
- check_guarded.py: 8109dcf98b8023f68eee897a5b95ba0cf5d0adc3d986ecc067b9c97db1a035c5

Windows native Git 2.45.2.windows.1 / Python 3.12.0; from root:

    python -B verification/git-cleanup/check.py
    python -B -O verification/git-cleanup/check.py
    python -B verification/git-cleanup/check_remote.py
    python -B -O verification/git-cleanup/check_remote.py
    python -B verification/git-cleanup/check_remote_bounds.py
    python -B -O verification/git-cleanup/check_remote_bounds.py
    python -B verification/git-cleanup/check_guarded.py
    python -B -O verification/git-cleanup/check_guarded.py

All eight final executions exit 0. Existing real-Git suite normal
237.89s, optimized 215.94s: 47 named controls (prior 44 plus
registry and equal-but-unissued prior receipt refusals), 2,048 finite
states, one eligible, 11 abstract omissions, 22,528 modeled transitions,
7 actual source mutants killed, decision-table FP/FN=0/0. Guarded actual
normal 167.97s, optimized 190.79s: 23 named real fixture controls, 3
actual transition omission mutants detected before any unsafe mutant
deletion, no selected survivors. Six actual authority omissions, 64
bounded authority worlds (1 admitted), 512 reference transitions,
6 reason-specific controls, 12 typed CI negatives, FP/FN=0/0 for
the authority model. Every named fixture assertion passed; no live
deletion or remote write. Initial disconnected Windows run lacked a
receipt and is excluded; no inference from its partial execution.
A shell-only preflight syntax error executed no test and is excluded.

Remote original normal/-O: 57 controls, 9 actual source mutants, 256
bounded worlds (1 complete observation), FP/FN=0/0. New remote bounds
normal/-O: 12 strict identity/re-observation, 16 page/header/endpoint,
4 actual inert-child bounded capture/fault, 5 collision/CI-policy-bound,
2 global-budget controls (39 distinct); 1 numeric equality omission
mutant with 8 specific equivalent-value witnesses, 4 page/response
mutants, 2 global/collision mutants; FP/FN=0/0 in the bounded cases,
no selected survivors. No actual GH, token, provider or remote write.

Native pinned Ruff 0.17.8 focused exit 0:

    ruff check --no-cache tests/test_git_cleanup.py verification/git-cleanup/bounded_remote.py verification/git-cleanup/check_remote_bounds.py verification/git-cleanup/guarded_cleanup.py verification/git-cleanup/check_guarded.py

WSL Ubuntu 22.04 / Git 2.34.1 / Python 3.10.12 (portable standalone;
not project Python 3.12) in separate unshare -Urn network namespace:

    unshare -Urn python3 -B verification/git-cleanup/check_remote.py
    unshare -Urn python3 -B -O verification/git-cleanup/check_remote.py
    unshare -Urn python3 -B verification/git-cleanup/check_remote_bounds.py
    unshare -Urn python3 -B -O verification/git-cleanup/check_remote_bounds.py
    unshare -Urn python3 -B verification/git-cleanup/check_guarded.py --unsupported-witness
    unshare -Urn python3 -B -O verification/git-cleanup/check_guarded.py --unsupported-witness

All six exit 0. Same 57+39 remote and 64/512 authority model results,
actual newly-created Linux fixture specifically returns
REF_EXISTENCE_UNVERIFIED/HOLD before any destructive command; its
worktree, local ref and bare fixture origin are preserved. Installed
Git lacks show-ref --exists; full actual deletion on WSL and the
inherited positive real-Git apply suite are NOT RUN, not a Linux
apply PASS. No toolchain/dependency acquisition. A qualifying modern
Linux actual fixture run remains required for parity. Native wrapper
executes these exact normal check entry points; no full hosted CI
was initiated by this author. Counts are unique fixtures/models,
not summed across modes or platforms.

The proof is tied to the above exact source, not arbitrary future HEAD.
Fresh base integration and independent exact-HEAD review remain required.
Actual live writer exclusion, trustworthy CI policy, session authority
and durable recovery are not established; retain all actual resources.
## Main integration and terminal replay supplement

The normal local signed merge `b957a74c62a0730a8f78dcff5fad28d4f1a4042b`
(tree `02969a20d3b0f971b6a9fdc3e3ca2119657c2f1f`, ordered parents
`70518e562da13ca8449b3eaec9f91e2e19bdfd15` and
`16d0c95e3a9fd85da7a6b132fc444cc625c915f4`) preserved all nine prior
PR commits, previous canonical rule and decision, and seven independently
merged current-main paths. This is local integration evidence, not a GitHub
merge or live cleanup.

Actual native Python 3.12 wrapper command
`python -I -B -m pytest -p no:cacheprovider -q tests/test_git_cleanup.py`
exit 0 (1 wrapper passed in 381.79 s, all four inner scripts).
The explicit optimized standalone `python -B -O verification/git-cleanup/<script>`
commands all exit 0: check.py 47 actual controls/7 source mutants (224.89 s);
check_remote.py 57/9 (0.31 s); check_remote_bounds.py 39 actual controls
(0.77 s); check_guarded.py 23 controls/3 transition mutants (157.44 s).
WSL reran remote and bounded verifiers and unsupported-Git guard witness
normal and optimized, all six exit 0; the old Git remains HOLD, not
full Linux apply proof.

Terminal fixture replay now separately requires the exact registered resource,
verified phase/journal, known local bare destination, and effective configured
origin equality **before any terminal origin readback**. The readback itself
uses `show-ref --verify` in the registered local bare repository (both exact
refs), not the configured origin or a network transport. A valid completion
must use that exact bare readback; configuration drift must HOLD before it;
the selected omission mutant intercepts the forbidden read before executing
it. The previous noncooperating-writer, moving refs, path-race, and
durable-recovery limits remain; this is not a live authorization bridge.

The single inherited blank line at EOF of `catalog/rules/core/git.md`
was removed to satisfy cumulative diff whitespace validation (no policy
semantics changed). Historical rule digest retained above:
`41ebd4c8397ca396f06142a32069e808a7afcdb1ab2b747c2907068b74c8507d`.
New exact rule SHA-256:
`73245d055090a277da67d00dcb5e0eafc5872788bd9cd8f90cb6eff529584dee`.
New exact source SHA-256:
`guarded_cleanup.py` `6be1be3049438da379dcf256b922769c43e4efd1efd25fb05da0cd1e5eacaa04`,
`check_guarded.py` `d02c80cb623a250ad092fe75ac9fbe020562e8da457bf3c57d4bf4fe10a6f07f`.
Focused pinned Ruff exit 0; standalone normal and optimized model-only
both exit 0 (64 authority worlds/512 transitions/12 typed negatives,
6 omission mutants). An initial standalone attempt with `-I` failed
import before execution (exit 1); the documented `-B` entry point is
required. Actual revised fixture verification is recorded separately below.

### Revised terminal fixture receipts

Exact signed behavior commit `774cc131088da2ddbf29faaa1819e93630f99f5d`,
tree `b920e70dd0956d08e54062ab076f087426b17f60` (signature locally
verified against the existing public signer). On Windows Python 3.12 /
Git 2.45.2.windows.1, actual commands:

    python -B verification/git-cleanup/check_guarded.py
    python -B -O verification/git-cleanup/check_guarded.py

Both exit 0, elapsed 186.55 s and 186.08 s respectively. Each reported
24 actual fixture controls, 4/4 actual transition source mutants,
64 authority worlds (1 admitted), 512 transition-model cases,
12 typed CI negatives, 6/6 authority omission controls, selected
survivors 0, FP/FN 0/0, remote writes 0, live authority false. The
new selected mutant's local bare read was intercepted before execution;
no configurable transport was invoked in the terminal readback.

WSL Ubuntu 22.04 Git 2.34.1 / Python 3.10.12, actual commands:

    unshare -Urn python3 -B verification/git-cleanup/check_guarded.py --unsupported-witness
    unshare -Urn python3 -B -O verification/git-cleanup/check_guarded.py --unsupported-witness

Both exit 0; exact old-Git refusal `HOLD_NO_MUTATION`, 64/512 model
and 6 omitted-authority controls pass, full actual apply and actual
transition mutants NOT RUN on this older Git. No dependency acquisition.
The final receipt-only commit leaves all tested behavior blobs unchanged.

## Durable worker-restart reference (inactive, synthetic only)

The existing guarded fixture and prior receipts are unchanged. This extension
creates a new disposable fixture with a still-live trusted supervisor. It
is not a live cleanup path, hook, service, or arbitrary-repository CLI.

The supervisor must retain the original minted fixture registration, exact
resource identities, original CI policy, private in-memory HMAC key and latest
digest anchor. It persists a bounded canonical five-state journal in an
exclusive directory in that fixture with strict JSON types, unique keys,
exact fixture/CI binding, previous digest, and SHA-256 HMAC. Re-read and
verify exact bytes; a different digest, stale or corrupt receipt, wrong
identity, changed bound policy, unknown state or failed write is HOLD. Its
cooperative worker lease is distinct from the underlying guarded Git lease;
an unknown/foreign/busy lease is never taken over. Existing actual Git
decisions, ancestry, identity, local origin, conditional ref deletion and
worktree protection remain mandatory.

Each fresh child process has no repository path, key, Git command or authority.
Only a bounded fixed prepare/execute/verify message sequence is accepted by
the still-live supervisor, which performs the existing synthetic fixture
operations. The child may exit at each boundary. Persist intent before effect;
only after the existing operation returns exact verified evidence and a new
actual observation agrees may the supervisor persist its verified checkpoint.
On worker restart, discard per-worker plans and receipt objects; reconstruct
only authenticated verified checkpoints under fresh authority/actual proof.
A crash prior to intent can start afresh; a persisted PREPARED stage is
uncertain and stays HOLD even when actual absence or an unchanged ref is
observed. A persisted WORKTREE_VERIFIED can finish the next step only under
fresh policy, session exclusion and actual state checks. COMPLETE is
observation-only; a reappearing ref is never removed on replay.

Atomic same-directory replacement, file fsync and exact readback are exercised.
On POSIX also fsync the containing directory. Portable Windows directory
fsync is unavailable; actual worker-process restart/fault evidence is not
a power-loss durability claim. Persistence uncertainty is sticky and no
in-place rollback is authorized. The supervisor's anchor is intentionally
not reconstructed from disk: if the supervisor/key/anchor itself is lost,
recovering authorization is not supported. No arbitrary path or real repo
may be presented to this reference. A hostile process with arbitrary Python
execution, noncooperating local/remote writers, full supervisor or OS
crash, durable external session authority, cross-host lease and actual
operational deployment remain unproved/HOLD.

Rerunnable verification:
`python -B verification/git-cleanup/check_durable.py` and the same with
`-O`; the ordinary test wrapper includes the new check. The independent
decoder oracle enumerates exact type/binding/stage/MAC histories; real
process controls use fresh spawned workers and authentic local files and
Git fixtures. The selected omission mutations are actual source mutations;
unsafe operations or false checkpoint effects are intercepted, never
executed on real resources. Earlier prototype native proof (before the
additional binding/transition controls): 20 actual cases, 1 anchor
omission and 4 decoder omission mutants, 240 typed worlds/5 admitted,
FP/FN 0/0, exit 0. Final revised exact source results will be appended
after actual execution; this preliminary result does not prove the
additional controls.

### Final durable worker verification receipt

Exact source commit `1ec68f01c78ee79e4b96f471a521733a43f6305b`,
tree `298141e51c5317fa685fbc55b40e923d7b49bc31`.
Current integration base `567d9de1ac4284f849f94d8004838d2645a072cf`,
normal signed local merge `a05fcef35de50b709e2493aa4f2ee087c61e54bf`
(ordered parents `fd9420bd0ea74ef9fff7d21a72355e02fe381931` and
`567d9de1ac4284f849f94d8004838d2645a072cf`). Four new-main
capability-benchmark paths were disjoint. Both local signatures verified
against the existing public signer; the earlier original PR ancestry
and historical receipts are retained. The cumulative binary/full-index
14-path source diff SHA-256
`e7108f0477d92dc6cf05c438449ae2dba52612b75a018d1783884b6efe2c97e6`
passed whitespace validation. Exact source hashes:

- durable_cleanup.py: `84440b909414ac9a21c09e3cace4282215961947a64cbd3f6e1bce92f1a81bb7`
- check_durable.py: `2e43c9a2c4951dab84a1e6f5666407475d60860d73281acc0b34db9f5536a266`

Native Windows Git 2.45.2.windows.1 / Python 3.12:

    python -I -B -m pytest -p no:cacheprovider -q tests/test_git_cleanup.py
    python -B -O verification/git-cleanup/check_durable.py
    python -B -O verification/git-cleanup/check.py
    python -B -O verification/git-cleanup/check_remote.py
    python -B -O verification/git-cleanup/check_remote_bounds.py
    python -B -O verification/git-cleanup/check_guarded.py

Actual normal wrapper exit 0 (all five commands, 1 passed in 475.71 s).
All five optimized commands separately exit 0: durable 152.26 s,
decision 178.16 s, remote 0.27 s, bounded 0.77 s, guard 143.04 s.
The optimized durable check reported 22 actual controls, 3/3 actual
transition omissions and 4/4 decoder omissions, 240 typed worlds with
5 admitted, 10 invalid literals, FP/FN 0/0, no remote writes or live
authority. Guard reported 24 actual fixture controls, 4/4 actual
transition omissions and 6/6 authority omissions, 64 authority states,
512 transitions, 12 typed negatives, FP/FN 0/0. Prior decision 47 controls,
remote 57, bounded 39, all preserved. Focused pinned Ruff 0.17.8 exit 0.

WSL Ubuntu 22.04 Git 2.34.1 / Python 3.10.12, each normal and optimized
(`-B` and `-B -O`) through `unshare -Urn` (eight commands):
check_remote.py, check_remote_bounds.py, check_guarded.py
`--unsupported-witness`, check_durable.py `--unsupported-witness`;
all exit 0. Both old-Git witnesses report HOLD_NO_MUTATION. Model and
remote fixture proofs pass, real positive apply and actual transition
mutants on this older Git remain NOT RUN.

Designated independent reviewer tested the exact cumulative patch digest
and tree above on modern Linux Git 2.56.1 / Python 3.12.16. All ten
standalone commands (five check scripts, normal and optimized) actually
exit 0, with the same durable 22 actual controls / 3 transition +
4 decoder mutants, 240 typed worlds / 5 admitted, 10 invalid literals
and FP/FN 0/0, and all prior controls passing. Reviewer also confirmed
exact staged whitespace check; scoped source-only APPROVE. The
independent modern-Linux run supplies the real disposable fixture parity
missing from old WSL Git. Its public source clone was read-only;
no provider call, actual remote write, real-repository deletion or
production action. Counts are unique controls per verifier, not summed
across modes/platforms.

These are implementation safety receipts for an inactive synthetic reference.
Whole-supervisor restart/anchor recovery, actual owner/session authority,
external writer exclusion and live cleanup/rollout remain HOLD. The
broader #288 operational mission is **not** accepted solely by these
results. This receipt-only commit leaves every tested behavior blob
unchanged.

## Content-bound post-merge CI evidence reference (inactive)

This increment closes the *synthetic evidence validation* gap between the
earlier declared-job collector and a content-bound post-merge profile. It does
not establish a live owner-approved profile, complete provider inventory,
authenticated integration-source readback or cleanup authority. It introduces
no live GH adapter, workflow, registration, permission or setting.

The expected context explicitly names synthetic repository/id, main ref,
exact integrated commit, trusted-context policy revision / policy file Git
blob and SHA-256, exact profile SHA-256 and complete expected workflow
inventory. The profile must match those values and canonical, typed policy
bytes, including each workflow's ID, path, source blob, SHA-256, disposition
and required/excluded job names. The expected context/inputs remain an
explicit unverified external trust boundary outside the fixture; a caller
cannot grant cleanup by fabricating them. The fixture actually creates a
policy commit and a two-parent Git integration in a new disposable repo,
reads exact policy and workflow objects with Git, then advances main and
confirms that newer workflow bytes/revision cannot substitute.

The bounded supported YAML projection rejects duplicate keys, aliases/tags,
unknown scalar types, unproven event/ref filters, dynamic job names, unknown
matrix expressions, reusable/needs/continue-on-error semantics, and unknown
job conditions. It admits only an explicit push branch, simple finite
matrix include expansion, unconditional required jobs, and an exact
recognized pull-request-only job exclusion (or whole PR-only workflow).
An excluded job on a push may be absent or explicitly completed/skipped;
unexpected execution, missing required matrix legs, unknown names or
duplicate global job identities fail closed. Excluded is not an arbitrary
N/A shortcut. Unsupported workflows or unclassified inventory stay HOLD.

The inert fixture adapter executes the existing `post_merge_ci` collector
against two bounded complete synthetic API page sets. It additionally checks
workflow metadata ID/path/state, exact integrated push run/ref/path/attempt,
the complete required/excluded job census, exact per-job integration and
attempt and global job identities. Required jobs must be completed success;
pending, skip, failure, conflicting reruns or stale/missing evidence HOLD.
All decision-bearing identities must match on the second observation. This
is drift detection, not a hosted atomic snapshot or exhaustive writer proof.
The result is always HOLD with apply_authorized/live_authority false, even
when synthetic evidence matches.

### Evidence before current-base re-integration

Exact changed behavior source hashes (SHA-256):

- postmerge_profile.py: `a7b03cf42c5e808f26077a6f19e980dc557dec082edd43d5932e0539d6da5613`
- check_postmerge_profile.py: `3137362862c7d180d6cc63fca220ca32d3a5c716d5a76c3e2d699ecb5a0f3ddc`
- tests/test_git_cleanup.py: `a549e72c40e2ae66ad3706a989d6a2be78d52e1237d132905032d81a1efd0354`
  (additive wrapper entry only; existing five inner checks unchanged).

Actual native Windows Git 2.45.2.windows.1 / Python 3.12.0 / PyYAML 6.0.5:

    python -B verification/git-cleanup/check_postmerge_profile.py
    python -B -O verification/git-cleanup/check_postmerge_profile.py

Both exit 0; pinned Ruff 0.17.8 focused check exit 0. Actual WSL Ubuntu
22.04 Git 2.34.1 / Python 3.10.12 / PyYAML 5.4.1:

    unshare -Urn python3 -B verification/git-cleanup/check_postmerge_profile.py
    unshare -Urn python3 -B -O verification/git-cleanup/check_postmerge_profile.py

Both exit 0; this exact-source Git object fixture does not require the
modern show-ref absence command, so old-Git parity here is distinct from
the existing cleanup apply HOLD. The project-pinned Python/PyYAML runtime
is independently covered by native/modern Linux.

Each run: independent seven-predicate finite oracle 128 typed worlds,
one admitted (non-vacuity), FP/FN 0/0 within model; 45 actual inert
collector projection controls with exact expected verdict/reason and no
observed mismatch; 13 actual workflow classifier controls; all 10 selected
source omission mutants exposed (no survivor). Real disposable Git source
membership and later-revision mismatch exercised. No network/provider
calls, actual remote writes, production data or live authority.

A separate native static source projection read the existing public Agent
Ops `.github/workflows/ci.yml` at exact SHA-256
`1161528b252654d4755e9ae1cdc477eff0ffaff10ecd9df51b575ca360d5ccf3`.
Its supported main-push projection exactly matched the independently
named four jobs (api-database, client (ubuntu-latest), client
(windows-latest), node-windows) plus PR-only osv-image-fixture.
This is a source-only compatibility observation, **not** an exhaustive
live main workflow inventory, owner-approved post-merge policy, or
permission. Existing pre-merge profiles are not promoted to post-merge
authority by this reference. Dynamic/advisory provider workflows, real
required/excluded inventory and policy revision/entitlement require
separate trusted observation and disposition before any live adapter.

Whole-supervisor recovery, ownership/all-writer coordination, remote CAS,
consumer distribution/settings, protected-branch entitlement and live
deletion remain HOLD. The previous verified worker and Git fixtures are
retained. The broader #288 operational mission is not accepted through
this incremental preview.

### Current-base integration and replay receipt

Normal signed local merge `c5f73498f89fbb01ade15fc17c53049c64f5ba13`
(tree `a43e72623a2fc80b5269041cbd0d159fd3167c0f`), ordered parents
`5c0e63968a957e292e9066c99f57f9f6a9e6d076` and
`b95f16bd1a0b488ce0fb7d1733ed126502b1b6ac`; local signature independently
read back as valid against existing public signer. Main #296 and #297
added seven disjoint paths (provider-health verification and merge-gate
documentation). All sixteen reviewed PR path blobs are unchanged by
integration; current main AGENTS, Git/verification rules, canonical
pre-push hook, CI workflow, pyproject and uv.lock object IDs are unchanged
from the earlier base. #297's dated installation observation preserves
native quality-gate limitations, not a new trusted post-merge CI authority.
Original published PR ancestry and labels are retained.

Exact cumulative source patch (binary/full-index, current base to this
signed merge) SHA-256:
`23f49206edd9050276d16a7cb375ff3b7abc95488138b2a2e4051e9a46c2ea73`.
Clean diff check; 16 affected paths. Actual exact integrated native
Windows targeted normal/-O postmerge check both exit 0, elapsed
3.60 s / 3.82 s, same 45/13/10/128 results, FP/FN 0/0.
Focused pinned Ruff exit 0. Full ordinary wrapper:

    python -I -B -m pytest -p no:cacheprovider -q tests/test_git_cleanup.py

Actual exit 0 (one wrapper passed in 447.09 s; all six inner commands).
The unchanged earlier optimized five-script evidence is retained; the
changed postmerge verifier itself ran both modes on this exact base.
Actual exact-base WSL Ubuntu 22.04 protected network namespace targeted
normal/-O each exit 0, same results. Prior old-Git actual cleanup
non-acceptance remains unchanged.

Designated independent reviewer APPROVE and modern Linux normal/-O
postmerge execution both passed on exact incremental behavior source
`5c0e63968a957e292e9066c99f57f9f6a9e6d076`, tree
`cbd62378b2390b7d503d2589b6753e1531830dda`. Those exact tested behavior
blobs and assumptions are preserved by the normal disjoint base merge;
earlier independently verified modern Linux cleanup receipts are likewise
retained. Fresh exact integrated/final-HEAD independent review remains a
separate gate; this receipt does not substitute author verification for it.

These results add source-only post-merge evidence validation, not an
actual approved provider policy, native or consumer enforcement, durable
independent ownership/session authority, recovery after supervisor loss,
external-writer exclusion, hosted remote expected-tip CAS, or live cleanup.
Those operational requirements remain HOLD; neither a merged source
policy nor passing tests grants permission to delete real assets.

## Owner-approved staged acceptance boundary (2027-01-02)

[#288](https://github.com/altsun/agent-ops/issues/288) explicitly preserves
the original requirements and remains open. Phase 1 is canonical
merge-commit governance, read-only non-authorizing dry-run, inactive
synthetic/disposable proof, exact independent review and applicable CI,
then only eligible consumer governance/pins via reviewed merge commits.
No production deployment or unsafe platform auto-delete. Consumers with
deployment triggers or private entitlement uncertainty remain HOLD.

Phase 2, [#309](https://github.com/altsun/agent-ops/issues/309), tracks
trusted ownership/session authority, complete external writer exclusion
(including GitHub), real authoritative post-merge CI policy, whole-supervisor
durable recovery, safe revalidation/expected-tip compare-and-delete,
partial failure and post-action verification. Unsupported remote CAS or
unestablished authority stays HOLD. No live activation or deletion of real
refs/worktrees is authorized by Phase 1 evidence, even when dry-run
reports ELIGIBLE. Retain and report; do not auto-close #288 or #309.
No original mandatory criterion is removed. The previous source proof
is preserved, with only these governance/documentation clarifications.

The exact base `7b0c7d2b386935a16edeb84a059baa6c0fe55c7d` was
normally integrated as signed local merge
`4b8a85f5c160c36f18e0e2328b29974c3314c636`
(tree `57c732997f6e4bfdd4216485977998efdc5e530e`, ordered parents
`f0144a77d5b15626a979fe6465ec42966e76a156` and
`7b0c7d2b386935a16edeb84a059baa6c0fe55c7d`). The four #298
provider-fallback paths are disjoint, and the prior canonical base
AGENTS, Git/verification rules, hook, CI workflow and dependency
manifest/lock are unchanged. Previous signed PR commits retained.
Only the canonical Git rule and these two documentation paths clarify
Phase 1 versus Phase 2; no executable verifier or workflow is changed.

Canonical rule SHA-256 before the owner-approved scope clarification:
`73245d055090a277da67d00dcb5e0eafc5872788bd9cd8f90cb6eff529584dee`.
After: `ad552438bec7f1661040a639dfbf916ac9dcbb29dc763d37a4eb8e6f9c490212`.
Historical receipts retain their original exact rule hashes.

Narrow documentation scope guard, rerunnable from repository root with
`python -B -` (or `python -B -O -`) and the following input:

```python
from pathlib import Path
text = Path("catalog/rules/core/git.md").read_text(encoding="utf-8")
heading = "### Future Phase 2 operational contract (HOLD; not activated)"
before_clauses = (
    "Platform automatic branch deletion MUST remain disabled in Phase 1",
    "Phase 1 (#288): read-only preview and governance only.",
    "Retain all real\ncandidate refs and worktrees under this workflow",
    "or perform a live apply.",
    "Operational cleanup is a separate Phase 2 gate (#309).",
    "Unknown evidence is HOLD, not ELIGIBLE.",
)
after_clauses = (
    "For a separately authorized Phase 2 apply",
    "compare-and-delete the exact local tip",
    "remote deletion requires verified unchanged-tip protection",
    "Never use force deletion",
)
def phase_boundary(s):
    if s.count(heading) != 1:
        return False
    before, after = s.split(heading)
    return all(c in before for c in before_clauses) and all(
        c in after for c in after_clauses
    )
selected = (before_clauses[0], before_clauses[2], before_clauses[3],
            before_clauses[4], before_clauses[5], after_clauses[0],
            after_clauses[2])
if not phase_boundary(text):
    raise SystemExit("scope clause missing")
for clause in selected:
    if text.count(clause) != 1 or phase_boundary(text.replace(clause, "")):
        raise SystemExit("scope omission not detected")
print("PHASE_BOUNDARY_TEXT_PASS 1 positive, 7/7 selected omissions, document-only")
```

Actual normal and optimized invocations both exit 0, one known-positive
boundary and seven selected textual omissions rejected. This is a
narrow non-vacuous document consistency check, not a proof of natural
language interpretation, native enforcement, or live behavior. Current
exact independent review must assess the complete text and every
operative requirement, not treat this guard as approval. All prior
executable verification evidence remains separate; the full exact-current
native wrapper replay will be recorded below.

### Exact Phase 1 scope replay receipt

Signed scope-only behavior tree
`500c8eb51faaaa3480e3b940c1abdc64bbfc7cc5` at local
`b0166b26e39caa4febd805f5558d206753af9831`, base
`7b0c7d2b386935a16edeb84a059baa6c0fe55c7d`. All thirteen executable
PR blob IDs match prior reviewed/published `f0144a7`; only the three
rule/documentation paths clarify the staged boundary. The cumulative
binary/full-index sixteen-path source patch SHA-256 is
`93ce17f75c824fd4a161943a1ad108e54c2399e1ca6585421ac1446c24d81280`.
Both new local signatures were verified against the existing public signer.
Whitespace/ancestry/scope checks passed.

Actual exact-current native Windows Python 3.12 / Git 2.45.2.windows.1:

    python -I -B -m pytest -p no:cacheprovider -q tests/test_git_cleanup.py

Exit 0, 1 wrapper passed in 465.28 seconds (all six inner verifier
commands). The document scope guard above also passed actual native
normal/optimized and WSL normal/optimized (Ubuntu 22.04 existing
Python 3.10.12, isolated network namespace), both one positive and
seven selected omissions; same exact rule SHA-256. Source code and
previous optimized actual proof remain unchanged.

Designated independent reviewer confirmed APPROVE for this exact source
tree/base, all twelve modern Linux standalone normal/optimized verifier
commands and both document scope guards passed. This receipt-only
descendant has unchanged reviewed rule, README and executable bytes;
fresh exact final review remains required. No provider call, real
cleanup, deployment or automatic deletion is authorized by these
results. Phase 2 #309 and overall #288 remain open/HOLD.
