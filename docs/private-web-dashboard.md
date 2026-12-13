# Private web dashboard

The mobile dashboard is a separate server-rendered Worker, not a new route on
the ingest API or a public static site. It shows received token usage and
API-equivalent reference cost by model, project, or day, for the current and two
previous Vietnam calendar months. The data is read-only. Unknown values do not
become zeros; no mixed-currency cost total is computed. It does not show
subscription payments, raw event records, device lists, or review samples.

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
months, allowed groups and the API-equivalent metric; projects accepts no
query. It returns only dashboard fields. It does not export events, reveal device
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
   issues GETs to `/v1/dashboard/usage`, `/v1/dashboard/costs`, and, for the project
   view, `/v1/dashboard/projects`. Requests never follow redirects. An upstream error never falls back to demo data.
5. To stop reads, remove live mode or revoke the dashboard credential; to
   remove phone access, disable the route as well. Keep the API, CLI, capture
   hooks, and database independent.

No Cloudflare resources, live tokens, routes, or database connections were
created or used in this change. Native Access and phone-login acceptance must
be verified at the synthetic hostname before enabling the live credential.

## Verification

```sh
npm run test:dashboard
CHROME_BIN=/path/to/chromium node verification/private-dashboard/browser.mjs
```

Five Node regressions cover request routing, scoped reports, exact amounts,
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
Filters, month selection, unknown data and no horizontal overflow passed.
It uses a temporary Chromium profile and private automation pipes. The run in
the isolated cloud container set `CHROME_NO_SANDBOX=1`; leave the Chromium
sandbox enabled elsewhere. This does not replace a real phone login check.

The Chromium fixture pre-renders ten known synthetic documents and returns them
through the private debugging pipe; it opens no HTTP listener. Its exact GET
URL map only selects a prepared document, and Chromium DNS and proxy use are
disabled. Unknown origins, routes, query variants and methods return a fixed
plain-text response without a render. The checker covers 145 method/URL states
and rejects two controls that remove the GET or exact-URL requirement. Chromium
also checks that an unknown query and a different origin cannot open a fixture.
The fixture metadata labels these inputs as synthetic without changing any
production report fields.

The `report-policy-check.mjs` verifier independently computes Vietnam month
edges from explicit calendar fixtures and evaluates 33,600 combinations of
scope, method, path, query, time and device binding. It rejects six mutants for
mixed permissions, writes, device tokens, timezone, window and project
query scope. The API/Worker integration tests use the real handlers with a
query recorder instead of PostgreSQL: they verify field projection, no query
on denials, unchanged CLI access, and that a legacy token cannot load the new
Worker. These tests do not provision or exercise a real token or database.

### Dashboard wire and usage aggregation

The three dashboard responses are versioned by
[`schemas/dashboard-response.v1.schema.json`](../schemas/dashboard-response.v1.schema.json).
`npm run schemas:build` regenerates their standalone validator. Both the API
producer and Worker consumer reject responses outside the schema. The 35-case
wire verifier checks unknowns, exact monetary/token strings, cross-metric
mismatches, row bounds and extra fields; a widened projection negative control
is rejected. The existing CLI responses are not changed.

Dashboard usage reads received model requests directly, grouped only by project,
model, or Vietnam-local day, independently of pricing. Cost still groups by
currency, and null/unknown values stay null. The regression in
`services/api/tests/database.test.ts` covers a priced request and an unpriced
request with the same model through ingestion and the two dashboard endpoints.
A separate in-memory SQL check with PGlite 0.3.14 passed for all three groupings;
it also demonstrated the incorrect legacy currency grouping. This probe uses
synthetic minimal tables and does not replace the migrated PostgreSQL CI suite.

```sh
PGLITE_ENTRY=/path/to/pglite/dist/index.js node --import tsx verification/private-dashboard/usage-sql-check.mjs
```
