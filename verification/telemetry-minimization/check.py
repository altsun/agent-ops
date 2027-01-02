"""Offline verification of telemetry minimization across local sinks and retries.

Synthetic sentinel values only. No network: HTTP is an in-process mock transport.
The permitted-field oracle is derived from the versioned wire schema, not from
the capture or storage implementation.

Run from the repository root with the project installed:
    python -B verification/telemetry-minimization/check.py
"""

from __future__ import annotations

import contextlib
import io
import json
import logging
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


def event_keys_allowed(event: dict[str, Any]) -> bool:
    if not isinstance(event, dict) or not set(event) <= ALLOWED:
        return False
    usage = event.get("usage")
    return usage is None or (isinstance(usage, dict) and set(usage) <= USAGE_ALLOWED)


def make_event(event_id: str | None = None) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "event_id": event_id or "1a90db91-0fb0-4908-8b29-57238bfeb714",
        "event_kind": "model.request.finished",
        "device_id": DEVICE_ID,
        "project_id": PROJECT_ID,
        "project_slug": "synthetic-project",
        "agent_provider": "codex",
        "model_provider": "openai",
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
    }


def scan_sinks(box: Outbox) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}

    def record(label: str, value: Any) -> None:
        found = sentinel_hits(value)
        if found:
            hits.setdefault(label, []).extend(found)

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
    for path in sorted(box.spool.glob("*")):
        record("spool.file", path.read_text(encoding="utf-8", errors="replace"))
    warning = box.root / "capture-warning.json"
    if warning.exists():
        record("capture-warning.json", warning.read_text(encoding="utf-8", errors="replace"))
    return hits


def stored_codes(box: Outbox) -> set[str]:
    codes: set[str] = set()
    with box.connection() as db:
        for row in db.execute(
            "SELECT last_error_code FROM outbox WHERE last_error_code IS NOT NULL"
        ):
            codes.add(str(row["last_error_code"]))
        for row in db.execute("SELECT code FROM local_diagnostics"):
            codes.add(str(row["code"]))
    warning = box.root / "capture-warning.json"
    if warning.exists():
        value = json.loads(warning.read_text(encoding="utf-8"))
        if isinstance(value, dict) and isinstance(value.get("code"), str):
            codes.add(value["code"])
    return codes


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


def run_sync(box: Outbox, handler) -> tuple[int, list[dict[str, Any]], str]:
    settings = Settings(device_id=DEVICE_ID, api_url="http://127.0.0.1:1", environment="test")
    seen: list[dict[str, Any]] = []
    requests: list[dict[str, Any]] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        requests.append({
            "path": request.url.path,
            "event_ids": [e["event_id"] for e in body["events"]],
        })
        return handler(request, body)

    stdout, stderr = io.StringIO(), io.StringIO()
    records: list[str] = []
    handler_log = logging.Handler()
    handler_log.emit = lambda record: records.append(record.getMessage())  # type: ignore[method-assign]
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
    return delivered, requests, output


