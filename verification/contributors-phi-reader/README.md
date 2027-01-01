# Phi Calculator contributors reader enrollment — offline preview only

**L3 (authorization boundary).** This is an inactive synthetic candidate on Agent Ops base
`f787c90fb5534327ae7d4e725f94f7699071d843`, tree
`1c128f300ddf6d9bb1717c49744e4f496742b88f`. It neither registers nor
runs a GitHub Actions workflow and grants no real reader or writer authority.
The original Phi V4 workflow is untouched: although its false input returns
PREVIEW, its job and reusable workflow both declare write permissions; do not
use it to qualify a least-privilege observation.

## Narrow contract and reusable implementation

Add only Phi to the existing pure planner and bounded reader's allowlists.
The new admission is manual-only in both; all non-synthetic Phi
`BoundedReads` and `HttpsGet` constructor paths explicitly HOLD, even if a
caller presents a token. Existing profile semantics remain unchanged.
No writer, GitHub transport, schema, provider config, deployed workflow, or
release workflow is added or activated; the existing pure planner extracts
only the pinned V4 pure functions, not its writer.

The synthetic `preview.py` binds an exact typed owner/repository/ref/workflow,
full main SHA, matching expected/workflow SHA, run ID, attempt 1, explicit
confirmation, and an issued/expires interval of at most 600 seconds. A single
sticky wall-clock fence checks the grant before and after every inert
exchange and after the completed receipt, clipping each exchange timeout
to the remaining grant lifetime. Wrong scope or expiry before the first
read causes zero exchange calls. A post-exchange rollback/expiry is terminal,
not a retry. Context values and repeated synthetic invocation do **not**
establish real identity, cross-run uniqueness, permission, or durable
reservation; the caller/exchange is trusted local test code, not a sandbox.
A real provider refusing cancellation cannot be stopped by a mock; the
existing hard process supervisor and hosted job timeout are separately
required for a future real reader. The direct prototype CLI always HOLDs.

Reuse the existing pinned pure planner, bounded transport and P2
matching-refs branch positive control, with no duplicate census or renderer.
The planner checks two complete closed censuses, regular exact README blob,
preservation of all bytes outside the opted-in block, prior generated
identity retention, current-base and open-PR file scope, repeated matching
refs positive-control/absence and terminal base/identity checks. This is a
read-only PROPOSAL_ONLY receipt, never a commit/PR or writer permission.
No-change is connectivity only, not a proposal or proof of branch absence.

## Independent known-answer and bounds

