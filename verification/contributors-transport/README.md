# Contributor README reader transport (P1, L3, disconnected)

Base: signed 3ae65aba6b0ff5c67797e0c625b1166802cf8cd2 (#200).
This candidate adds an inactive stdlib HTTPS GET transport and a bounded
adapter over an explicit exchange interface; it factors the V2 planner
core so the same read operations and V4 pinned pure generator are exercised.
The existing fixture CLI remains synthetic and emits the same receipt
shape; historical evidence is unchanged. The P1 synthetic transport labels
its output SYNTHETIC_TRANSPORT_ONLY, not provider proof. No workflow,
scheduler, secret reader, token lookup, writer, app, credential, settings,
real repository census, deployment or logging service is installed or used.

A future reader requires independently authenticated, authorized repository
identity, owner stable ID, default branch and exact event/ref/base SHA;
matching caller fields alone does not authenticate or authorize the caller.
The adapter constrains stdlib HTTPS to api.github.com:443, default TLS
trust and hostname verification, explicit GET and origin-form route, version
and Accept headers, no request body, retry, redirect, proxy or ambient
credential lookup. A token parameter is necessary for the dormant wire
object; no credential is read in this prototype. The transport is not a
sandbox for untrusted Python callables; the verifier injects trusted
synthetic exchanges.

Only four existing public owned targets: ForkLens, Manga Reader,
Relationships, Dependency Updater; exclude all other repositories and Agent
Ops while #156 overlaps README. No consumer changes. The allowlist is paired
with the existing pinned V4 repo ID/default/owner constraints. Verify
repository metadata before scoped data and re-read metadata/base after
planning. Bound at 180 requests, 20 pages per existing V4 paginator,
2 MiB per response, 8 MiB aggregate raw response bytes, 10-second per-request
and 120-second logical elapsed limits, and fixed header limits.
No raw body/author/README/token/sensitive exception persisted or emitted.
The pure core may return candidate bytes in memory to a trusted caller;
a future runner must emit only a digest/count receipt, never those bytes.

Redirects, malformed framing, unknown statuses, rate limits, malformed or
duplicate JSON, foreign/missing/contradictory pagination, incomplete census,
scope/base/PR/list/detail drift and budget violation fail closed.
A GitHub 404 may conceal permissions rather than prove absence.
Only mocked synthetic branch-not-found is admissible; real 404/branch
absence remains HOLD pending verified provider/token permission behavior.
Unsupported content types, transfer encodings and oversized pages HOLD,
not partial results. Existing V2 complete closed PR double census and stable
competing open list/detail/post-file identity remain required. No atomic
snapshot or CAS exists.

Timeout limitation: stdlib DNS resolution, header reading and socket calls
do not guarantee a hard process deadline on every platform. Socket timeout
and elapsed checks refuse late results; independently enforced hard runner
timeout and hosted cancellation behavior must be verified before real
execution. No real TLS socket or GitHub authentication/permissions tested;
one actual stdlib adapter request call is intercepted with a synthetic
connection fixture and checked for exact host, port, TLS settings, headers,
method and cleanup. Actual framing, accepted API version, and eventual
consistency remain NOT RUN. The mock does not prove hosted behavior.

## Dormant reader caller design (not installed)

Before implementing a real caller, independently verify repository-local
Actions GITHUB_TOKEN confinement to selected repo and exact permissions:
contents: read and pull-requests: read only; unspecified permissions none.
Reusable workflow and caller must both pin exact reviewed central commit and
action digests, reject fork/pull_request_target and arbitrary repo input, no
secrets inheritance, PAT/app key or create/approve PR setting. Use expected
repository ID, owner ID, default ref and GitHub event SHA, verified from
independently authenticated runner context, not arbitrary event payload.
First real trial requires separate approval for read-only/manual observation
on one selected public repo; observe exact bound status, permission, route,
response sizes, deadline, privacy and actual branch absence semantics.
Do not install or start a timer in this PR.

Only later consider staggered weekly schedule, native Actions scheduling
delays/omissions acknowledged, one run per repo, concurrency per repository,
explicit budget/timeouts, no automatic retries. The writer remains separate
future GitHub App/short-lived selected-repository token design, requiring
separate approvals and exact live base/receipt/diff revalidation. Write
permission cannot enforce create-only or CAS semantics. No auto merge,
credential federation, protection weakening, scope widening or writer
registration is authorized by this prototype.

Primary documented endpoint/transport behavior:
- https://docs.github.com/en/rest/using-the-rest-api/getting-started-with-the-rest-api
- https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api
- https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api
- https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#permissions

GitHub documents generated pagination links, REST JSON/version headers and
permission-related 404 possibilities; code refuses redirects and changes
to fixed origin and scope. Actual version selection 2026-03-10 is a
documented REST version; live compatibility remains unverified.

## Independent bounded oracle, controls and commands

The existing independent literal fixture oracle is exercised through new raw
JSON/header exchange: 64 rendered worlds, exact original/new byte parity,
FP/FN 0. Separately 64 literal admission worlds across four repositories,
GET versus POST, body present/absent, foreign route and owner identity, four
admitted and 60 rejected with expected zero wire calls, FP/FN 0.
120 additional negative controls include direct route/method/body, exact
metadata, status/header/framing/JSON/size, foreign pagination, real-mode 404
HOLD, post-observation base/identity drift, read/byte/time caps and intercepted
wire admission. Eight source mutants killed, no survivors. Existing V2
normal/optimized verifier: 64 worlds, 41 negatives, seven killed mutants,
CLI positive/negative retained after shared-core refactor. No actual provider
calls. Bounded finite-state and mutation controls, not a theorem of all HTTP
or concurrency behaviors.

Run from repository root:

    python -B verification/contributors-transport/check.py
    python -O -B verification/contributors-transport/check.py
    python -B verification/contributors-planner/check.py
    python -O -B verification/contributors-planner/check.py

Native Windows Python 3.12.0 and WSL Python 3.10.12 both normal and optimized
P1 runs exit 0, return identical evidence. Native V2 regression normal
and optimized exit 0. See evidence.json. Hosted CI NOT RUN.

## V2 independent-review correction

Prior staged tree 81da827c75523a0eaf0edb1550d2af61f4ed11f8 retained.
Two independent findings corrected. Python's create_default_context may
honor ambient SSLKEYLOGFILE and create a key log before a reset. Construct
SSLContext(PROTOCOL_TLS_CLIENT), load default SERVER_AUTH trust explicitly,
require CERT_REQUIRED, check_hostname and keylog_filename None. No socket,
real token or credential is involved in the inert synthetic environment
control; the synthetic key-log path stays absent. The prior context mutant
creates the disposable synthetic log, establishing non-vacuity. Raw ASCII
C0 and DEL bytes are refused before urlsplit normalization; 66 literal
prefix/suffix controls (including leading NUL) each prove zero wire calls.
Omitting that raw guard admits the leading NUL witness. All prior controls
retained. Windows and WSL normal/optimized all four exit 0 with identical
128 bounded worlds, FP/FN 0, 120 negatives, eight actual source mutants
killed, zero survivors. Native unchanged V2 shared planner normal/optimized
regression again passes. The initial 54-negative/six-mutant receipt is
historical, not a substitute for the corrective proof. No actual TLS wire
or GitHub operation, credential use, scheduler or writer.
