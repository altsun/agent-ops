# Validation evidence

## GitHub Releases LICENSE correction (2026-12-30, L4, offline)

Exact signed pre-correction PR #191 HEAD
`b9f9d296136d779b7cc5685f265b4ed563f74755`. Addressed Codex P1
omitted MIT notice: only required root regular mode100644 LICENSE,
exact committed hash/size/mode and role, package readback rejects
missing/duplicate/wrong metadata; no license text or other path changed.
Direct exact-parent projection: 27 files/76,035 bytes; notice 1,063
bytes SHA-256 `71b002e637e5e4cecc0cad3e2582217cf3f584135d1507b89dcb78e254531d28`.
Actual native full ordinary non-E2E pytest exit0: 838 passed, 21 skipped,
3 deselected, 72 subtests, one existing warning, 241.63s (wrapper 242.586s),
durable log SHA-256 `540808172882b28a9416f1721010d8b4bbfedc4bbb7b825b1e3cf963e5e3ef03`.
Earlier interrupted full attempt had no terminal result, UNVERIFIED;
fresh rerun after no active Python process confirmed. Actual normal/-O
Windows and WSL pass byte-identical evidence
`e7a9e816156bfecaf545112dad5bd8c905ec8f63b8bdf4c257dc386dd3e07ccf`;
23+/188-/32 mutants killed, zero survivors, 177,147 + 2,049 bounded
worlds FP/FN0/0; 2+ /10- notice-specific controls and five actual source
mutants. Actual signed WSL normal/optimized pass exact eight-path,
three-asset fixture, committed LICENSE bytes independently checked
and prior controls preserved; new versioned receipts and full scope
in [formal verification](../verification/github-releases/README.md).
Native Ruff/mypy PASS. Existing exact locked Node suite and full ordinary
Linux NOT RUN (dependencies unavailable offline); no actual hosted tag,
CI, release or production/activation/remote mutation by this correction.

## Historical pre-license GitHub Releases current-base census correction (2026-12-30, L4, offline)

Verified exact current main `f93706ff16f9ff17c75b8f52ac932454884c2ba9`;
only dependency manifests changed from initial base, frozen correction
applied conflict-free and exact implementation/harness bytes unchanged.
Full native non-E2E pytest exit0: 838 passed, 21 skipped, 3 deselected,
72 subtests, one existing warning; 265.13s, wrapper 265.904s; durable
log SHA-256 `0b36064027b2ae93d58bf92cc1cffc8592b0630e99c166d16ec0bcdec181c667`.
Exact current formal check normal (through pytest) and -O (46.680s)
native, WSL normal/-O (11.609/10.979s), all exit0 with identical
`evidence.json` SHA-256
`6718bdbf3382ec5784c60d11103333d688fb9af419a6f8627c31f6bcd431b78c`;
21 positive, 178 negative, 27/27 mutants, 177,147 + 2,049 bounded models,
FP/FN0/0. WSL actual signed synthetic gate normal/-O exit0, ephemeral
fixture keys, unchanged positive/negative and workflow preflight contracts.
Native Ruff src/tests and changed release F,E9, mypy25 source files,
static node-types (12,960 tuples plus policy controls) and shared rules
(64+12 cases) all exit0. See the current proof and prior independent-review
finding controls in [verification](../verification/github-releases/README.md).
Exact locked Node suite NOT RUN (AJV8.21.0 tarball not observed;
installed8.20.0, no installations), full ordinary Linux NOT RUN, hosted
tag/CI/API/actual publication/protection authority and review HOLD.
No remote mutation, tag, release, paid API, deployment or activation.

## Historical first GitHub Releases takeover (2026-12-30, L3, offline)

Exact prepared base `7e09dc4bd365c5458d2f67d030ce18ddcf50ebda`.
Preserved original DeepSeek handoff on unrelated base
`6b3aadd0c2c99d7173fb1f7425945b78a44f36b4`: all 12 original file
SHA-256 hashes still match initial snapshot, no original changes/stash/reset.
Used a separate ordinary local clone/branch without shared-object links,
no access-control/ACL/global Git config/signing changes. Original handoff
evidence SHA-256 `9992067673b6e131891add4acf3e8a8448e83c021c01c0547193d99393a6d2e9`
preserved in [handoff.evidence.json](../verification/github-releases/handoff.evidence.json).
Initial handoff standard verifier normal/-O and focused pytest reproduced
the reported 14 positive/106 negative, 18 mutants, exact evidence bytes
(1 passed, 37.72s); this is historical, not current proof.

