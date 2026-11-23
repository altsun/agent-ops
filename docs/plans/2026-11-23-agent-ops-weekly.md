# Agent Ops — implementation plan for weekly findings (16–23 November 2026)

**Date:** 2026-11-23 · **Repository:** `altsun/agent-ops` · **Status:** planned; work proceeds via reviewed PRs.

## Baseline / existing evidence

- `IMPLEMENTATION_PLAN.md` / `docs/compatibility.md` record successful **2026-11-08** native `PostModelRequest` smoke tests on CLI `0.164.0-alpha.11.1` and VS Code `openai.chatgpt-26.1021.22027-win32-x64`, with automatic SQLite → central delivery. These observations do not prove new versions, restart/logon, WSL, remote or cloud support.
- M4 already implements pinned catalog commit, `config_revision`, stable content hashes, managed output/adoption and drift protection; cross-device/native-load acceptance is still open.
- `config/pricing.openai.2026-11-20.json` imports GPT-6.2 Sol and Astra **Standard short-context text** reference rates only. Current evaluator does not represent processing tiers/long context/cache-write lifetimes, and `equivalent_verified` is false. Historical evaluations are append-only and revised only via an explicit, audited reprice operation.
- Invariants: no telemetry should block coding; never replace null usage with zero; no prompt/code/credentials uploaded; lost ACK must not inflate usage or cost; `api_estimate`, `api_equivalent`, and actual expenses must remain distinct. Do **not** deploy, edit production billing, install system hooks, or create paid resources without authorization.

## PR 1 — P0: GPT-6.2 pricing safety (implement first)

**Problem:** The text prices in `config/pricing.openai.2026-11-20.json` apply to short-context Standard requests. OpenAI states that requests **over 272,000 input tokens** incur 2× input/cache and 1.5× output rates **for the full request**. Fast, Batch, Ultrafast, background, regional, write lifetimes, etc. have separate pricing. The existing schema cannot prove which processing tier applied to a particular request.

**Scope / design:**
1. Make GPT-6.2 API estimation **fail closed** unless the ingested request has trustworthy, explicitly verified processing-tier evidence, known input-token count, a matching verified price version and a supported cost basis. A missing tier, unsupported tier, unsupported long context, unknown cache writes or incomplete usage must not use short-context Standard prices.
2. Preserve all raw usage and existing `event_id` values. Maintain append-only `cost_evaluations`. Any repair of already-priced historical events must use a separately authorized `/v1/costs/reprice` operation that appends revisions; import alone never reprices.
3. Preserve unaffected models' behavior and keep unverified subscription `api_equivalent` unpriced. Do not call API estimates subscription charges.
4. Extend the event/price contract only as required by the implementation; record provenance and never assume that a Codex hook exposes billing tier. Keep native collector fail-open and privacy-preserving.
5. Add focused SQL/API regression tests for short-context boundary (272000), unsupported long context (272001), missing tier, wrong tier, nullable usage, subscription, idempotent ingest, and audited repricing. Include a test simulating a previously priced event that needs correction.
6. Update `docs/administration.md` with supported/unsupported pricing bases, migration/rollout order and explicit historical repair instructions; update validation evidence after actual tests.

**Acceptance:** unverified GPT-6.2 requests never return `priced`; no old short-context price on unsupported long-context requests; no SQL migration checksum edits; repeat operations do not duplicate usage/cost; targeted integration tests and CI pass.

**Suggested touchpoints:** new `db/migrations/005_*.sql`, `schemas/telemetry-event.v1.schema.json` (when expanding canonical envelope), `services/api/tests/management.test.ts`, generated validators when applicable, `docs/administration.md`.

**Official references:**
- https://developers.openai.com/api/docs/models/gpt-6.2-sol
- https://developers.openai.com/api/docs/models/gpt-6.2-astra
- https://developers.openai.com/api/docs/pricing
- https://learn.chatgpt.com/docs/hooks

## PR 2 — P0: Codex telemetry regression / replay correctness

- Record exact CLI, VS Code extension and bundled agent binary versions separately, along with trust settings in a sanitized compatibility report.
- Execute one read-only fixed task on CLI and VS Code; verify callback count and actual fields (including nullable `token_usage`) without collecting prompts, code or credentials.
- Confirm automatic local SQLite capture, scheduled sync, loss-of-ACK replay and one central usage entry per canonical `event_id`; distinguish transport idempotency from duplicate native callbacks with freshly generated IDs.
- Include retry/offline/fail-open tests and `docs/compatibility.md` updates. Retain `PostModelRequest` as primary usage source.
- Release gates: owner-authorized live tests, approved separate Neon test resource, and restart/logon behavior where relevant. No silent production rollout.
- Sources: https://learn.chatgpt.com/docs/hooks and Codex release notes for the installed build.

## PR 3 — P1: two-device deterministic distribution and native instruction loading

- Pin one catalog commit + manifest and render one skill and one rule on two machines; verify `project_id` matches while device IDs remain unique; compare `catalog_commit`, `config_revision`, managed-output hashes.
- Reopen Codex in repository root and child directory; verify actually loaded `AGENTS.md` / `AGENTS.override.md` precedence, not only catalog merge order.
- Inject managed output drift and interrupted atomic write; prove no unapproved overwrite and safe rollback.
- Report discrepancies and user-owned prerequisite steps; do not overwrite manual instructions.
- Sources: https://github.com/vercel-labs/skills/releases and https://learn.chatgpt.com/docs/agent-configuration/agents-md

## Deferred — P2: OTLP evaluation

- Only run a CLI OTLP proof-of-concept if hooks miss required data or an independent cross-check is necessary. Never sum OTLP and hook usage for one request/session without a grounded deduplication policy.
- Record exporter credentials, failure recovery, source correlation and request coverage without uploading sensitive data.

## Delivery sequence and checks

1. Save this roadmap (no production changes).
2. Implement PR 1 on a separate branch, run isolated tests/CI, open PR for review. Do not auto-merge.
3. Implement PR 2 after PR 1; PR 3 thereafter. Keep OTLP optional.
4. For each PR report: changed files, tests actually executed, unresolved gates, migration/rollback behavior and the PR URL.

The target outcome is trustworthy usage ingestion, **no misleading cost estimate when billing context is unknown**, and reproducible distributed agent configuration across devices.
