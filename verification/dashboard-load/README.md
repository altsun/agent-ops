# Dashboard/ingestion load isolation (opt-in, synthetic TCP only)

Baseline: `98d8ae5ecb0cf65031fb1728d47c8881e32991f8` (main, checked
2026-12-14). PR #63 merged at `d0ed26ea46b6c7dfe601c135a87ea9c097284b70`.
This harness extends the transaction-slot scenario in
`services/api/tests/database.test.ts`, the canonical event and `seed` helpers,
and the bulk-load setup in `scripts/benchmark.ts`. The harness adds no API,
database schema, Worker, production configuration, or dependency. A separate
PR-only `.github/workflows/dashboard-load-pr.yml` lane runs it on the runner's
native PostgreSQL 16.

## Reproduce locally

Prerequisites: Node >=22.12, the repository's already-installed locked Node
dependencies, and native PostgreSQL 15+ with `initdb`, `postgres`, `pg_ctl`,
and migration extensions available. Use a non-root, ordinary OS account. No
provider account, credential, cloud database, container image download, or
external service is needed. Do not install dependencies as part of the run.
Run from the repository root; a missing native binary is a hard failure.

```sh
node verification/dashboard-load/check.mjs
node --import tsx verification/dashboard-load/benchmark.mjs > dashboard-load-local.json
# Larger workload (matches existing 100,000 event fixture scale):
node --import tsx verification/dashboard-load/benchmark.mjs --large > dashboard-load-large.json
```

Windows PowerShell, if PostgreSQL binaries are not in PATH:

```powershell
node verification/dashboard-load/check.mjs
node --import tsx verification/dashboard-load/benchmark.mjs '--pg-bin=C:\Program Files\PostgreSQL\17\bin' |
    Set-Content -Encoding utf8 dashboard-load-local.json
if ($LASTEXITCODE -ne 0) { throw 'Benchmark not accepted' }
```

The script starts a fresh private native cluster in an OS temporary directory,
with a fresh random password, SCRAM host auth, a loopback-only random TCP port,
no Unix socket, and a dedicated `_perf_test` database. It ignores incoming
DATABASE_URL and PG* connection settings and checks data-directory, host,
port and role before creating the database or running migrations. The real
handler receives only the injected TCP adapter and synthetic registry; it is
called in-process, not served over HTTP. The observer uses one separate local
connection. The generated JSON contains only synthetic timings and counts, no
URL/password or tokens. The cluster is stopped and deleted in `finally`; if
shutdown fails the tool reports the owned path for manual `pg_ctl stop`.
Do not point the harness at an existing database. Native PostgreSQL 16 startup
and cleanup passed in the hosted run recorded below; local Windows native
startup was not run.

## Experiment

- Three paired baseline/mixed runs, order B/M, M/B, B/M, using a fresh pool,
  truncate/seed, ANALYZE and identical warmup per arm. 10,000 historical
  fixture events by default (100,000 with `--large`). Fixed synthetic IDs and
  2026-11 Vietnam month; 4 ingestion workers, 50 batches each, 25 events each
  (5,000 measured events per arm). Four separate synthetic session IDs share
  the canonical fixture device/project. Each measured request uses the real
  ingestion handler and its validation/ACK path; only preload uses bulk SQL.
- Mixed arm: 6 closed-loop report callers, split across 2 distinct API
  handler instances, alternating actual `usage` and `costs` model reports,
  15 ms think time. Shared `pg.Pool` max 8; server max_connections 24.
  Stop issuing reports when the ingestion workers finish, then settle them.
  The baseline uses the same observer, pool settings, warmups and work.
- Per-request timings include handler validation, queueing, SQL and JSON parse;
  report timings also include fixture assertions. Nearest-rank p50/p95 for
  all attempts and successful ingestion; accepted events/s over the timed
  ingestion interval. Report attempts/s and successes/s include report drain;
  report latency by kind and outcome, with server SQLSTATE 57014,
  global capacity, pre-adapter 503 (consistent with local preflight, but not
  uniquely attributed without runtime instrumentation), recognized pg connection/client
  timeout messages, and other failures separate. Generic 503 alone is never
  sufficient evidence of a statement timeout. Unknown errors remain `other`.