Current corrected scope: explicit default-off workflow flag and exact Bash
guard; reviewed CI trigger source SHA-256, exact tag/push/commit/repo/head
identity and strict run pagination; exact checker source and signed SSH
provenance; package allowlist and exact digest/state; validated official
API/upload hosts, tag ref, stable release ID, complete observed pagination,
no-overwrite checks and observed race rejection. No actual activation,
live tag/PR/release/push/dispatch/deploy/scans/production/paid API. The
current rerunnable specification/oracles/receipts are in
[verification/github-releases](../verification/github-releases/README.md).

| Exact current check | Actual result |
| --- | --- |
| Windows Python 3.12 `python -I -B verification/github-releases/check.py --evidence-out <scratch>` | exit 0; 177,147 + 2,049 bounded worlds, 19 positive/142 negative, 25/25 actual mutants, 0 survivors, bounded FP/FN 0/0. |
| Windows Python 3.12 exact optimized `python -I -B -O verification/github-releases/check.py --evidence-out <scratch>` | exit 0, 37.859s, byte-identical deterministic evidence; same 19/142/25 controls. |
| Ubuntu-22.04 WSL Python 3.15.3 exact normal/-O same verifier | both exit 0, 9.071/7.516s, regenerated byte-identical evidence. |
| Final deterministic evidence | SHA-256 `e19752d28a77c2f42e7f26a410d6417d2a43c32855ce852e4446886e4ff37ab5`. |
| Linux actual production signed provenance fixture `verification/provenance/test_offline.py` | exit 0; 6,561+32+3 models, synthetic real signed commit/tag, 18 expected rejections, archive isolation. First attempts lacked documented exporter python alias / shell quoting; fixed only process-local preexisting venv PATH. |
| Linux actual signed release gate `verification/github-releases/check-signed.py` normal/-O | both exit 0, ephemeral keys only, actual committed checker and independent GNU SHA-256 oracle, 7 fixture paths, 3 assets, same-input deterministic package/manifest/checksum/plan, 2 signed negatives; actual Bash preflight 1 positive/7 negatives/1 mutant. Versioned [normal](../verification/github-releases/signed-linux-normal.json) and [optimized](../verification/github-releases/signed-linux-optimized.json) receipts. |
| Windows full `python -B -m pytest -q -m "not e2e" -p no:cacheprovider` | **exit 0; 838 passed, 21 skipped, 3 deselected, 72 subtests passed, 1 existing PytestRemovedIn10Warning**, 270.16s (wrapper 271.202s). Full bounded 900s native run with existing dependencies, no live DB/provider env. Local durable log SHA-256 `a337fcce5aa568ad4a830eba70fcb3ab97e7bc640b34c15c860e1c41e0042038`. |
| Windows `ruff check src tests --no-cache`, release scripts/verification F,E9, `python -B -m mypy --no-incremental` | exit 0 each; mypy no issues in 25 source files. Initial isolated F401 unused import fixed and signed fixture rerun; broader legacy script style warnings are not claimed clean. |
| Workflow YAML structural parse | exit 0; exact tag trigger, narrow permissions, activation condition. Initial PowerShell inline quote error corrected with literal script. |
| `node verification/node-types/check.mjs`, `python -I -B verification/shared-rule/check.py` | exit 0 each; 12,960 node tuple states and existing policy controls; 64 membership and 12 profile model cases, existing negative controls detected. |
| Read-only exact main catalog package projection | 26 files, 74,972 bytes, 8 rules/10 skills/2 hooks/5 catalog/1 manifest, version 0.1.0, manifest projection SHA-256 `90921f2cc84a9ba3782babd7329c8b93680de341a41f9756857afabe06486679`. No actual release package/tag built. |

Previous handoff cited 5 failed/28 setup errors from sandboxed
git clone exit128 and MSYS BaseNamedObjects denial. The old raw failure
log is not independently available; these are reported causes, not a
reclassification of failures into PASS. Native ordinary full suite
did not reproduce them. The interrupted intermediate native full run
lost terminal result when MSI disconnected, so remains UNVERIFIED, not
PASS. Fresh genuine reconnect confirmed no active duplicate and preserved
candidate/original hashes; separate final durable run above completed.
Intermediate local verifier syntax-anchor/quoting errors during correction
were fixed; final actual checks and receipts above supersede intermediate
runs. Full ordinary Linux suite NOT RUN (existing offline venv missing
jsonschema, psycopg, fastapi, mypy, ruff; no install). Hosted tag CI,
actual release API and real independent timestamp/protection/authority/
concurrency acceptance remain HOLD, separate approval. No actual
merge/security/operational release PASS. UI screenshots N/A.

