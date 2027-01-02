# Telemetry minimization verification across retries and diagnostics (#247)

Offline, synthetic verification that prompt, response, raw error, transcript, credential and personal-path values do not reach the local telemetry sinks or retry diagnostics. This directory is verification-only: it changes no capture, transport, API, schema or configuration behavior.

## Scope and risk

- **Risk:** L2 (verification harness and documentation only; no runtime behavior changed). The verifier reads the existing implementation and derives its permitted-field oracle from the versioned wire schema.
- **In scope:** `agentops.capture` normalization and hook entrypoint, `agentops.storage.Outbox` (SQLite outbox, emergency spool, warning file, diagnostics, quarantine), `agentops.transport` retry/rejection/split/recovery paths, the schema boundary, and captured stdout/stderr/log records.
- **Out of scope:** remote API/Cloudflare/Neon logs, database server storage, OS-level logs, earlier databases/backups, quarantined operator-tampered payloads (preserved for inspection by design and never uploaded/exported), and successful user-declared labels. Those are not asserted by this suite.
- **Isolation and synthetic metadata:** the standalone verifier points `CODEX_HOME` at an empty temporary directory for the duration of the run and restores the previous environment value afterward, so it never reads the user's Codex configuration. Every synthetic event and raw hook fixture carries external `{"synthetic": true, ...}` metadata outside the closed production envelope, matching `tests/fixtures/event.json`.

## Boundary map

| Stage | Input | Permitted content | Unknown/disallowed treatment |
| --- | --- | --- | --- |
| Codex hook intake (`normalize_native`) | Raw provider hook JSON, which may contain `prompt`, `response`, `error`, `transcript`, `api_key`, `metadata` and arbitrary extra keys | Projection of allowlisted fields only: identity, labels, model, timestamps, status, bounded `usage` counters | Extra raw keys are dropped before validation; the normalized event is validated against `schemas/telemetry-event.v1.schema.json` (`additionalProperties: false`) |
| Hook process (`python -m agentops.capture`) | Bounded stdin (max 1 MiB) | One validated canonical event stored locally (setup creates the database schema; the hook never migrates) | Fail-open: no stdout/stderr, exit 0 on telemetry errors; diagnostics store only a fixed code. The verifier pre-initializes the outbox as setup would |
| Local outbox (`Outbox.capture` / `insert`) | Canonical event | `payload_json` = canonical validated event; emergency spool file = the same event JSON | Unknown top-level or nested `usage` fields raise before any row/spool write. On a SQLite error the event is written to the emergency spool and `capture-warning.json` stores only a fixed code; spool import returns it to SQLite with the same event ID. A tampered legacy stored envelope is quarantined at claim with `last_error_code=invalid_event` and is not uploaded or exported (the quarantined payload is preserved for operator inspection) |
| Delivery (`agentops.transport.sync_once` / `send`) | Stored events and HTTP responses | Request body contains only stored events; durable state stores state, attempt count and fixed codes | Response bodies, server messages, transport exception text and request headers are never persisted as diagnostic content. 401/403 -> `credential_rejected` (+ fixed diagnostic), 429 -> `rate_limited`, 5xx/4xx/transport exception -> `transport_failure`, 413 -> batch split/`batch_split`/`event_too_large`, per-event rejections -> the ingest-response schema code (`invalid_event`, `event_id_conflict`, `device_mismatch`, `project_unregistered`, `session_source_conflict`). httpx may emit request-level log records (method/URL/status) without bodies; captured records are checked sentinel-free |
| API ingestion (`services/api`) | Batch JSON | Valid event fields only; responses contain fixed status/code values | `ingest-request.v1` is closed on the batch envelope and `telemetry-event.v1` is closed on event and `usage` fields (`additionalProperties: false`). Unknown event fields are rejected per event as `invalid_event`; unknown batch envelope fields fail the request as `invalid_batch`. Existing vitest coverage in `services/api/tests/contract.test.ts` checks rejection without a DB query and fixed response codes |
| Diagnostics (`local_diagnostics`, `capture-warning.json`) | Fixed operator-safe code | `code` string only (diagnostics rows use `safe_details_json={}`; the warning file is `{"code": ...}`) | Callers pass fixed codes only; exception text, payloads and personal paths are never stored |

The authoritative permitted field list is `schemas/telemetry-event.v1.schema.json`; the verifier reads `properties` from that file at runtime rather than duplicating the list. At the time of writing the top-level fields are: `schema_version`, `event_id`, `event_kind`, `device_id`, `project_id`, `project_slug`, `agent_provider`, `model_provider`, `account_alias`, `native_session_id`, `native_turn_id`, `native_agent_id`, `native_attempt_id`, `source_record_id`, `source`, `adapter_version`, `agent_version`, `model`, `observed_effort`, `billing_mode`, `billing_mode_source`, `status`, `occurred_at`, `captured_at`, `time_source`, `usage`, `config_revision`, `task_id`; `usage` permits only `semantics`, `input_tokens`, `cached_input_tokens`, `output_tokens`, `reasoning_output_tokens`, `quality`, `cache_write_input_tokens`.

