# Repository Size Budget — P0 advisory-only

Risk **L2 (moderate)**: local reporting and opt-in shared guidance; no
enforcement, runtime/provider change, CI workflow, hook, scanner, deployment,
or consumer mutation. Prepared against Agent Ops main
526b4e31594dc6f3062b591b52100ddd07c4d2e8. Existing catalog, rules, open PRs and
history were inspected; no duplicate size-budget application was found.
The sole unrelated open PR was #156. Historical receipts remain unchanged.

## Specification and units

For exact local commit OIDs B and H, define R(c) as all Git object identities
reachable from c through commit parents, trees and blobs. A proposed PR
introduces the unique blob OIDs in R(H) minus R(B); each OID contributes its
uncompressed object size once. This intentionally includes an added blob
deleted before the final head, files introduced through a merge parent, and
identical content reused across paths. It excludes blobs reachable anywhere
in base history, even if no longer present in its tree. No ancestry inference
or diff-path approximation is needed; the caller must separately establish
the authoritative exact current base and head (including fork policy).

Separate metrics and dimensions:

| Metric | Warning or manual review at or above | Proposed HOLD at or above |
| --- | ---: | ---: |
| GitHub reported size (decimal KB) | 500,000 KB (500 MB) | 5,000,000 KB (5 GB) |
| Each new Git blob (uncompressed bytes; report max) | 10,485,760 (10 MiB) | 52,428,800 (50 MiB) |
| Sum of unique new blob sizes (bytes) | 26,214,400 (25 MiB) | 104,857,600 (100 MiB) |
| 7-day comparable reported repository growth | +25,000 KB (25 MB) | Not defined |
| 30-day comparable reported repository growth | +100,000 KB (100 MB) | Not defined |

The proposed HOLD classification is an advisory review signal, never a
blocking result or merge authority. Exactly-at-threshold counts as reaching
it. Raw bytes, MB (decimal), MiB (binary), pack/disk/checkout size, external
LFS content and a hosting provider's reported KB are not interchangeable. A
declared GitHub KB value is only a caller-supplied observation, not verified
live by this executable. Canonical LFS pointer blobs count their actual
pointer bytes toward Git blob budgets; declared remote content is not
measured, downloaded or claimed verified. Only exact small canonical v1
pointer syntax is recognized; extended or noncanonical pointer formats
remain ordinary measured Git blobs, never claimed external content.

## Usage and configuration

Run manually on an authorized complete local Git repository, from a trusted
Python 3.12+ and Git installation, with no remote fetch, hook installation,
network or scanner. Example uses placeholders, not a real target:

    python -I -B scripts/report-repository-size.py --repo <local-repo> --base <exact-40hex> --head <exact-40hex> --repository-id 123456 --archived false --as-of 2026-12-29

Optional --github-reported-size-kb supplies an independently obtained
nonnegative integer in GitHub's reported unit. Optional --config points to a
bounded local JSON file following schemas/repository-size-budget.v1.schema.json.
No actual user configuration is introduced by P0. The no-config default
corresponds to {"schema_version":1,"overrides":[],"exceptions":[]}.

A per-repository override declaration has numeric positive stable
repository_id, nonempty reason and approved_by, expires_on (exclusive UTC
date YYYY-MM-DD), and limits (one or more threshold keys from the schema).
The effective warning must be strictly below its proposed HOLD. Duplicate
repository overrides, nonpositive/invalid thresholds and malformed dates
fail closed; an expired override uses defaults. A declaration is not proof
that an approver actually authorized it, and does not enable enforcement.

An exception declaration has repository_id, metric, ceiling (that metric's
native unit), reason, approved_by, expires_on; for new_blob/pr_new_blobs also
requires exact base and head commit OIDs. Repository-size/growth scopes are
the stable repository ID plus metric (no Git commit scope). Duplicate
exception scopes are denied. A stated date is a caller's evaluation date,
not an authenticated clock; expiry is exclusive (on expiry date, expired).
Expired, mismatched or above-ceiling exceptions cannot apply. The result
preserves raw WARNING/PROPOSED_HOLD even for a declared applicable exception,
and does not print its reason/approver text. An exception never grants
authority or changes missing evidence into verified evidence.

