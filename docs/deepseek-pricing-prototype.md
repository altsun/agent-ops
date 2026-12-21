# DeepSeek scheduled pricing preview

> 2026-12-21: production scheduled pricing is implemented separately by
> migration 007; see [DeepSeek scheduled pricing](deepseek-scheduled-pricing.md).
> The preview and its 2026-12-05 catalog remain an offline experiment.

Status: offline prototype, not enabled for production. Base inspected:
`altsun/agent-ops@a51b690fd9e0687c8531695ec486e222e8b74952`, after PR #14.
No existing migrations, ingestion, reports, capture, or OpenAI policy are changed.

## Verified sources (2026-12-05)

- [Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing/): USD per
  million tokens, two daily peak windows, weekends and Chinese public holidays
  off-peak; legacy Flash API identifiers route to the current Flash model.
- [Change Log](https://api-docs.deepseek.com/updates/): V4 Pro was retained with
  separate rates after September 14, reversing the earlier retirement notice.
  Flash pricing announcement effective September 10 at 04:00 UTC; the August 16
  V4 pricing announcement was effective 16:00 UTC. These do not establish the
  effective date of the later holiday exception or every intervening rate.
- [Chinese pricing](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/):
  Beijing local time 09:00–12:00 and 14:00–18:00 weekdays except public holidays.
- [Responses API](https://api-docs.deepseek.com/guides/responses_api/): cached
  tokens are a subset of input; reasoning tokens are a subset of output.
- [2026 State Council holiday notice](https://en.bjhd.gov.cn/workinginhaidian/supportingservices/publicholidays/202512/t20251211_4797062.shtml):
  published holiday periods and adjusted workdays. Preview treats the entire
  published periods as holidays, and all Saturdays/Sundays as off-peak even
  when designated makeup workdays. Before enabling historical pricing, confirm
  the provider's exact treatment of adjusted weekday leave; it is not separately
  confirmed by the provider in the pricing table.

| Model | Band | Cache hit | Cache miss | Output |
|---|---|---:|---:|---:|
| Flash | peak | .006 | .30 | 1.20 |
| Flash | off-peak | .003 | .15 | .60 |
| V4 Pro | peak | .044 | 1.32 | 3.96 |
| V4 Pro | off-peak | .022 | .66 | 1.98 |

## Contract and scope

`config/pricing.deepseek.prototype.2026-12-05.json` is a deliberately incompatible,
preview-only catalog (not a v1 price import). The rates are the observed rates;
`effective_from` is a conservative observation cutoff at 2026-12-05 01:36 UTC,
not a claim of the official historical effective date. `effective_to` is an
exclusive preview/review cutoff at 2027-01-01 00:00 Beijing time, not a promise
that the provider's rates remain unchanged until then. No earlier or later
usage may be priced by this snapshot. A verified new snapshot is required for
production use or extensions. The historical holiday tests use synthetic rate
intervals, not historical price assertions. No 2027 calendar is assumed.

`db/prototypes/deepseek_pricing.sql` exposes a session-local PostgreSQL function:

```
pg_temp.deepseek_pricing_preview(event_json, trusted_evidence_json, catalog_json)
```

It is outside `db/migrations`, and all its objects are temporary. Use only
reviewed catalog data and operator-reviewed evidence from an independent source;
these parameters are NOT an authentication or attestation storage mechanism.
Evidence has `event_id`, `model_provider`, `model`, `source` equal to
`operator_reviewed_provider_billing_time`, and `billing_timestamp` with a
known offset. The provider docs do not establish whether start, completion, or
another instant controls requests crossing a pricing boundary. Do not substitute
`occurred_at`, `captured_at`, or even an arbitrary provider response timestamp.
If actual billing-time attribution cannot be established, keep the event unpriced.

Only exact provider/model pairs and `api_metered` attempt-delta usage can be
priced. Input/cache/output counts must be present and valid. Existing conservative
cache-write gate is preserved (explicit zero required). DeepSeek context caching
is automatic, and the published rates have no separate cache-write tier; however,
missing cache-write telemetry must not be converted to zero in the generic hook.
An adapter backed by provider evidence can normalize that separately in a later PR.

The amount is `(input - cached)*miss + cached*hit + output*output_rate`, scaled
by 0.000001, stored as PostgreSQL `NUMERIC(38,12)`. Do not add reasoning again.
The result is a token-only `api_estimate`, not an invoice or subscription equivalent.
As of Nov 18 at 12:00 Beijing time, model-triggered server-side web search/fetch
is charged through model tokens, but standalone tools and other separately billed
APIs are outside scope. Missing or conflicting data yields null, not zero.
Return metadata includes the version, calendar and band for later audit.

`scripts/deepseek_pricing_preview.py` is a pure offline Decimal reference oracle,
not a production cost calculator. It is not imported by agentops. Run:

```
python -m pytest -q tests/test_deepseek_pricing_prototype.py
```

The PostgreSQL parity test creates a fresh temporary cluster with TCP disabled,
uses only its unique Unix socket, and ignores DATABASE_URL and PG environment
variables. It checks all synthetic vectors in UTC, Asia/Ho_Chi_Minh and
America/Los_Angeles server timezones. Requires local initdb, pg_ctl, psql and a
non-root POSIX user. It skips otherwise. Do not replace it with a production URL.

## Integration gates (not implemented by this preview)

1. Review provider billing-time attribution, holiday interpretation and cache
   breakdown against trusted provider evidence; do not call paid API for tests.
2. Add versioned schedule/calendar tables and import schema with uniqueness,
   non-overlapping half-open ranges, append-only provenance and an admin-only
   attestation bound to immutable events. Do not import as flat prices.
3. Extract a common PostgreSQL evaluation routine for ingest and reprice;
   explicitly block DeepSeek from generic flat-rate fallback. Preserve GPT-6.2
   attestation checks, idempotent events, transactional reprice revisions,
   report completeness and all existing historical migration checksums.
4. Add disposable PostgreSQL integration tests through the actual ingest,
   reprice, report and budget paths, including missing evidence, overlapping
   versions, price provenance, duplicate events, retry and rollback. Require
   full suite/CI success before activation. Keep pricing unpriced until then.

## Validation recorded in this environment

89 reference-vector tests passed; PostgreSQL parity skipped (no binaries).
No full repository checkout, Ruff/mypy, or full repository suite was run.
No production connection, inference call, remote workflow, push or merge.
