# Stage 4B offline load verification

Use the committed harness on a clean disposable checkout. It performs no Git network operations.

## Run

Prerequisites: clean disposable checkout at the reviewed commit, a non-root POSIX user, `initdb`, `pg_ctl`, `psql`, and the repository's Python >=3.12 / pytest environment installed using its lockfile. Never supply a production DSN. The fixture starts a fresh Unix-socket cluster per test, strips PG* and DATABASE_URL, runs migrations 001-006 and installs Stage 4B only there. The runner rejects missing binaries, root, a HEAD different from the explicitly supplied full SHA, tracked/untracked checkout modifications, and an existing output directory. It rejects skips as failures to verify.

Run the committed script from the checkout. Set `REVIEWED_SHA` to the exact full commit SHA under review (not an older PR head). The output directories must be new and outside the checkout:

```sh
uv run --locked --offline python scripts/stage4b_load_probe.py \
  --repo . --expected-head "$REVIEWED_SHA" --events 10001 --samples 20 --output /tmp/stage4b-10001
uv run --locked --offline python scripts/stage4b_load_probe.py \
  --repo . --expected-head "$REVIEWED_SHA" --events 100000 --samples 20 --output /tmp/stage4b-100000
```

If the locked environment is already installed, its Python executable can be used directly instead of uv. Default: run the exact existing PR load test with `AGENTOPS_STAGE4B_LOAD_EVENTS` set, followed by a separate measured test on another disposable cluster. `--probe-only` avoids the duplicate workload but cannot establish that the original 100k test passed. No workflow dispatch, push, merge, deployment, paid API, or production access is performed.

## Outputs

- `run.json`: reviewed commit, workload, runtime, individual pytest results, verification status. `verified` requires both requested tests to pass without skips and the measured scenario to complete. `original_100k_verified` additionally requires the 100k original test.
- `pytest.log`, `junit.xml`: actual test evidence.
- `metrics.json`: synthetic seed throughput; read latency samples (each includes local psql process/connection and result parsing); before/after revocation and final-drain phases; decision gate timing; per-batch gate wait, conservative lock-hold bound including wait, acquired-to-commit hold estimate, and wall time; drain throughput; forced contention; rollback / late failure; PostgreSQL restart and exact lost-ACK replay. `complete` stays false on failure. Normal drain throughput excludes the artificial contention and restart; includes local client and metric recording overhead.
- `*-plan.json`: `EXPLAIN (ANALYZE, BUFFERS, SETTINGS, FORMAT JSON)` for actual prepared report, budget function and its parameterized underlying aggregate, view, horizon, keyset, latest cost and decisions. The budget-function plan alone does not expose nested PL/pgSQL SPI statements; the extracted aggregate plan is a supplementary diagnostic. If contrib `auto_explain` is available, `*-budget-nested.log` contains nested execution plans >=50 ms (capped at 8 MiB); absence of a logged plan does not mean zero work. The extra EXPLAIN budget execution is rolled back.
- `budget-function.sql`: actual function definition from the synthetic cluster.

## Review criteria

Require exactly 100,000 events in the original test and measured scenario; no skips; no stale live priced result after revoke; report and budget known amount NULL and missing 100,000; original priced history unchanged; exact single advancement under duplicate requests; rollback and injected ledger failure leave revisions/checkpoint/batches unchanged; restart preserves progress; drain revises all events exactly once (300,000 total cost revisions); no resurrection, correct replay, and zero work after completion. Review existing CI and concurrency semantics separately.

Compare both workloads on identical hardware, PostgreSQL version/configuration, and sample count. Review actual rows, loops, buffers, temp spills, index usage on selective keyset/horizon/decision lookups; a full-scope report scan is not automatically an error. Measure the three read phases independently. Separate artificial contention from real batch hold time. `gate_hold_bound_incl_wait_ms` spans the timestamp before the explicit lock request through post-COMMIT, so it conservatively bounds lock hold and includes lock wait; it is not the exact hold interval. `gate_hold_estimate_ms` spans the post-acquisition timestamp through post-COMMIT and can undercount hold when the backend is descheduled before that sample. `wall_ms` is the separate client wall time used with drain throughput. The fixture tests graceful restart (not host power-loss or distributed recovery). The workload is synthetic homogeneous Flash, not a forecast for production mix. p95 uses nearest-rank; with 20 samples it remains noisy. No agreed product SLO was supplied, so numbers require review rather than an invented pass threshold. If results are missing, skipped, or unexpectedly slow, do not mark the merge gate as satisfied.

Stage 4A/C/D remain separate; production DeepSeek remains unpriced. Green benchmark results cannot authorize production pricing.

## Executed verification (2026-12-14)

Measured source revision: `c557670efe6e177dfabad89ddb9f8e6d9e5e8372`, the merge
of the PR branch with `main` at `98d8ae5ecb0cf65031fb1728d47c8881e32991f8`.
These measurements predate the harness timing correction: the recorded gate
hold values are acquired-to-commit estimates, not the conservative
`gate_hold_bound_incl_wait_ms` including lock wait. No new benchmark numbers
are claimed for the corrected harness here.