### Independent-review census correction (L4; pre-integration base)

Two blocking P2 defects in the initial staged tree were corrected in a
separate preserved candidate: malformed release rows may not authorize
absence; malformed later CI rows may not hide a newer run. Actual loopback
and source mutation proof adds 2 positive / 36 negative controls and
2 omission mutants; total 21 positive / 178 negative, 27/27 mutants
killed, 177,147 + 2,049 states FP/FN 0/0. Current evidence SHA-256
`6718bdbf3382ec5784c60d11103333d688fb9af419a6f8627c31f6bcd431b78c`.
Native Windows normal/-O exit0 (optimized 44.521s); WSL normal/-O exit0
(11.057/9.637s), identical bytes. The preceding 838-test receipt is for
the first immutable candidate, not a full-suite claim for this correction.
See the exact correction spec, reasons, rerunnable controls and remaining
live acceptance HOLD in the verification README. No live tag/release or
remote mutation; activation remains disabled.

### Historical DeepSeek local handoff (not current evidence)


## Local GitHub Releases implementation (2026-12-28, L3, for review)

Risk: L3 supply-chain/release integrity and idempotent publication. Base checked
clean at `6b3aadd0c2c99d7173fb1f7425945b78a44f36b4`; the patch is uncommitted and
**not** pushed. No real tag, GitHub Release, PR, deployment, production access,
secret or paid API was used. Intended behavior, allowlist, operator runbook and
review gates plus the exact acceptance checklist and safe rollback plan are in
[GitHub Releases runbook](github-releases.md); formal
specification/oracles/controls are in
[verification/github-releases/README.md](../verification/github-releases/README.md).
Base branch: observed local refs (no fetch) show the uncommitted patch sits on
unrelated feature branch `feat/codex-otlp-authoritative-source-20261227` at
`6b3aadd...`, which is already an ancestor of `origin/main`
`541a2d9d4a090a0fa4af7036d06978830b5f764d` via PR #151; local `main` is stale
at `cf45125c85b0ed0639bea990ed99b67ebdc015d8`. Carry the patch onto a fresh
branch from reviewed trusted main before any authorized commit/PR; no Git
metadata was written here.

Local checks on the patch working tree (Python 3.12.0, Windows):

| Check | Result |
| --- | --- |
| `python -B verification/github-releases/check.py` | PASS; 177,147 gate states (1 accepted, 22 omitted-gate counterexamples), 2,049 publication states (create=1, resume=4, noop=1, reject=2,043), 14 positive / 106 negative controls, 18/18 targeted source mutants killed (15 workflow/gate/model + 3 regression mutants, 0 surviving), oracle FP/FN 0/0; loopback HTTP 4 positive / 14 negative |
| `python -B -m pytest -q tests/test_github_releases.py -p no:cacheprovider` | PASS; 1 passed; regenerates and byte-compares deterministic `verification/github-releases/evidence.json` (SHA-256 `9992067673b6e131891add4acf3e8a8448e83c021c01c0547193d99393a6d2e9`, 4,174 bytes) |
| `python -B -m pytest -q -m "not e2e" -p no:cacheprovider` | FAIL environment-only: 805 passed, 19 skipped, 3 deselected, 72 subtests passed; 5 failed / 28 setup errors from sandboxed `git clone --no-local` (exit 128) and MSYS `sh.exe` `BaseNamedObjects` denial in existing catalog/coderabbit/benchmark/no-force-push tests; no release-patch code changed and failures are not counted as PASS |
| YAML parse of `.github/workflows/release.yml` | PASS; `release` workflow with `push` tag trigger `v*` |
| `node verification/node-types/check.mjs` | PASS; existing CI/Dependabot pins unchanged (12,960 tuple states, 90 setup-uv policy states, etc.) |
| `python -B verification/shared-rule/check.py` | PASS; catalog/profile model unchanged |
| `ruff check --no-cache tests/test_github_releases.py` | PASS |
| `ruff check --no-cache <changed scripts> --select F,E9` | PASS; broader full-file ruff reports pre-existing E501/UP warnings in the untracked scripts/verifier (CI targets `src tests`) |
| Read-only `release_package.collect_files('.', HEAD)` | PASS; 25 allowlisted files (7 rules, 10 skills, 2 hooks, 5 catalog, 1 manifest), 64,134 bytes |