def verify() -> dict[str, int]:
    checks = 0
    with tempfile.TemporaryDirectory(prefix="agentops-minimization-") as tmp_name:
        tmp = Path(tmp_name)
        project = tmp / "project"
        project.mkdir()
        (project / ".agentops.yaml").write_text(
            "schema_version: 1\n"
            f"project:\n  id: {PROJECT_ID}\n  slug: synthetic-project\n"
            "telemetry:\n  billing_mode: chatgpt_subscription\n",
            encoding="utf-8",
        )
        raw = {
            "hook_event_name": "PostModelRequest", "cwd": str(project),
            "session_id": "synthetic-session", "turn_id": "synthetic-turn",
            "model": "synthetic-model", "request_id": "synthetic-request",
            "attempt_number": 1,
            "token_usage": {"input_tokens": 12000, "cached_input_tokens": 8000,
                            "output_tokens": 2500},
            "prompt": SENTINELS[0], "response": SENTINELS[1], "error": SENTINELS[2],
            "transcript": SENTINELS[3], "api_key": SENTINELS[4],
            "metadata": {"path": SENTINELS[5]}, "unknown_envelope": "dropped",
        }
        normalized = normalize_native(raw, DEVICE_ID)
        checks += 1
        assert event_keys_allowed(normalized), "normalized event escaped the schema allowlist"
        assert not sentinel_hits(canonical(normalized)), (
            "raw hook sentinel reached normalized event"
        )
        assert str(tmp) not in canonical(normalized), "cwd path reached normalized event"
        checks += 1
        assert normalized["event_kind"] == "model.request.finished"
        assert normalized["usage"]["input_tokens"] == 12000
        assert normalized["model"] == "synthetic-model"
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
            raise AssertionError("wire schema accepted an unknown telemetry field")
        box = Outbox(tmp / "data")
        box.initialize()
        assert box.capture(normalized) == "sqlite"
        payload = box.existing_payload(normalized["event_id"])
        checks += 1
        assert payload and "synthetic-project" in payload, "positive control: allowed field missing"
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

        # Transport retry/rejection paths with sentinel-laden response bodies.
        def responder_for(status: int, *, retry_after: str | None = None, body: str | None = None):
            def handler(request: httpx.Request, batch: dict[str, Any]) -> httpx.Response:
                headers = {"Retry-After": retry_after} if retry_after is not None else {}
                return httpx.Response(status, text=body or SENTINELS[1], headers=headers)
            return handler

        scenarios = [
            ("unauthorized", responder_for(401, body='{"code":"' + SENTINELS[2] + '"}')),
            ("forbidden", responder_for(403, body=SENTINELS[2])),
            ("rate-limited", responder_for(429, retry_after="7", body=SENTINELS[2])),
            ("unavailable", responder_for(503, body=SENTINELS[2])),
            ("bad-request", responder_for(400, body=SENTINELS[2])),
        ]
        for name, handler in scenarios:
            reset_attempts(box)
            delivered, requests, _ = run_sync(box, handler)
            assert delivered == 0, name
            assert requests, f"{name}: no request observed"
            assert not scan_sinks(box), f"{name}: sentinel reached a local sink"
            assert stored_codes(box) <= SAFE_CODES, f"{name}: non-fixed code stored"
            with box.connection() as db:
                row = db.execute("SELECT state, last_error_code FROM outbox WHERE event_id=?",
                                 (normalized["event_id"],)).fetchone()
            assert row["state"] == "pending" and row["last_error_code"] in SAFE_CODES, name
            expected_code = {
                "unauthorized": "credential_rejected", "forbidden": "credential_rejected",
                "rate-limited": "rate_limited", "unavailable": "transport_failure",
                "bad-request": "transport_failure",
            }[name]
            assert row["last_error_code"] == expected_code, (name, row["last_error_code"])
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
        delivered, _, _ = run_sync(box, lambda request, batch: response_200(request, rejected))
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
        first = make_event("1a90db91-0fb0-4908-8b29-57238bfeb714")
        second = make_event("2b90db91-0fb0-4908-8b29-57238bfeb715")
        split_box.capture(first)
        split_box.capture(second)
        call_count = {"value": 0}

        def split_handler(request: httpx.Request, batch: dict[str, Any]) -> httpx.Response:
            call_count["value"] += 1
            if len(batch["events"]) > 1:
                return httpx.Response(413, text=SENTINELS[2])
            return response_200(request)

        delivered, requests, _ = run_sync(split_box, split_handler)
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
        accepted_box.capture(make_event("3c90db91-0fb0-4908-8b29-57238bfeb716"))
        delivered, _, _ = run_sync(accepted_box, lambda request, batch: response_200(request))
        assert delivered == 1 and accepted_box.status()["counts"] == {"acked": 1}
        assert not scan_sinks(accepted_box)
        checks += 1

        # Malformed stored envelope is quarantined before upload and never sent.
        quarantine_box = Outbox(tmp / "data-quarantine")
        quarantine_box.initialize()
        clean = make_event("4d90db91-0fb0-4908-8b29-57238bfeb717")
        quarantine_box.insert(clean)
        with quarantine_box.connection() as db:
            db.execute("UPDATE outbox SET payload_json=? WHERE event_id=?",
                       (json.dumps({**clean, "prompt": SENTINELS[0]}), clean["event_id"]))
        seen_events = quarantine_box.claim("synthetic-worker")
        assert seen_events == [], "invalid stored envelope was claimed for upload"
        assert quarantine_box.status()["counts"] == {"quarantined": 1}
        assert not sentinel_hits(quarantine_box.status())
        checks += 1

    # Mutation controls: the oracle must reject each deliberate leak.
    mutants_killed = 0
    leaky_event = {**normalized, "prompt": SENTINELS[0]}
    if not event_keys_allowed(leaky_event) and sentinel_hits(json.dumps(leaky_event)):
        mutants_killed += 1
    if not stored_codes_all({"SYNTHETIC-SENTINEL-ERROR-7f3a"}):
        mutants_killed += 1
    if sentinel_hits({"detail": SENTINELS[2]}):
        mutants_killed += 1
    assert mutants_killed == 3, "a leak mutation survived the oracle"
    return {"checks": checks, "sentinels": len(SENTINELS), "mutants_rejected": mutants_killed}


def stored_codes_all(codes: set[str]) -> bool:
    return bool(codes) and codes <= SAFE_CODES


def main() -> int:
    result = verify()
    print(
        "PASS: telemetry minimization: "
        f"{result['checks']} checks, {result['sentinels']} synthetic sentinels, "
        f"{result['mutants_rejected']} mutants rejected"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
