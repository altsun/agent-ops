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
- `metrics.json`: synthetic seed throughput; read latency samples (each includes local psql process/connection and result parsing); before/after revocation and final-drain phases; decision gate timing; per-batch gate wait, conservative hold upper bound, and wall time; drain throughput; forced contention; rollback / late failure; PostgreSQL restart and exact lost-ACK replay. `complete` stays false on failure. Normal drain throughput excludes the artificial contention and restart; includes local client and metric recording overhead.
- `*-plan.json`: `EXPLAIN (ANALYZE, BUFFERS, SETTINGS, FORMAT JSON)` for actual prepared report, budget function and its parameterized underlying aggregate, view, horizon, keyset, latest cost and decisions. The budget-function plan alone does not expose nested PL/pgSQL SPI statements; the extracted aggregate plan is a supplementary diagnostic. If contrib `auto_explain` is available, `*-budget-nested.log` contains nested execution plans >=50 ms (capped at 8 MiB); absence of a logged plan does not mean zero work. The extra EXPLAIN budget execution is rolled back.
- `budget-function.sql`: actual function definition from the synthetic cluster.

## Review criteria

Require exactly 100,000 events in the original test and measured scenario; no skips; no stale live priced result after revoke; report and budget known amount NULL and missing 100,000; original priced history unchanged; exact single advancement under duplicate requests; rollback and injected ledger failure leave revisions/checkpoint/batches unchanged; restart preserves progress; drain revises all events exactly once (300,000 total cost revisions); no resurrection, correct replay, and zero work after completion. Review existing CI and concurrency semantics separately.

Compare both workloads on identical hardware, PostgreSQL version/configuration, and sample count. Review actual rows, loops, buffers, temp spills, index usage on selective keyset/horizon/decision lookups; a full-scope report scan is not automatically an error. Measure the three read phases independently. Separate artificial contention from real batch hold time; the gate is explicitly pre-acquired in the instrumented transaction and the post-COMMIT timestamp gives an upper bound, not exact lock release. The fixture tests graceful restart (not host power-loss or distributed recovery). The workload is synthetic homogeneous Flash, not a forecast for production mix. p95 uses nearest-rank; with 20 samples it remains noisy. No agreed product SLO was supplied, so numbers require review rather than an invented pass threshold. If results are missing, skipped, or unexpectedly slow, do not mark the merge gate as satisfied.

Stage 4A/C/D remain separate; production DeepSeek remains unpriced. Green benchmark results cannot authorize production pricing.

## Authoring verification

The integrated script and unit tests were syntax-compiled; nine targeted unit tests passed locally, covering timing, percentile, EXPLAIN and verification rejection of skipped/incomplete results. Root and missing-PostgreSQL guards rejected execution in the authoring environment. The original repository could not be cloned (GitHub DNS unavailable) and no PostgreSQL executable was installed, so the real harness, SQL plans and 100k performance have NOT been executed here.