**NOT RUN / limits:** hosted GitHub Actions tag CI or release workflow, actual
GitHub Release API publication, signed-SSH positive provenance fixture
(`verification/provenance/test_offline.py` requires Linux/GNU `sha256sum`/`bash`;
WSL returns `E_ACCESSDENIED`, and bundled Git Bash/MSYS fails with a sandbox
`BaseNamedObjects` fatal error before the test runs, so it is not counted;
the production checker's positive acceptance remains an explicit acceptance
blocker), full application/PostgreSQL/E2E suite (no affected runtime code
changed). The checker positive provenance orchestration uses a synthetic
disposable checker; the production provenance checker is exercised in a negative
unsigned-tag control. Live GitHub response semantics (draft listing,
`target_commitish` echo, asset `digest`, redirects/uploads, exact body) remain
explicit acceptance items. Bounded models and synthetic loopback controls are
not an unbounded proof or release authorization. Manga remains untouched,
artifact-first, and its staged workflow remains outside `.github/workflows` and
disabled until separate approval. No independent Astra review was performed.

## DeepSeek API estimate in the private snapshot dashboard (2026-12-21, L3)

Risk: L3 financial-display invariants. The private current-month snapshot
dashboard now reads its cost summary with `metric=api_estimate` and renders it
under "Chi phí API ước tính"; usage simply keeps `metric=api_equivalent` as its
required selector. The reporting API allows `api_estimate` only on
`/v1/dashboard/costs`; the usage route still rejects it. Cost rows are joined
only to the selected metric's current evaluations, so `api_estimate` and
`api_equivalent` amounts are never added together. The separate Cloudflare/live
dashboards continue to request `api_equivalent`.

Targeted checks on the final tree (Node 26.13.0, npm 11; separate test
PostgreSQL 17.4 container):

| Check | Result |
|---|---|
| `npx vitest run services/api/tests/database.test.ts` with `ENVIRONMENT=test` and the dedicated `_test` database | 17 passed; includes a two-event case where the newest evaluation of one event is `api_estimate` and the other's is `api_equivalent`; each dashboard metric selects only its own row |
| `npx vitest run services/api/tests/dashboard-scope.test.ts` | 6 passed; cost route accepts `api_estimate`, usage route rejects it, SQL parameter is the selected metric |
| `npm test` with the dedicated test database | 62 passed across 6 files; `schemas:build`, `verify:neon-query` and `test:dashboard` passed |
| `npm run build` | validators, strict TypeScript and Worker bundle passed |
| `npm run test:dashboard` | passed; report policy 72,240 states/8 rejected mutants, wire 40 cases, listener 3,744 states/6 rejected mutants, publisher 5,184 cases/6 rejected controls, snapshot schema/projection/store/integration/reader checks passed |

No Python source changed. No paid provider request or provider invoice was
used or claimed. The `usage-sql-check.mjs` PGlite lane was not run because
that optional module is not installed; the real PostgreSQL Vitest lane above
covers the metric join, and the verifier source was updated for the new
parameter and a sixth negative control.

### Production rollout applied 2026-12-21

The snapshot dashboard was the missing path after the scheduled-pricing
rollout: it still queried `api_equivalent`, so every DeepSeek event appeared
unpriced even though `api_estimate` already held priced evaluations.

1. The nine-file snapshot package was staged from the updated tree and
   deployed to the existing Vercel project with `--prod`, replacing its
   production deployment while keeping the existing protected alias.
2. The local production API process and the loopback snapshot source listener
   were restarted from this checkout so both loaded the new dashboard policy
   and metric parameter. `--dry-run-source --isolated-source` returned
   `source_validated_no_write`.
3. The two existing `agent-ops-private-snapshot-*` scheduled tasks still had
   their working directory on an older checkout. Their working directories
   were repointed to this checkout (triggers and command lines were kept). A
   manual task trigger then returned `LastTaskResult: 0`.