- Application pool samples on events, completion and observer ticks: total,
  idle, waiting, peak busy = total-idle, minimum headroom = max-peak busy.
  Event order may conservatively count a releasing client as busy. Separate
  ~20 ms observer queries sample server client connections, nonreserved
  connection headroom, advisory locks in the two-int namespace, and active
  ingestion SQL. The observer is included in server connection counts. These
  are sampled extrema, not continuous guarantees; the observer itself adds
  overhead. A sample of two slots and active ingestion is required per mixed
  arm; absence is insufficient evidence, not proof of no overlap. Activity
  and lock observation are not an atomic distributed snapshot.
- Independent deterministic probes: hold both actual advisory slots on two
  TCP transactions; deny a real report with private 503 and verify EXPLAIN
  ANALYZE skipped report execution; accept ingestion while both held; release
  one slot, verify report recovery; check rollback/zero locks and pool drain.
  Force `pg_sleep(5)` through the real `dashboardQuery`, require SQLSTATE
  57014 from the 4,000 ms server timeout, then prove both slots usable and
  no outstanding advisory locks or checked-out pool clients. The synthetic
  sleep is not included in baseline/mixed latencies. No client wall-time
  guarantee follows from the statement timeout.

## Verification and acceptance

`check.mjs` is dependency-free. It exhaustively compares nearest-rank
percentiles to an independent rank-count oracle (5,461 vectors), checks
63 accounting/outcome combinations, and explores 430 reachable states and
1,452 transitions in a bounded explicit connection/slot ownership model.
Four ownership mutants are rejected (third slot, early disconnect release,
leaked connection, leaked slot); the model exhibits connection exhaustion
with at most two slots. Five arithmetic negative controls, two additional
rank contrasts, two invalid input tests, and nine corrupt ACK/ledger/report
fixtures are rejected. `model-results.json` records the executed checks.
The summary reductions also pass a 200,000-sample regression, avoiding the
JavaScript argument-count limit of spreading sample arrays into `Math.max`/`Math.min`.
The model is not a proof of the driver, PostgreSQL scheduler, or provider.

The live local harness independently compares every persisted event ID,
input/output tokens and exact price against the canonical fixture, verifies
ACK identities, and validates report arithmetic at the snapshot's count.
No SQL aggregation or app pricing algorithm is reused in these oracles.
The final total must match all 5,000 expected new events plus the seed.
Raw timing and observation arrays are included for independent recomputation.
Every pair must have no failed ingestion, exact ledger, at least one successful
report, observed two-slot overlap with active ingestion, no unexpected report
errors/pool or client timeout, and peak slots <=2. Controlled report capacity
rejections and server statement timeouts are counted, not silently dropped.
Exit 0 means evidence validity only; exit 2 means at least one pair invalid or
insufficient; exit 1 means a setup, probe, cleanup, or runtime failure.

**No performance SLO is approved.** Review each pair's p50/p95 and throughput
ratios, minimum pool and server headroom, report success/timeout rates and
recovery before approving a separate activation decision. A large increase
in ingestion tail latency, throughput loss, or zero headroom is a blocker
for a workload-isolation claim, even when all data-integrity checks pass.
No green status from this script authorizes dashboard activation. Consider
additional device/project diversity, longer bursts and varying pool sizes
before setting a production SLO.

## Neon HTTP limitation / evidence status

TCP exercises real PostgreSQL transactions and the pg Pool. Neon HTTP sends
ordered read-only transaction batches via the provider; a local pg.Pool does
not represent Neon provider pooling, HTTP request queueing, compute wakeup,
network latency, retries, cancellation semantics or per-isolate connection
pressure. Existing `services/api/tests/neon-adapter.test.ts` mocks the Neon
HTTP transaction ordering and timeout SQL; it does not measure those effects.
A PGlite/SQL emulator is not a substitute for native concurrent PostgreSQL.

Authoring environment (historical): Node v22.16.0, no native
PostgreSQL/initdb/pg_ctl or Docker, GitHub DNS unavailable and locked Node
dependencies unavailable in local runtime. Dependency-free checks and JS syntax
checks executed there; the real PostgreSQL benchmark was not run there. The
hosted run below supplies native PostgreSQL evidence; the migrated integration
suite, Windows native startup, and Neon HTTP acceptance remain **not run**. Do
not activate the dashboard based on this patch.

## Hosted native acceptance (opt-in by PR paths)

