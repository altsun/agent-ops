# Repository Size Budget — P1B synthetic inventory readiness

Risk **L3 (high)**: completeness, scope authorization and attribution
invariants before an observation could be eligible for history. Prepared
against verified Agent Ops main 18c89ee62df2e487f2f8b06f24b65abab37528d9;
only unrelated #156 was open. No duplicate adapter found. P0 #182 and P1
#183 source, rules, historical/aggregate receipts and default behavior
remain unchanged. This package is a **read-only synthetic fixture
acceptance boundary**, not an authenticated inventory collector.
No actual repository inventory was fetched, no account/private store or file
was written by the CLI, and no scheduler, consumer, CI gate, scanner,
production or deployment authority is granted.

## Source, scope and approval contract

A later separately authorized read-only connector would need to faithfully
observe the GitHub REST authenticated user repository path /user/repos,
explicit owner affiliation, all visibility, all owned public/private
repositories including archived and forks, and observed pagination
metadata. This prototype models that exact source projection; it does
not claim any connected application/token has this access or that
a particular provider response is complete. Do not substitute a default
listing, public user listing, organization/collaborator listing,
per-repository installation or Actions token, or a different source
as an owner's full portfolio. No upstream provider request construction,
authentication, credential read or live integration is implemented.

The local CLI takes two independent existing synthetic JSON files:
an approved **expected scope receipt**, and a projected connector-shaped
capture. Each has schema_version 1, mode SYNTHETIC_INVENTORY_READINESS,
and explicit kind. They must be distinct paths (resolved identity check).
Neither may be used to obtain a live account scope or to manufacture an
approval from the same inventory response. The expected receipt includes:

- kind synthetic_expected_scope, synthetic approval_ref, approved true,
  stable numeric owner_id and owner_type User, exact scope
  OWNER_AFFILIATION_ALL_PUBLIC_PRIVATE_INCLUDING_ARCHIVED, source object
  and explicit query; no names, login or token.
- source object kind github_rest_user_repos, endpoint /user/repos,
  auth_source synthetic_authenticated_owner_connector,
  unit github_reported_kb_decimal, scope as above.
- query endpoint /user/repos, affiliation owner, visibility all,
  per_page 100. This is an explicit projected query witness, not a
  generated or executed HTTP request.
- approved_at and expires_at exact UTC seconds; the declared approval
  interval must cover the entire acquisition, expiry exclusive.
- expected_count, expected_private_count and a list of unique independently
  supplied numeric repository IDs with expected public/private visibility;
  counts must reconcile with the list. The list represents the explicitly
  expected synthetic scope, not an inferred full portfolio. **Never
  hard-code actual owner ID, inventory counts, private IDs, names, or
  account-specific baseline in source or public evidence.** A newly
  observed unknown ID or visibility change requires reconciliation of the
  independently approved expected scope, not silent scope expansion.

The separate capture has kind synthetic_connector_capture, SHA-256 of
the canonical expected receipt, exact source object, a declared principal
witness with same numeric owner ID/type User, literal auth_state
SYNTHETIC_OWNER_AUTHENTICATED and exact UTC observed_at, acquisition
started_at/completed_at, optional anchor_request, and pages. The separate
receipt digest binds the declared expectation (not authentication,
a signature, actual approval evidence, or proof of independence of
real acquisition). The fixture source/principal fields may only be
synthetic declarations; this CLI never proves a session, scope,
private visibility grant, clock or portfolio authenticity. Real use
would require separately trusted owner approval and an independently
established expected identity/scope witness, neither derived solely
from these pages.

Page contract: 1-based consecutive page number, exact HTTP status 200,
explicit owner-affiliation/all-visibility query, principal ID equal to
approved owner, exact UTC receive time ordered inside acquisition,
link_next object with observed true and explicit next_page integer
or null (observed terminal absence), and at most 100 projected rows.
The capture interval is bounded to 300 seconds; principal witness is
within it and must be observed no later than the first page. A connector that cannot attest the Link-next/terminal
metadata or owner principal/selector is UNVERIFIED, not presumed
complete. Require explicit last-page terminal null, nonempty
nonterminal page, ordered chain, no duplicate projected IDs and
consistent source/scope/principal. Do not treat an HTTP 200 or empty
terminal page as independent portfolio completeness. No response
total_count is invented; compare against the separately approved
expected IDs and counts instead.

Each projected repository row is limited to id, owner {id,type},
size (nonnegative reported decimal KB), visibility public/private,
literal private consistent with visibility, archived and fork booleans.
Foreign owner/organization/collaborator rows, ambiguous auth/token
class, owner mismatch, source mismatch, nonmatching query, malformed
or unexpected fields (including raw full_name, token, names) fail
closed. Archived/fork rows are included; do not apply a hidden active
or fork filter. Personal User scope only; enterprise/internal/org
visibility not supported by this prototype.

