# DeepSeek scheduled API pricing (production)

Migration `007_deepseek_scheduled_pricing.sql` prices DeepSeek API usage from
versioned, administrator-imported rate catalogs. It seeds no prices and makes
no provider calls. The result is a token-only **`api_estimate`** in USD, not
a provider invoice. The current-month private snapshot dashboard reads its
costs with `metric=api_estimate` and labels them "Chi phí API ước tính"; live
API-equivalent dashboards remain on `api_equivalent`. The two metrics are never
combined in one amount.

## Deployed state (2026-12-21)

The owner confirmed token-billed API usage and authorized rollout. Production
has migrations 001-008 (008 grants the runtime role INSERT on
`reprice_operations` for the existing reprice endpoint), the checked-in
catalog is imported and both versions are active, and the workspace manifest
is `api_metered`. Append-only project declarations cover the two project IDs
that held legacy `unknown` DeepSeek events; an explicit bounded reprice was
run. See [validation evidence](validation.md#production-rollout-applied-2026-12-21).
The current-month snapshot dashboard now requests `metric=api_estimate` for its
cost section, so the activated DeepSeek rates are displayed as an API estimate.
The Cloudflare/live worker dashboards remain API-equivalent-only, and the
production API/CLI can still read either metric separately.

## What is priced

Only `model.request.finished`, `model_provider=deepseek` events with
`billing_mode=api_metered` (or legacy `unknown` covered by an explicit project
declaration) for the models in a catalog (`deepseek-flash`, the accepted
legacy aliases `deepseek-v4-flash` / `deepseek-v4-flash-vision-exp`, and
`deepseek-v4-pro`). Usage must be `attempt_delta`, reported or derived, with
known input, cached and output counts, an explicit zero cache-write count, and
reasoning no greater than output when present. Anything else stays unknown
(`insufficient_usage` / `unpriced`), never zero.

The token formula uses PostgreSQL `NUMERIC(38,12)`:

    ((input - cached) * cache_miss + cached * cache_hit + output * output) / 1,000,000

Reasoning is already a subset of output and is never billed twice.

## Billing time and band selection

The tariff band is selected in Asia/Shanghai time. Weekdays 09:00-12:00 and
14:00-18:00 are peak; weekends, Chinese public holidays listed in the imported
calendar, and all other hours are off-peak. Boundaries are half-open.

The evaluator chooses the tariff timestamp in this order:

1. An existing `deepseek_billing_attestations` row for the event
   (`operator_reviewed_provider_billing_time`). This is authoritative.
2. Otherwise, an event whose canonical `time_source` is `provider` uses its
   `occurred_at` as a **tariff-time proxy** (DeepSeek Harness log imports set
   this). The assumption records `billing_time_basis=provider_event_timestamp`.
3. Otherwise the event stays `unpriced` with `billing_time_not_verified`.
   Capture-clock events need an operator attestation.

The provider pricing page does not say which server-side instant controls a
request that crosses a boundary. A provider-event-timestamp estimate can
therefore differ from an invoice near a boundary; an operator-reviewed
attestation is the only way to override that attribution.

## Rate versions and activation

Catalogs use `schemas/deepseek-scheduled-pricing-import.v1.schema.json` and
are stored in the existing immutable DeepSeek evidence tables. The import
function is `import_deepseek_scheduled_pricing(jsonb)` (admin SQL/API only).
It does not activate anything. A version is usable only after an explicit,
append-only action in `deepseek_price_activation_actions`:

    action: activate | revoke
    version_id: <rate version>
    action_id: <new UUID, used for exact idempotent retry>
    review_sha256: <digest of the operator's review record>

The latest action for the version is authoritative. Activation never
backfills. Revocation appends unpriced revisions for every currently priced
event of that version in the same transaction, so reports and budgets stop
using it immediately without waiting for a job. Re-activation is another
explicit action; previously unpriced events still need a new explicit reprice.
The rate validity ranges already prevent model aliases from overlapping.

Only an event's `occurred_at` band is used for the event's report period;
reports and budgets keep their existing event-occurrence periods.

## Operator sequence

The checked-in catalog is
`config/deepseek-pricing-import.2026-12-21.json`; its evidence snapshot is
`docs/deepseek-pricing-evidence-2026-12-21.md`. The catalog records the
2026-12-05 observation cutoff, the USD rates re-read on 2026-12-21, and a
validity ending at 2027-01-01 00:00 Asia/Shanghai. Nothing is imported
automatically.

1. Import the reviewed catalog with an admin credential:

   ```powershell
   uv run agentops pricing import-deepseek .\config\deepseek-pricing-import.2026-12-21.json --no-dry-run
   ```

   The same operation is available to the API as
   `POST /v1/pricing/deepseek/import` and directly as
   `SELECT import_deepseek_scheduled_pricing($1::jsonb)`.

2. Activate each reviewed version with a new action JSON file (one action per
   version). Use a real SHA-256 of your review record; the digest is an audit
   reference, not a substitute for reviewing the rates:

   ```json
   {
     "schema_version": 1,
     "action_id": "<new lowercase UUID>",
     "version_id": "deepseek-flash-2026-12-05",
     "action": "activate",
     "review_sha256": "<64 lowercase hex characters>"
   }
   ```

   ```powershell
   uv run agentops pricing set-deepseek-status .\activate-flash.json --no-dry-run
   ```

   `deepseek-v4-pro-2026-12-05` is a separate version and needs its own
   activation action. The API route is `POST /v1/pricing/deepseek/status`;
   the SQL function is `set_deepseek_rate_version_status(jsonb)`. Activation
   affects new evaluations only.

3. To price already-ingested events, run an explicit, bounded reprice with a
   new `operation_id` and the desired UTC window (the existing 10,000-event /
   366-day bounds apply):

   ```json
   {
     "schema_version": 1,
     "operation_id": "<new lowercase UUID>",
     "from": "2026-12-01T00:00:00Z",
     "to": "2027-01-01T00:00:00Z",
     "project_id": null
   }
   ```

   ```powershell
   uv run agentops pricing reprice .\reprice-deepseek.json --no-dry-run
   ```

   Retrying the same request with the same `operation_id` is idempotent and
   never appends duplicate revisions. To revoke a version use the same status
   command with `action: revoke` and a new action UUID. To read priced rows:
   `GET /v1/costs?...&metric=api_estimate` or the CLI cost report with
   `agentops cost --metric api-estimate --from ... --to ...`.

## Billing-mode prerequisite

`billing_mode` comes from the registered project manifest at import/capture
time. A manifest value of `unknown` means its DeepSeek Harness imports are not
eligible for this or any cost evaluation. Declaring the correct value
(`api_metered` for API-balance usage) is a separate operator decision and is
not inferred from a provider route or model name. On 2026-12-21 the agent-ops
workspace manifest was changed from `unknown` to `api_metered` after the
operator confirmed token-billed API usage. Set it before new imports/capture;
changing it does not rewrite events that already carry `unknown`.

For already-captured `unknown` DeepSeek usage, an administrator can record an
append-only project declaration through
`declare_deepseek_billing_mode(jsonb)` (schema
`schemas/deepseek-billing-mode-declaration.v1.schema.json`, API
`POST /v1/pricing/deepseek/declare-billing`, CLI
`agentops pricing declare-deepseek-billing <file> --no-dry-run`). The request
names a `project_id`, `billing_mode: "api_metered"`, a bounded
`effective_from`/`effective_to` window (or `effective_to: null`), a new
`declaration_id` and a `review_sha256`. The original envelope remains
immutable and keeps `unknown`; the evaluator uses the latest matching
declaration and records `billing_mode_basis=project_declaration` plus the
declaration id. It does not change existing evaluations: run an explicit
reprice afterwards. Other projects, and events outside the declared window,
stay `not_applicable`.

## Provenance and failure behavior

Priced revisions keep `price_id=NULL`, `calculator_version='deepseek-scheduled-v1'`,
`metric='api_estimate'`, `currency='USD'`, and an
`assumptions.deepseek` object with the rate version/import/schedule/calendar
IDs, evidence digests, band, effective rates, billing timestamp, and
`billing_time_basis`. Unknown reasons are machine-readable:
`billing_time_not_verified`, `no_unique_price_version`, `rate_not_active`,
`calendar_not_covered`, `unknown_model`, `usage_not_attempt_delta`,
`missing_or_unsupported_token_breakdown`, or `invalid_catalog`.

Unsupported modes/models do not affect other providers. The existing GPT-6.2
safety attestation and generic OpenAI pricing path are unchanged; the generic
`price_versions` table still rejects DeepSeek flat rates. Nothing here changes
expense records or invents an invoice. The catalog is a reviewed public-price
snapshot; provider-side evidence for a particular request remains the job of
the existing operator attestation function.

Migration 007 also conditionally grants the known restricted runtime role
`agentops_api` the SELECT/INSERT privileges its trigger, import and activation
paths need on the DeepSeek evidence tables (and leaves the existing PUBLIC
function-EXECUTE convention in place for the renamed ingest/reprice routines
and new functions). The disposable PostgreSQL test suite creates that role and
exercises import, activation and priced ingestion as the restricted runtime
login. No production grant or credential change was made by this change.
