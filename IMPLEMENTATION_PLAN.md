# Implementation plan

Scope: M0 and M1 of docs/agent-ops-implementation-spec.md. Native installation and production deployment are not authorized.

## Milestones

- M0: inspect repository and native versions; establish Python/TypeScript tooling and lockfiles, canonical JSON Schemas, synthetic fixtures, compatibility evidence and architecture decisions. Validate both runtimes against the same contract.
- M1: implement bounded, fail-open capture; durable SQLite outbox and emergency spool; leased/retrying HTTP delivery; TypeScript local API and Worker entrypoint; real PostgreSQL migrations and transactional idempotent ingestion; versioned NUMERIC cost evaluations; CLI cost/usage reports. Exercise capture through HTTP to PostgreSQL and report with synthetic fixtures, including replay, conflicts, missing usage and missing prices.
- M2 (later): native payload mapping verified on each Codex surface, reviewed hook installation, Windows scheduled task installation and diagnostics. Preserve automatic collection architecture; no daily collect command.
- M3 (later): authorized Neon/Worker staging and production provisioning, device registry administration and multi-machine conformance on Neon HTTP.
- M4 (later): catalog distribution, manifest/lock, managed sections and drift protection.
- M5 (later): expense ledger, audited repricing, budgets, exports/restores and performance hardening.

## Validation and release gates

Run Python lint/type/unit tests and TypeScript strict/build/unit tests. Run real PostgreSQL migrations and API integration tests, then Python capture → outbox → sync → local TypeScript HTTP API → PostgreSQL cost → CLI report. Use a dedicated test database; synthetic prices never seed production. Record actual commands/results and remaining gates in docs/validation.md.

No existing AGENTS.md was found in the repository or inspected parent directories. Repository initially contains only the untracked specification. Git operations use per-command safe.directory because sandbox ownership differs; do not change global Git configuration.

## Delivery status

M0 foundation and M1 local synthetic vertical slice implemented and tested. See
docs/validation.md for executed checks, file groups, results and limitations.
M0 native surface verification remains unverified; it is not a supported-integration
claim. M2–M5 are pending. Cost remains in the working M1 pipeline, with no manual
daily collection replacement or fabricated subscription expense.

Cloud credentials, actual native hook callbacks/trust, VS Code smoke test, global scheduler/hook installation and production deployment remain explicit release gates. A parser passing synthetic tests does not prove native compatibility.