Canonical input and UTC parsing reuse the unchanged corrected P1
helpers, including exact integer tokens, no float/exponent/nonfinite
JSON, duplicate-key refusal and strict UTF-8 and timestamp validation.
Schema is structural; runtime also checks cross-file digest, semantic
scope/count/identity, exact ordering, bounded acquisition and anchors.
One schema covers both distinct input kinds, registered in the existing
schema-format inventory. No import changes to P1 or P0 behavior.

Synthetic example is generated by verification/repository-size-inventory/check.py;
do not pass actual API responses or user-private approval files. Run
manually with trusted Python 3.12+ in an isolated synthetic context:

    python -I -B scripts/check-repository-size-inventory.py --approval <synthetic-scope.json> --capture <synthetic-capture.json>

## Reconciliation, no shrinkage and historical anchors

Let E be the independently declared expected stable ID→visibility map and
O the validated observed projection. Structural and auth gates precede
reconciliation. Compute absent E−O, unexpected O−E, and visibility
mismatches on E∩O. A successful terminal capture missing even one
expected private ID is UNVERIFIED / OBSERVED_SUBSET_ONLY (with aggregate
missing counts), never a smaller portfolio, deletion, zero size or
growth delta. Extra/mismatched IDs (even equal total counts), or
changed visibility, are UNVERIFIED / SCOPE_MISMATCH. In either case total
reported KB is null, historic delta is null, no history eligibility.
Two terminal-complete-looking subsets with different categories or IDs
remain individually unverified and are **not** unioned, substituted or
used to infer a scope. An empty returned subset is not an empty
portfolio unless the independent receipt explicitly declares and
is consistent with an empty expected set. A truly empty synthetic
expected fixture may report observed zero, but never real portfolio
assurance.

Only exact matching E/O IDs and visibility plus all structural gates
yield FIXTURE_SCOPE_RECONCILED / EXACT_EXPECTED_FIXTURE_IDS. This is
a synthetic consistency receipt with aggregate expected/observed/
missing/extra/visibility counts and reported KB total only; it is
not a live acceptance authority. Keep units identical to P0/P1;
GitHub KB decimal is not raw uncompressed Git bytes/MiB, disk size,
or LFS external contents.

Acquisition completion is the actual **declared synthetic** observation
instant, not a desired timestamp written into history. Optional
anchor_request has comparison_at exact UTC and window_days 7 or 30.
Only compare actual completion with exactly comparison_at minus that
window; exact matching synthetic instant is explicitly labeled
EXACT_SYNTHETIC_ANCHOR. A late/early/different-second capture refuses
historical anchor eligibility (UNVERIFIED / anchor_not_exact) even if
expected IDs reconcile; report actual completion, never backdate.
Date-only historical input or malformed UTC is refused, and an absent
anchor request is UNVERIFIED_NO_ANCHOR_REQUEST (no historical evidence).
Do not synthesize missing anchors from a date-only baseline. Exact
anchor matching is intentionally conservative and a real schedule may
not meet it; any alternative tolerance/aggregation requires separate
design and owner approval, never silently loosen P1. P1B does not
calculate actual growth, write snapshots or pass output to P1. The
existing P1 synthetic store remains dormant, bounded 40 days / 16 MiB;
live/private collection and storage must be approved separately.

CLI stdout is a machine JSON diagnostic receipt; scope-reconciled fixture
exit0, unverified condition exit2. Unknown input syntax may be ordinary
argparse error. Exact scope/anchor fixture status is not overall PASS,
actual portfolio verification, actual authenticated coverage or
authorization. Always full_portfolio_verified=false,
collection_authority=false, history_write_authority=false,
scheduler_authority=false, blocking_authority=false, and historical_delta_kb=null.
No raw repository IDs, owner/principal IDs, names, approval reference/
digest, source/query/scope identifiers, token or inventory rows in
output. Counts and aggregate values are synthetic only; actual private
scope/data must not be published. No config or file writes, no alternate
endpoint, no credentials or token prompt, no hidden retries.

Limits: approval 256 KiB, capture 2 MiB, up to 2,000 expected and observed
IDs, 20 pages, max 100 rows/page, exact JSON-safe integer aggregate.
Require regular input files; no network, hidden output file, history
cache or persistence. Separate fixture digest detects accidental
mismatch only and is not signed authority. Malicious self-declared
fixtures/re-sealing, hostile concurrent external modifications, live API
auth and filter semantics/permissions, completeness of a changing remote
portfolio, real clock/source freshness and private output handling by an
external caller are outside this synthetic proof. No actual user's
private data was accessed or saved by this adapter.

## L3 rerunnable proof and evidence

From repository root:

    python -I -B verification/repository-size-inventory/check.py
    python -I -B -O verification/repository-size-inventory/check.py
    python -m pytest tests/test_schema_format_verification.py tests/test_contract_capture.py -q
    python -m pytest -m "not e2e" -q
    ruff check scripts/check-repository-size-inventory.py verification/repository-size-inventory
    ruff format --check scripts/check-repository-size-inventory.py verification/repository-size-inventory

