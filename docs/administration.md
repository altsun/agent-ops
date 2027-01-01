# Administration and recovery

All commands below are explicit operations. Import commands preview and validate
locally by default; `--no-dry-run` sends them to the API. Capture never imports this
code or uses the network. Never seed synthetic fixtures into production.

## Credentials and cloud gates

`python scripts/local_registry.py --include-admin` creates/reuses separate upload,
report and admin secrets generated from 32 random bytes in the OS keyring
and prints only hashes for the registry. Reuse requires the canonical
generated-token encoding and exact matching nonsecret provenance marker
under service `agentops-provisioning-v1`, bound to the installation device,
purpose and token SHA-256. The marker is a local OS-keyring trust record,
not a cryptographic entropy proof or another secret. Token shape alone does
not establish entropy. The API's SHA-256 bearer-token protocol is unchanged.
The admin token has `admin:write`; upload and report tokens cannot import or reprice.
The admin keyring username is `<device-id>:admin`; `AGENTOPS_ADMIN_TOKEN` is an
explicit process-local override. Do not put these secrets in committed files.

Legacy/unmarked existing tokens continue to work for normal client reads
against their established registry. They are not silently enrolled or
automatically rotated; registry emission refuses an unmarked, malformed,
wrong-device/purpose or mismatched credential unless that purpose is
explicitly selected for rotation. Do not create or edit provenance markers
manually. Schedule coordinated owner maintenance for deliberate migration:
use `--rotate upload`, `--rotate report` or `--include-admin --rotate admin`
as appropriate, repeating `--rotate` for each enabled legacy purpose (for
example `--rotate upload --rotate report`). Record the complete registry
output and update the server registry deliberately: replace old entries or
set them `revoked:true`. Do not rotate merely to inspect an existing credential.
No server revocation is performed by this script.

All requested purposes are preflighted before any write, with exact readback
before registry output. On observed write failure, compensation attempts to
restore only values still matching this invocation's attempted writes.
OS keyring has no portable transactional compare-and-swap; process death,
concurrent writers or backend rollback failure can leave inconsistent local
state. On `credential_provisioning_recovery_required`, stop, preserve the
server registry, and arrange deliberate owner recovery without printing
tokens. Do not run concurrent provisioning or credential edits.
The script prints entries for this installation only: merge them with other devices
rather than overwriting a multi-device registry. Rotation can interrupt delivery
until server configuration is updated; it never deletes local pending events.

`GET /v1/projects` and `/v1/devices` require report scope. These registry lists are
bounded to 1000 entries. Cloud provisioning, secret uploads, production migrations,
deployment and an actual two-device run remain owner-operated release gates.

After authorization, use a separate Neon `_test` database with migrations applied:

```powershell
$env:ENVIRONMENT = 'test'
$env:ALLOW_NEON_CONFORMANCE = '1'
# Set DATABASE_URL locally; do not paste credentials into a report.
npm run test:neon
```

This test uses Neon HTTP and retains clearly synthetic identities in the isolated
test database. It checks commit/replay/conflict and never runs on a production DB.
It has not been run against Neon in this change.

## Pricing, expenses, repricing and budgets

DeepSeek scheduled API pricing has its own import, activation and billing-time
rules: see [DeepSeek scheduled pricing](deepseek-scheduled-pricing.md). Like
OpenAI imports below, nothing is seeded and an import never reprices existing
evaluations.

The checked-in `config/pricing.openai.2026-11-08.json` contains verified OpenAI
Standard text rates in USD per million tokens, sourced from
https://developers.openai.com/api/docs/pricing on November 8, 2026.
It covers `gpt-6-astra`, `gpt-6.1-sol`, `gpt-6.1-terra`, `gpt-6-luna` and
`gpt-5.3-codex`. Preview it with:

```powershell
uv run agentops pricing import ./config/pricing.openai.2026-11-08.json
```

The incremental `config/pricing.openai.2026-11-20.json` adds GPT-6.2 Sol and
GPT-6.2 Astra Standard short-context text rates, sourced from their official
model pages. Preview this import separately:

```powershell
uv run agentops pricing import ./config/pricing.openai.2026-11-20.json
```

The new rates apply from the recorded verification time. Earlier events remain
unpriced for these model IDs unless a separately verified historical interval
is imported. The GPT-6.2 prices are **reference rates only**, not authorization to price any
individual request. Migration `005_gpt62_pricing_safety.sql` deliberately leaves
GPT-6.2 events `unpriced` until an administrator has reviewed independent
provider request/billing evidence and attested that specific request's
`processing_tier=standard` and input count. The API does not infer processing
tier from model name, billing_mode, Codex hook, or the configured account.
The verified request must have at most **272,000 input tokens**. When a request
exceeds 272,000 input tokens, OpenAI's published long-context multiplier applies
to the **entire** request; this estimator does not support it yet and leaves
the amount `unpriced`, rather than incorrectly applying the short-context rate.
Fast, Batch, Ultrafast and other processing tiers remain unsupported.

**Operator-only attestation:** call `POST /v1/pricing/attest` using an
`admin:write` token and JSON with exactly these fields:
```json
{
  "schema_version": 1,
  "event_id": "<the already ingested event UUID>",
  "processing_tier": "standard",
  "verified_input_tokens": 12000,
  "verification_source": "operator_reviewed_provider_request",
  "evidence_sha256": "<64 lower-case hex characters>"
}
```
The `evidence_sha256` value must be a **real** SHA-256 of an independently
reviewed, suitably redacted provider-side request/billing record; do not hash a
fabricated placeholder and label it verified. This endpoint records an
**operator attestation**, not proof that the server independently authenticated
provider evidence. It accepts only an existing GPT-6.2 API-metered model-request
event whose recorded input count matches, enforces <=272K and Standard, and is
idempotent for byte-equivalent JSON payloads (conflicting evidence returns 409).
It never stores prompts, responses, API keys, or raw provider logs.

