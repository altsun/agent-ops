# Agent Ops current-month snapshot pilot

This scaffold is separate from the existing sample and live packages in
[PR #83](https://github.com/altsun/agent-ops/pull/83). No store, publisher,
credential, scheduled job or real data is configured by this patch. The
staged default always serves a clearly labelled synthetic fixture. An injected,
server-only loader renders a stored snapshot only after an explicit private
deployment configuration. Request attributes, headers, cookies and query
parameters cannot select or configure it.

## Wire contract

The structural contract lives in `schemas/dashboard-snapshot.v1.schema.json`
(compiled to `services/api/src/validation/dashboard-snapshot.cjs`). Runtime
admission (`snapshot-site/snapshot.mjs`) remains the byte-level authority: it
also enforces canonical serialization, the 65,536-byte cap, freshness and ICT
month equality, unique rows and exact aggregate sums. `snapshot-schema-check.mjs`
checks agreement on structural cases and keeps those runtime-only denials
separate.

One canonical minified UTF-8 JSON document (up to 65,536 bytes), no extra
fields, containing current Vietnam calendar month only and model-family
aggregation only. Example is entirely synthetic:

```json
{"schema_version":1,"month":"2026-12","captured_at":"2026-12-15T07:45:00.000Z","published_at":"2026-12-15T07:49:00.000Z","usage":{"totals":{"usage_events":"5","input_tokens":"1200","output_tokens":null},"rows":[{"model":"GPT","usage_events":"5","input_tokens":"1200","output_tokens":null}]},"costs":{"totals":{"unpriced_events":"2"},"rows":[{"model":"GPT","known_amount":"0.005","currency":"USD","priced_events":"3","unpriced_events":"2"}]}}
```

The snapshot's `costs` object is the **`api_estimate`** cost summary for the
token-billed API usage; its rendered heading is "Chi phí API ước tính". Usage
still covers all received model requests. The separate API-equivalent live
dashboards use `api_equivalent` and are never mixed into this snapshot. A
snapshot stored before the metric switch can remain visible until the next
successful publication, when the same freshness and layout rules apply.

`captured_at` is the oldest read's start, `published_at` is when the
complete object is prepared to publish. Both are UTC, canonical ISO 8601 with
milliseconds. Publication must end within ten minutes of capture; the whole
interval and the reader's current time must belong to the indicated ICT month.
At 60 minutes after capture, or after ICT rollover, return private unavailable
rather than rendering old or synthetic data. A future provider may return a
previously published snapshot, but it must pass each read's freshness check;
this does not promise global read-after-write consistency. The display shows
capture start, not exact DB transaction time or complete ingestion.

To avoid sending raw identifiers, only the fixed model-family labels GPT,
Claude, Gemini, DeepSeek and Khác are accepted. No project view, regions,
device indexes, exact source model keys, raw cost/telemetry records, previous
months or pagination. At most five unique family usage rows and at most 100
cost rows unique by family and currency. A future publisher must refuse an
incomplete, oversize or paged result instead of exporting a truncated report.
Amounts and counts are exact canonical decimal strings; unknown token totals
are null rather than zero. Each section's totals are recomputed from its own
rows; independent reads do not imply a shared database transaction across
usage and costs. No cross-currency spend total or subscription charge is
calculated. Do not send, log, or persist source API inputs or responses.

## Package, activation boundary, rollback

```sh
node services/dashboard/snapshot-site/stage.mjs /absolute/path/to/new-stage
```

The path must not exist. Upload only that directory as a separate project,
not the repository. Its default Web Handler is fixture-only and uses the same
responsive dashboard renderer, but intentionally omits unavailable filters
and page links. Both `/` and `/api/dashboard` must sit behind owner-only
Vercel Authentication for **All Deployments** before any live-loader wiring.
The worker/server gets only a dedicated read capability for the one hosted
object; the publisher gets a separate write capability, stores its
`dashboard:read` bearer locally, and atomically replaces one object per
successful, bounded capture. No database password, ingestion/admin key,
provider write permission, auth bypass, or public object URL belongs on
Vercel or in the browser. API registry revocation is enforced; automatic
bearer expiry is not currently implemented and operator rotation is separate.

The snapshot package is fixture-only unless the server-side
`AGENT_OPS_VERCEL_SNAPSHOT_MODE` is explicitly `snapshot`; an absent mode or
`synthetic` never contacts storage. Other mode values fail closed. In snapshot
mode use only the independently verified canonical HTTPS hostname in
`AGENT_OPS_VERCEL_SNAPSHOT_HOST`, the exact same hostname plus `/v1/snapshot` in
`AGENT_OPS_VERCEL_SNAPSHOT_URL`, and only the dedicated private storage reader
bearer in `AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN`. Do not load any such values in
a public/browser context. The loader checks configuration before transport,
rejects redirects and out-of-origin responses, omits cookies, denies caching,
limits the received response to 65,536 bytes and shares the 2.5-second request
deadline. Snapshot/admission validation is independent and runs again after
the bounded stream. Errors are generic and responses private, no-store. Verify
positive owner phone access and negative anonymous/other-account access on
both aliases, separate read/write authorization at storage, revocation, stale
and malformed cases, and the bounded publisher's isolated impact on ingestion.
Until then keep fixture-only. To roll back real snapshots, disable publisher
and the live reader/deployments, revoke both store keys and the dedicated
local report key, and remove the one object through approved storage
administration. Disabling a Vercel alias alone does not revoke object access
or retrospectively clear bytes.

## Verification

Risk L3: private aggregate admission and failure behavior. Run
`node verification/private-dashboard/vercel-snapshot-check.mjs` or
`npm run test:dashboard`. The staged function is checked over a bounded
product of routes, methods, filters, source outcomes and wire/freshness
classes. The independent oracle uses literal timeline and known exact totals
with explicit intended outcomes. Eight mutated validators/policies must fail
the intended invariants, including stale cutoff, exact projection, missing
controls, rollover and no synthetic fallback. Real-code checks load the exact
package, enforce the 2.5-second deadline on a non-cooperating loader,
demonstrate both ready/unavailable states and disallow ambient fetch while
running. This does not verify provider IAM/SSO, real clock synchronization,
native mobile browser behavior, source aggregation or production capacity.

Candidate receipt (Node v24.24.0): **PASS** for isolated nine-file module load,
8,736 bounded request states (116/780/1,092/6,552/196 for 200/400/404/405/503),
26 wire/freshness classes, eight rejected targeted mutants, explicit stale-month
rollover, and the non-cooperative loader deadline. Artifact and commands above.
Private hosted identity and storage tests are **NOT RUN** in this scaffold.
