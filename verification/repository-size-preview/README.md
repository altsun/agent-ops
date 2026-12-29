# Repository Size Budget — P2 decision preview (not enforcement)

Risk **L2 (moderate)** for this deliberately non-operational, local diagnostic.
It proposes a decision presentation only, with no authority or integration
into merge, release, workflow, hook, consumers, inventory collection, storage,
or scheduler. Any real blocking decision would raise the verification scope and
require explicit owner approval and a separate review.

Base: `f1296c424affcc8aecff6f2f90473bce59d8f644` (merged P1B). Existing
shared rule, P0 policy/schema/reporter, P1 history and P1B synthetic inventory
adapter were inspected and remain unchanged. No duplicate P2 implementation
was found. PR #156 was unrelated. The same P0 policy already defines per-repo
thresholds and exact-scope declaration semantics, so this preview adds no
second schema, default limits, exception evaluator, or persistent policy.

## Specification

Manually invoke only the local, checked-out P0 script using the current
Python interpreter and literal P0 arguments. Consume its actual stdout/exit
contract, not a caller-imported report. Missing, malformed, inconsistent,
diagnostic, or incompatible report remains UNVERIFIED; the preview emits
only bounded aggregate fields, not the underlying command stderr/paths or
repo IDs, base/head OIDs, approver names, reasons, or blob content. The caller
must retain the exact P0 input identity separately if reviewing a decision.
P0 remains the source of graph completeness, history traversal, threshold
evaluation and scope checks; the wrapper does not independently validate
Git internals or authenticate the installed reporter.

For the received raw metric severities, define a preview signal by:
if any raw severity is PROPOSED_HOLD, PROPOSED_HOLD; otherwise if any
WARNING, MANUAL_REVIEW; otherwise if any WITHIN_THRESHOLD, NO_THRESHOLD_SIGNAL;
otherwise UNVERIFIED. This is an informational severity join, never a
decision to block or approve a PR. Exceptions do not reduce a raw severity
or signal. `local_blob_preview` joins the two byte-unit Git metrics only
when the supplied archive scope is known active and P0 successfully reported
the complete local graph; `threshold_signal` joins raw reported metrics,
including a caller-declared decimal KB observation. These signals are
separate from overall `gate_status`.

| Circumstance | Result |
| --- | --- |
| Known active local Git graph, no threshold reached | Local NO_THRESHOLD_SIGNAL; overall UNVERIFIED |
| Known active, any relevant warning | Local and/or raw MANUAL_REVIEW; overall UNVERIFIED |
| Known active, any relevant proposed HOLD | Local and/or raw PROPOSED_HOLD; overall UNVERIFIED |
| Valid declared exception, exact scope/date/ceiling | Preserve raw severity and declaration; no waiver or approval |
| Missing/invalid graph, ambiguous scope, malformed local report | Local UNVERIFIED; overall UNVERIFIED |
| Caller-declared archived | ARCHIVED_NOT_EVALUATED (not a verified archive check or PASS) |

The P0 limits and declaration status are preserved from its report:
repository size is decimal KB, blob metrics are actual uncompressed bytes
(including LFS pointer bytes not external content). A caller-declared
repository KB value stays labeled as caller-declared; unavailable growth
has null values and UNVERIFIED, never zero. A growth exception cannot
turn this into evidence. Scope requires P0 exact repository ID, metric,
base/head for Git metrics and exclusive evaluation-date expiry, ceiling,
nonempty declarative approval and reason; that is only a structured
declaration, not verified authorization, a trusted clock, observed live
visibility, or operational budget adoption. Prior receipt semantics and
all thresholds remain unchanged.

All authority flags are false, including blocking, merge and exception
authority, live inventory and growth verification. Since P1B cannot
establish real comparable full-owner scope, overall active gate remains
UNVERIFIED even for local NO_THRESHOLD_SIGNAL and manual review is required.
No operational PASS, HOLD, or exit code can authorize action. The archived
skip is based solely on caller-declared scope. The helper is not a hosted
check, cannot apply exceptions to a merge, and does not create decisions
that change thresholds.

## Manual use: local preview only

For an authorized complete local repository, use the same exact P0 args
and existing schema documented in ../repository-size-budget/README.md:

    python -I -B scripts/preview-repository-size-budget.py -- --repo <local-repo> --base <exact-40hex> --head <exact-40hex> --repository-id 123456 --archived false --as-of 2026-12-29