A synthetic config example (values illustrative, not policy adoption):

    {
      "schema_version": 1,
      "overrides": [{
        "repository_id": 123456,
        "limits": {"blob_warning_bytes": 20971520},
        "reason": "Synthetic planning example",
        "approved_by": "Synthetic reviewer",
        "expires_on": "2026-12-30"
      }],
      "exceptions": []
    }

The schema covers structure, allowed keys, numeric bounds and conditional
Git scope. The executable additionally enforces strict integer types,
date validity, warning/hold ordering, duplicate identities and exclusive
expiry. It refuses duplicate JSON keys rather than accepting last-value wins.
Use only verified current archive state: true = ARCHIVED_NOT_EVALUATED,
unknown = UNVERIFIED_SCOPE, false = local object reporting. It does not infer
archive state from a checkout.

## Result and failure boundary

The JSON output contains exact input base/head, repository ID, effective
thresholds, aggregate object evidence, metric values/status/exception state,
and explicit mode WARNING_ONLY and blocking_authority false; no individual
object lists, paths, file content, credentials or exception text. No report
is ever written into the repository by this reporter. Observe caller-supplied
metadata separately from local measurements. Missing repository KB and
growth observations are individually UNVERIFIED; growth is a P1 design
only. LOCAL_BLOBS_REPORTED does not imply full repo or overall security PASS.
Exit 0 = report completed (including warning/proposed HOLD, or explicit
archived skip); exit 2 = UNVERIFIED/unverified archive scope. These are
diagnostic exit codes, not a pre-push or workflow gate.

Fail closed if a provided SHA is absent/not a commit, Git exits unsuccessfully,
object closure is missing, partial/shallow/alternate/replacement/grafted
history is detected, inventory exceeds bounds, input is malformed or
metadata are ambiguous. Use full base and head graph traversal with
--missing=print, then batch type/size inventory for the union; missing objects
are not treated as zero. No lazy fetch or remote transport permitted by the
child Git environment. No source checkout, Git ref mutation, source code
execution or hook bypass. Only an explicit repository root (including bare)
is accepted; SHA-1 Git object format is currently supported. The reporter
uses trusted installed Git, not an adversarial source validator or full
cryptographic pack integrity check. A valid Git header/object size alone
does not prove every byte of a large object is uncorrupted. The combined
object limit is 250,000, config 64 KiB, up to 100 overrides/exceptions each,
Git call timeout 120s, numeric values bounded to exact JSON-safe integers.
Captured Git output is bounded by post-call inventory checks, not a hard
host-memory limit for adversarial Git output; operational resource limits
would need separate validation. Small (<=1024-byte) new blobs are read only
in process for canonical pointer recognition, never stored or emitted.
Repository-local config is standard Git metadata, no credential APIs are used.

## Shared catalog and rollout

The new opt-in rule is catalog/rules/core/repository-size.md. Existing
defaults/profiles, project manifests, pins, locks and historical verification
remain unchanged. To propose later adoption use the native tool's existing
catalog resolution on an exact reviewed catalog revision and add only
core/repository-size to a consumer's rules.include. Preview the managed
instruction section and expected catalog/pin/lock/snapshot update, check
existing ownership and drift, preserve user/manual sections and opt-out,
and require separate approval before sync. Use native distribute/recovery
rather than copying or fabricating a lock. The existing pytest catalog
fixture verifies opt-in rule absence by default, exact single inclusion,
dry-run nonmutation and native managed sync on LF and CRLF synthetic
checkouts. No consumer was changed or synced outside that fixture.

