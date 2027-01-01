# Offline private dashboard history preview: three civil months

Risk L3 (privacy, access, retention and historical accounting). Exact reviewed
source base 0e641bd38df407d6e664c1f076068b8bb8fb7e9a, tree
23cec09b40501bbda46dbbbf6b6ea7394cf7b9a0. Existing user-authorized
current-month snapshot publisher, store, reader, deployment, schedules, source
policy, schemas and UI are unchanged. This folder is disconnected; no
production entrypoint, provider/credential access, actual historical query,
storage expansion, application registration or deployment. All I/O here is
injected and synthetic. No code outside this folder changes.

## Current behavior and why December is absent

- Current Worker stores a single fixed key snapshot-v1 and replaces it every
  publication. Expiration is capture +60 minutes. Current validator requires
  capture, publication and current time in the same ICT month, age <60min,
  publication delay <=10min. The Vercel reader has a zero-input fixed URL; the
  snapshot entry allows model/page1/current month only, and hides the month
  selector. Previous privacy snapshots were not designed to persist.
- The general report policy currently derives exactly current and two prior
  civil months, but the isolated loopback snapshot source explicitly accepts
  only current month. The fact that a general report window is syntactically
  allowed does not establish actual data availability, source authority to
  query it, or that any older report is recoverable. No deletion of underlying
  events is inferred. Do not reconstruct December/November from expired
  snapshots or fabricate zero. January current-month refresh remains separate.

## Proposed limited archive, not an activation

Visible months are current + exactly two prior closed ICT civil months. The
current slot uses the existing unchanged admitSnapshot and 60-minute
freshness; never fall back to an older archive or a fixture to cover stale/
missing current data. A missing historical key is explicit archive_missing
(no report/cards), different from valid empty report 0 events with unknown
tokens null, corrupt/unavailable, and stale/current_unavailable. A closed
report is labelled archived_as_of/received_events_only (not live, not
finalized, not actual billed cost). Only exact month selector; no model/project
or day drilldown, page, arbitrary range or search by this path.

history-preview.mjs is a standalone proposed model. The existing projector
accepts only complete usage/cost model pages and redacts all but enumerated
catalog IDs and fallback families. The prototype independently checks source
schema, exact derived [month-start,next-month-start), metric, timezone,
received_events_only coverage, page1/no more rows and projection consistency.
Only a post-close capture for an in-window month is admitted; even separate
publication must be after capture, not in the future, not >10min delayed.
Archive writes require recent capture (<60min) and remaining retention
margin; archive reads check the fixed civil retention, not today's freshness.
Capture time is the start of aggregation; sequential matching usage/cost
counts do not establish a common transactional watermark or complete eventual
ingestion. The archive is explicitly a point-in-time received-only summary,
not an immutable final month's underlying dataset. Later arrivals may be
missing; do not silently amend/overwrite, infer absence, or claim billing
reconciliation. A new finality/watermark mechanism needs separate proof.

The canonical historical envelope retains sanitized v2 aggregate rows,
window, coverage, scope, capture and publication times, separate archive
version and SHA256 over all preceding sanitized fields. Strict raw byte
canonicalization, exact keys, label allowlist, exact BigInt/count/decimal
shapes, null preservation and cross-model count constraints are checked. The
existing live aggregate checks are reproduced prospectively solely in the
preview; parity controls compare actual unchanged live parser content
decisions. Any future runtime factoring requires fresh exact review and
regression to prevent drift. The digest detects a mismatched bound envelope,
not source signatures or malicious privileged storage reinterpretation.
Source provenance today comes from admitted synthetic report contract; actual
source transport identity, as-of timestamps and coverage must be observed and
bound in separate approved rollout. No raw user/project/model strings,
credentials, event payloads or raw report hashes are persisted.

