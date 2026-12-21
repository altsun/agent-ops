# Private web dashboard

The mobile dashboard is a separate server-rendered Worker, not a new route on
the ingest API or a public static site. It shows received token usage and
API-equivalent reference cost by model, project, or day, for the current and two
previous Vietnam calendar months. The data is read-only. Unknown values do not
become zeros; no mixed-currency cost total is computed. It does not show
subscription payments, raw event records, device lists, or review samples.

The current-month snapshot variant (the Vercel private snapshot) shows the
token-billed `api_estimate` cost section and labels it "Chi phí API ước tính".
The live Worker dashboard continues to show the `api_equivalent` reference
section. These are separate metrics; the dashboard never adds them into one
amount. `/v1/dashboard/costs` accepts either `metric=api_equivalent` or
`metric=api_estimate`; `/v1/dashboard/usage` keeps the explicit
`metric=api_equivalent` selector and rejects the cost estimate metric.

The CLI's existing local dashboard remains unchanged. An upstream report token
is held only on the Worker, not in markup, JavaScript, browser storage or the
login session. Use a **dedicated** Agent Ops token whose registry record has
`device_id: null`, `scopes: ["dashboard:read"]` and `revoked: false`. Do not reuse
or combine CLI, ingest, admin or device permissions. The owner Access policy
is separate from this API credential.

The reporting API itself enforces the dashboard capability on a separate
`/v1/dashboard/` namespace. The dashboard token cannot reach any legacy
data or write route, and a CLI token cannot call the dashboard namespace.
The API only admits GETs for the exact current or previous two Vietnam
months, allowed groups and an explicit cost metric (`api_equivalent` or
`api_estimate`); projects accepts no query. It returns only dashboard fields.
It does not export events, reveal device
metadata or include subscription expense records. Unauthenticated public
`/healthz` remains unchanged.

## Activation gate (not run by this patch)

The bundled configuration has no route, disables `workers.dev` and preview
URLs, and contains no owner, Access audience, or data-source credentials. Do
not add a route to the existing API worker or enable public preview URLs.