Independent model: three literal IDs each independently absent/public/private
in expected and observed assignments, 3^6 = 729 worlds. An index-aligned
tuple reference (not map subtraction) independently derives exact-scope,
missing/private-missing/extra/drift counts and permitted aggregate. 27
exact assignments admit, 702 refuse; non-vacuous, FP/FN 0 in this bound.
Actual adapter function results checked in each world. Six exact
7/30-day worlds (early/exact/late seconds) call the actual read-only
adapter with inputs in disposable fixtures, only exact matches admit
synthetic anchor, FP/FN 0 in bound. No mathematical model establishes
full remote completeness, authenticity or all operational scenarios.

62 actual named executable controls, including separate independently
declared expected receipt, exact full scope and reversed/page partition,
two distinct terminal-success subsets including missing expected
private IDs, terminal empty scope vs subset, same-count different ID,
extra ID, private visibility drift, collaborator/org/per-repo token and
other endpoint/incorrect owner/source/query/witness, mismatching
approval digest/expiry/source/query/count/private count, principal witness
after first page, duplicate
expected/observed IDs, malformed/negative/bool/noninteger size,
unexpected name/token, unknown Link metadata despite 200, non-200,
unfollowed next link/missing terminal/empty nonterminal, page sequence,
time drift, exact/late 7 and 30 day/date-only anchor, unsupported
window, invalid receipt/input, and all input/page/count/byte caps.
The max 2,000-row 20-page valid fixture is also benchmarked. Every
actual CLI invocation verifies empty stderr, recursive forbidden identity/
name/token/source/scope keys absent and no authority flags true, no
historic delta, input bytes unchanged and directory listing unchanged
(no output/private state written). Positive and negative controls test
actual behavior; known subset does not emit total or delta.

Eleven targeted actual-source mutants remove exact scope reconciliation,
owner ID, source class, principal ID, observed Link witness, terminal
chain, approval digest, owner affiliation query, duplicate observed ID,
exact historical anchor, or principal-before-first-page timing. Each admits the corresponding actual
known-invalid fixture which baseline refuses for its reason. Mutation
programs and copied exact unchanged P1 helper exist only in disposable
synthetic directories. No network, actual API call or production
code execution. The initial development proof passed 54 controls;
final receipt adds source/query binding explicitly into expected
approval, tests all explicit size/row/page bounds, and binds the principal
witness before the first page with an actual negative and mutation. All final controls
are executed, none hidden or skipped.

Native Windows Python 3.12.0 and WSL Python 3.15.3, both normal and -O
exit0; 62 actual controls, 11/11 actual targeted source mutants and
729+6 bounded worlds FP/FN0 in each. Exact unchanged P1 helper SHA-256
7cd049ffb6467923dfa4ed7c30260a13544f2d0370a8d2b321285b41ffb61b8a,
adapter 4a18d891a0a70a247d9524fd47fb4982ce25e59547480abf3edae6f7eed9d7fe,
checker cb7f7abde8cdd2591766210673d535098ee60d923bff7dbacce47906824e49b7;
matched exact WSL copied bytes. Four versioned native receipts included.
Benchmark one synthetic maximum 2,000 rows/20 pages, approval 68,623B,
capture 250,311B; normal/optimized local one-run seconds Windows
0.2819/0.2049, WSL 0.0763/0.0643; full suite Windows 12.058/13.370s,
WSL 5.735/4.744s. Not real network or actual account overhead, no
hardware/remote guarantee. Existing native schema/contract focused
tests 80 passed, schema meta validated, Ruff lint/format passed.
Full existing native ordinary non-e2e suite exit0: 837 passed, 21 skipped,
3 deselected, 72 subtests, one existing PytestRemovedIn10Warning,
256.77s (installed dependencies, database/provider env absent). The
standalone adapter principal temporal guard and its standalone checker
were tightened while this suite ran; ordinary schema/runtime/test source
unchanged and that suite does not invoke the standalone checker. Exact
final standalone controls replayed normal/-O on both platforms above.
Schema
inventory normal/-O retained existing P0/P1 and registration/URI
controls, exact 19 schemas/44 format positions/2,441 cases; new
2 positive, 5 negative, 1 date-time schema mutant. WSL schema proof
NOT RUN because existing isolated Python lacks jsonschema (no install);
standard-library P1B verification exercised on both.

No UI changes (screenshot evidence NOT APPLICABLE). No actual collection,
private store, scheduler, remote write, CI dispatch, consumer sync,
blocking or production deployment. Before any real authenticated
acquisition, obtain separate explicit owner scope approval, independently
verified owner principal and selector, exact expected stable identity/
visibility witness, complete observed pagination and authentication
coverage evidence, privacy/retention storage disposition, source/time
verification and independent acceptance. Incomplete scope remains HOLD;
do not schedule or substitute another token/listing. P2 enforcement and
actual scheduler/consumer rollout remain separate approval. This proof
cannot establish that any current live connector can see an entire
portfolio.