Two distinct bounded historical keys use history-v1:YYYY-MM and fixed
expiration at ICT start of subject month +3 months (December 2026 expires
March 1 2027 00:00 ICT); readers also refuse expired/out-of-window cached
bytes. Each record <=64KiB, at most two archive keys accessible in the
rolling window plus existing live key. This is not evidence of provider
physical deletion, cache propagation or storage quota. The preview handler's
fixed synthetic host allows only canonical /v1/history/YYYY-MM and read GET
or write PUT with distinct role digests, no query, origin, alias, list, tunnel,
redirect or read-to-write. Writer never receives existing payload. Internal
existing-key observation may expose only status (same digest idempotent no
write, different/corrupt HOLD409); this status disclosure/retention expansion
requires explicit owner approval for a distinct archival role, not silent
reuse of the current write-only capability. KV read/check/write is NOT a
compare-and-set; eventual consistency and external writers are not excluded.
One authorized publisher, no retries (especially uncertain ACK), no overwrite
or repair of a different existing record. Re-observe time before write and
immediately after archive GET I/O, before interpreting even a missing value.
Absent404 means absence only within the still-admitted closed month; clock
rollback, expiry or rollover out of that window returns unavailable503, never
archive_missing. No additional read or write. Reject per-invocation clock
rollback/expiry. Trusted platform UTC across invocations
is a prerequisite, not proven. Unknown/denied/ambiguous provider result HOLD.
No actual KV or hosted UI authority. The page seam models an independently
injected true owner decision and exact one month selector. Real Vercel
Authentication / All Deployments and server-only reader must remain the
actual access boundary; a browser/header flag is never authority. Future
rendering integration must explicitly normalize live report row group_key
versus archive row model with a single reviewed display adapter and tests
for both shapes; this preview has no active rendering integration.

## Verification and limits

Run from repo root: node verification/private-dashboard/history-preview/check.mjs.
Offline calendar oracle uses ICU Asia/Ho_Chi_Minh plus independent linear
month-index arithmetic, literal rollover/leap and boundary examples.
648 finite calendar worlds, 3072 actual inert Request/Response route-role-
method-state/body worlds with independent capability table, 66 owner-only
page-selector worlds; all FP/FN 0, six successful store witnesses, 59 direct
controls, 17 actual source omission mutants killed (two compound mutations
for redundant guards). Positives include true empty archive, precise huge
integer/decimal aggregates and approved model labels. Negatives include
pre-close capture, partial/mismatched source pages, raw labels, invalid/extra/
duplicate report fields, digest rebind/transplant, stale live no fallback,
archive expiry on retained bytes, cross-role/query/owner spoof, conflicting
archive, clock rollback before claim, expiry after read before write, absent
GET rollback/expiry/rollover (two separately killed omission mutants), and
ambiguous stored write ACK without retry. Absent GET stays 404 across a
rollover only if the exact requested month remains eligible; the last eligible
millisecond still admits absence. Literal ICT boundary instants and exact
single-read/no-write effects checked. The injected Map is not real KV or
durable reservation. All verification executes with ambient fetch refused
except existing unchanged publisher's owned synthetic local-loopback
regression; no actual production endpoint/secret/credential/network provider.

Actual Windows Node26.13.0 and WSL Ubuntu-22.04 retained Node24.22.3:
final history verifier EXIT0 on both with identical counts. Existing unchanged
snapshot-model-names-check (2400 worlds), snapshot-store-check (2160 states),
snapshot-reader-check (6048), snapshot-publisher-check (5184) and
snapshot-integration-check all EXIT0 both systems. Existing standalone
snapshot-schema-check blocked on Windows by missing local ajv; not rerun on
WSL/no install. Current application/runtime source untouched. Hosted provider,
real auth, actual archive source, native browser keyboard/rendered before-
after screenshots, actual KV expiry/propagation/costs and rollback not run.
Native browser acceptance is required for later actual UI wiring.

## Separate rollout gates

1. Owner must separately approve retention beyond current 60 minutes,
   historical disclosure (current+two closed, not twelve), distinct server-only
   history capabilities, provider namespace/limits and no paid overage.
   Review and verify exact provider retention plus owner-only auth with
   synthetic fixture before real data. Keep old endpoint and writer unchanged.
2. To collect closed history, separately approve one exact bounded aggregated
   model-only GET pair per allowed month after closure using a reviewed
   dedicated narrow source admission (same exact loopback/credential boundary,
   no arbitrary range or alternate port, no raw events or live DB access by
   dashboard). Re-observe actual complete schema/window/coverage/receipt;
   if source cannot serve it or rows are partial/inconsistent, show unknown.
   Existing local snapshot source denies old month; no query/backfill yet.
   December/November restoration depends on real authorized aggregate
   availability, never infer from prior snapshot or raw counts. A later
   approved archive-only writer and exact receipt readback make a separate
   acceptance step; no automatic read-to-write or uncertain retry.
3. Separate exact-reviewed integration PR(s) for source admission, archive
   store/reader and UI. Preserve current schema, v1/v2 reader/publisher and
   60-minute current freshness. Independent Astra review, native synthetic
   browser selector/accessibility and before/after visuals, privacy controls,
   actual provider-specific bounded publication and owner UI readback require
   their own authorization and gates. No live history retention, backfill,
   schema migration, deploy, storage writes or CI triggered by this preview.
