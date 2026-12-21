# Implementation plan

Scope: local implementation and validation across M0–M5 of docs/agent-ops-implementation-spec.md. Native installation and production deployment are not authorized. External acceptance gates remain explicit.

Cache measurement follow-up: preserve optional native cache-write counts; report
known read/write totals, measured-request coverage and token read ratio. Synthetic
tests cover native capture, wire validation, PostgreSQL reports, repricing and
lost-ACK replay. Missing/nonzero writes leave API cost unknown until the price
contract supports write rates/lifetimes. No production migration or paid probe.

## Milestones

- M0: inspect repository and native versions; establish Python/TypeScript tooling and lockfiles, canonical JSON Schemas, synthetic fixtures, compatibility evidence and architecture decisions. Validate both runtimes against the same contract.
- M1: implement bounded, fail-open capture; durable SQLite outbox and emergency spool; leased/retrying HTTP delivery; TypeScript local API and Worker entrypoint; real PostgreSQL migrations and transactional idempotent ingestion; versioned NUMERIC cost evaluations; CLI cost/usage reports. Exercise capture through HTTP to PostgreSQL and report with synthetic fixtures, including replay, conflicts, missing usage and missing prices.
- M2: hook probe, preview/backup/owned-group install/uninstall and Windows owner-account scheduler lifecycle implemented. Synthetic tests use isolated homes without installing real tasks. Live CLI and user-driven VS Code smoke checks passed capture and automatic central delivery using already-installed hooks/trust and scheduler. Cross-layer hook deduplication, live retries and restart/logon behavior remain open. No daily collect command.
- M3: local/Worker API, device/report/admin credentials and rotation, registry reports and opt-in isolated Neon HTTP conformance harness implemented. Cloud provisioning, runtime role review, secret upload, deployment and two-device staging run remain gates.
- M4: offline catalog, profiles, core/stack rules, four skills, strict manifest, pinned commit lock, content snapshots, dry-run/adoption, managed sections, drift protection, owned cleanup and rollback implemented and tested.
- M5: expense ledger, transactional idempotent imports, audited bounded repricing, timezone soft budgets, notification deduplication, quality reports, paginated event export, full JSONL snapshot and SQLite backup implemented. PostgreSQL dump/restore and 100k synthetic report validation passed locally. Capture startup was optimized from p95 713.9 ms to 193.3 ms for 30 isolated synthetic subprocesses using the shared schema; native/cloud performance acceptance remains open.

## Validation and release gates

Run Python lint/type/unit tests and TypeScript strict/build/unit tests. Run real PostgreSQL migrations and API integration tests, then Python capture → outbox → sync → local TypeScript HTTP API → PostgreSQL cost → CLI report. Use a dedicated test database; synthetic prices never seed production. Record actual commands/results and remaining gates in docs/validation.md.

No existing AGENTS.md was found in the repository or inspected parent directories. Repository initially contains only the untracked specification. Git operations use per-command safe.directory because sandbox ownership differs; do not change global Git configuration.

## Delivery status

M0 foundation and M1 local synthetic vertical slice implemented and tested. See
docs/validation.md for executed checks, file groups, results and limitations.
M0 native surface verification remains unverified; it is not a supported-integration
claim. M2/M3 have local implementations with native/cloud acceptance gates; M4 is
implemented locally; M5 administration/recovery and synthetic capture startup have
executed local evidence. Native/cloud acceptance remains open; the full MVP is not accepted.
Cost remains in the working pipeline, with no manual daily collection replacement
or fabricated subscription expense.

Cloud credentials, actual native hook callbacks/trust, VS Code smoke test, global scheduler/hook installation and production deployment remain explicit release gates. A parser passing synthetic tests does not prove native compatibility.

2026-11-08 collection update: installed CLI 0.164.0-alpha.11.1 emitted a real
PostModelRequest callback against an isolated loopback synthetic Responses server.
The observed attempt usage shape now maps input/cache/output/reasoning; malformed
and unsupported usage stays unknown. Native capture-to-outbox regression passes.
Live-provider accounting, persistent trust and VS Code/scheduler acceptance remain open.

2026-11-08 live recheck: one CLI and one user-driven VS Code smoke check
confirmed automatic capture and delivery on an existing installation. No hook
or task changes were made. Restart/logon and full native acceptance remain open.
Published examples use synthetic usage; see docs/compatibility.md.

