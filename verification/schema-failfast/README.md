# Fail-fast JSON Schema diagnostics (L3)

## Property and scope

The generated validators are used by the API and dashboard to admit or reject JSON. They need Boolean validity, not a complete diagnostic list; the scoped tracked JavaScript/TypeScript callers do not read validator `.errors`. Collecting every error on repeated invalid fields can allocate unnecessary diagnostics. Change the single AJV generator setting from `allErrors: true` to `allErrors: false` and regenerate the thirteen standalone validators. No JSON Schema, dependency, route, access-control, DB migration, response or lockfile change.

The invariant is that every case in the frozen finite corpus has the same Boolean verdict before and after regeneration, matching the independent Draft 7 JSON Schema oracle. Invalid inputs must produce a nonempty diagnostic list, valid inputs must clear it, repeated unexpected property families must not grow candidate diagnostic counts, and candidate diagnostic count must remain within the precommitted bound of 128 for the defined corpus. This is a bounded resource claim, not a proof of worst-case memory/time, arbitrary input complexity or end-to-end availability.

## Reproduce

Use the exact lockfile and installed dependencies (Node 24.22.3, AJV 8.20.0 and ajv-formats 3.0.1). The manifest also pins the six package versions, exact schemas, before/after generated SHA-256 values, generator and fixture digests. Python jsonschema 4.26.0 independently labels the expanded corpus. The original frozen 204 cases are preserved in `fixtures.json`. The oracle adds 294 deterministic benign repeated-item/property cases, has an output-path existence guard, binds 498 labels and verifies the precommitted expanded digest. Use two unused output paths.

```sh
python -I -B verification/schema-failfast/prepare_oracle.py /tmp/schema-failfast-normal.json
python -I -B -O verification/schema-failfast/prepare_oracle.py /tmp/schema-failfast-opt.json
node verification/schema-failfast/check.mjs /tmp/schema-failfast-normal.json
node verification/schema-failfast/check.mjs /tmp/schema-failfast-opt.json
npm test
npm run typecheck
# Real database tests require a dedicated, disposable _test PostgreSQL database only:
# ENVIRONMENT=test DATABASE_URL=<isolated-local-test-database> npm run test:integration
```

The Node verifier regenerates the baseline (all-errors) and candidate (fail-fast) in the original generator order, checks their exact expected byte hashes and the checked-in candidate, evaluates actual functions and compares to independent precommitted labels. Restoration of all-errors is a negative resource control; explicit always-accept and always-reject model mutations are evaluated and rejected by known-answer cases. Its temporary baseline module directory is removed after execution. No external calls.

## Observed evidence

- Exact base `db1bcba1cf0794a03d5490b7b473c0b172ee2550`; 6 cached dependency archives independently matched SHA-512 integrity and metadata before generation; unchanged-generator baseline regenerated 13/13 identical to committed output.
- Independent Python 3.12.16 / jsonschema 4.26.0: normal and optimized expanded JSON byte-identical; SHA-256 `9067aa643789214ee29a5e602dcb7ddee9d60d5aa3ad539d9a5f0064c84e0843`.
- Actual 13 validators on Node 24.22.3 Linux and native Windows (checker SHA-256 `1bf2327fa079361a8cdddb539a961d910c4a9e0ff59adf5d5ed2286c3671fceb`): 498/498 expected verdicts (75 valid, 423 invalid); maximum diagnostics 226 baseline versus 4 candidate; 239 cases reduced; 17 repeated-property families flat candidate versus accumulating baseline. All-errors restoration exceeds 128, always-accept rejected in 423 cases and always-reject rejected in 75. Cross-platform final verifier output byte-identical SHA-256 `fde40b877a01b2e12405676a4513d20451d9ce409d17b85f28377d3aeab2d376`.
- Native Windows exact pinned runtime, offline npm ci 67 packages (lifecycle scripts disabled); full `npm test` exit 0, 37 Vitest tests pass, 25 integration tests intentionally skipped without a DB, dashboard suites pass. Log SHA-256 `0fddeb3edbe3eb87d784e51bfc195220fb3c458beca16d89bb485276ce1131c8`. Typecheck exit 0, and all 13 regenerated hashes match.
- Isolated Linux Node 24.22.3, offline npm ci 66 packages; PostgreSQL 17.12 test DB in pinned container `sha256:7abab9a9ae79e6a7f2408a1a812f009d37335570a9f4fb9c015ebefbffd18024` (network-none, non-root, read-only root and source, disposable temp DB/Vite cache). Actual 17 database + 8 management tests passed, no skips; log SHA-256 `9600448290663aad6ff4774707e5a017408a8ecb8d2d79f1f304eb98b69bd7fc`. Prior harness startup failures due loopback binding/cache mount were corrected without app changes; no real database or production.

## Limits

This bounded oracle and regression evidence show no acceptance regression in the defined corpus and demonstrate reduced error accumulation, not a proof of unbounded JSON parsing, validator performance, denial-of-service immunity, all security findings or production availability. Full hosted CI and independent exact-HEAD review remain separate merge requirements.
