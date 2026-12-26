# Integrated snapshot handoff (offline)

This change connects the snapshot wire contract, the fixed-key storage Worker
and the local pure projection. Deployment config stays **out of this repo**:
no Workers route, namespace ID, hostname, bindings, application settings, real
snapshot, or credential is checked in. The Worker and Vercel reader can be
tested against memory; that is not a hosted integration receipt.

## Windows publisher interface

See [one-shot Windows publisher](SNAPSHOT-WINDOWS-PUBLISHER.md) for the local
command and isolated source-only check. No production configuration is
performed by this integration.

The Windows publisher runs under the same user who owns the dedicated
`dashboard:read` credential in Windows Vault. The report API stays loopback;
do not bind it publicly or introduce a tunnel. Retain the exact source scope
and device-null registry entry separately from any storage capability.
A separate Vault entry for the write-only storage bearer is required only
after the provider boundary passes its isolated tests. Read secret values into
memory just before use through the installed credential-store interface;
avoid logs, CLI arguments, shell transcripts, temporary files and telemetry.
Do not elevate to obtain a credential and do not fall back to plaintext.

If a schedule is separately approved, configure a single instance every 30
minutes. Do not overlap jobs or replay a backlog after sleep:

1. Freeze `captured_at` and derive the current ICT month. Read the two report
   routes `/v1/dashboard/usage` and `/v1/dashboard/costs`, model grouping,
   page 1, with the existing exact official wire schema and matching window,
   under strict time and streamed byte bounds. Usage keeps the explicit
   `metric=api_equivalent` selector; the costs report selects
   `metric=api_estimate` and must echo that metric. The two metrics are never
   combined. Do not accept redirected
   responses or use a write/admin credential. The source API remains independently
   configured; verify its dedicated scope before launching the publisher.
2. Call `projectSnapshot(month, capturedAt, usage, costs)` in
   `services/dashboard/local-snapshot/project.mjs`. It rejects partial pages
   and inconsistent counts, uses exact integer/decimal accounting and maps
   source model names to fixed public family labels by default (v1). Explicit
   v2 named-model mode admits only exact IDs in the reviewed catalog allowlist;
   every other raw key remains collapsed to a family label. No arbitrary source
   report keys are allowed in the output. A concurrent ingestion mismatch is a no-op, not an
   approval to publish either partial result.
3. Immediately before writing, add canonical UTC-millisecond
   `published_at`; serialize once with `JSON.stringify` and UTF-8 encode.
   Require `admitSnapshot(bytes, now)` and respect the Worker margin of at
   least 65 seconds remaining. Use just the fixed `PUT /v1/snapshot`
   with the storage write-only bearer, `Content-Type: application/json`,
   no redirect and bounded deadline. An uncertain PUT may already have
   committed. Do not retry or infer the prior snapshot was preserved. A caller
   that omits the write integration starts no job and creates no snapshot.
4. The optional owner-only Vercel loader issues a fixed, redirect-free GET to
   the independently approved storage origin using the separate read-only
   bearer. It bounds streamed bytes and observes the supplied signal. The
   staged handler is **fixture-only by default**; the account/alias settings
   and load-test headroom remain distinct activation gates.

The machine never receives the storage-reader bearer; the Vercel web server
never receives the source or storage-write bearer. The Worker consumes only
hash fingerprints, validates the complete snapshot, and uses a dedicated
KV namespace with one fixed object and hard application freshness. No
production topology/settings, source credential activation or schedule is
established by this patch. See [snapshot wire/rollback](VERCEL-SNAPSHOT.md)
and the [store verification](snapshot-store/README.md) for prerequisites.

## Reproduction and evidence

```sh
npm run test:dashboard
npm run build
node verification/private-dashboard/snapshot-integration-check.mjs
```

Offline composition against PR #83 head
`70ffc6e014e7c5c60bd530519be80f6161c342c3`: **PASS** for 4,096
projection histories, 2,160 store cases / 16 boundary checks / four rejected
store mutants, and 8,736 Vercel snapshot states / 26 wire classes / eight
rejected snapshot mutants. The integration uses a separate synthetic report
pair, actual writer/reader routing with disjoint test capabilities, an in-memory
KV seam and the real staged renderer. It checks truncation, private label
projection, exact BigInt display, separate role denials, and expired cached
bytes. The existing dashboard/API checks and build passed. No production
credentials, Workstation Vault, hosted route, KV namespace or provider
configuration was exercised here.

The private-store loader verifier
`node verification/private-dashboard/snapshot-reader-check.mjs` additionally
passed 6,048 bounded method/route/config/response combinations and rejected
six targeted mutations: off-origin config, redirect policy, redirected
response, mismatched response URL, source-bearer substitution, and widening
the streamed byte limit. It checks private/no-store errors and prevents a
failed or absent snapshot from masquerading as sample success when active.
A deployed storage origin, response and Vercel SSO must still be verified
separately with synthetic data before real publication.