2026-12-04 provider update: exact model/provider pairs from bounded local Codex
config can now attribute `openai` or `deepseek`; unmatched pairs stay unknown.
Synthetic outbox, PostgreSQL ingestion and full E2E tests pass. At that point
DeepSeek usage was collected but remained unpriced until peak/off-peak and
holiday pricing could be represented; the 2026-12-21 entry below implements it.
Live DeepSeek callback capture remains unverified.

2026-12-19 DeepSeek Harness import: added explicit offline import of committed
token usage from local DSH 0.3.0-rc.4 v4 session logs into the local outbox,
with a bounded allowlisted Node reader, disjoint-bucket token normalization,
deterministic source IDs for idempotent replay, inherited fork-prefix
exclusion, and fixed-code diagnostics. A local Windows smoke import queued
usage from the registered agent-ops workspace sessions. This is normalized
import, not an installed DSH live hook/plugin, automatic collector, cloud
delivery, or proof of provider billing. See docs/deepseek-harness.md.

2026-12-19 DSH polling automation: added a separately owned Windows Task
Scheduler task (`agent-ops-dsh-<device-id>`) that runs `agentops import-dsh`
every five minutes through the existing windowless launcher, with explicit
`AGENTOPS_DATA_DIR`/sessions-root/node arguments, `IgnoreNew`, StartWhenAvailable,
least privilege and a four-minute limit. With explicit user permission the
task was installed for the current owner and a manual trigger returned 0 and
queued new events (pending 184 -> 220, no spool). This is polling only; there
is no DSH live plugin/hook, no cloud sync credential/deployment, and no
reboot/logon or multi-device guarantee. The generated task XML no longer has an
encoding declaration, which real Task Scheduler registration rejected as
malformed. See docs/deepseek-harness.md and docs/validation.md.

2026-12-20 formal verification follow-up: the DSH import's earlier
`NOT APPLICABLE` note was insufficient under L3. Added
`verification/dsh-import/check.py` with bounded exhaustive checks for token
normalization (123,532 inputs against an independent set-based oracle), a
25-state idempotent replay model, and a 15-pair scheduler ownership model,
plus non-vacuity witnesses and targeted mutation controls with no surviving
mutants. These are bounded models, not an unbounded implementation proof;
tests/test_dsh_verification.py runs the checker in the Python suite.

2026-12-21 DeepSeek scheduled API pricing: migration 007 adds
`api_estimate` pricing for `api_metered` DeepSeek requests using versioned
imported rate catalogs, a Beijing peak/weekend/holiday calendar, explicit
append-only activation/revocation actions, and unchanged ingest/reprice/report
paths. An operator attestation wins for billing time; otherwise a provider
stamped event time is a labelled proxy. Activation never backfills and
revocation appends unpriced revisions atomically. The checked-in production
catalog and evidence snapshot are not seeded automatically; import, activation
and bounded reprice remain explicit admin actions. The current-month snapshot
dashboard reads its cost section with `metric=api_estimate`; the separate live
API-equivalent dashboards stay on `api_equivalent`, and the two metrics are
never combined.
Migration 007 also permits append-only project billing-mode declarations for
already-captured `unknown` DeepSeek usage, and migration 008 adds the runtime
INSERT grant on `reprice_operations` needed by the existing reprice endpoint.
Production rollout on 2026-12-21 (after owner confirmation of token billing)
changed the workspace manifest to `api_metered`, applied migrations 006-008,
imported and activated the catalog, declared both legacy project IDs, and
repriced; details and snapshot totals are in docs/validation.md.

2026-12-21 snapshot dashboard estimate: the private current-month snapshot now
requests its cost section with `metric=api_estimate` and renders "Chi phí API
ước tính"; the live Worker/Cloudflare dashboards stay on `api_equivalent`, and
the two metrics are never combined. The dashboard cost route accepts either
metric, while usage keeps the `api_equivalent` selector. The Vercel snapshot
package was redeployed, the local API/listener were restarted, and both
snapshot scheduled tasks were pointed at this checkout. Production showed
DeepSeek's USD estimate in the rendered page; details are in docs/validation.md.
