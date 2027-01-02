"""Offline verification of telemetry minimization across local sinks and retries.

Synthetic sentinel values only, with external synthetic-fixture metadata. No
network: HTTP is an in-process mock transport. The permitted-field oracle is
derived from the versioned wire schema, not from capture or storage code.
All user configuration is isolated in temporary directories.

Run from the repository root with the project installed:
    python -B verification/telemetry-minimization/check.py
"""

from __future__ import annotations

import contextlib
import io
import json
import logging
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

import httpx
from jsonschema import ValidationError

from agentops.capture import normalize_native
from agentops.contract import canonical, validate_event, validator
from agentops.settings import Settings
from agentops.storage import Outbox
from agentops.transport import sync_once

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads(
    (ROOT / "schemas" / "telemetry-event.v1.schema.json").read_text(encoding="utf-8")
)
ALLOWED = frozenset(SCHEMA["properties"])
USAGE_ALLOWED = frozenset(SCHEMA["properties"]["usage"]["anyOf"][0]["properties"])

DEVICE_ID = "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c"
PROJECT_ID = "eb31aa79-d251-49ce-bf64-a265565a4dd7"
SENTINELS = tuple(
    f"SYNTHETIC-SENTINEL-{name}-7f3a"
    for name in ("PROMPT", "RESPONSE", "ERROR", "TRANSCRIPT", "CREDENTIAL", "PERSONALPATH")
)

# Closed set of fixed, operator-safe codes that may be written to local repositories.
SAFE_CODES = frozenset({
    "credential_rejected", "rate_limited", "transport_failure", "batch_split",
    "time_budget", "event_too_large", "invalid_event", "event_id_conflict",
    "device_mismatch", "project_unregistered", "session_source_conflict", "missing_ack",
    "capture_failed", "capture_input_too_large", "invalid_event_conflict",
})


def sentinel_hits(value: Any) -> list[str]:
    text = value if isinstance(value, str) else json.dumps(
        value, sort_keys=True, default=str, ensure_ascii=True
    )
    return [item for item in SENTINELS if item in text]


def serialized_contains_path(serialized: str, path: Path) -> bool:
    """Detect a path in JSON-escaped or raw form on any OS."""
    lowered = serialized.lower()
    candidates = {str(path), path.as_posix(), json.dumps(str(path))[1:-1]}
    return any(candidate and candidate.lower() in lowered for candidate in candidates)


def event_keys_allowed(event: dict[str, Any]) -> bool:
    if not isinstance(event, dict) or not set(event) <= ALLOWED:
        return False
    usage = event.get("usage")
    return usage is None or (isinstance(usage, dict) and set(usage) <= USAGE_ALLOWED)


def make_event_fixture(event_id: str | None = None) -> dict[str, Any]:
    """Return a fictional event wrapped with external synthetic metadata."""
    return {
        "synthetic": True,
        "description": "Fictional event for offline telemetry-minimization checks; not telemetry",
        "event": {
            "schema_version": 1,
            "event_id": event_id or "1a90db91-0fb0-4908-8b29-57238bfeb714",
            "event_kind": "model.request.finished",
            "device_id": DEVICE_ID,
            "project_id": PROJECT_ID,
            "project_slug": "synthetic-project",
            "agent_provider": "codex",
            "model_provider": None,
            "account_alias": None,
            "native_session_id": "synthetic-session",
            "native_turn_id": None,
            "native_agent_id": None,
            "native_attempt_id": "synthetic-request.1",
            "source_record_id": None,
            "source": "codex_native_hook",
            "adapter_version": "0.1.0",
            "agent_version": None,
            "model": "synthetic-model",
            "observed_effort": None,
            "billing_mode": "chatgpt_subscription",
            "billing_mode_source": "user_config",
            "status": "completed",
            "occurred_at": "2027-01-02T00:00:00Z",
            "captured_at": "2027-01-02T00:00:00Z",
            "time_source": "capture_clock",
            "usage": {
                "semantics": "attempt_delta", "input_tokens": 12000,
                "cached_input_tokens": 8000, "output_tokens": 2500,
                "reasoning_output_tokens": None, "quality": "reported",
                "cache_write_input_tokens": 0,
            },
            "config_revision": None,
            "task_id": None,
        },
    }


