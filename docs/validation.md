# M0/M1 validation evidence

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