Optional `--config` and `--github-reported-size-kb` belong to the P0
arguments (after the delimiter). No actual policy or repo config is supplied
or adopted here. Wrapper exit 0 means diagnostic generated with a local
preview or declared archive skip, NOT successful gate; exit 2 for unknown
local scope/report or invalid wrapper invocation. Read the machine JSON
to distinguish known advisory signals from overall UNVERIFIED. The
wrapper discards reporter stderr rather than copying diagnostics into
public output; inspect P0 locally if necessary. P0 limits still apply;
wrapper timeout 900 seconds caps its own wait, not a proven process-tree
resource boundary. No OS-level adversarial sandbox guarantee or hostile
Git/config compatibility is claimed. Use trusted source and Git only.

## Verification and limits

    python -I -B verification/repository-size-preview/check.py
    python -I -B -O verification/repository-size-preview/check.py
    ruff check scripts/preview-repository-size-budget.py verification/repository-size-preview
    ruff format --check scripts/preview-repository-size-budget.py verification/repository-size-preview

Bounded formal model: independently specified existential severity
oracle compares the actual projection across 288 abstract worlds
(3*3*4*4*2; two known local raw severities, reported KB severity including
unknown, declared exception state, archive scope). This includes abstract
combinations not realizable by a single valid graph, a conservative domain
for the projection only; it is not a proof of P0 measurement arithmetic.
Each world must preserve raw severity/exception, all false authority flags,
unknown growth and overall unknown regardless of declaration. Non-vacuity:
nine distinct local/raw signal pairs; all four relevant local outcomes
(no signal, manual review, proposed HOLD, unknown) observed, actual
positive controls for the respective scope and signal transitions.
Bounded oracle discrepancies FP=0, FN=0. This is exhaustive enumeration of
the explicit finite abstract domain, not unbounded Git or live coverage.

Actual native disposable Git fixture uses independent SHA-1 blob identity
from the literal Git blob header and bytes, genuine commits/trees/history
with duplicated blob content and intermediate removed blobs. Independently
declared tiny limits let the actual P0/preview CLI exercise both warning
and hold boundary without repeating large P0 fixtures. Expected actual
maximum 8 bytes, unique new total 13 bytes; exact aggregate hold at 12
and warning at 4. Additional controls cover zero delta, declared decimal
KB hold distinct from local data, correct exception scope and nonwaiver,
exclusive expiry, ceiling exceeded, wrong head/repository, unknown growth,
expired overrides, unknown/archive scope, missing commit, duplicate
declaration, invalid commands and local report protocol drift. Commands
check unchanged fixture Git files/config bytes and no stderr, raw IDs,
paths or approval text in results. No actual repository inventory or
real config used.

Five actual-source mutants (hold dominance, exception waiver, scope guard,
promoted overall gate, authorization flag) each fail the specific independent
oracle witness without crashing. Native final Windows Python 3.12.0 and
WSL Ubuntu-22.04 Python 3.15.3, both normal/-O exit 0, 21 named controls
(no skips), 5/5 mutants, 288 worlds, 9 signal pairs. Timings full synthetic
suite (not actual PR or network latency): Windows 17.217/17.360s, WSL
3.490/2.239s. Receipts `receipt.{windows,wsl}[.optimized].json`
contain exact source SHA-256; P0 unchanged SHA-256
`0f87589c9f7f3286ad53b2d9f3fbab26d0438694a38502c899ba832d2b29a17a`.
Preview source SHA-256
`f8b6b4da143bf0828a268ee93a469584b1b6a3301aa7e1d0ec8a090561c49d83`.
An initial local lint failure for a long mutant string was corrected
without changing its meaning; initial native prototype 20 controls passed;
final receipts supersede prototype, preserve earlier P0/P1/P1B evidence.
Schema/lint/runtime existing source and ordinary test suite unchanged;
ordinary full CI NOT RUN here (new manual entrypoint only; no dispatch).
Independent review is required before any PR. Screenshots not applicable.

## Rollout boundary

No threshold changes, private inventory data, actual history writes, active
scheduler, required check, hook/workflow installation, consumer sync,
force-push, history rewrite, LFS migration, scanner, API calls, paid
service, or deployment. Before operational P2: verify full authorized
inventory scope with comparable actual anchors (currently INCOMPARABLE),
establish explicit owner-approved repository-specific budgets and time
bound exception authority, choose precise enforcement and unknown-data
policy, validate real provenance and fail-closed behavior in an isolated
rehearsal, and separately obtain approval for staged consumer rollout.
Do not infer permission to enforce from a local preview or green CI.