4. The stored snapshot captured at `2026-12-21T15:47:23.354Z` contained total
   unpriced events `509`; DeepSeek `USD 3.2983344` for 1,823 priced events
   plus 195 unpriced events, and GPT 314 unpriced. Priced rows now sort before
   unknown currency rows for the same model. The actual protected page was
   fetched with `vercel curl`; it showed "Chi phí API ước tính", the DeepSeek
   USD amount and the 195 unpriced row, and no "Chi phí API quy đổi" section.
   The figures are API estimates, not a provider invoice.

## DeepSeek scheduled API pricing (2026-12-21, L3)

Risk: L3 financial-estimate invariants. Intended behavior: only
`api_metered` DeepSeek requests receive token-only USD `api_estimate` amounts
from an explicitly activated, non-overlapping rate version; billing time,
calendar/holiday band and token formula are exact; activation never backfills;
revocation atomically makes affected current costs unknown; OpenAI/GPT-6.2
paths and unknown usage are unchanged. Positive controls use the checked-in
production catalog; negative controls cover malformed catalog/contract,
unactivated versions, missing/unsupported usage, out-of-validity timestamps,
capture-clock events without attestation, invalid transitions, and stale
revoke. An independent `Decimal` hand formula (not derived from SQL output)
gives Flash peak `0.004248`, Flash off-peak `0.002124`, and Pro peak
`0.015532` for the synthetic token vectors.

Executed on a clean checkout with a disposable PostgreSQL 17.12 Linux
container (`agentops-ds-test:local`, source mounted at `/work`) for the
test suites below, plus the separately recorded production rollout:

| Check | Result |
|---|---|
| `python -m pytest -q tests/test_deepseek_scheduled_pricing.py` | 15 passed; 11 contract/schema tests plus 4 real-PostgreSQL lifecycle/boundary/declaration/runtime-role tests |
| `python -m pytest -q tests/test_deepseek_pricing_storage.py tests/test_deepseek_pricing_evaluator.py tests/test_deepseek_stage4b.py` | 47 passed; existing offline prototypes remain on their 001-006 base |
| `npx vitest run` with `ENVIRONMENT=test`, a dedicated `_test` PostgreSQL database, and migrations applied | 60 passed across 6 files; includes DeepSeek import/activation route validation |
| `npm run build` | schema validators (including the three new contracts), strict TypeScript and Worker bundle passed |
| `npm run test:dashboard` | passed |
| `python -m ruff check` on modified Python sources/tests; `python -m mypy src/agentops` | passed; mypy clean for 25 source files |
| Full `python -m pytest -q` (PYTHONPATH=/work/src) | 673 passed, 16 skipped, 59 subtests passed; one environment-only failure: the container's git lacks `git hook run --to-stdin` for `test_no_force_push.py`, unrelated to this change |

The new PostgreSQL tests exercise actual migrations 001-008, real
`ingest_events`, `reprice_events`, `current_cost_evaluations`, the cost report
SQL extracted from `services/api/src/database.ts`, and the admin SQL
functions. They cover production rule version, exact import/idempotency,
provider-timestamp vs operator-attested billing basis, activation,
reprice/retry, revocation/re-activation history, the actual USD cost report,
holiday/weekend/boundary vectors, aliases, invalid usage, and server
time-zone independence. They also cover the project billing-mode declaration
for already-captured `unknown` DeepSeek usage (original envelope unchanged),
project isolation, and the restricted `agentops_api` runtime role importing,
activating, declaring, ingesting and repricing. The catalog evidence snapshot's SHA-256 matches the
checked-in import request. No formal proof was attempted: the invariants are
finite-decimal arithmetic, validated catalog constraints, status transitions
and atomic SQL statements, covered by the independent oracle and negative
controls above. No paid API request or provider invoice was used or claimed.

### Production rollout applied 2026-12-21

After the owner confirmed the workspace uses token-billed DeepSeek API usage
and asked to deploy, `.agentops.yaml` was changed from `billing_mode: unknown`
to `api_metered`. New DSH imports immediately carried `api_metered`.

1. A pre-migration JSONL backup was written outside the source tree to
   `.local/prod-backups/agentops-pre-007-20261221.jsonl` (5110 rows, SHA-256
   `fd165e0da3b822c89f5bc410cc0618b97f7d05aece4d8bc28b87fe5ee8499e1e`) using
   the schema-compatible pre-006 backup routine and the stored migration
   credential. The live production database had migrations 001-005 only.
