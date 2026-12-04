# Validation evidence

## Opt-in Codex callback probe

The [live probe guide](codex-callback-probe.md) documents one fixed turn and a
read-only SQLite observation for CLI and manually driven VS Code. Offline tests
use temporary SQLite and synthesized CLI JSON only: they exercise session/project
isolation, ambiguity rejection, explicit opt-in, non-writable SQLite, duplicate
candidates, and unknown/zero or matching/mismatching token counters.
Seven probe tests passed locally under Python 3.12 and 3.13. No live
model calls, installed hooks, trust changes, or sync were exercised by these tests.

## Cache measurement follow-up (2026-11-08)

Preserved optional native cache writes without dropping other usage counters.
Synthetic tests cover read/write subset validation in Python and TypeScript,
legacy omitted and explicit null counters, mixed known/unknown report totals,
token read-ratio denominator, zero input, replay and explicit repricing. CLI
table/JSON/CSV output carries cache counters; native subprocess capture retains
nonzero writes in SQLite without prompt content or a network stack.

Executed against the dedicated local PostgreSQL 17.4 `agentops_test` database:
44 API tests passed, including migration/checksum replay, ingestion, reports and
repricing. The synthetic HTTP/SQLite/PostgreSQL/CLI E2E test passed. Python Ruff,
mypy and non-E2E tests passed; TypeScript/schema build and Worker bundle passed.
The initial sandboxed Vitest run could not rename temporary files; the successful
run used the local test database outside the sandbox. No paid inference requests,
production migration/deployment, hook/task installation or personal usage reads.

Write-rate/lifetime pricing remains outside the price contract. Missing or
nonzero writes yield unknown API cost for new ingestion and explicit repricing;
historical cost revisions remain unchanged. See operations.md for rollout order.

