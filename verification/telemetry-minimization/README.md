# Telemetry minimization verification across retries and diagnostics (#247)

Offline, synthetic verification that prompt, response, raw error, transcript, credential and personal-path values do not reach the local telemetry sinks or retry diagnostics. This directory is verification-only: it changes no capture, transport, API, schema or configuration behavior.

## Scope and risk

- **Risk:** L2 (verification harness and documentation only; no runtime behavior changed). The verifier reads the existing implementation and derives its permitted-field oracle from the versioned wire schema.
- **In scope:** `agentops.capture` normalization and hook entrypoint, `agentops.storage.Outbox` (SQLite outbox, emergency spool, diagnostics, warning file), `agentops.transport` retry/rejection/split paths, and the event/ingest-request schema boundary.
- **Out of scope:** remote API/Cloudflare/Neon logs, database server storage, OS-level logs, earlier databases/backups, and successful user-declared labels. Those are not asserted by this suite.

## Boundary map

| Stage | Input | Permitted content | Unknown/disallowed treatment |
| --- | --- | --- | --- |
| Codex hook intake (`normalize_native`) | Raw provider hook JSON, which may contain `prompt`, `response`, `error`, `transcript`, `api_key`, `metadata` and arbitrary extra keys | Projection of allowlisted fields only: identity, labels, model, timestamps, status, bounded `usage` counters | Extra raw keys are dropped before validation; the normalized event is validated against `schemas/telemetry-event.v1.schema.json` (`additionalProperties: false`) |
| Hook process (`python -m agentops.capture`) | Bounded stdin (max 1 MiB) | One validated canonical event stored locally | Fail-open: no stdout/stderr, exit 0 on telemetry errors; diagnostics store only a fixed code |
| Local outbox (`Outbox.capture` / `insert`) | Canonical event | `payload_json` = canonical validated event; emergency spool file = the same event JSON | Unknown top-level or nested `usage` fields raise before any row/spool write; a legacy or tampered stored envelope is quarantined at claim with `last_error_code=invalid_event` and is not uploaded or exported |
| Delivery (`agentops.transport.sync_once` / `send`) | Stored events and HTTP responses | Request body contains only stored events; durable state stores state, attempt count and fixed codes | Response bodies, server messages and exception text are never persisted or logged. 401/403 -> `credential_rejected` (+ fixed diagnostic), 429 -> `rate_limited`, 5xx/4xx/transport -> `transport_failure`, 413 -> batch split/`batch_split`/`event_too_large`, per-event rejections -> the ingest-response schema code (`invalid_event`, `event_id_conflict`, `device_mismatch`, `project_unregistered`, `session_source_conflict`) |
| API ingestion (`services/api`) | Batch JSON | Valid event fields only; responses contain fixed status/code values | Request/event schemas are closed (`additionalProperties: false`); unknown event fields are rejected per event as `invalid_event`, unknown batch envelope fields as `invalid_batch`; existing vitest coverage in `services/api/tests/contract.test.ts` checks rejection without a DB query and fixed response codes |
| Diagnostics (`local_diagnostics`, `capture-warning.json`) | Fixed operator-safe code | `code` string only, `safe_details_json={}` | Callers pass fixed codes only; exception text, payloads and personal paths are never stored |

The authoritative permitted field list is `schemas/telemetry-event.v1.schema.json`; the verifier reads `properties` from that file at runtime rather than duplicating the list. At the time of writing the top-level fields are: `schema_version`, `event_id`, `event_kind`, `device_id`, `project_id`, `project_slug`, `agent_provider`, `model_provider`, `account_alias`, `native_session_id`, `native_turn_id`, `native_agent_id`, `native_attempt_id`, `source_record_id`, `source`, `adapter_version`, `agent_version`, `model`, `observed_effort`, `billing_mode`, `billing_mode_source`, `status`, `occurred_at`, `captured_at`, `time_source`, `usage`, `config_revision`, `task_id`; `usage` permits only `semantics`, `input_tokens`, `cached_input_tokens`, `output_tokens`, `reasoning_output_tokens`, `quality`, `cache_write_input_tokens`.

