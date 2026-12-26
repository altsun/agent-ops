# Private dashboard snapshot store (Cloudflare Worker + KV)

This is an isolated **inactive** Worker candidate. No Wrangler configuration,
route or KV ID is checked in. Provider settings must be prepared privately and
keep both `workers.dev` and preview URLs disabled. It does not
expose the Agent Ops API, contact PostgreSQL, accept the source
`dashboard:read` key, or configure Vercel/Cloudflare credentials.

## Narrow contract

| Method at `https://<approved-host>/v1/snapshot` | Capability | Effect |
| --- | --- | --- |
| GET | Read-only bearer | Reads one fixed key; returns canonical JSON only while valid (200), otherwise empty 404/503 |
| PUT | Write-only bearer | Replaces one fixed key with a fully validated snapshot (empty 204) |
| Any other path, query, origin or HTTP method | None | Denied without KV access |

The read and write bearers must be independently generated 32-byte random
values, represented as canonical unpadded base64url. Configure only their
lowercase SHA-256 hex fingerprints as encrypted Worker secrets
`SNAPSHOT_READ_TOKEN_SHA256` and `SNAPSHOT_WRITE_TOKEN_SHA256`; hash the literal
base64url string, not the decoded bytes. A missing or identical configuration
fails closed. The Worker uses platform constant-time comparisons of 32-byte
digests. The reader bearer is Vercel server-only, the writer bearer stays in the
local publisher's credential store, and the source Agent Ops read credential
stays on that same machine in a separate credential entry. Do not put any
credential in args, URLs, source, preview artifacts or browser storage.

Bind one dedicated KV namespace as `SNAPSHOT` and the exact approved hostname
as `SNAPSHOT_HOST` (no scheme, port, path or wildcard). No consumer receives a
Cloudflare management/KV API token; only the Worker gets the namespace
binding. The issuer/publisher must be single-instance and serialize writes.
Requests have no selectors and cannot list, delete, tunnel, retry or proxy.
No CORS or cacheable HTTP responses; disable cache overrides, auth header/body
logging, and any public alternate endpoint. The candidate suppresses Worker
observability rather than accidentally logging private request details.
Provider account administrators retain control of their own namespace.

Both paths stream at most 65,536 bytes through the same strict versioned
snapshot validator as the Vercel reader. The new validator admits both the
legacy v1 family contract and the opt-in v2 enumerated reported-model contract.
Both versions use the same existing fixed `snapshot-v1` KV key; this historical
key name is not the document version. A separate owner-approved rollout must
make both readers compatible before switching publication. The validator rejects extra fields,
unknown model groups, noncanonical JSON, future/expired timestamps and an
out-of-window ICT month. The store gives KV a rounded-down absolute expiration
of capture + 60 minutes; PUT rejects less than 65 seconds of remaining
retention, leaving a margin for KV's 60-second minimum. The HTTP reader
validates the embedded time again after fetching, whether or not KV has removed
or cached the old key. In normal use the publisher samples every 30 minutes;
the dashboard displays actual capture time, not “live”.

KV is eventually consistent: a POP can see the previous complete fresh
snapshot, or a cached miss, for 60 seconds or more; no linearizable or immediate
read-after-write/revocation claim. Provider/API propagation and account
administration are not covered by application-level expiry. Revoking the HTTP
reader requires changing its configured fingerprint or disabling the route;
blocking further publication does not retract bytes already seen by an owner.

At 30-minute refresh, one authorized publisher consumes 48 KV writes/day. On an
existing Workers Free account, the daily product caps are 100,000 Worker
requests, 100,000 KV reads and 1,000 KV writes, with one write per second on a
single key and 1 GB of shared account storage. Confirm the account plan and
other usage, leave it Free, and do not enable overages or an account upgrade.
The public-facing origin must be permission-gated but can still exhaust
provider limits if bombarded with unauthorized requests; this is not an
availability guarantee.

Before enabling real data, use **only a known synthetic snapshot** to verify
anonymous, cross-role, wrong-route, stale and oversize denials on the exact
hostname. Check owner-only Vercel access and that provider configuration
matches these fail-closed assumptions. Do not open the customer's local API
port or add a tunnel. Keep sample mode until these and the product's other
activation checks pass.

Sources: [Cloudflare Workers limits](https://developers.cloudflare.com/workers/platform/limits/);
[KV limits](https://developers.cloudflare.com/kv/platform/limits/);
[KV consistency](https://developers.cloudflare.com/kv/concepts/how-kv-works/);
[KV expiration](https://developers.cloudflare.com/kv/api/write-key-value-pairs/);
[WebCrypto comparison](https://developers.cloudflare.com/workers/runtime-apis/web-crypto/).

## L3 verification

```sh
node verification/private-dashboard/snapshot-store-check.mjs
```

The capability-table oracle derives observable access from the set of operations
granted per role, not the production credential comparison. It exhaustively
compares 2,160 finite combinations of runtime-visible route/origin, request
method, bearer class, secret state, modeled KV state and publication age against
the actual Request/Response handler with an instrumented single-key binding.
Five non-vacuous examples expose the success cases. Sixteen extra controls
check streamed size, expiration and retention margin, canonical/known-only
data, backend errors and silent no-cache rejection. Deliberate mutations reject
read-to-write elevation, a query alias, stale publication to a reader, and
identical digests. The production snapshot schema has its own model/checks;
this oracle's valid/invalid ages are chosen independently of that parser.

Local Node pass only, with WebCrypto SHA-256 and Node's native byte comparator
in the Worker comparator seam. No rollout, hosted Workers runtime, auth setup,
network, freshness propagation, provider quotas or real dataset has been
tested by this verifier. URL constraints are applied to the URL received by the
edge runtime, after any platform URL normalization.