The reference fixture contains only normalized public PR census fields
(IDs/numbers, state/base, merged time and public account identity when merged)
and the exact **public** Phi README at
[161a50b6c3e40b643b36ce337371570c5cb792fc](https://github.com/altsun/phi-calculator/commit/161a50b6c3e40b643b36ce337371570c5cb792fc),
tree `00f49743e4ad90a0612561d32162ffb1557b4ff5`. It is a historical
known-answer capture, input to fabricated wire responses, **not** a live
provider receipt. At capture, two read-only REST closed-main censuses
(all-state listing and ascending filtered listing) agreed: 32 distinct
closed, 31 merged, 28 owner, 1 bot, 2 eligible human accounts, no open PR
and no exact automation branch. The 2 eligible records are hamitarsln
ID 98461887, #24 (already credited), and CalibratedGhosts ID 261813947,
[#40](https://github.com/altsun/phi-calculator/pull/40). The independently
written literal oracle inserts the one new row **before** hamitarsln;
original README blob `d30d5243660402c135a08503fb420d590fe670fe`
(11,967 B) -> `c1bb9031d223753f7540b9b91d7c464ca2e121b1`
(12,118 B), outside bytes exactly equal; undoing that one literal insertion
recovers the original full bytes. The actual planner/reader uses 16
inert GET exchanges and emits only counts, identity, digests and state,
not README contents, contributor handles or IDs in the receipt.

The independent bounded oracle is the conjunction of six valid/invalid
axes (owner, attempt, main ref, expected SHA, unexpired grant, manual event);
64 worlds with exactly 1 admitted and 63 zero-wire refusals, FP=FN=0.
34 direct negatives exercise wrong repo/ID/types/ref/owner/workflow,
schedule, live constructors, unknown or incomplete/duplicate/drifting census,
malformed body, branch present, bad blob, grant rollback and expiry.
Actual targeted source omissions: owner/attempt/expected SHA/workflow SHA/TTL,
clock rollback, manual-only generic transport and planner, two live-constructor
guards. All 10 distinct mutants had literal distinguishing witnesses; none
survived these selected controls. Prior credits, no-change and CRLF have
positive witnesses. These finite test worlds and actual implementation
counterexamples do not constitute an unbounded correctness proof, actual
provider permission proof, complete population of future censuses, or
production security clearance.

## Reproduction and actual result

Windows Python 3.12.0 and WSL Ubuntu 22.04 Python 3.10.12, local only,
no acquisition or live provider. WSL used a separate network namespace.
Run normal and optimized from repository root:

```text
python -B -s verification/contributors-phi-reader/check.py
python -B -s -O verification/contributors-phi-reader/check.py
python -B -s verification/contributors-planner/check.py
python -B -s verification/contributors-transport/check.py
python -B -s verification/contributors-reader-p2/check.py
python -B -s verification/contributors-reader-pilot/check.py
python -B -s verification/contributors-relationships-reader-combined/check.py --ci
```

Repeat the five regression commands with `-O` after `-s`; all 6 suites,
both modes, both hosts: 24 successful executions, exit 0. Existing planner
64 worlds/41 negatives/7 mutations; transport 64 plans +64 admission worlds,
120 negatives/8 mutations; P2 64 plans +64 ref worlds,28 negatives/8
mutations, actual child timeout; DU manual pilot 128 context +16 plan
worlds,45 negatives/6 mutations +14 workflow mutants; REL portable combined
256 contexts,10 PROPOSAL_ONLY +2 NO_CHANGE +16 HOLD actual mock parent/child,
3 mutants, historical exact source/scope refusal and candidate intent match.
All applicable reported FP/FN=0, no selected survivors. Initial diagnostic
invocations not counted: `-I` suppresses the legacy SSLKEYLOGFILE synthetic
mutation witness, and REL combined requires its documented `--ci`
argument; the correct commands above completed. No historical receipt
changed. No full hosted CI, real token/permission, provider API or deployment.

## Legitimate follow-on, separate approvals

1. Independently review this inactive source on the fresh exact central
   main; rebind to current base if main changes. Source-only PR and ordinary
   CI require separate owner approval. Do not repin the active V4 writer
   or existing REL read-only pilot.
2. A separate reviewed central source change may remove **only** the explicit
   Phi live HOLD and add a fixed hosted entry (reuse existing trusted
   supervisor and bounded HTTPS GET client) after proving the actual
   owner-context admission and exact workflow source/readback. The hosted
   caller should be a new one-job `workflow_dispatch` only on Phi main:
   `permissions: {contents: read, pull-requests: read}`, no schedule,
   writer workflow or external credential. Require owner actor ID 23631165,
   repository ID 1493616805, exact expected main SHA, attempt 1, explicit
   confirm and short issued/expires integer epoch window bound to actual run.
   Verify the source digest and exact central signed commit before any token
   handoff; no inherited debug/key logging, no persisted checkout credentials.
   No persistent activation flag or write token. Set concurrency with no
   cancellation, hard bounded one invocation/process/join and short job
   timeout, no retries; the workflow's permission declaration is not a
   proof of effective token privileges.
3. Only after owner approval of exact source/base and **one** ordinary free
   hosted reader run, qualify a redacted authentic PROPOSAL_ONLY receipt
   with exact before/new blob, independent census, open scope, branch positive
   control, freshness and actual run identity. Treat pending/unknown,
   authorization errors, missing scope, drift or provider limitations as
   HOLD; no schedule/PR creation.
4. A subsequent separately reviewed least-privilege writer path (or ordinary
   owner signed documentation PR) must re-read actual current source and
   grant, validate exact proposed bytes, avoid competing PR/ref and preserve
   existing CI/CD and author credits. Never reuse this synthetic receipt as
   write authority. No automated write, activation, permissions, schedule,
   dispatch, real token or deployment is performed by this prototype.

Freeze status: live Agent Ops main advanced to f2bdf1d7433d11572a61dfb32f70684d835f1b1a during the offline run. The four relevant pre-change source blobs (planner, transport, P2, reusable workflow) still match the pinned provisional base, and the new preview path was absent. This is not a current-main stage; rebind and revalidate before any publication.
