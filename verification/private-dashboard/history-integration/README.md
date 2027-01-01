# Private dashboard three-month integration (inactive)

Risk L3: authorization, privacy, retention and historical accounting; actual
hosted activation must independently reassess blast radius and provider controls.
Exact current reviewed base `72307a778d6a8ced24e54c5d8439ebde41fb0de0`, tree
`4643c12f086e512e423c369025d73080fddb60fc`, normal verified #257 merge of
original base `0e641bd38df407d6e664c1f076068b8bb8fb7e9a` and release-only
head `c143aeb02e3e0cb4e42d0825d5d7ed60e3d6599f`. Four changed release-only
paths disjoint from dashboard. Actual dashboard source before hashes and
historical V2 proof preserved. This integrates the immediately preceding
frozen V2 standalone model into the **existing** snapshot dashboard.
The `history-preview/` dossier describes that earlier disconnected model, not
the current integrated diff. Its historical proof files remain byte-identical.

## Actual source integration and invariants

- Existing snapshot-site `entry.mjs` and `vercel.mjs` now accept a separately
  injected server-only history binding. The default export still passes only
  the existing process environment; no history environment flag is read. Without
  the explicit binding, the old routes/rendering/current 60-minute freshness
  remain unchanged. With any incomplete binding, fail closed; never fallback to
  fixture or report API. Both existing aliases `/` and `/api/dashboard` use the
  same controller, with one exact optional `?month=YYYY-MM` selector, current
  plus two prior closed ICT months. No group/project/day/page/query aliases.
- `history/page.mjs` demands an independently injected true server owner
  authorization decision before any loader. It never trusts caller headers,
  query or cookies as an authority by itself. Real Vercel owner-only All
  Deployments and actual trusted authorization adapter are prerequisites not
  proven. No active wiring exists. The current loader stays the existing fixed
  GET and strict `admitSnapshot`; archive reads use separate fixed reader and
  exact canonical host/path, no redirects/cookies/browser metadata, bounded
  stream and deadline. Distinct credential from live reader required. A missing
  historical response is accepted only as an exact empty 404 after post-I/O
  monotonic clock and closed-window checks. Both successful and failed reads
  re-observe time; selector recomputed from that observation. Current never
  falls back to archive. Real provider DNS/TLS/credential/owner authentication
  remain NOT RUN.
- Existing `site/view.mjs` renders actual current `group_key` and explicitly
  normalized archive `model` through the existing report UI. Historical rows
  are one complete model page; no old data on unavailable state. Missing or
  corrupt archive shows a clear message and no numeric cards. Valid empty
  archive renders zero events with unknown tokens, not a fabricated zero on
  missing. Closed month displays capture as-of and received-events-only/late
  ingestion warning, not finalized data or paid billing. The server-side
  selector is accessible, no additional independent application. The staged
  snapshot package is exactly 13 files: previous nine plus four pure history
  reader/page modules. It contains no source or store writer, no configuration,
  credentials or data. Other package routes remain byte/behavior compatible.
- `history/archive.mjs` is the actual versioned wire validator extracted from
  V2. Verifier asserts byte-equivalent canonical clauses after removing only
  fixture/import/export declarations; actual source builder and V2 builder
  agree on exact synthetic bytes for both months/full/empty. Closed capture
  binds exact ICT window, period, scope model, coverage received_events_only,
  projected v2 model allowlist/collapsed families, exact totals and sanitized
  SHA256 receipt. Capture must begin after closure, publication preparation
  within ten minutes; a write candidate still <60 min old. Expiry fixed at
  subject month+3 ICT, not renewed by a read. Integrity digest is not a source
  signature, finality, shared DB transaction or proof of provider insertion.
