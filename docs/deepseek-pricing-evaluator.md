# DeepSeek shared pricing evaluator (stage 3, offline experiment)

> 2026-12-21: see [DeepSeek scheduled pricing](deepseek-scheduled-pricing.md)
> for the production implementation in migration 007. This document describes
> the earlier offline experiment, which remains on migrations 001-006.

Base reviewed: `0ac4fd844a376a7d0a8fada5cb881127aec06f89`, PR #17,
following PR #16 (`dec2954e03e518bb1ec418b3ae49ab7362dda20c`).
See [prototype](deepseek-pricing-prototype.md) and
[immutable evidence storage](deepseek-pricing-storage.md). No production
activation is authorized. Provider billing-time attribution, holiday semantics,
and token breakdown still require independent evidence. A syntactically valid
SHA-256, a URL, an operator name or green tests do not establish those facts.

## Scope and integration

The new SQL is under `db/prototypes`, not `db/migrations`. Migrations 001–006,
existing routes, backup CLI, production configuration and catalog are unchanged.
`scripts/build_deepseek_evaluator.py` assembles a transactional SQL script by
reusing the PR #16 preview implementation, changing only its temporary namespace
and lifetime. The script prints SQL; it does not connect to any database. The
experiment refuses installation unless the database is a fresh `postgres`
database with no telemetry or catalog imports, the login is `preview`, and the
cluster accepts only local Unix-socket connections (TCP disabled). These checks
are tripwires, not a security boundary; never install on a real database.

The experiment wraps the actual ingest and reprice functions from migration 005
rather than replacing their deduplication, session handling or event transaction
logic. Both paths append cost evaluations through a single DeepSeek-specific
BEFORE INSERT trigger. The trigger calls the same preview evaluator with
trusted, immutable storage inputs and the current synthetic decisions. There
is no flat-rate fallback; `price_id` remains NULL for scheduled rates. A new
ingested event cannot already have a stage 2 attestation, so even with a rate
activated its initial evaluation must be unpriced. An explicit reprice is needed
after the independent evidence is recorded. Non-DeepSeek estimates retain the
legacy evaluator, including the GPT-6.2 gate. The preview still requires valid
attempt-delta counters and explicit zero cache writes, and never bills reasoning
tokens twice. Beijing boundaries are half-open; billing time is independent of
`occurred_at`. Reports/budgets retain their existing event occurrence periods.

## Decisions and transitions

The private `deepseek_offline.decisions` ledger is append-only and references
immutable PR #17 rate versions or billing attestations. Each request includes:
`schema_version: 1`, `scope: synthetic_offline_only`, a unique `action_id` UUID,
`previous_action_id` (null initially), exactly one of `version_id` or `event_id`
(the other null), `action`, `review_sha256`, and `evidence`. Calls are made via
`deepseek_offline.apply_decision(jsonb)` inside the disposable DB only. A repeated
identical action ID is idempotent, even after a later revocation; a different
payload or stale predecessor fails. All digests in tests are fabricated.

| Action | Rate version | Event evidence |
|---|---|---|
| `activate` | Review references for billing rule, calendar rule and token rule | Requires original stage 2 attestation, matching exact billing timestamp and billing evidence hash, plus independent token evidence hash |
| `correct` | Six replacement decimal rates, same version/range/models/calendar; new review references | Replacement known-offset billing time, billing evidence hash and token evidence hash |
| `revoke` | Terminal; evidence null, review hash required | Terminal; evidence null, review hash required |

The rate `evidence` object contains `billing_rule_sha256`,
`calendar_rule_sha256`, `token_rule_sha256`; corrections also require `peak` and
`off_peak` each with `cache_hit`, `cache_miss`, `output` decimal strings.
`review_sha256` on a rate correction identifies the independent reviewed rate
correction evidence and rationale. Event `evidence` contains
`billing_timestamp`, `billing_evidence_sha256`, `token_evidence_sha256`.
The original attestation is never changed. This exercise does not correct raw
telemetry counters, calendar rules, rate validity ranges or model aliases.
Those corrections require a new reviewed contract; revoke affected decisions
and keep costs unknown. In particular, migration 006 prohibits overlapping
model ranges, so importing an overlapping replacement is not a workaround.