2. `npm run db:migrate:prod` applied 006 and 007; later 008 was applied after
   a live reprice surfaced that the restricted runtime role lacked INSERT on
   `reprice_operations`. A rolled-back reprice as `agentops_api` then
   succeeded, confirming the grant before any further committed reprice.
3. Through the restarted local production API and admin CLI: the checked-in
   catalog imported (`imported: 2`), both versions activated (`affected: 0`),
   and durable project declarations were recorded for both project IDs that
   held legacy `unknown` DeepSeek usage (2026-12-01 through 2026-12-21
   16:00Z). The explicit reprice operation covered 1961 events.
4. Verification through the production API cost report (`metric=api_estimate`)
   at the first post-reprice snapshot showed `deepseek-flash`: 1452 priced
   events, USD `2.717638980000` known amount; 91 old-project events remained
   unpriced because they are capture-clock events without billing-time
   attestation; 6 remained `insufficient_usage`. The original telemetry
   envelopes stayed unchanged; funded legacy events show
   `billing_mode_basis=project_declaration` in assumptions. No provider
   invoice is claimed: the UI/API values are `api_estimate` numbers.

At the time of the initial rollout the private snapshot dashboard was still on
`api_equivalent` and did not display these DeepSeek estimates. The follow-up
above switched its cost section to `api_estimate`; the separate live
API-equivalent dashboards remain on `api_equivalent`.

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

One read-only CLI smoke check and one separate user-driven VS Code check
confirmed automatic capture and delivery on an existing installation. Neither
installed or changed hooks/tasks or used a manual sync. Public reproducible
examples use the explicitly synthetic fixtures documented above.

This does not verify restart/logon behavior, retries, other installations, or
provider billing. See [compatibility](compatibility.md) for what was observed.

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

## DeepSeek Harness usage import (2026-12-19)

Verification risk: **L3 High**. The change reads local untrusted session logs,
adds a privacy boundary around prompt/response content, and feeds token counts
that later enter financial cost reporting. It does not change PostgreSQL cost
calculation, authentication, deployment, or the existing Codex capture path.
Intended behavior: an explicit offline command imports only allowlisted DSH v4
usage metadata into the existing SQLite outbox; unknown usage, unregistered
projects, corrupt logs and fork prefixes fail closed without leaking content.
Acceptance: schema/validator accepts `agent_provider=deepseek_harness`; DSH
disjoint buckets map to complete canonical prompt accounting; repeat import is
idempotent with stable IDs; no prompt/response/path bytes reach the event;
Node+zstd reading works against isolated synthetic logs; the installed DSH
version's real session store can be read locally.

Invariant-to-evidence mapping:

- **Provider contract**: `tests/test_dsh_import.py` and the generated validator
  test in `services/api/tests/contract.test.ts` accept only the reviewed
  `deepseek_harness` provider alongside `codex`; `other_harness` and `null`
  are rejected. The JSON Schema is regenerated from `scripts/define-contract.py`
  and the compiled TypeScript validator is regenerated from that schema.
- **Token accounting**: pure mapping tests use expected values derived
  independently from the installed DSH `0.3.0-rc.4` `TokenUsage` contract and
  `dsh-token-meter` turn-usage rules (disjoint buckets, total consistency,
  optional cache fields unknown, reasoning subset). Positive, zero, cache
  read/write, missing-total, unknown-cache, inconsistent-total, reasoning
  overflow and overflow-limit cases are covered. No test derives expectations
  from the importer implementation.
- **Truthful unknowns**: missing `usage`, malformed usage and external provider
  routes produce `null` usage or `null` provider/model attribution rather than
  zero or guessed providers. Attempts with reported usage retain failed status.
- **Privacy boundary**: synthetic sessions embed distinctive prompt, reasoning,
  response, replay-state and tool-content markers. Reader and outbox assertions
  prove the markers, source path, raw route provider, raw stream keys and
  content do not enter stored JSON. The real local import was also scanned for
  the same structural markers without printing any session content.
- **Durability/idempotency**: real SQLite outbox tests cover first import,
  back-to-back re-import (`events_captured=0`, duplicates counted, unchanged
  payload), dry-run with no writes, unregistered-project skip, corrupt and
  unsupported logs, fork-prefix exclusion, seeded-log missing-cut skip and
  deterministic event IDs. A changed payload for an existing deterministic ID
  is refused as `dsh_event_id_conflict` instead of overwriting.