def scan_sinks(box: Outbox) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}

    def record(label: str, value: Any) -> None:
        found = sentinel_hits(value)
        if found:
            hits.setdefault(label, []).extend(found)

    try:
        with box.connection() as db:
            for row in db.execute("SELECT payload_json, last_error_code, lease_owner FROM outbox"):
                record("outbox.payload_json", row["payload_json"])
                record("outbox.last_error_code", row["last_error_code"])
                record("outbox.lease_owner", row["lease_owner"])
            for row in db.execute("SELECT code, safe_details_json FROM local_diagnostics"):
                record("diagnostics.code", row["code"])
                record("diagnostics.safe_details_json", row["safe_details_json"])
            for row in db.execute("SELECT state_json FROM collector_checkpoints"):
                record("checkpoints.state_json", row["state_json"])
            for row in db.execute(
                "SELECT session_key, native_session_id, config_revision FROM local_sessions"
            ):
                record("local_sessions", dict(row))
    except sqlite3.Error:
        # The database may be deliberately unavailable while the spool is active.
        pass
    for path in sorted(box.spool.glob("*")):
        record("spool.file", path.read_text(encoding="utf-8", errors="replace"))
    warning = box.root / "capture-warning.json"
    if warning.exists():
        record("capture-warning.json", warning.read_text(encoding="utf-8", errors="replace"))
    return hits


def stored_codes(box: Outbox) -> set[str]:
    codes: set[str] = set()
    try:
        with box.connection() as db:
            for row in db.execute(
                "SELECT last_error_code FROM outbox WHERE last_error_code IS NOT NULL"
            ):
                codes.add(str(row["last_error_code"]))
            for row in db.execute("SELECT code FROM local_diagnostics"):
                codes.add(str(row["code"]))
    except sqlite3.Error:
        pass
    warning = box.root / "capture-warning.json"
    if warning.exists():
        value = json.loads(warning.read_text(encoding="utf-8"))
        if isinstance(value, dict) and isinstance(value.get("code"), str):
            codes.add(value["code"])
    return codes


def stored_codes_all(codes: set[str]) -> bool:
    return bool(codes) and codes <= SAFE_CODES


def reset_attempts(box: Outbox) -> None:
    with box.connection() as db:
        db.execute("UPDATE outbox SET next_attempt_at=0 WHERE state='pending'")


def response_200(request: httpx.Request, rejected: dict[str, Any] | None = None) -> httpx.Response:
    batch = json.loads(request.content)
    results = []
    for event in batch["events"]:
        if rejected is not None and event["event_id"] == rejected["event_id"]:
            results.append(rejected)
        else:
            results.append({"event_id": event["event_id"], "status": "accepted"})
    return httpx.Response(200, json={
        "schema_version": 1, "batch_id": batch["batch_id"],
        "received_at": "2027-01-02T00:00:00Z", "results": results,
    })


