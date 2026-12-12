# DeepSeek Stage 4B: scalable invalidation and resumable reprice (offline)

Reviewed base: `12224f2d7a375ad62f8079fed970cf7572be4215` (PR #19 merged,
followed by #20). This is an optional extension to the [Stage 3 evaluator](deepseek-pricing-evaluator.md),
not a production migration, authorization, API route, scheduler, or billing integration.
Migrations 001–006 and the PR #16 arithmetic/catalog and PR #17 evidence contracts
are unchanged. The Stage 3 installer retains its existing behavior by default.

## Invariants

1. The latest committed event decision and rate-version decision both must be
   non-revoked and match the exact decision IDs in the latest priced revision.
   Missing/malformed provenance fails closed. Non-DeepSeek and non-priced rows
   retain their existing semantics, including GPT-6.2 safety checks.
2. Correction or revocation inserts an immutable decision and a durable job in
   one transaction. It does not scan/write each affected event in that transaction.
   An indexed upper UUID bound freezes the job's candidate horizon. Activation
   still creates no job and never implicitly backfills previously unpriced usage.
3. `current_cost_evaluations` masks an invalid latest priced revision as unpriced
   (amount, currency and price ID are NULL). The nested live estimate is masked
   too, with reason `decision_changed_pending_reprice`. The raw cost revision
   and its provenance remain immutable. There is no fallback to older revisions.
   The existing report query and `budget_status` consume this view unchanged.
4. After a decision commit, a newly started report/budget statement cannot count
   the stale price, even if no worker ever runs. An already-running statement may
   have the previous MVCC snapshot. Historical budget notifications are not
   retracted, and raw-ledger readers are history readers, not live-cost readers.
5. Every successful batch appends revisions using the existing evaluator trigger,
   with the **latest** decisions (not the queued historical decision). A worker
   cannot restore a revoked rate/event. It records job and batch IDs in assumptions.
   Reprice, ingest, decisions and workers share the Stage 3 READ COMMITTED gate
   lock, acquired before event locks. The design favors correctness over throughput.
6. Batch cursor, revision writes and immutable batch acknowledgement commit or
   roll back together. Exact `(action_id, request_id, batch_size)` replay returns
   the original batch result plus `duplicate: true`, not the latest job state.
   Reusing a request ID with another job or size fails. A new request ID is needed
   for a new batch. The worker generates a separate calculation run UUID.

## Contract and implementation

The Stage 3 SQL refactor extracts only its validated commit step into private
`commit_decision`; the existing Stage 3 implementation remains the default.
The optional Stage 4B script replaces that step and the current-cost view, in the
same atomic install transaction. It reuses all Stage 3 validation, transition,
predecessor, replay, storage and evaluator code. The original preview SQL is not
rewritten except for the existing Stage 3 namespace/lifetime assembly.

- `deepseek_offline.reprice_jobs`: one per correction/revocation action UUID;
  upper bound `through_event_id`, exclusive cursor `after_event_id`, scanned and
  revised counts, completion timestamp. No per-event enqueue or row count needed
  to invalidate. Queue deletion/truncation is blocked; progress is mutable only
  by the trusted offline operator. The decision FK is authoritative.
- `deepseek_offline.reprice_batches`: append-only request and result history,
  with recorded principal/time. Replayed responses report their original cursor.
- `deepseek_offline.advance_job(action_id, request_id, batch_size DEFAULT 500)`:
  processes at most 1,000 candidate event IDs per tick (1–1,000 allowed). A rate
  job keyset-scans DeepSeek events up to the frozen high key; event jobs scan the
  exact event only. It checks the latest raw cost revision; only stale **priced**
  revisions within the queued scope are appended. Previously unpriced rows still
  need explicit reprice. An exact-full final batch needs one further tick to
  mark completion. No polling process, scheduled workflow or notification is
  introduced. Stage 4B `apply_decision` returns `affected: 0` because it performs
  no synchronous revision writes; use the job counters for actual batch progress.
- An event inserted after the decision (even below the cursor) cannot carry a
  newly stale price because ingest/reprice takes the same gate and uses the
  latest decisions. Later overlapping correction/revoke jobs either process a
  stale row with the latest decision or skip it if another operation resolved it.
  Corrupt historical priced provenance is masked; if it cannot be associated
  with a rate job it may require explicit reprice for reconciliation.

The guard requires a fresh socket-only local cluster, database `postgres`, login
`preview`, no telemetry/catalog/decisions, and the Stage 3 commit function. It is
only a tripwire; never use it to justify connecting to a real database. All new
functions/tables remain private to the trusted offline database owner, invoker
security only. Calling the private commit step directly, writing queue tables,
using renamed legacy entry points or bypassing triggers is unsupported. The
real role/grant design, direct-reader audit and backup/restore are Stage 4C.

## Verification

Build commands print SQL only and never connect to PostgreSQL:

```sh
python scripts/build_deepseek_evaluator.py --stage4b > stage4b-preview.sql
python -m pytest -q tests/test_deepseek_pricing_evaluator.py tests/test_deepseek_stage4b.py
```

Tests start a fresh Unix-socket PostgreSQL cluster, ignore database environment
variables, use actual migrations 001–006, and install the assembled Stage 4B SQL.
The lifecycle test uses real ingest, reprice, report SQL and budget function,
checks missing evidence, immediate correction masking, event/rate correction,
transaction rollback and injected late failure, immutable history, lost ACK,
real PostgreSQL restart, concurrent jobs/reprice/revocation, no resurrection,
late arrival, and unchanged OpenAI GPT-6.2 safety. The load test defaults to
10,001 actual synthetic events (exceeding the former hard cap). It uses actual
ingest/attestation/activation and appends initial priced revisions through the
shared trigger; this intentionally avoids the separate legacy 10,000-event
explicit reprice cap, which is not changed here. It tests immediate report and
budget invalidation, multiple workers with an identical request and full queue
drain. The 100,000-event stress run is opt-in on POSIX:

```sh
AGENTOPS_STAGE4B_LOAD_EVENTS=100000 python -m pytest -q \
  tests/test_deepseek_stage4b.py::test_postgresql_revoke_over_legacy_cap
```

Local patch authoring: Git blob hashes of the original Stage 3 SQL, builder and
PR #16 preview were verified against the reviewed base. The installer/static
CLI tests passed (2 passed). Both real PostgreSQL tests skipped because the
sandbox lacks server tools and runs as root. No full clone (GitHub DNS blocked),
full suite, Ruff/mypy, PostgreSQL execution, load measurements or 100k run was
possible here. This is not a claim that the SQL or load tests pass. Require a
successful disposable PostgreSQL run, including the 100k test, before treating
Stage 4B as verified; measure query plans, read latency and gate lock time under
load. The global gate serializes workers, and the view adds two indexed decision
lookups per DeepSeek priced event. A higher-throughput design is not proven.

## Remaining Stage 4 gates

- 4A: collect independent provider evidence for request billing timestamp
  attribution, adjusted holiday/workday rules, cache-write/usage normalization,
  model aliases and effective rate boundaries. Do not extend the preview's
  Beijing 2027-01-01 cutoff or treat synthetic review digests as verification.
- 4C: real least-privilege roles, independent reviewer/operator separation,
  raw-ledger consumer audit, provenance and queue backup/restore, notification
  reconciliation policy, and trusted-admin threat model.
- 4D: migration/checksum review and rollback, disabled-by-default production
  integration, isolated shadow ledger, activation review and kill switch.
  No production pricing can be authorized by this experiment or green tests.

No paid API, production database access, remote workflow, push, merge or deploy
is needed or authorized by this patch. Keep DeepSeek production usage unpriced.

## Load measurement companion

[Run the opt-in benchmark and review its evidence](deepseek-stage4b-load-verification.md).
The harness runs the original stress test and an instrumented disposable cluster;
it is not added to normal CI. CI run [47608453176](https://github.com/altsun/agent-ops/actions/runs/47608453176)
passed on the original PR head `e49d7471a0da01bc397a35ff4fbc5188eaccf5aa`:
Ubuntu reported 387 passed, 2 deselected, including all four Stage 4B tests.
Windows client and API/database jobs also passed. The load test used its default
10,001 events. The 100,000-event run and actual performance review remain open
merge gates; CI evidence for the original head does not establish results for a
later head. Production remains unpriced.