## Revision, concurrency and reporting invariants

- Both independent approvals must be current before pricing. Activation never
  backfills or changes existing revisions. Reprice is explicit and idempotent.
- Correct/revoke appends a new revision for each currently priced affected event
  in the same transaction as the decision. The shared evaluator recalculates or
  returns null. Previously unpriced events require an explicit reprice. Old
  amounts, original evidence, review hashes and revision history are retained.
- A global transaction advisory lock serializes supported ingest, reprice and
  decision entry points, before the existing event/admin locks. The experiment
  requires READ COMMITTED so evaluation after a lock sees the committed decision.
  Stage 2 evidence imports remain immutable. Direct owner writes or direct
  calls of renamed legacy functions are unsupported; a trusted DBA can always
  change DDL or grants. No SECURITY DEFINER or grants are added.
- Each decision has a maximum of 10,000 impacted current priced events. A scope
  larger than this fails atomically, with no partial revocation. This is only
  a bounded experiment; a production design needs a reviewed scale strategy
  that can invalidate large revoked scopes before reports continue using them.
- An exception during revision insertion rolls back the decision too. Use
  distinct operation UUIDs across reprices and decisions; collisions with an
  existing cost calculation run roll back. The ledger and all offline cost
  revisions reject UPDATE/DELETE and nonempty TRUNCATE.
- Provenance in `cost_evaluations.assumptions.deepseek` includes evaluator
  outcome/reason, immutable import/version/calendar/schedule and rule IDs,
  billing timestamp, base and current evidence digests, event/rate action IDs,
  review references, and the applicable band for priced results. `calculator_version`
  identifies this implementation. Decimal math is exactly the shared preview's
  NUMERIC(38,12); `api_estimate` is token-only, not an invoice.
- The existing `current_cost_evaluations` view selects the latest revision, so
  report and budget totals cannot double-count previous revisions. Unknowns
  remain NULL and are counted as missing. Budget notifications are historical
  threshold observations: they are not deleted/retracted when a correction or
  revocation lowers cost. Budget/report statements already in flight may have
  observed the preceding committed state; subsequent statements see the new
  revision. No actual notification or external request is sent in these tests.

## Offline verification

From a complete checkout at the reviewed base, use the existing test tooling:

```sh
python -m pytest -q tests/test_deepseek_pricing_evaluator.py
```

The PostgreSQL tests create their own disposable Unix-socket cluster, ignore
DATABASE_URL and PG environment variables, apply actual migrations 001–006 and
the experimental SQL. They exercise ingest, exact and conflicting replays,
missing and mismatched evidence, malformed rate correction, atomic rollback,
explicit reprice, rate/event correction and revocation, reprice/revoke races,
immutable history, the SQL from the real TypeScript cost report, the real
`budget_status` function, Beijing window edges, weekends/holidays, validity
cutoffs, server timezone independence and the existing GPT-6.2 safety gate.
The report SQL is executed directly, not the HTTP handler; TypeScript API and
CLI end-to-end integration remain unverified. The synthetic expanded rate
periods in the holiday test are not historical price assertions.

Recorded in the patch-authoring environment: two Python builder/static contract
tests passed; two PostgreSQL integration tests skipped because local server
binaries and a non-root runner were unavailable. Full checkout was unavailable
(network DNS blocked); no full suite, Ruff, mypy, actual SQL execution or API
integration was performed. A successful static check is not a database test.
No production migration, paid API request, remote workflow, push or merge.

Before a production migration can even be proposed, require independent
provider evidence and reviewed authorization, successful local PostgreSQL and
full CI, privilege design for the actual API/DB roles, migration/checksum and
backup/restore coverage for the new ledger, large-scope revocation semantics,
notification/reconciliation policy and an explicit activation review. Stage 3
remains outside production migrations; storing evidence alone still cannot
price DeepSeek in production.