The separate `dashboard-load-pr.yml` lane is limited to same-repository PRs
into main that touch the harness or its workflow. It runs once per current PR
revision on a standard Ubuntu 24.04 image using its native PostgreSQL 16,
without starting the preconfigured host service or using a provided DSN.
Dependency setup uses the locked npm graph with lifecycle scripts, audit and
funding disabled. The benchmark itself creates and removes its own disposable
cluster, and the job records only synthetic measurements in the log, with no
artifact upload, user secrets, external database, security scan or deploy.

Policy verification (offline, Python + PyYAML, from repo root):

```sh
python -B verification/dashboard-load/check-ci-policy.py
```

PASS on the staged workflow: 480 bounded policy cases, six reachable allow
witnesses, and fourteen targeted invalid workflow mutations rejected for their
intended reasons. The script check requires the exact executed sequence: an
unwrapped standalone benchmark command that captures `status`, the status
propagation line before any other exit or status reset, and the receipt fence
as the last executed command. Negative controls include a commented-out
benchmark, an early `exit 0`, a `status=0` reset, a heredoc or `if false`
wrapper, and a trailing `|| true` on the receipt fence. This models the
documented event/path contract and checks parsed YAML plus Bash syntax; it is
not a proof of GitHub scheduling, runner software, shell isolation or
PostgreSQL performance. The existing independent fixture oracle and bounded
ownership/measurement controls still run separately with
`node verification/dashboard-load/check.mjs`.

Before policy evaluation, the workflow loader rejects duplicate or non-string
keys instead of allowing the last value to hide a malformed mapping. The 58
inert raw YAML controls cover root and nested scopes, including quoted keys.

Before checking Bash syntax, the verifier rejects characters outside printable
ASCII, tab and LF in the parsed wrapper. The 768 inert text cases exhaust the
byte range at the start, interior and end of a token and distinguish LF as the
only accepted line separator. The workflow itself is unchanged.

The offline check also passed all 256 exit statuses for the isolated checked
Bash fragment, using a separate expected status and continuation-marker rule.
Four fixed-answer ordering cases record a limit: if the receipt summary fails
under `errexit` before the propagation line, its nonzero status can replace the
benchmark's original nonzero status. The job still fails. This check runs no
benchmark or PostgreSQL and does not prove hosted runner behavior.

Hosted run on 2026-12-20: workflow run `50595500909`, job `156118507174`,
head `32bab187d123ed24f90b75b1bc4e0e0d6aa05cb2`, evaluated merged tree
`683c85c09bb3451a42139b67b9dc31828da9df78`, Ubuntu 24.04, Node 22, PostgreSQL
`16.16 (Ubuntu 16.16-1.pgdg24.04+1)`. `check.mjs` and `benchmark.mjs` exited
0; the job verified `measurement_valid == true` and `activation_approved ==
false`, all three pairs were valid, and every deterministic probe passed
(private 503 denial, denied plan skipped, SQLSTATE 57014 after the 4-second
timeout, ingestion accepted while both slots held, both slots recovered, no
timeout or other report outcome).

Observed mixed-vs-baseline results (synthetic, 5,000 new events per arm):

| Pair | Ingestion p50 ratio | p95 ratio | throughput ratio | mixed min shared-pool headroom | mixed report outcomes (ok / capacity / pre-adapter 503) |
|---|---:|---:|---:|---:|---|
| 1 | 1.274 | 1.269 | 0.823 | 0 | 185 / 114 / 54 of 353 |
| 2 | 1.354 | 1.532 | 0.662 | 0 | 199 / 128 / 63 of 390 |
| 3 | 1.349 | 1.532 | 0.710 | 0 | 204 / 125 / 66 of 395 |

All mixed arms sampled both advisory slots with active ingestion, server
connection headroom was 12, and ingestion did not fail or reject events.
However every mixed arm hit **zero shared-pool headroom**, with capacity
refusals and higher ingestion latency/lower throughput. Under the acceptance
rule above this is **not a passed workload-isolation claim** and does not
approve dashboard activation or any SLO. Hosted PostgreSQL 16 timings are not
directly comparable to PostgreSQL 17.12 and do not establish Windows, Neon
HTTP or production behavior. No artifact was uploaded; the receipt appears
only in the job log. A later head of this PR reruns the workflow; its numbers
may differ and must be read on their own.