Attestation itself **never changes existing evaluations**. After collecting
valid evidence, explicitly run `agentops pricing reprice` for a bounded,
reviewed time window to append a new cost revision. Importing new rates alone
also never reprices. A pre-migration GPT-6.2 event already labeled `priced`
may remain in historical/current reports until the operator authorizes this
audited reprice; include such events in a deliberate repair window. Preserve
prior evaluations for audit and keep retry `operation_id` unchanged.
After repricing, verify that unverified/long-context events are `unpriced`,
attested Standard short-context events are `priced`, and usage totals have
not changed. Do not run this against production without explicit authorization.

Unknown or nonzero cache writes remain unknown. With
`equivalent_verified: false`, ChatGPT subscription events stay unpriced.
Pricing attestations are retained in the PostgreSQL backup/export inventory.

Pricing files are not automatically loaded. Import with `--no-dry-run` only into an
API whose usage matches Standard text pricing. The current import contract cannot
represent service tiers, long-context surcharges, cache writes, regional uplifts
or tool/media fees. These rates do not establish subscription equivalence:
`equivalent_verified` remains false. Unlisted model IDs and aliases remain unknown.
The validity interval starts at verification, not a guessed historical launch date.
Keep UUIDs unchanged for retries; future updates need new versions and
non-overlapping intervals. Import does not reprice existing evaluations.

```powershell
uv run agentops pricing import ./verified-prices.yaml
uv run agentops pricing import ./verified-prices.yaml --no-dry-run
uv run agentops expenses import ./expenses.json
uv run agentops expenses report --from 2026-11-01T00:00:00Z --to 2026-12-01T00:00:00Z
uv run agentops budget import ./budgets.yaml
uv run agentops budget status
uv run agentops quality
uv run agentops pricing reprice ./reprice-operation.json
```

Import bodies use `schema_version: 1` and an array named `prices`, `expenses` or
`budgets`. See the matching `schemas/*-import.v1.schema.json`. Unknown properties,
numeric JSON monetary amounts and arbitrary notes are rejected. Monetary values
are decimal strings, calculated in PostgreSQL NUMERIC. Source URLs cannot contain
credentials. Example prices are accepted only in `ENVIRONMENT=test`; verified
pricing still requires an operator to verify provenance and model applicability.

Imports are transactional and retry-safe by price UUID, expense identity
`external_id + source + account_alias`, or budget ID/version. Different payloads
under the same identity conflict. Budget changes require increasing versions.
Refund/credit amounts may be negative only with a matching original expense in
the same account/source/currency. Expenses are separate from token-based estimates;
currencies are never combined. Expense reporting groups by payment time.

Repricing uses `schemas/reprice-request.v1.schema.json`: stable `operation_id`,
RFC 3339 `from`/`to`, nullable `project_id`. Retries must keep the same operation ID
and request. It appends cost revisions without editing usage, atomically updates
the current view, and is capped at 366 days and 10,000 events per operation. Reports
use current evaluations. Previous evaluations remain in database backups.

Budgets evaluate the calendar month in their timezone. Estimates are USD; actual
expenses preserve currency. Project allocation of actual subscription expenses is
unsupported. An exceeded known amount is reported as exceeded; missing usage or
no known amount is incomplete. Notification thresholds are idempotent by budget
version/month/threshold. Evaluation happens on a budget status request, with no
cloud cron. Nothing blocks Codex or changes its model. Coverage concerns received
events only, never a claim that all native requests were captured.

## Backup and restore

```powershell
uv run agentops telemetry backup ./outbox-backup.db
uv run agentops export --output ./events.jsonl --from 2026-11-01T00:00:00Z --to 2026-12-01T00:00:00Z
npm run db:backup -- ./database.jsonl
```

Local backup uses the SQLite Backup API. It contains canonical events and local
queue state, not credentials, and refuses existing output files. JSONL event export
uses bounded pages, a fixed receipt cutoff and original event IDs, and prints a
SHA-256 checksum. It is a portable received-event export, not a transactionally
frozen snapshot across HTTP pages under concurrent ingestion.

`db:backup` reads DATABASE_URL explicitly and exports all application tables plus
migration checksums in one repeatable-read read-only transaction. It streams rows
and returns monetary decimals as strings. It includes no token registry or DB
connection string. This archive is for portability/inspection; automatic generic
JSONL restore is not provided. Use PostgreSQL's tested dump format for full restore:

```powershell
# Use libpq's supported local credential mechanism; do not put secrets in argv.
pg_dump --format=custom --file=agentops.dump --dbname=agentops
Get-FileHash agentops.dump -Algorithm SHA256
createdb agentops_restore_test
pg_restore --exit-on-error --dbname=agentops_restore_test agentops.dump
```

Restore into a new isolated database and verify counts, canonical event IDs,
migration checksums and decimal values before directing a client to it. Do not
overwrite a valued database or reset production. Event replay through the existing
ingestion contract retains IDs and deduplicates; use the bound device token for
each device. Full dumps include price/evaluation history, ledger, budgets and
notifications. Database backups are not cluster-role backups or HA/PITR.

An opt-in load check (`npm run test:performance`) requires `ENVIRONMENT=test`,
`ALLOW_PERFORMANCE_TEST=1` and a local database ending in `_perf_test`. It resets
only that dedicated database's test fixtures, ingests 100,000 synthetic requests
and verifies the PostgreSQL report. It is not a cloud performance promise.