The clean checkout was mounted read-only into an ephemeral Debian 12 Linux
container and run as non-root uid 997 with Python 3.12.16, pytest 9.2.0, and
PostgreSQL 17.12. The disposable cluster used `shared_buffers=128MB`,
`work_mem=4MB`, `fsync=on`, `synchronous_commit=on`, a Unix socket only,
database `postgres`, and login `preview`. Each test created a fresh cluster under
`/tmp`, stripped `PG*` and `DATABASE_URL`, loaded migrations 001–006, and
installed the assembled Stage 4B SQL. The runner used `--samples 20`; the original
stress test ran first, followed by the instrumented probe on a separate cluster.
No production access, paid API, workflow dispatch, PR merge, or deployment was
used.

| Events | Original stress test | Instrumented probe | `verified` | `original_100k_verified` | `complete` |
|---:|---|---|---:|---:|---:|
| 10,001 | passed, 16.065 s | passed, 42.033 s | true | false (expected) | true |
| 100,000 | passed, 150.961 s | passed, 345.519 s | true | true | true |

Both runs reported exactly two passing test cases and no skips. The 100k run
confirmed no stale live priced result after revoke; report and budget
`known_amount` NULL with 100,000 missing events; unchanged raw priced history;
exact single advancement under duplicate requests; rollback and injected late
ledger failure leaving revisions, checkpoint, and batch records unchanged;
progress across a real PostgreSQL restart; exact lost-ACK replay; no
resurrection; zero work after completion; and 300,000 total cost revisions after
drain.

Measured wall time in milliseconds includes a new local psql process/connection
and result parsing for every sample:

| Phase | Metric | 10,001 p50 / p95 | 100,000 p50 / p95 |
|---|---|---:|---:|
| priced | report | 203.1 / 243.6 | 1,915.1 / 2,120.4 |
| masked before worker | report | 196.5 / 209.1 | 1,865.8 / 2,031.3 |
| drained | report | 117.1 / 120.1 | 1,002.7 / 1,135.1 |
| priced | budget | 161.8 / 168.4 | 1,568.5 / 2,199.6 |
| masked before worker | budget | 157.1 / 160.0 | 1,465.9 / 2,248.3 |
| drained | budget | 80.1 / 86.5 | 682.6 / 793.7 |

| Metric | 10,001 | 100,000 |
|---|---:|---:|
| Seed time / throughput | 9.029 s / 1,107.7 events/s | 100.803 s / 992.0 events/s |
| Ordinary drain time / throughput | 1.913 s / 4,704.6 events/s | 23.286 s / 4,251.6 events/s |
| Non-empty drain batches | 10 | 99 |
| Gate-hold estimate (acquired → committed) p50 / p95 / max | 174.1 / 179.8 / 179.8 ms | 184.8 / 273.6 / 343.9 ms |
| Revoke decision hold estimate (acquired → committed) | 5.822 ms | 6.592 ms |
| Graceful PostgreSQL restart | 0.613 s | 0.526 s |
| Lost-ACK replay after restart (wall) | 28.814 ms | 30.968 ms |
| Rollback check | 269.3 ms | 324.2 ms |

At 100k, the selective horizon, latest-cost, event-decision, and rate-decision
plans ran in 0.03–0.07 ms using their respective indexes; the 1,000-row keyset
plan took 0.39 ms. The masked view plan took 1,314.9 ms and recorded 964,410
shared hits plus 48,735 reads. Priced and masked report/budget plans recorded
1,752,881 shared hits plus 48,730 reads because the view evaluates two indexed
decision lookups for each priced DeepSeek row; after drain the latest rows are
already unpriced, so those checks short-circuit and the plans record about
1,048,981 shared hits plus 52,830 reads. The view selected latest revisions
through `Incremental Sort` over `cost_evaluations_pkey` with no temporary spill.
The existing report grouping/order sort used an external merge with
`work_mem=4MB` (sort space 78,528 kB; 19,646 temp blocks written), while the
extracted budget aggregate had no temporary spill. Forced gate contention
observed about 3 seconds of wait and returned one original and one exact
duplicate response without advancing the checkpoint twice. `auto_explain`
captured the >=50 ms nested budget statements.

Review result: no correctness defect was found in invalidation, historical
immutability, latest-decision evaluation, exact batch replay, rollback,
concurrency ordering, restart recovery, or non-DeepSeek safety under the tested
invariants. Performance remains explicitly bounded: the global gate serializes
writers, the per-row decision lookups scale with priced DeepSeek events, and the
default report grouping sort spills at 100k. This is a homogeneous synthetic
Flash workload measured with 20 noisy samples and local-client overhead; no
product SLO was supplied. Green results do not authorize production pricing or
establish high-throughput production behavior.