- `history/source.mjs` provides separate unregistered closed-source admission
  and collector. The existing `listen.ts`, current-only source policy,
  publisher, schedule and production configuration are unchanged. New factory
  requires explicit short grant (enabled true, exact closed month, issuance,
  expiry <=10min) and distinct token, exact loopback 127.0.0.1:8789, literal
  usage then costs queries, model/page1/VN window; one pair, no retries or
  automatic iteration. Actual wire body capped64KiB, canonical JSON, complete
  schema/no extra pages, exact metric and response window revalidated; any
  denial/partial/clock drift stops the grant. One shared 2.5-second deadline
  covers both delegated handler and body, with the actual Request's linked
  AbortSignal retained through settlement, a native monotonic elapsed fence,
  and grant/window recheck before body I/O. Timeout is terminal for the ordered
  pair; a late result cannot begin reading its body. An ignoring downstream
  handler can still continue its in-flight operation; abort is a cancellation
  request, not proof of server-side cancellation. The separate actual provider
  read-only/timeout behavior must be verified before any live binding.
  Collector observes oldest read
  start and end and returns only projected receipt, never executes a store
  write. Future listener must preserve current read-only transaction,
  duplicate-header/loopback/no-other-route rules and exact separate registry
  identity. The grant is a trusted injected fact, not a verified owner grant
  mechanism; no actual query/registry binding is enabled by this code. Both
  reads are independently observed; consistent counts do not prove shared DB
  snapshot or complete ingestion.
- `history/store.mjs` is an **unregistered** archive adapter with a separately
  supplied namespace `dashboard-history-v1`, exact `history-v1:YYYY-MM` keys,
  distinct read/write and live role digests, explicit separate KV binding object,
  fixed host and literal route. This object identity is not proof of actual
  provider namespace exclusivity. Default writer disabled. A future writer
  requires exact short issued/expiry grant bound to month and full bytes SHA256,
  valid closed receipt, and one process-local consumed attempt before I/O;
  conflicting existing record HOLD409, identical bytes no overwrite, one put
  only while valid after read, expiry fixed by subject month, uncertain ACK or
  post-write time failure HOLD without retry. No CAS/exclusive/durable writer
  reservation, no physical deletion or real KV propagation proved. A status
  acknowledgement is not readback; separately approved exact observation and
  provider-side retention/free quota/identity are mandatory before activation.
  Store source uses Node-compatible crypto/Buffer, provider compatibility must
  be independently established; no Worker compatibility setting or deployment
  changed. No raw source/name/credential payload persisted in archive.

## Formalization and evidence

The finite transition model's scope is the exact code seams with inert
capabilities, trusted synthetic clocks, fixed month and canonical routes.
Independent oracle is a literal capability/effect/status table, literal ICT
boundary instants, plus V2's independent ICU month oracle and exact unchanged
wire clauses. The archive/source/page tests exercise actual handlers, not only
predicate wrappers. Required invariants: owner denial precedes all loads;
exact role and route only; one permitted read or write, no alternate source;
current uses existing freshness/never fallback; closed report status, expiry
and missing semantics are based on fresh post-I/O observation; source ordered
pair, exact window/metric/schema; sanitized known-answer full/empty archive;
explicit writer gate with no unauthorized or duplicate put. Model assumes
trusted server configuration/injected transport/monotonic platform clock and
bounded provider response contract. Actual browser and store/provider bindings
must be verified separately; this is not unbounded proof or real authority.

Run from repository root:

```
node verification/private-dashboard/history-preview/check.mjs
node verification/private-dashboard/history-integration/check.mjs
node verification/private-dashboard/vercel-check.mjs
node verification/private-dashboard/vercel-live-check.mjs
node verification/private-dashboard/vercel-snapshot-check.mjs
node verification/private-dashboard/report-policy-check.mjs
node verification/private-dashboard/snapshot-model-names-check.mjs
node verification/private-dashboard/snapshot-store-check.mjs
node verification/private-dashboard/snapshot-reader-check.mjs
node verification/private-dashboard/snapshot-publisher-check.mjs
node verification/private-dashboard/snapshot-integration-check.mjs
```