## Oracle and controls

- **Independent oracle:** allowed top-level and `usage` keys are derived from the wire schema, not from capture/storage code. Synthetic sentinels are placed only in non-allowlisted raw inputs, HTTP response bodies and exception text; a sink is rejected if any sentinel appears in `payload_json`, `last_error_code`, `lease_owner`, `local_diagnostics`, `collector_checkpoints`, `local_sessions`, the emergency spool or `capture-warning.json`.
- **Positive controls:** known-valid events are accepted, normalized allowlisted fields persist (`project_slug`, `model`, `usage.input_tokens`), a 200 accepted ACK marks the event acked, and a 413 split delivers both halves with their original event IDs exactly once. A sink scan finds `synthetic-project` in the stored payload, showing the scan is not vacuous.
- **Negative controls:** unknown top-level and nested `usage` fields are rejected by `validate_event`, `Outbox.capture` and both closed wire schemas; an invalid envelope in the hook process fails open silently and stores only `capture_failed`; a tampered stored envelope is quarantined and never claimed; 401/403/429/503/400 responses with sentinel-laden bodies store only fixed codes and no sentinel; stdout, stderr and Python log records remain sentinel-free.
- **Mutation controls:** three deliberate leaks (an extra `prompt` field on an event, a sentinel used as a stored code, and a sentinel in diagnostic details) are rejected by the oracle (`3 mutants rejected` in the verifier output).
- **Cleanup/retry codes:** the fixed allowed code set is closed; any new code must be added deliberately to the verifier and to this document.

## Reproduce

From the repository root with the project installed (offline; no network or credentials):

```sh
python -B verification/telemetry-minimization/check.py
python -m pytest tests/test_telemetry_minimization.py tests/test_outbox.py tests/test_transport.py tests/test_contract_capture.py
```

The verifier prints `PASS: telemetry minimization: 24 checks, 6 synthetic sentinels, 3 mutants rejected` (counts may grow with added controls). The pytest module also runs the hook entrypoint as a subprocess on synthetic projects, confirming exit 0 with empty stdout/stderr, allowlisted persisted fields and no sentinel in SQLite or spool sinks. CI runs the suite on Linux and Windows without network access.

## Safe triage steps

1. Do not print, paste or upload event payloads, spool files, database rows or journal contents while triaging; they may contain sanitized metadata or legacy private data.
2. Inspect only fixed diagnostics codes (`agentops status` / `Outbox.status()` counts, `local_diagnostics.code`) and event states (`pending`, `inflight`, `acked`, `quarantined`). Do not clear or delete the outbox, spool or diagnostics as a first response.
3. If a credential is suspected of exposure, revoke/rotate that device token using the existing operator workflow; never copy the credential into an issue, log or PR.
4. Preserve the database, spool and warning file for operator inspection. A legacy or tampered pending envelope is quarantined before upload automatically; do not hand-edit `payload_json` to bypass validation.
5. Report a suspected defect with the repository, commit SHA, fixed diagnostic code, state counts and reproduction flags only. Do not include raw prompts, responses, paths, credentials or snapshots in the report.
6. Removal of already-stored records or backups is a separate retention concern (#242); this verifier neither performs nor authorizes deletion.

## Limitations

- Synthetic sentinel checks cannot prove that every possible secret-like value is absent from allowlisted label fields; `docs/security.md` notes an arbitrary secret resembling an ordinary label cannot be identified by syntax.
- Earlier databases, backups and operator-exported archives may still contain legacy metadata; this suite does not scan them.
- API server/Cloudflare/Neon logs and operating-system logging are outside this offline harness; existing `services/api/tests/contract.test.ts` covers fixed response codes and rejection without DB access.
- Passing this verifier is bounded verification evidence, not a production security sign-off or a substitute for independent review.