1. With explicit deployment approval, create the separate Worker and a
   [Worker-level Cloudflare Access application](https://developers.cloudflare.com/workers/configuration/cloudflare-access/).
   Configure a policy for only the intended owner's exact email. No Bypass
   policy, service tokens, or Static Assets router. Use the Worker directly
   through Access, because the Worker requires the verified `ctx.access` context
   and the application's audience on every request.
2. Configure `DASHBOARD_ACCESS_AUD` and `DASHBOARD_OWNER_EMAIL` through the
   environment settings, not source. Set `DASHBOARD_MODE=synthetic`; attach the
   approved HTTPS hostname only after its Access protection is in place.
3. At the synthetic hostname, verify an unauthenticated browser cannot see the
   reports, a wrong account is rejected, the owner can sign in on a phone, and
   the response is never edge-cached. A missing or invalid Access context,
   audience or owner identity must deny the request.
4. Only after a separate approval for real reports, configure
   `DASHBOARD_REPORT_ORIGIN` as the exact canonical HTTPS API origin (no path or
   trailing slash), set `DASHBOARD_REPORT_TOKEN` as a Worker secret, and switch to
   `DASHBOARD_MODE=live`. The reporting API must first support
   `dashboard:read`; without it the dashboard fails closed. The dashboard only
   issues GETs to `/v1/dashboard/usage` and `/v1/dashboard/costs`; both
   must support the paged response before the Worker is switched to live.
   Requests never follow redirects. An upstream error never falls back to demo data.
5. **Disable the dashboard** by switching the Worker to synthetic mode or
   removing its live route. Remove the dashboard hostname if phone access
   should stop entirely. This does not revoke the API credential.
6. **Contain a suspected credential exposure** by revoking the dedicated
   dashboard token in the Agent Ops API's serving registry on every active
   deployment. Removing the Worker secret, disabling live mode, or detaching
   the hostname does not stop direct API requests. Confirm the serving API
   returns `401` for the revoked token and that legacy token scopes still
   work; rehearse this with synthetic credentials on an isolated API first.
   Revocation blocks new authorization checks after the updated registry is
   active; it does not cancel already admitted requests or retract data.
   Rotate the dashboard credential only if and when live access is approved
   again. Keep the API, CLI, capture hooks, and database independent.

No Cloudflare resources, live tokens, routes, or database connections were
created or used in this change. Native Access and phone-login acceptance must
be verified at the synthetic hostname before enabling the live credential.

## Verification

### Shutdown and credential containment

This model assumes an otherwise permitted request and that the API has loaded
the registry shown in the model. A Worker-only stop is not containment for
direct requests. Check the eight control combinations and the counterexample:

```sh
node --input-type=module <<'JS'
const readPaths = (routeAttached, liveMode, apiRevoked) => ({
  worker: routeAttached && liveMode && !apiRevoked,
  direct: !apiRevoked,
});

let cases = 0;
for (const route of [false, true]) {
  for (const live of [false, true]) {
    for (const revoked of [false, true]) {
      const got = readPaths(route, live, revoked);
      if (got.direct !== !revoked ||
          got.worker !== (!revoked && route && live)) throw Error('invalid stop state');
      cases++;
    }
  }
}
const detached = readPaths(false, false, false);
if (cases !== 8 || detached.worker || !detached.direct) throw Error('missing counterexample');
console.log('8 stop states checked; Worker-only containment rejected.');
JS
```

The eight cases passed. For implementation evidence, the dashboard scope
suite (`npx vitest run services/api/tests/dashboard-scope.test.ts`) checks
that a revoked synthetic token returns `401`; the Worker regression suite
(`node --test verification/private-dashboard/regression.mjs`) checks that
synthetic mode performs no upstream fetches. This is not a bound on
configuration propagation or an acceptance test for live incident response.

```sh
npm run test:dashboard
CHROME_BIN=/path/to/chromium node verification/private-dashboard/browser.mjs
```

Six Node regressions cover request routing, scoped reports, exact amounts,
Vietnam month boundaries, synthetic isolation, credential redaction and
malformed upstream bodies. The finite verifier drives the actual handler over
5,832 combinations of identity, audience, configuration, method, route and
mode. An independent oracle requires that only an allowed, valid report read
may call the upstream; it also checks the fixed route/method/origin, no-store
responses and no credential reflected into the page. Six mutants remove owner,
method, route, redirect, synthetic or cache protections; all are rejected.
This is bounded verification of app behavior after Cloudflare provides the
identity context. It does not prove Cloudflare policy, session, or CDN setup.

The offline Chromium fixture uses synthetic reports at 390 and 1,100 CSS px.
Filters, month selection, both independent pagers, unchanged monthly cards, unknown data, and no horizontal overflow passed.
It uses a temporary Chromium profile and private automation pipes. The run in
the isolated cloud container set `CHROME_NO_SANDBOX=1`; leave the Chromium
sandbox enabled elsewhere. This does not replace a real phone login check.

The Chromium fixture pre-renders 28 known synthetic documents and returns them
through the private debugging pipe; it opens no HTTP listener. Its exact GET
URL map only selects a prepared document, and Chromium DNS and proxy use are
disabled. Unknown origins, routes, query variants and methods return a fixed
plain-text response without a render. The checker covers 235 method/URL states
and rejects two controls that remove the GET or exact-URL requirement. Chromium
also checks that an unknown query and a different origin cannot open a fixture.
The fixture metadata labels these inputs as synthetic without changing any
production report fields.

The `report-policy-check.mjs` verifier independently computes Vietnam month
edges from explicit calendar fixtures and evaluates 53,760 combinations of
scope, method, path, query, time and device binding. It rejects seven mutants for
mixed permissions, writes, device tokens, timezone, window, project
query scope, and noncanonical page input. The API/Worker integration tests use the real handlers with a
query recorder instead of PostgreSQL: they verify field projection, no query
on denials, unchanged CLI access, and that a legacy token cannot load the new
Worker. These tests do not provision or exercise a real token or database.

### Dashboard wire and usage aggregation

The three dashboard responses are versioned by
[`schemas/dashboard-response.v1.schema.json`](../schemas/dashboard-response.v1.schema.json).
`npm run schemas:build` regenerates their standalone validator. Both the API
producer and Worker consumer reject responses outside the schema. The 37-case
wire verifier checks unknowns, exact monetary/token strings, cross-metric
mismatches, row bounds and extra fields; a widened projection negative control
is rejected. The existing CLI responses are not changed.

The model, project and day detail tables have separate 100-row usage and
cost pagers. The page parameter is optional (default 1), a canonical positive
decimal, never a model or project name. Group keys are sorted bytewise, nulls
last; cost rows also sort by currency, nulls last. The project label is joined
for each visible project, independent of the capped compatibility catalog
endpoint. Filters reset both page numbers. A stale/empty page shows no rows
and permits returning to the first page.

Usage reads received model requests independently of pricing. The four cards
are entire-month totals, not a sum of the visible rows. Exact count/token
strings remain lossless, all-unknown token totals stay null, and zero stays zero.
Cost detail keeps currencies separate. A received event without an applicable
evaluation for the selected metric is explicitly counted as unpriced, not
reported as zero cost. A single SQL statement derives the detail page and its totals from
the same snapshot; usage and costs are separate reads. If ingestion changes
the report between clicks, offset pages and totals can shift. No historical
snapshot, shared snapshot between metrics, or stable cross-click export is
promised.

The dashboard SQL runs with `SET LOCAL statement_timeout = '4000ms'` inside a
read-only transaction. Both adapters apply it before the report: Neon HTTP
uses a read-only ordered batch; TCP uses an explicitly pinned pool connection
and rolls back a failed transaction before returning it. Legacy report and
ingest queries keep their existing path. The timeout bounds a server statement,
not queueing, connection setup, concurrent requests, or production latency.
After authorization, each API handler admits at most two dashboard requests
before calling either database adapter; it rejects excess work without an
application queue. Both adapters also share two PostgreSQL transaction-level
advisory slots per database (`(1095713875, 1)` and `(1095713875, 2)`). This
two-integer namespace does not overlap the existing ingestion and management
bigint keys. When both slots are held, the report subquery is not executed
and the API returns the same private, non-cacheable 503 as a timeout. A valid
empty report remains distinct. PostgreSQL holds the slot until the transaction
settles, even if the client stops waiting. The concurrent usage and cost requests
from a single refresh fit the budget when idle.

This caps report execution, not total connections or admission-check traffic
across API isolates. PostgreSQL still plans the statement and may acquire
relation locks while planning. This is not workload isolation: before enabling
live access, verify ingestion latency and connection headroom under overlapping
requests in an isolated environment.

Run `node verification/private-dashboard/admission-check.mjs` for the bounded
model: four synthetic requests in two instances, two shared slots and
disconnect/settlement interleavings. It passed 328 states and 1,148 transitions;
the per-instance-only and release-on-disconnect controls were both rejected.
The model does not prove driver or provider behavior. The real PostgreSQL CI
test in `services/api/tests/database.test.ts` holds both slots on distinct
connections, verifies `EXPLAIN ANALYZE` visits no report execution node on
rejection, confirms ingestion is still accepted, and checks admission resumes
on commit. Run via `npm run test:integration` with an isolated migrated
`_test` database and `ENVIRONMENT=test`. The mocked Neon batch verifies that
the same admission SQL runs inside the timed read-only batch; no live Neon,
Cloudflare, connection-saturation, or production workload measurements were made.

A timeout returns the same private, generic 503 as other report failures.

```sh
npm test
PGLITE_ENTRY=/path/to/pglite/dist/index.js node --import tsx verification/private-dashboard/usage-sql-check.mjs
```

The in-memory PGlite checker ran 52 SQL page states over 1,108 generated events,
against independent event-level aggregation (not the paged SQL). It rejects
five mutations: removing the page offset, using only the page for usage or
cost totals, excluding missing evaluations, and changing currency tie order.
It also checks that the read-only flag and timeout are scoped to the fixture
transaction. Vitest intercepts the real Neon driver's HTTP batch and checks TCP
rollback and legacy isolation with a mock pool. The migrated PostgreSQL
integration lane still runs separately; PGlite does not measure Neon or
production database scheduling. Cloudflare Access and native phone login
were not exercised.

### Opt-in dashboard/ingestion load benchmark

See [`verification/dashboard-load/README.md`](../verification/dashboard-load/README.md)
for the synthetic, disposable PostgreSQL TCP benchmark, independent fixture
oracle, bounded connection/slot model, and negative controls. It compares
ingestion-only and overlapping dashboard report workloads with shared-pool
and server headroom samples and timeout/recovery probes. The formal and
arithmetic checks do not establish real PostgreSQL or Neon HTTP timing.
Native TCP results must be collected before a separate activation decision.