## Oracle and controls

- **Independent oracle:** allowed top-level and `usage` keys are derived from the wire schema, not from capture/storage code. Synthetic sentinels are placed only in non-allowlisted raw inputs, HTTP response bodies and a raised transport exception; a persisted sink is rejected if any sentinel appears in `payload_json`, `last_error_code`, `lease_owner`, `local_diagnostics.code`, `local_diagnostics.safe_details_json`, `collector_checkpoints.state_json`, `local_sessions`, the emergency spool directory or `capture-warning.json`.
- **Positive controls:** known-valid events are accepted, normalized allowlisted fields persist (`project_slug`, `model`, `usage.input_tokens`), and the stored payload contains `synthetic-project`; `model_provider` is `None` under the isolated empty `CODEX_HOME`; a 200 accepted ACK marks the event acked; a 413 split delivers both halves with their original event IDs exactly once; a forced SQLite failure writes the event to the emergency spool with a fixed warning code and recovers through `import_spool` with the same event ID; the log-capture mechanism detects a planted log sentinel.
- **Negative controls:** unknown top-level and nested `usage` fields are rejected by `validate_event`, `Outbox.capture` and the `telemetry-event` schema; unknown batch envelope fields are rejected by the `ingest-request` schema; the hook fails open silently on an invalid envelope and records only `capture_failed`; a tampered stored envelope is quarantined at claim and never uploaded; 401/403/429/503/400 and a transport exception carrying sentinel text leave only fixed codes and no sentinel; stdout/stderr and captured log records remain sentinel-free; path checks detect both raw and JSON-escaped Windows paths.
- **Leak controls:** five deliberately planted leaks are detected by the oracle/scanner in real persisted sinks: an extra `prompt` field in a stored outbox `payload_json`, a sentinel in a stored `last_error_code`, a sentinel in `local_diagnostics.safe_details_json`, a sentinel in an emergency-spool file, and a sentinel in `capture-warning.json`. These are detector self-controls over real persisted sinks; they do not mutate production source code and are not reported as source mutants.
- **Fixed codes:** the allowed operator-safe code set is closed; any new code must be added deliberately to the verifier and to this document.

## Reproduce

From the repository root with the project installed (offline; no network or credentials):

```sh
python -B verification/telemetry-minimization/check.py
python -m pytest tests/test_telemetry_minimization.py tests/test_outbox.py tests/test_transport.py tests/test_contract_capture.py
```

The verifier prints `PASS: telemetry minimization: 27 checks, 6 synthetic sentinels, 5 leak controls detected` at this revision (counts may grow with added controls). The pytest module also runs the hook entrypoint as a subprocess on synthetic projects, confirming exit 0 with empty stdout/stderr, allowlisted persisted fields and no sentinel in SQLite or spool sinks. CI runs the suite on Linux and Windows without network access.

## Safe triage steps

1. Do not print, paste or upload event payloads, spool files, database rows or journal contents while triaging; they may contain sanitized metadata or legacy private data.
2. Inspect only fixed diagnostics codes (`agentops status` / `Outbox.status()` counts, `local_diagnostics.code`) and event states (`pending`, `inflight`, `acked`, `quarantined`). Do not clear or delete the outbox, spool, quarantine files or diagnostics as a first response.
3. If a credential is suspected of exposure, revoke/rotate that device token using the existing operator workflow; never copy the credential into an issue, log or PR.
4. Preserve the database, spool and warning file for operator inspection. A legacy or tampered pending envelope is quarantined before upload automatically; do not hand-edit `payload_json` to bypass validation.
5. Report a suspected defect with the repository, commit SHA, fixed diagnostic code, state counts and reproduction flags only. Do not include raw prompts, responses, paths, credentials or snapshots in the report.
6. Removal of already-stored records, quarantined files or backups is a separate retention concern (#242); this verifier neither performs nor authorizes deletion.

## Limitations

- Synthetic sentinel checks cannot prove that every possible secret-like value is absent from allowlisted label fields; `docs/security.md` notes an arbitrary secret resembling an ordinary label cannot be identified by syntax.
- Earlier databases, backups and operator-exported archives may still contain legacy metadata; this suite does not scan them. A deliberately tampered or legacy pending row containing private data is quarantined but preserved locally for operator inspection; it is not uploaded or exported.
- API server/Cloudflare/Neon logs and operating-system logging are outside this offline harness; existing `services/api/tests/contract.test.ts` covers fixed response codes and rejection without DB access.
- The verifier uses an in-process mock HTTP transport; real network I/O, real credentials and real API responses are not exercised.
- Passing this verifier is bounded verification evidence, not a production security sign-off or a substitute for independent review.