- **Real interface**: the Node reader was exercised through Python subprocesses
  with raw and zstd-compressed isolated v4 logs. A local Windows smoke run
  against installed DeepSeek Harness `0.3.0-rc.4` scanned 15 v4 files. At the
  recorded snapshot it queued 166 pending events from three sessions whose cwd
  resolved to the registered agent-ops manifest; 38 records from other
  workspaces were skipped as unregistered, with no plaintext path in the
  summary. The second of two back-to-back runs captured zero and reported all
  166 as duplicates; the outbox held 166 pending rows and no spool files.
  The local outbox lives under ignored `.local/dsh-client`; it was not synced.

Executed commands and results (Windows, Python 3.12, SQLite 3.42, plain Node
v26.13.0, post-change working tree):

- `python -m pytest -q -p no:cacheprovider tests/test_dsh_import.py` →
  **39 passed**.
- `python -m pytest -q -m "not e2e"` → **586 passed, 14 skipped, 3 deselected,
  59 subtests passed** (the skips are existing environment/optional checks).
- `python -m ruff check src tests` → **passed**; `python -m mypy` → **passed**
  (22 source files).
- `npm ci` (to sync the updated main lockfile) → exit 0; `npm test` → **35
  passed, 24 database tests skipped** plus **6/6** dashboard/Node verifier
  suites passed; `npm run typecheck` → exit 0; `npm run build` → exit 0.
- `agentops import-dsh --dry-run` and real `agentops import-dsh` against the
  installed DSH session root → summary above; `agentops status` reported
  `pending=166`, `spool_count=0`, no storage warning.
- `uv build --wheel -o .local/dsh-wheel-check` → exit 0; the built wheel
  contains `agentops/dsh_import.py`, `agentops/dsh_session_reader.mjs`, and the
  updated canonical schema with `deepseek_harness`.

Formal verification: the earlier `NOT APPLICABLE` assessment was insufficient
under the L3 policy because bounded token arithmetic and deterministic replay
are formalizable high-risk invariants. It was withdrawn and replaced by the
bounded models in `verification/dsh-import/check.py` and its detailed
specification in `verification/dsh-import/README.md`. `python
verification/dsh-import/check.py` exited 0 with: 123,532 bounded token inputs
matching an independent set-based DSH oracle (0 mismatches); four targeted
token mutants rejected with 1,355 / 8,116 / 4,318 / 4,512 counterexamples and
no survivors; all 25 reachable idempotency states and 8 actions explored with
all three outcomes (captured, duplicate, conflict) reachable and explicit
witnesses; three replay mutants rejected (overwrite capture time, overwrite on
conflict, duplicate creates a row) and no survivors. Non-vacuity witnesses
include accepted complete/unknown-cache/zero/`MAX`-boundary usage, rejected
inconsistent/reasoning-over-output/insufficient-cache usage, the three replay
outcomes, and safe/unsafe scheduler ownership transitions. Method: bounded
model checking plus mutation negative controls, not an unbounded proof or
proof-assistant certificate. Independent oracle derivation: DSH's installed
`TokenUsage` JSDoc and token-meter equations (set-based candidate complete
prompts), not a second copy of the Python branches or values derived from its
output. Shared assumptions: DSH's disjoint-bucket accounting is truthful and
the deterministic UUIDv5 ID / duplicate comparison mirrors the model; a real
provider billing receipt is not verified. Limits: finite representative bounds
(0..3, `MAX-1`, `MAX`), no concurrency/crash proof, Windows-only smoke
evidence, Node v26.13.0 rather than the minimum zstd-capable Node 22.15, no
live DSH plugin/hook, no cloud sync, and no local PostgreSQL/E2E run (the
generated validator contract test ran; DB integration tests were skipped).
Opt-in scheduled polling is separately recorded below. DeepSeek pricing
remains unpriced or prototype-only; this change seeds no prices.

## DeepSeek Harness automatic polling task (2026-12-20)