P0 now: optional local report, shared rule, schema and evidence. No collector
or automatically invoked check; no automatic blocking. P1 separately
proposed: opt-in read-only, bounded pagination with a completeness contract,
account/source/unit/scope attestation, exact UTC scan timestamp, stable numeric
repository identity even after rename/archive; reject duplicate, malformed,
partial, drifted inventories. A missing project is NOT_OBSERVED, not deleted
or zero. Compare only equal source/scope/units and exact comparable UTC
7-day/30-day daily anchors; calculate signed delta in decimal KB, with missing
or date-only historical observations UNKNOWN. Baseline supplied by owner is
155 unique repositories and 8,523,071 KB total (8,523.071 MB decimal), two
above 500 MB and none above 1 GB; date-only, not independent live freshness.
Do not include raw account inventory or identifying private repository names
in this public project. Proposed 35–40 daily snapshots max, private local
bounded storage with atomic version/digest, retention and expiry; failed
reads must preserve the last valid observation, never invent zero. Aggregate
output only outside Git. P1 acceptance cases: pagination completion/duplicate
ID, rename/archive/scope change, missing/incomparable anchor, integer
boundaries, atomic storage interruption, expiry and retention. No collector
implemented or run here. P2: individually approved repo budget and any
blocking merge mechanism, separately reviewed after P1 and explicit owner
authorization. No force, history rewrite, LFS migration, deployment or
production access at any stage under this P0 scope.

## Rerunnable verification

From repository root:

    python -I -B verification/repository-size-budget/check.py
    python -I -B -O verification/repository-size-budget/check.py
    python -m pytest tests/test_catalog.py -k repository_size_rule_opt_in_sync -q
    python -m pytest tests/test_catalog.py -q
    ruff check scripts/report-repository-size.py verification/repository-size-budget
    ruff format --check scripts/report-repository-size.py verification/repository-size-budget

The independent literal threshold table checks 21 exact below/at/above
worlds in owner-specified units. A bounded three-identity set relation
enumerates all 64 base/head membership combinations against an independent
bitmask difference oracle. Both model bounds report FP/FN zero; this is
not proof of arbitrary Git internals. The native fixture independently
derives Git blob OIDs using literal blob header plus original bytes and
known source graph, checks exact counts/sizes (not reporter outputs as
expectations), builds commits/merge with actual local Git objects and
compares actual CLI results. Twenty-four named controls include a valid
no-new-blob PR, add-then-delete intermediate, duplicate content, rename,
historical resurrection, merge, exact 10/25/50/100 MiB and above 100 MiB,
decimal repository thresholds, optimized result, archive state, missing
identity, actual shallow clone, missing reachable loose blob, expired
exception/override, active declaration, wrong head scope, ceiling, boolean
threshold and duplicate exception scope. Four targeted actual-source
mutants demonstrate removal of base subtraction, one-commit-only history,
strict-greater warning and inclusive expiry each causes a known boundary
or graph witness to be wrong. No mutant is accepted due merely to an
unrelated exception. First Windows fixture run reached the final missing
blob control but the synthetic loose object was read-only; it failed exit1.
Corrected only disposable fixture file mode before removing that object
and added exact aggregate 100 MiB control; final receipts below.
No production source, repository inventory, provider, paid service, GitHub
API, actual consumer, CI dispatch, scanner, deployment, or hook used by
these tests. UI evidence is NOT APPLICABLE.

Receipts: receipt.windows.json, receipt.windows.optimized.json,
receipt.wsl.json and receipt.wsl.optimized.json. Tests use explicit
require checks independent of Python assert; optimized mode is supported
and exercised. Normal Windows3.12/Git2.45.2 and WSL Python3.15.3/Git2.34.1
both exit0, 24 controls, 4/4 actual mutants, 21+64 bounded model worlds.
Native Windows catalog synthetic LF/CRLF focused test passed 2/2 (30 unrelated
deselected); full native catalog suite 30 passed, 2 skipped (existing
Windows symlink creation limitation), 68.59 seconds; Draft-07 schema
meta-validation and empty defaults valid.
Test-suite timing (fixture prep / validation incl controls/mutations) normal
Windows 3.078 / 21.003s; WSL 2.411 / 2.850s. Optimized Windows
3.295 / 22.867s and WSL 1.821 / 2.068s, both exit0 with identical control/model
scope. These are full synthetic
fixture-suite overhead measurements, not per-PR latency or real-repo
scale guarantees. Limits: possible history shapes beyond finite model,
large/adversarial resources, noncanonical LFS, repository freshness,
actual exception approvals, remote reported KB and growth, and arbitrary
Git internals/platforms remain unverified.