All eleven commands EXIT0 on actual Windows Node26.13.0 and retained WSL
Ubuntu22.04 Node24.22.3. Integrated oracle: 2592 page, 540 store, 240 source
worlds; FP/FN0 for each, 35 accepted witnesses, 36 direct controls, 16 actual
source omission mutants killed (one compound redundant redirect guard). V2
648 calendar/3072 store/66 page worlds FP/FN0, six witnesses, 59 controls,
17 mutants. Actual legacy snapshot reader 6048 worlds and six mutants;
report-policy 72240 states and eight mutants. Existing affected tests retain
actual assertions; the stage manifest now checks exactly four new reader
files, and the old credential mutation targets the precise unchanged live
credential line rather than the new distinct-token check. Initial survivor
was an obsolete mutation anchor, corrected and killed. Independent review
found a 2.5-second body-only deadline gap; actual hung handler/body witnesses
now return unavailable with one call, shared Request abort, no late body read,
no second attempt. Four omission mutants (missing outer race, missing Request
signal, missing shared body cancellation, missing pre-body grant check) killed. The Request is retained
through settlement so weak follower implementations cannot drop propagation.
Actual final current-base timing: Windows hung handler 2511ms and shared
body 2507ms; WSL 2501ms and 2502ms respectively. Body witness includes 1500ms
handler wait, so the deadline is not restarted. Both observed abort true,
late body reads0, body cancellation1, one handler attempt and second503.
The initial native correction exposed Request abort follower lifetime; retained
Request and replay resolved it, not a skipped signal assertion. Initial WSL command
quoting failure corrected with explicit retained Node path; all suites then
EXIT0. Standalone snapshot-schema-check NOT RUN (previous native attempt
missing ajv; no install). Other full application/security/hosted checks NOT
RUN; existing source/publisher/worker/runtime config and release paths untouched.

Native Chrome159.0.8154.113, sandbox explicitly enabled, fresh synthetic
context at 390x900 and 1280x900, dark/vi-VN: actual base and final integrated
handlers precompute route responses, all page requests fulfilled by fixture
interceptor; no external page requests observed. Sixteen screenshots; exact
base/current disabled history status/header/body byte parity across five
routes. Month selector labels, focused keyboard submit, archive model heading,
empty vs zero vs corrupt, mobile/desktop overflow and UTC as-of verified.
See `browser-receipt.json` for exact SHA256, size, viewport and source hashes.
Screenshot pairs retained externally for later PR attachment (not uploaded).
Before historical URLs return old 400; pair with archived/zero/corrupt for Dec
and missing for Nov. Current pair uses exact current base. Native iOS, real
owner authentication, provider network/namespace/retention, actual production
source availability, resource quota, data backfill, activation/rollback/deploy
NOT RUN. Re-capture if final reviewed base/HEAD or render assumption changes.
Reproduce with installed Python Playwright and official sandbox-capable Chrome:

```
python -I -B verification/private-dashboard/history-integration/browser.py --before-root <exact-clean-base-checkout> --chrome <installed-chrome> --output <new-evidence-dir>
```

## Separate authorization and activation gates

1. Source-only PR/CI/review/merge requires owner approval; no settings/activation.
   Attach immutable screenshots before Ready/merge. Existing publisher remains
   current-month only; no scheduled history capture or automatic backfill.
2. Explicit owner approval for current+two closed-month retention beyond 60min,
   exact private distinct storage namespace/binding and scopes, free provider
   quota/expiry, trusted owner-only server adapter on both existing aliases.
   Verify with synthetic-only hosted witness, no real historical data. Real
   role binding/revocation/owner-negative anonymous/other-account, native
   retention and uncertainty/rollback controls are required; Node Worker
   compatibility and actual single-writer/durable grant requirements unresolved.
3. Separately approve one bounded read-only historical usage/cost aggregate
   pair per exact closed month using reviewed isolated source admission and
   distinct short-lived grant/registry. Preserve raw privacy; if no actual
   complete source data, show unknown. December/November never inferred from
   lost prior snapshots. Actual owner auth, exact metadata and read-only receipt
   must be verified before any real archive write. No production DB/provider
   access in this candidate.
4. Separate approval for each exact sanitized archive publication/receipt
   digest, dedicated writer, expiry/no-overwrite and exact readback. No retry of
   uncertain ACK; external writers and eventual KV consistency are not proven
   excluded. Retain existing current 60min, no default 12-month retention.
   Only after verified history reader/owner UI acceptance may user consider a
   narrow scheduled post-close capture. Roll back by disabling the new history
   binding without changing current live source/publisher; any archive retention
   or deletion separately verified/approved. No actual migration or deploy.
