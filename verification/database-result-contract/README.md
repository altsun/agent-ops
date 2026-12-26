# Database result and acknowledgement admission (L3 bounded)

## Changed property

An API success response may only be formed from exactly one scalar SELECT row with the expected own JSON field. The six administrative write paths require JSON objects; budget status requires an array of objects. Ingestion admits exactly one result per distinct submitted event ID, regardless of result order; compare canonical lowercase UUID identities without modifying the persisted request envelope, and the entire response must match the existing generated schema. A malformed, incomplete, foreign, duplicate or ambiguous database result returns the existing generic HTTP 503 rather than a false 200 acknowledgement. No SQL, transaction, routing, authentication, pricing, lockfile or deployment changes.

The real PostgreSQL regression exposed an existing contract discrepancy: the SQL procedure emits a permanent `session_source_conflict` rejection and allows valid batch peers, but the old response schema omitted this code. Add that one defined value and regenerate only the ingest-response validator, preserving all other twelve validators exactly. This PR is stacked on #136 (base `5e4b444f7eac256b2a12e030945c561c7d1f553e`) because #136 changes the generator to fail-fast. Its earlier source-bound historical schema-failfast proof remains intentionally unchanged; this proof binds the additional schema change.

## Reproduce

```sh
npm ci --ignore-scripts
node verification/database-result-contract/check.mjs
npm run typecheck
npx --no-install vitest run
```

Use only the pinned dependencies (offline cache where available). For actual DB tests use **only** a dedicated isolated disposable database whose name ends in `_test`, with `ENVIRONMENT=test` and a test-only `DATABASE_URL`. No production database or caller credentials. The checker is source-bound, executes actual helper exports and generated validator, compares preclassified fixture labels using independent order-insensitive identity oracle, and evaluates six targeted source mutants in a synthetic VM. It reconstructs the exact previous schema by removing the one added enum code, compiles the historical schema independently, and validates the original 12 unchanged generated validator hashes.

## Evidence

- On exact old main DB adapter mock receipts (Node 24.22.3), all three new actual-handler groups failed because HTTP 200 was emitted instead of 503 for malformed admin, budget and incomplete ingestion results. Corrected source passes all.
- Exact stacked source: 220 scalar cases (8 accepted/212 refused), 8,205 ingestion cases (10 accepted/8,195 refused), 74 response schema cases (12 accepted/62 refused), zero mismatches. Six mutations rejected (row count 5, extra field 4, object shape 16, array item 4, canonical expected UUID 3, event identity 117 mismatches); two historical missing-code controls distinguish the schema before/after. Node 24.22.3 on native Windows and Node 22.24.0 isolated Linux produce equal non-runtime outcomes.
- Native Windows full API Vitest: 41 passed; 26 actual DB tests intentionally skipped without a test DB; typecheck passed.
- Linux Node 22.24.0, network-none nonroot container, PostgreSQL 17.12 disposable database, same pinned lockfile: 67/67 actual tests including all 26 database/management tests passed, typecheck passed. Log SHA-256 `2f2e07fd73c0f6a848ba6f533488b4eeacc5924e22283b483662119de2abd553`. First attempt before correcting the existing schema discrepancy passed 64/65; the failing permanent-session-source regression is preserved, not suppressed. Independent review also identified mixed-case UUID compatibility; fixed expected identity normalization and added actual mock and real DB regression. PostgreSQL returns canonical lowercase UUIDs; valid mixed-case requests still succeed.
- Exact candidate regeneration changes only the ingest-response standalone validator; other twelve bytes match the previous manifest.

## Limits

Administrative responses enforce cardinality and plain-object/record-array shape, not endpoint-specific field/value schemas (an empty object is still accepted). Ingestion retryable semantics are not separately verified beyond the existing Boolean schema. Finite result admission and schema labels, not a claim of arbitrary JSON data safety, service/database authenticity or all security findings. A 503 after a DB commit does not assert rollback or promise that no write occurred; retry behavior relies on existing idempotency mechanisms and stable IDs. No production, external API, real data or paid service. Hosted CI and independent exact-HEAD review remain separate merge gates.