def run_sync(box: Outbox, handler) -> tuple[int, list[dict[str, Any]]]:
    settings = Settings(device_id=DEVICE_ID, api_url="http://127.0.0.1:1", environment="test")
    requests: list[dict[str, Any]] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append({
            "path": request.url.path,
            "event_ids": [e["event_id"] for e in body["events"]],
        })
        return handler(request, body)

    stdout, stderr = io.StringIO(), io.StringIO()
    records: list[str] = []

    class ListHandler(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(self.format(record))

    handler_log = ListHandler()
    root_logger = logging.getLogger()
    root_logger.addHandler(handler_log)
    previous_level = root_logger.level
    root_logger.setLevel(logging.DEBUG)
    try:
        with httpx.Client(transport=httpx.MockTransport(wrapped)) as client:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                delivered = sync_once(
                    box, settings, "synthetic-upload-token", client=client, budget=10
                )
    finally:
        root_logger.removeHandler(handler_log)
        root_logger.setLevel(previous_level)
    output = stdout.getvalue() + stderr.getvalue() + "\n".join(records)
    if sentinel_hits(output):
        raise AssertionError("sentinel appeared in captured stdout/stderr/log records")
    if stdout.getvalue() or stderr.getvalue():
        raise AssertionError("transport path emitted process output")
    return delivered, requests


def verify() -> dict[str, int]:
    checks = 0
    with tempfile.TemporaryDirectory(prefix="agentops-minimization-") as tmp_name:
        tmp = Path(tmp_name)
        codex_home = tmp / "codex-home"
        codex_home.mkdir()
        previous_codex_home = os.environ.get("CODEX_HOME")
        os.environ["CODEX_HOME"] = str(codex_home)
        try:
            project = tmp / "project"
            project.mkdir()
            (project / ".agentops.yaml").write_text(
                "schema_version: 1\n"
                f"project:\n  id: {PROJECT_ID}\n  slug: synthetic-project\n"
                "telemetry:\n  billing_mode: chatgpt_subscription\n",
                encoding="utf-8",
            )
            raw_fixture = {
                "synthetic": True,
                "description": (
                    "Fictional hook payload with synthetic sentinel fields; not telemetry"
                ),
                "payload": {
                    "hook_event_name": "PostModelRequest", "cwd": str(project),
                    "session_id": "synthetic-session", "turn_id": "synthetic-turn",
                    "model": "synthetic-model", "request_id": "synthetic-request",
                    "attempt_number": 1,
                    "token_usage": {"input_tokens": 12000, "cached_input_tokens": 8000,
                                    "output_tokens": 2500},
                    "prompt": SENTINELS[0], "response": SENTINELS[1], "error": SENTINELS[2],
                    "transcript": SENTINELS[3], "api_key": SENTINELS[4],
                    "metadata": {"path": SENTINELS[5]}, "unknown_envelope": "dropped",
                },
            }
            assert raw_fixture["synthetic"] is True
            normalized = normalize_native(raw_fixture["payload"], DEVICE_ID)
            checks += 1
            assert event_keys_allowed(normalized), "normalized event escaped the schema allowlist"
            wire = canonical(normalized)
            assert not sentinel_hits(wire), "raw hook sentinel reached normalized event"
            assert not serialized_contains_path(wire, tmp), (
                "temporary path reached normalized event"
            )
            assert not serialized_contains_path(wire, project), (
                "project path reached normalized event"
            )
            checks += 1
            assert normalized["event_kind"] == "model.request.finished"
            assert normalized["usage"]["input_tokens"] == 12000
            assert normalized["model"] == "synthetic-model"
            assert normalized["model_provider"] is None, "isolated CODEX_HOME was not honored"
            checks += 1

            # Unknown fields are rejected for a canonical event, both top-level and nested.
            for bad in ({**normalized, "prompt": SENTINELS[0]},
                        {**normalized, "usage": {**normalized["usage"], "prompt": SENTINELS[0]}}):
                try:
                    validate_event(bad)
                except (ValueError, ValidationError):
                    pass
                else:
                    raise AssertionError("unknown telemetry field was accepted")
                checks += 1

            # Closed wire envelopes: batch envelope unknowns and event/usage unknowns.
            batch = {"schema_version": 1,
                     "batch_id": "5e90db91-0fb0-4908-8b29-57238bfeb718",
                     "events": [normalized]}
            validator("ingest-request").validate(batch)
            try:
                validator("ingest-request").validate({**batch, "prompt": SENTINELS[0]})
            except ValidationError:
                checks += 1
            else:
                raise AssertionError("unknown batch envelope field was accepted")
            for name in ("telemetry-event", "ingest-request"):
                schema = (SCHEMA if name == "telemetry-event" else json.loads(
                    (ROOT / "schemas" / "ingest-request.v1.schema.json").read_text(encoding="utf-8")
                ))
                assert schema.get("additionalProperties") is False, name
                checks += 1
            try:
                validator("telemetry-event").validate({**normalized, "prompt": SENTINELS[0]})
            except ValidationError:
                checks += 1
            else:
                raise AssertionError("telemetry schema accepted an unknown event field")

            box = Outbox(tmp / "data")
            box.initialize()
            assert box.capture(normalized) == "sqlite"
            payload = box.existing_payload(normalized["event_id"])
            checks += 1
            assert payload and "synthetic-project" in payload, (
                "positive control: allowed field missing"
            )
            assert event_keys_allowed(json.loads(payload or "{}"))
            checks += 1
            for bad in ({**normalized, "prompt": SENTINELS[0]},
                        {**normalized, "usage": {**normalized["usage"], "prompt": SENTINELS[0]}}):
                try:
                    box.capture(bad)
                except (ValueError, ValidationError):
                    pass
                else:
                    raise AssertionError("Outbox.capture accepted an unknown telemetry field")
                checks += 1
            assert box.status()["counts"] == {"pending": 1}
            checks += 1
            assert not scan_sinks(box), "sentinel found in local sinks after capture"
            assert stored_codes(box) <= SAFE_CODES
            checks += 1

            # Retry/rejection paths: sentinel-laden response bodies and exception text.
            def responder_for(
                status: int, *, retry_after: str | None = None, body: str | None = None
            ):
                def handler(request: httpx.Request, batch: dict[str, Any]) -> httpx.Response:
                    headers = {"Retry-After": retry_after} if retry_after is not None else {}
                    return httpx.Response(status, text=body or SENTINELS[1], headers=headers)
                return handler

            def raising_handler(request: httpx.Request, batch: dict[str, Any]) -> httpx.Response:
                raise httpx.ConnectError(SENTINELS[2], request=request)

            scenarios = [
                ("unauthorized", responder_for(401, body='{"code":"' + SENTINELS[2] + '"}')),
                ("forbidden", responder_for(403, body=SENTINELS[2])),
                ("rate-limited", responder_for(429, retry_after="7", body=SENTINELS[2])),
                ("unavailable", responder_for(503, body=SENTINELS[2])),
                ("bad-request", responder_for(400, body=SENTINELS[2])),
                ("transport-exception", raising_handler),
            ]
            expected_codes = {
                "unauthorized": "credential_rejected", "forbidden": "credential_rejected",
                "rate-limited": "rate_limited", "unavailable": "transport_failure",
                "bad-request": "transport_failure", "transport-exception": "transport_failure",
            }
            for name, handler in scenarios:
                reset_attempts(box)
                delivered, requests = run_sync(box, handler)
                assert delivered == 0, name
                assert requests, f"{name}: no request observed"
                assert not scan_sinks(box), f"{name}: sentinel reached a local sink"
                assert stored_codes(box) <= SAFE_CODES, f"{name}: non-fixed code stored"
                with box.connection() as db:
                    row = db.execute("SELECT state, last_error_code FROM outbox WHERE event_id=?",
                                     (normalized["event_id"],)).fetchone()
                assert row["state"] == "pending" and row["last_error_code"] in SAFE_CODES, name
                assert row["last_error_code"] == expected_codes[name], (
                    name, row["last_error_code"]
                )
                if name in ("unauthorized", "forbidden"):
                    with box.connection() as db:
                        diagnostic = db.execute(
                            "SELECT safe_details_json FROM local_diagnostics "
                            "WHERE code='credential_rejected'"
                        ).fetchone()
                    assert diagnostic is not None and diagnostic["safe_details_json"] == "{}"
                checks += 1

            # Recovery: a permanent per-event rejection quarantines without losing identity.
            reset_attempts(box)
            rejected = {"event_id": normalized["event_id"], "status": "rejected",
                        "code": "invalid_event", "retryable": False}
            delivered, _ = run_sync(box, lambda request, batch: response_200(request, rejected))
            assert delivered == 0
            with box.connection() as db:
                row = db.execute("SELECT state, last_error_code FROM outbox WHERE event_id=?",
                                 (normalized["event_id"],)).fetchone()
            assert row["state"] == "quarantined" and row["last_error_code"] == "invalid_event"
            assert not scan_sinks(box)
            checks += 1

            # 413 split keeps both event IDs and delivers each half exactly once.
            split_box = Outbox(tmp / "data-split")
            split_box.initialize()
            first_fixture = make_event_fixture("1a90db91-0fb0-4908-8b29-57238bfeb714")
            second_fixture = make_event_fixture("2b90db91-0fb0-4908-8b29-57238bfeb715")
            assert first_fixture["synthetic"] is True and second_fixture["synthetic"] is True
            first, second = first_fixture["event"], second_fixture["event"]
            split_box.capture(first)
            split_box.capture(second)

            def split_handler(request: httpx.Request, batch: dict[str, Any]) -> httpx.Response:
                if len(batch["events"]) > 1:
                    return httpx.Response(413, text=SENTINELS[2])
                return response_200(request)

            delivered, requests = run_sync(split_box, split_handler)
            assert delivered == 2, delivered
            assert len(requests) == 3, requests
            assert {eid for r in requests for eid in r["event_ids"]} == {
                first["event_id"], second["event_id"]
            }
            assert split_box.status()["counts"] == {"acked": 2}
            assert not scan_sinks(split_box)
            assert stored_codes(split_box) <= SAFE_CODES
            checks += 1

            # Positive control for recovery: a fresh pending event follows an accepted ACK.
            accepted_box = Outbox(tmp / "data-accepted")
            accepted_box.initialize()
            accepted_fixture = make_event_fixture("3c90db91-0fb0-4908-8b29-57238bfeb716")
            assert accepted_fixture["synthetic"] is True
            accepted_box.capture(accepted_fixture["event"])
            delivered, _ = run_sync(accepted_box, lambda request, batch: response_200(request))
            assert delivered == 1 and accepted_box.status()["counts"] == {"acked": 1}
            assert not scan_sinks(accepted_box)
            checks += 1

            # SQLite failure falls back to the emergency spool and warning file, then recovers.
            spool_box = Outbox(tmp / "data-spool")
            spool_box.root.mkdir()
            spool_box.path.mkdir()  # a directory in place of events.db forces sqlite3.Error
            spool_fixture = make_event_fixture("4d90db91-0fb0-4908-8b29-57238bfeb717")
            assert spool_fixture["synthetic"] is True
            spool_event = spool_fixture["event"]
            assert spool_box.capture(spool_event) == "spool"
            spool_files = list(spool_box.spool.glob("*.json"))
            assert len(spool_files) == 1
            spool_text = spool_files[0].read_text(encoding="utf-8")
            assert "synthetic-project" in spool_text
            assert event_keys_allowed(json.loads(spool_text)) and not sentinel_hits(spool_text)
            assert not scan_sinks(spool_box)
            spool_box.diagnose("capture_failed")
            warning = spool_box.root / "capture-warning.json"
            assert json.loads(warning.read_text(encoding="utf-8")) == {"code": "capture_failed"}
            assert stored_codes(spool_box) <= SAFE_CODES and not scan_sinks(spool_box)
            spool_box.path.rmdir()
            spool_box.initialize()
            spool_box.import_spool()
            assert spool_box.status()["spool_count"] == 0
            assert spool_box.status()["counts"] == {"pending": 1}
            claimed = spool_box.claim("synthetic-worker")
            assert len(claimed) == 1 and claimed[0]["event_id"] == spool_event["event_id"]
            assert not scan_sinks(spool_box)
            checks += 1

            # A tampered legacy envelope is quarantined before upload (preserved for inspection).
            quarantine_box = Outbox(tmp / "data-quarantine")
            quarantine_box.initialize()
            quarantine_fixture = make_event_fixture("5e90db91-0fb0-4908-8b29-57238bfeb718")
            assert quarantine_fixture["synthetic"] is True
            clean = quarantine_fixture["event"]
            quarantine_box.insert(clean)
            with quarantine_box.connection() as db:
                db.execute("UPDATE outbox SET payload_json=? WHERE event_id=?",
                           (json.dumps({**clean, "prompt": SENTINELS[0]}), clean["event_id"]))
            assert quarantine_box.claim("synthetic-worker") == []
            assert quarantine_box.status()["counts"] == {"quarantined": 1}
            assert not sentinel_hits(quarantine_box.status())
            checks += 1

            # Positive control: the log-capture mechanism detects a synthetic planted leak.
            log_records: list[str] = []

            class ProbeHandler(logging.Handler):
                def emit(self, record: logging.LogRecord) -> None:
                    log_records.append(self.format(record))

            probe = ProbeHandler()
            logging.getLogger().addHandler(probe)
            try:
                logging.getLogger("agentops.synthetic-probe").error("probe " + SENTINELS[2])
            finally:
                logging.getLogger().removeHandler(probe)
            assert sentinel_hits("\n".join(log_records)), (
                "log capture did not detect planted sentinel"
            )
            checks += 1

            # Leak controls against real persisted sinks: the scanner/oracle must detect each.
            leak_controls = 0
            leak_box = Outbox(tmp / "leak-box")
            leak_box.initialize()
            leak_fixture = make_event_fixture("6e90db91-0fb0-4908-8b29-57238bfeb719")
            assert leak_fixture["synthetic"] is True
            leak_box.capture(leak_fixture["event"])
            leaky_event = {**leak_fixture["event"], "prompt": SENTINELS[0]}
            with leak_box.connection() as db:
                db.execute("UPDATE outbox SET payload_json=? WHERE event_id=?",
                           (json.dumps(leaky_event), leaky_event["event_id"]))
            hits = scan_sinks(leak_box)
            assert "outbox.payload_json" in hits, hits
            assert not event_keys_allowed(leaky_event)
            leak_controls += 1
            with leak_box.connection() as db:
                db.execute("UPDATE outbox SET last_error_code=?", (SENTINELS[2],))
            hits = scan_sinks(leak_box)
            assert "outbox.last_error_code" in hits, hits
            assert not stored_codes_all(stored_codes(leak_box))
            leak_controls += 1
            with leak_box.connection() as db:
                db.execute("INSERT INTO local_diagnostics VALUES(?,?,?,?)",
                           ("7e90db91-0fb0-4908-8b29-57238bfeb71a", "probe", 0.0,
                            json.dumps({"detail": SENTINELS[2]})))
            hits = scan_sinks(leak_box)
            assert "diagnostics.safe_details_json" in hits, hits
            leak_controls += 1
            leak_box.spool.mkdir(parents=True, exist_ok=True)
            (leak_box.spool / "leak.json").write_text(
                json.dumps({"synthetic": True, "prompt": SENTINELS[2]}), encoding="utf-8"
            )
            hits = scan_sinks(leak_box)
            assert "spool.file" in hits, hits
            leak_controls += 1
            (leak_box.root / "capture-warning.json").write_text(
                json.dumps({"code": SENTINELS[2]}), encoding="utf-8"
            )
            hits = scan_sinks(leak_box)
            assert "capture-warning.json" in hits, hits
            assert not stored_codes_all(stored_codes(leak_box))
            leak_controls += 1
            assert leak_controls == 5, leak_controls
            return {
                "checks": checks, "sentinels": len(SENTINELS),
                "leak_controls": leak_controls,
            }
        finally:
            if previous_codex_home is None:
                os.environ.pop("CODEX_HOME", None)
            else:
                os.environ["CODEX_HOME"] = previous_codex_home


def main() -> int:
    result = verify()
    print(
        "PASS: telemetry minimization: "
        f"{result['checks']} checks, {result['sentinels']} synthetic sentinels, "
        f"{result['leak_controls']} leak controls detected"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