Verification risk: **L3 High**. A persistent Windows Task Scheduler entry is
new local automation and executes a local import every five minutes for the
signed-in owner. It does not add network, authorization, cloud deployment, or
financial calculation. Intended behavior: an explicitly permitted, separately
owned owner task runs `import-dsh` every five minutes with the chosen data
directory/sessions root/Node, hidden and without overlap; previews never
register or execute anything; unowned tasks are refused. Acceptance: generated
XML has the expected paths/arguments/repetition/principal; the existing sync
task and hooks are unchanged; a real Windows registration succeeds only after
the encoding issue is fixed; a manual trigger and a scheduled trigger both
return 0 and add new pending events with no spool file.

Evidence mapping:

- **Ownership and preview**: `tests/test_scheduler.py` covers dry-run
  `manage_dsh_task`/`dsh_task_script` for the separately named
  `agent-ops-dsh-<device>` task, owned-description refusal, uninstall/status
  scripts, bad identity/action rejection, missing parameters, and the Typer
  `scheduler install-dsh` preview using an explicit initialized data dir.
  `subprocess.run` is monkeypatched to fail if preview executes a task.
- **Action contract**: `tests/test_install_plan.py` asserts the exact
  `pythonw -m agentops.background --env AGENTOPS_DATA_DIR=... <agentops.exe>
  import-dsh --root ... --node ...` argv, `PT5M` interval, `PT4M` limit,
  `IgnoreNew`, `StartWhenAvailable`, `InteractiveToken`, `LeastPrivilege`,
  optional `--node`, and rejection of relative/missing roots or uninitialized
  data dirs. The XML encoding-declaration regression is asserted so the
  in-memory `Register-ScheduledTask -Xml` form stays registrable.
- **Environment launcher**: `tests/test_background.py` keeps the existing
  no-environment behavior intact and verifies leading `--env NAME=value`
  overrides reach the child while inherited values and later command arguments
  (including a literal `--env`) are preserved. Malformed override names are
  rejected with a fixed error.
- **Real Windows smoke (explicit user permission)**: preview first; a first
  registration attempt failed because Task Scheduler rejected the XML encoding
  declaration as malformed. Removing the declaration (covered by the
  regression assertion) made registration succeed. The installed task is
  `agent-ops-dsh-<device-id>`, `Ready`, with the installed venv's
  `pythonw.exe` action, `AGENTOPS_DATA_DIR` pointing to the ignored local
  client, and explicit sessions root/Node path. No Codex sync task existed or
  was installed; no hooks/trust were changed.
- **Execution**: after a manual `Start-ScheduledTask`, `LastTaskResult` changed
  from never-run to `0`, `LastRunTime` was 00:03:57 +07, and pending outbox
  rows grew 184 -> 220 with `spool_count=0`. Without another manual action, the
  five-minute trigger ran at 00:05:01 +07 with `LastTaskResult=0`,
  `NextRunTime=00:10:00 +07`, pending 220 -> 227, and `spool_count=0`; no
  storage warning. This confirms one automatic interval, not reboot/logon,
  locked-session, missed-run or multi-device behavior.
- **Formal verification**: the same `verification/dsh-import/check.py` contains
  an exhaustive scheduler ownership model over 3 states x 5 operations (15
  pairs). It verifies previews never mutate state, a foreign task is never
  modified/removed and its non-preview operations are refused, install reaches
  owned from absent/owned, uninstall reaches absent from owned/absent, and
  status preserves state. Witnesses reach every state and the install,
  uninstall, status, preview, foreign-refusal and idempotence paths. Two
  mutants (remove owner guard; preview mutates) were both rejected with
  counterexamples `foreign/apply_install` and `absent/preview_install`; no
  survivors. This is a bounded transition model of the ownership logic, not a
  proof of Windows Task Scheduler or the PowerShell runtime.

Executed commands/results after the scheduler changes (Windows, post-change
working tree): `python -m pytest -q -p no:cacheprovider tests/test_install_plan.py
tests/test_scheduler.py tests/test_background.py tests/test_cli.py` -> **43
passed**; `tests/test_dsh_verification.py` -> **1 passed** (runs
`verification/dsh-import/check.py`, exit 0); the full Python non-E2E suite
including the new wrapper -> **596 passed, 14 skipped, 3 deselected, 59
subtests passed**; `python -m ruff check src tests` -> passed; `python -m mypy`
-> passed (22 files). `npm` checks were unchanged from the previous commit (no
Node/schema changes in this step). The Task Scheduler
queries require the normal signed-in user token (a low-integrity confined
process is denied CIM access); the actual task itself runs under that owner
token as intended. No network sync, cloud deployment, or production change was
performed.