The [live CLI and VS Code verification](#live-cli-and-vs-code-verification-2026-11-08)
supersedes earlier native-readiness statements below. It reused existing hooks,
trust and scheduling; this verification installed or changed none of them.

## M2–M5 local implementation and lockfile repair (2026-11-08)

Current evidence supersedes older pending-work lists below. All database tests use
dedicated local PostgreSQL 17.4 databases, never the production Neon connection.
No native hooks/tasks, trust state, production migration or cloud deployment were
performed. Repository-local tooling avoids the host's older Node/global npm shim.

| Check executed | Result |
|---|---|
| Clean dependency resolution and `npm ci` with npm 10.9.4 / Node 22.23.4 | pass after esbuild 0.28.2 alignment and complete lock regeneration |
| Ruff / strict mypy | pass; 13 Python source modules |
| Python non-E2E | 60 passed, 1 symlink test skipped (Windows account lacks symlink privilege), 1 E2E deselected |
| `npm test` with real PostgreSQL | 36 passed, including 18 database/management tests |
| `npm run build` | standalone schema validators, strict TypeScript, esbuild Worker pass |
| `npm run test:e2e` | 1 passed, capture/outbox/HTTP/PostgreSQL/report/replay |
| `uv build`, wheel install into fresh isolated venv, CLI help and schema/fast-validator smoke outside source cwd | pass |
| `scripts/benchmark_capture.py`, 30 isolated valid synthetic subprocesses | before: p50 530.4 ms / p95 713.9 ms; after: p50 180.4 ms / p95 193.3 ms |
| `scripts/benchmark.ts`, dedicated `agentops_perf_test` | 100,000 events; ingest 31,959 ms, report 420 ms, exact `2960.000000000000 USD` |
| `scripts/backup.ts` on synthetic test database | consistent JSONL export passed; 8 records, checksum `5c3fc930f47f8f0c44e5d987b7398fca3f4f01f017bb6e383404d775f65597ec` |
| `pg_dump -Fc` then `pg_restore --exit-on-error` into new `agentops_management_restore_test` | 3 events restored; priced amount `0.029600000000` preserved |

The initial npm 11 lock regeneration alone exposed a platform metadata problem
under npm 10. Aligning esbuild with Vite's optional peer and regenerating the full
tree fixed both the missing-package error and platform installation failure.
No legacy-peer-deps or force-install workaround is used. CI also checks generated
validator drift. Database suites run sequentially because they share one test DB.

Capture validates the same canonical schema using fastjsonschema on valid input;
UUID format is supplied explicitly, with differential tests against Draft7Validator.
Rejected input retains the reference validation exception behavior. Trusted local
capture settings project only device/environment without loading Pydantic. Valid
capture imports neither jsonschema/Pydantic nor HTTP/reporting code. The measured
latency is a local synthetic startup result, not a native hook p95 guarantee.

New coverage: strict manifest, profiles/exclusions, dry-run/adoption, CRLF manual
preservation, pinned checkout and dirty checks, snapshot hash verification/rollback,
drift and traversal protection; isolated hook merge/uninstall/ownership conflict;
scheduler preview identity/ownership and encoded XML; admin credential separation
and rotation with an in-memory keyring; transactional import rollback/conflicts,
exact decimal/currency separation and refund references; example price exclusion;
repricing operation retry and revision retention; timezone budget periods,
incomplete/exceeded coverage and notification deduplication; paginated canonical
event replay; SQLite Backup API restore and event-export checksums.

Still open: native CLI/VS Code sanitized callbacks and exact token semantics,
trust approval and automatic delivery, cross-layer hook deduplication, owner-account
Windows scheduler registration/smoke, authorized Neon HTTP conformance and runtime
role review, production provisioning/deployment and actual two-device cloud run.
Opt-in tools are provided for staging/load tests; no cloud results are invented.
The full MVP is not marked accepted while these gates remain open.

## Earlier M0/M1 evidence

Executed 2026-11-08 on Windows, against dedicated local PostgreSQL 17.4 in Docker.
Python 3.12.0 / SQLite 3.42.0 (rollback journal), Node 22.23.4, npm 11 local tooling,
Vitest 4.1.12. The host's Node 20.9/npm 10 were insufficient for the final patched
tooling; Node/npm were installed only into ignored `.local/`, never globally.

| Check actually executed | Result |
|---|---|
| `uv sync` (creates uv.lock), npm install and final `npm ci` | pass; committed lockfiles |
| `ruff check src tests` | pass |
| `mypy` strict | pass, 7 source files |
| `pytest -m 'not e2e' -q` | **38 passed**, 1 E2E deselected |
| `npm run db:migrate:local` | pass on real PostgreSQL; repeat checksums pass |
| `npm test` with ENVIRONMENT=test and DATABASE_URL | **28 passed**, including 11 real PostgreSQL integration tests |
| `npm run build` | strict TypeScript + standalone schema generation + Worker bundle pass |
| `npm run test:e2e` | **1 passed**: real Python subprocesses and loopback HTTP TypeScript server backed by PostgreSQL |
| final npm audit | **0 vulnerabilities** |
| `uv build`, install wheel into a fresh venv, `agentops --help`, wheel schema validation | pass; packaged schemas available without source checkout imports |

67 tests total across unit, API/database integration and end-to-end suites. CI
workflow has Windows/Linux client jobs and a Linux PostgreSQL/API/E2E job; hosted
CI results are not claimed here. Database tests are explicitly skipped when the
test environment is absent, so an unconfigured `npm test` alone is not SQL evidence.

M0 delivered files: pyproject/uv.lock, package manifests/lock, tsconfig, schemas,
schema authoring/build scripts, synthetic fixture, contract validation, AGENTS.md,
IMPLEMENTATION_PLAN.md, compatibility/decision/security documents. Both languages
validate the shared fixture and reject unsafe counts, malformed dates, unknown
properties and invalid token subsets. Fixture SHA-256:
`063ab73a023cb04dcdeadd22d712832ec42e62340d732c138e7ae20e780183ad`.

M1 delivered files: src/agentops capture/settings/storage/transport/cli modules,
services/api local/Worker/database modules, migration SQL, migration/dev-registry/
E2E scripts, Docker Compose, tests and operations documentation.

Evidence includes:

- Golden PostgreSQL NUMERIC result `0.029600000000 USD`; reasoning remains an
  output subset. Failed requests retain reported usage. Missing model price,
  usage or cache split produces null amount with explicit reason.
- Ten identical replays and eight concurrent same-ID submissions produce one
  immutable event/evaluation. Different content under the same ID conflicts.
  Same-batch duplicate/conflicting IDs are classified before ingest.
- Example prices are ignored in production mode. Effective intervals are
  half-open and cannot overlap. Subscription equivalent and metered estimates
  remain separate; unknown billing remains unclassified. Reports select only
  the current revision, exclude lifecycle events, and keep decimal/token strings.
- Two bound devices can share a project ID. Explicit local-month boundaries
  convert to UTC correctly. Authentication/scopes/device binding and body limits
  reject before DB access; health has no DB access. Failed SQL returns no ACK.
- SQLite concurrency/lock contention, spool recovery, simulated disk failures,
  malformed spool preservation and expired leases retain events. Transport tests
  cover empty queue/no credential access/no network, offline/5xx/429/401,
  malformed/foreign/missing ACKs, permanent quarantine and recursive 413 splitting.
- E2E invokes the test-gated capture entrypoint for three synthetic events,
  commits them through real HTTP/PostgreSQL, simulates lost ACK/crashed lease,
  then retries to obtain duplicates. JSON and CSV CLI reports retain one priced
  amount and two unknown amounts. No manual daily collection command is introduced.

Remaining gates, not failures hidden as passes: real Codex CLI/VS Code hook
callbacks/trust and token mapping; Windows automatic scheduled execution and
installer tests (M2); authorized Neon HTTP/staging credentials and runtime roles
(M3); actual two-machine cloud run; M4 distribution; M5 budgets/expenses/import/
repricing administration/backup/export/restore and 100k-event performance tests.
No capture latency benchmark, cloud readiness or production deployment is claimed.

M0 foundation and M1 local synthetic vertical slice are delivered. The full MVP
and native automatic usage collection are **not** marked complete. Next milestone:
M2 versioned native payload verification and reviewed automatic hook/scheduler setup.
# Local API to production Neon configuration (2026-11-08)

Added a separate ignored production env file workflow, verified-TLS/non-test Neon
startup guard, OS-keyring device token provisioning and explicit CLI loopback opt-in.
Python Ruff and mypy passed; Python non-E2E suite: 40 passed, 1 deselected.
TypeScript Vitest: 18 passed, 11 database tests skipped (no database configured).
Schema generation, TypeScript `tsc --noEmit`, and esbuild Worker bundle passed
using repository-local Node 22.23.4. The npm build wrapper could not run because
this sandbox resolves its nested npm to an inaccessible user installation; its
three constituent build steps passed when invoked directly. No Neon credentials
were supplied, so no live connection, production migration, or E2E was performed.
Native capture, scheduling, pricing import and cloud release gates remain open.

## Audit fixes (2026-11-08)

Installed and activated Node 22.22.0 through the existing Windows nvm installation.
Before fixes, `npm test` passed all 36 API tests against the dedicated local
PostgreSQL `agentops_test` database.

Added durable configuration-write recovery, case-insensitive UUID acknowledgment
matching without changing stored event IDs, per-event permanent session-source
rejection in migration 003, and actual scheduler status lookup in `doctor`.
Regression tests cover interrupted writes (including interruption after lock
replacement), retry/rollback, preservation of later manual edits, uppercase event
IDs, mixed valid/conflicting ingest batches, and scheduler status/failure responses.

After fixes: Python non-E2E tests passed (70 passed, 1 skipped, 1 deselected);
Ruff and mypy passed. `npm test` passed all 36 tests with real local PostgreSQL;
`npm run build` passed schema generation, strict TypeScript checks and bundling.
`npm run test:e2e` passed (1 passed, 71 deselected), including real HTTP ingestion,
lost-ACK replay and reports. The E2E launcher required unsandboxed execution
because tsx could not read Windows account information inside the sandbox.

Only the local test database received migration 003. No production migration,
deployment, global hook installation or scheduler installation was performed.

## Keyring migration credentials (2026-11-08)

The production migration command now reads `agentops` / `database:migration`
from OS keyring using the repository's `.venv` Python. It validates verified TLS
and the same host, port and database as the runtime URL, without modifying the
runtime environment or printing credentials. Synthetic unit tests mock the
subprocess and never access user keyring/configuration.

`npm run typecheck` passed. `npm test`: 20 passed, 18 database tests skipped
because no dedicated test database was configured for this run.
The authorized `npm run db:migrate:prod` completed against Neon using the keyring
credential and verified existing migration checksums; no fixtures were seeded.
No production deployment, hooks or scheduled tasks were installed.

## Native usage mapping (2026-11-08)

Ran installed Codex CLI 0.164.0-alpha.11.1 with an isolated temporary test home,
reviewed invocation-only test hook and loopback synthetic Responses server. The
real PostModelRequest callback preserved input 12000, cached input 8000, output
2500 and reasoning output 1000. Stored only allowlisted fields in the explicitly
synthetic fixture; no user credentials or production endpoint were used. CLI startup
attempted plugin discovery but external network access was blocked; capture itself
has no network stack. No global hooks, scheduled tasks or production changes.

The native mapper now preserves those attempt totals/subsets and null missing
fields, ignores lifecycle usage and retains events with null usage for malformed
counts or unsupported cache-write billing. Capture initialization also fails open.
Tests cover status variants, zero/partial/missing/invalid counts, sanitization and
native entrypoint-to-SQLite durability. Python non-E2E suite: 87 passed, 1 skipped,
1 deselected; targeted capture suite: 41 passed. Ruff and mypy passed. Live-provider accounting,
VS Code callbacks, persistent trust and automatic scheduler execution remain gates.

## Cross-platform background launcher (2026-11-08)

Guarded the Windows-only CREATE_NO_WINDOW flag with a sys.platform branch;
other platforms use creationflags=0. Synthetic tests cover Windows and Linux
(with the Windows constant absent), preserving arguments, quiet output and exit codes.
On Windows, `uv run mypy --platform linux`, `uv run mypy --platform win32` and
`uv run ruff check` passed. `uv run pytest -m "not e2e"`: 102 passed, 1 skipped,
1 deselected. No direct Ubuntu runtime or E2E run was performed for this fix.

## Isolated capture recheck (2026-11-08)

- `uv run pytest -m 'not e2e' -q`: 102 passed, 1 skipped, 1 deselected.
- `uv run ruff check src tests`: passed; `uv run mypy`: passed (14 source files).
- Repeated the installed native CLI probe with a fresh temporary Codex home,
  invocation-only test hook trust and a loopback synthetic Responses server.
  External proxy traffic was directed to an unavailable loopback port; no user
  credentials or configuration were used. CLI exit 0 and fresh PostModelRequest
  callback matched all six usage fields: input 12000, cached input 8000,
  cache-write input 0, output 2500, reasoning output 1000, total 14500.
- No global hooks/tasks installed. Live-provider accounting, VS Code callbacks,
  persistent hook trust and actual scheduled execution remain unverified.

## Live CLI and VS Code verification (2026-11-08)

- Ran installed Codex CLI 0.164.0-alpha.11.1 with existing authentication and
  configuration, `exec --ephemeral --json --sandbox read-only`, and a fixed
  harmless request forbidding tools and edits. No hook trust bypass was used.
  Probe code retained only usage/status summaries, not prompts, responses,
  credentials, raw logs or personal paths in telemetry or committed evidence.
- CLI exited 0. Its session had exactly one completed PostModelRequest event:
  model gpt-6.1-sol, input 21375, cached input 0, output 10, reasoning output 0.
  Input/cache/output matched the CLI turn usage. This single attempt does not
  validate live retry accounting or a nonzero reasoning/cache subset.
- The existing global receiver and owner-account scheduled task were already
  configured. No installation, trust changes, task changes or manual sync occurred.
  Read-only scheduler inspection reported Ready, LastTaskResult=0, with a recent
  scheduled run. The exact CLI event became acknowledged locally and matched the
  central event export as parsed JSON.
- Initial sandboxed CLI startup and scheduler inspection hit access restrictions;
  reran the same scoped checks with approved elevated execution. No provider
  request completed during the restricted startup attempts.
- Confirmed the running VS Code extension app-server uses the bundled
  0.164.0-alpha.11.1 executable. Native source metadata alone is insufficient:
  Desktop sessions also use source=vscode; the extension is distinguished by
  originator=codex_vscode. Read only session attribution metadata, not transcripts.
- The user then sent the fixed harmless request in a new VS Code Codex chat.
  Native metadata identified a fresh originator=codex_vscode session, version
  0.164.0-alpha.11.1. Exactly one completed request was captured automatically:
  gpt-6.1-sol, input 24545, output 11, cached input 0, reasoning output 0. No
  collect command, trust bypass or configuration change was used. After the next
  existing scheduled run, the event was acknowledged locally and matched the
  central event export as parsed JSON. No manual sync was invoked. The Computer
  Use skill forbids automating the Codex extension UI, so the user performed the
  UI request. The scheduled run at 15:50:28 UTC reported LastTaskResult=0.
- Repeated local checks after the live smoke: 102 passed, 1 skipped, 1 E2E
  deselected; Ruff and mypy passed. Scheduler restart/logon, live retries and
  broader native acceptance remain open.

## Repository secret-read permissions (2026-11-08)

- Codex CLI 0.167.0: `python scripts/check-codex-permissions.py` passed outside
  the enclosing Codex sandbox with the repository's MXC permission configuration.
  The test copies the configuration into a trusted temporary workspace, isolates
  user configuration/environment and invokes only `codex sandbox`, with no model
  calls, agent hooks, production telemetry or network requests.
- Baseline `:workspace`: all 19 synthetic sensitive files and two ordinary files
  were readable; an ordinary write succeeded. Protected `repo-secrets`: all 19
  sensitive files raised PermissionError, both ordinary files remained readable
  and an ordinary write still succeeded. Cases cover root/nested `.env`, `.env.*`,
  `*.env`, credentials filename variants and credential directory descendants.
- The original `no home dir` occurred when launching the native sandbox inside
  the enclosing restricted executor; changing child home variables alone did not
  fix it. Running outside that executor resolved startup. The next failure showed
  the unelevated backend cannot enforce denied reads, so project configuration now
  explicitly selects MXC. Rechecking inside the enclosing executor still fails
  with MXC unavailable; this is an executor limitation, not evidence of enforcement.
- The native sandbox CLI requires an explicit `-P`; the test selects the profile
  named by the copied project's `default_permissions`. It does not verify that an
  already-open desktop chat reloaded the config. Project trust, legacy sandbox
  overrides, non-command surfaces, glob startup snapshots and depth limits remain
  relevant; see README and the official
  [permission](https://learn.chatgpt.com/docs/permissions) and
  [Windows sandbox](https://learn.chatgpt.com/docs/windows/windows-sandbox) docs.

## Process restart and delivery recovery (2026-11-20)

On Linux, ran the Windows XML/registration-plan, transport and recovery tests
from the source snapshot at `31c8bbab31eea6a76634287403ab7c7f8dcb02e6` with
Python 3.12 and the local fix:

```sh
PYTHONPATH=src python -m pytest -q tests/test_install_plan.py tests/test_scheduler.py tests/test_transport.py tests/test_recovery.py
ruff check src/agentops/storage.py tests/test_recovery.py
```

23 tests passed and Ruff passed on the changed Python files. Before the fix,
two of the five new tests failed on the original storage code: concurrent
spool removal and a claim interleaved with finishing an expired lease.
Subprocesses exit with `os._exit` at controlled interruption points.
Tests use real temporary SQLite, a deterministic retry clock and a fake HTTP
endpoint with a synthetic commit ledger. They cover uncommitted rollback,
spool replay after commit, waiting for lease expiry, offline retry, backlog
drain and same-ID duplicate ACK. The test run does not exercise PostgreSQL,
the production endpoint, host power loss or a real Windows restart/logon.

The planned Windows task has an interactive owner principal, a repeating
time trigger and StartWhenAvailable. It has no logon trigger. Test a missed
interval while the owner is signed out and automatic draining after the
same owner signs back in. Use an isolated Windows test installation with an
existing task, test credentials, and a local/test sink. Inspect the actual
principal, enabled state, triggers and conditions first. Queue synthetic
events before sign-out, then correlate task history and queue state with
the event IDs and row counts at the test sink. Record the observed timing
against NextRunTime and retry/lease eligibility. Run a separate observation
around an already planned reboot to distinguish reboot recovery from logon
recovery. Separately verify one expected callback per attempt on each
surface, since delivery idempotency only applies to matching event IDs.

## DeepSeek provider tracking (2026-12-04)

- Added `deepseek` to the canonical event schema and regenerated the TypeScript
  validators. Capture reads a bounded local Codex `config.toml` and assigns the
  provider only for an exact model/provider pair; ambiguous or unmatched models
  remain `null`. Tests isolate `CODEX_HOME`, so user configuration is not read.
- Synthetic capture-to-outbox test: `deepseek-flash` with
  `model_provider=deepseek` retained input/cache/output usage, stored the provider,
  and did not persist the isolated Codex home path.
- Python non-E2E suite: 167 passed, 2 skipped, 2 E2E deselected; five subtests
  passed. Ruff and mypy passed. TypeScript/Vitest: 26 passed, 21 database tests
  skipped in the non-database run. `npm run build` passed.
- Local PostgreSQL 17.4 integration: 14 passed, including an accepted
  `deepseek-flash` event with an `unpriced` evaluation and null amount.
  Synthetic end-to-end HTTP/queue/report test: 2 passed. The disposable test
  container was stopped afterward; the named test volume was retained.
- No live DeepSeek provider request, production migration, deployment, global hook
  or scheduled task was installed. Unit attribution uses official hook structure
  plus isolated local config; a real DeepSeek hook capture remains a release gate.
