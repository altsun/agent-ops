"""Sentinel-based telemetry minimization checks across capture, outbox and retries."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from jsonschema import ValidationError

from agentops.contract import validate_event, validator
from agentops.settings import Settings
from agentops.storage import Outbox
from agentops.transport import sync_once

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "verification/telemetry-minimization/check.py"
SCHEMA = json.loads(
    (ROOT / "schemas/telemetry-event.v1.schema.json").read_text(encoding="utf-8")
)
ALLOWED = frozenset(SCHEMA["properties"])
USAGE_ALLOWED = frozenset(SCHEMA["properties"]["usage"]["anyOf"][0]["properties"])
DEVICE_ID = "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c"
PROJECT_ID = "eb31aa79-d251-49ce-bf64-a265565a4dd7"
SENTINELS = (
    "SYNTHETIC-SENTINEL-PROMPT-7f3a",
    "SYNTHETIC-SENTINEL-RESPONSE-7f3a",
    "SYNTHETIC-SENTINEL-ERROR-7f3a",
    "SYNTHETIC-SENTINEL-TRANSCRIPT-7f3a",
    "SYNTHETIC-SENTINEL-CREDENTIAL-7f3a",
    "SYNTHETIC-SENTINEL-PERSONALPATH-7f3a",
)
SAFE_CODES = frozenset({
    "credential_rejected", "rate_limited", "transport_failure", "batch_split",
    "time_budget", "event_too_large", "invalid_event", "event_id_conflict",
    "device_mismatch", "project_unregistered", "session_source_conflict", "missing_ack",
    "capture_failed", "capture_input_too_large", "invalid_event_conflict",
})


def base_event() -> dict[str, object]:
    fixture = json.loads((ROOT / "tests/fixtures/event.json").read_text(encoding="utf-8"))
    assert fixture["synthetic"] is True
    return fixture["event"]


def sentinel_present(value: object) -> bool:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, default=str)
    return any(item in text for item in SENTINELS)


def serialized_contains_path(serialized: str, path: Path) -> bool:
    lowered = serialized.lower()
    candidates = {str(path), path.as_posix(), json.dumps(str(path))[1:-1]}
    return any(candidate and candidate.lower() in lowered for candidate in candidates)


def write_project(tmp_path: Path) -> tuple[Path, Path]:
    project = tmp_path / "project"
    project.mkdir()
    (project / ".agentops.yaml").write_text(
        "schema_version: 1\n"
        f"project:\n  id: {PROJECT_ID}\n  slug: synthetic-project\n"
        "telemetry:\n  billing_mode: chatgpt_subscription\n",
        encoding="utf-8",
    )
    data = tmp_path / "data"
    data.mkdir()
    (data / "config.json").write_text(json.dumps({
        "device_id": DEVICE_ID, "api_url": "http://127.0.0.1:1", "environment": "test",
    }), encoding="utf-8")
    return project, data


def run_capture(project: Path, data: Path, tmp_path: Path, mode: str, payload: object):
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT / "src"),
        "AGENTOPS_DATA_DIR": str(data),
        "PYTHON_DOTENV_DISABLED": "1",
        "PYTHON_KEYRING_BACKEND": "keyring.backends.null.Keyring",
        "CODEX_HOME": str(tmp_path / "codex-home"),
    }
    return subprocess.run(
        [sys.executable, "-m", "agentops.capture", mode],
        cwd=project,
        env=env,
        input=json.dumps(payload).encode("utf-8"),
        capture_output=True,
        timeout=60,
        check=False,
    )


def sqlite_sink_text(data: Path) -> str:
    db = sqlite3.connect(data / "events.db")
    try:
        chunks = []
        for table in ("outbox", "local_diagnostics", "local_sessions", "collector_checkpoints"):
            rows = db.execute(f"SELECT * FROM {table}").fetchall()
            chunks.append(json.dumps(rows, default=str))
        return "\n".join(chunks)
    finally:
        db.close()


def test_verifier_passes():
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHON_DOTENV_DISABLED": "1"}
    result = subprocess.run(
        [sys.executable, "-B", str(CHECK)],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=120, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    assert "PASS: telemetry minimization:" in result.stdout
    assert "27 checks, 6 synthetic sentinels, 5 leak controls detected" in result.stdout


def test_capture_hook_drops_raw_context_and_stays_silent(tmp_path):
    project, data = write_project(tmp_path)
    Outbox(data).initialize()
    raw_fixture = {
        "synthetic": True,
        "description": "Fictional hook payload with sentinel fields; not telemetry",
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
    result = run_capture(project, data, tmp_path, "codex", raw_fixture["payload"])
    assert result.returncode == 0
    assert result.stdout == b"" and result.stderr == b""
    db = sqlite3.connect(data / "events.db")
    try:
        rows = db.execute("SELECT payload_json FROM outbox").fetchall()
    finally:
        db.close()
    assert len(rows) == 1
    stored = json.loads(rows[0][0])
    assert set(stored) <= ALLOWED
    assert set(stored) == set(SCHEMA["required"])
    assert stored["usage"] is not None and set(stored["usage"]) <= USAGE_ALLOWED
    assert stored["project_slug"] == "synthetic-project"
    assert stored["model"] == "synthetic-model"
    assert stored["usage"]["input_tokens"] == 12000
    assert not sentinel_present(rows[0][0])
    assert not serialized_contains_path(rows[0][0], tmp_path)
    assert not serialized_contains_path(rows[0][0], project)
    assert not sentinel_present(sqlite_sink_text(data))
    assert not (data / "capture-warning.json").exists()
    assert not list((data / "emergency-spool").glob("*"))


def test_capture_invalid_envelope_fails_open_and_persists_no_sentinel(tmp_path):
    project, data = write_project(tmp_path)
    Outbox(data).initialize()
    bad = {**base_event(), "prompt": SENTINELS[0]}
    result = run_capture(project, data, tmp_path, "canonical-test", bad)
    assert result.returncode == 0
    assert result.stdout == b"" and result.stderr == b""
    db = sqlite3.connect(data / "events.db")
    try:
        assert db.execute("SELECT count(*) FROM outbox").fetchone()[0] == 0
        diagnostics = db.execute("SELECT code, safe_details_json FROM local_diagnostics").fetchall()
    finally:
        db.close()
    assert diagnostics and {row[0] for row in diagnostics} <= SAFE_CODES
    assert diagnostics == [("capture_failed", "{}")]
    assert not sentinel_present(sqlite_sink_text(data))
    assert not (data / "capture-warning.json").exists()


def test_sqlite_failure_spool_warning_and_recovery_are_sentinel_free(tmp_path):
    event = base_event()
    box = Outbox(tmp_path / "data-spool")
    box.root.mkdir()
    box.path.mkdir()  # a directory in place of events.db forces sqlite3.Error
    assert box.capture(event) == "spool"
    spool_files = list(box.spool.glob("*.json"))
    assert len(spool_files) == 1
    text = spool_files[0].read_text(encoding="utf-8")
    assert "synthetic-project" in text and not sentinel_present(text)
    box.diagnose("capture_failed")
    warning = box.root / "capture-warning.json"
    assert json.loads(warning.read_text(encoding="utf-8")) == {"code": "capture_failed"}
    assert not sentinel_present(json.loads(warning.read_text(encoding="utf-8")))
    box.path.rmdir()
    box.initialize()
    box.import_spool()
    assert box.status()["spool_count"] == 0
    assert box.status()["counts"] == {"pending": 1}
    claimed = box.claim("synthetic-worker")
    assert len(claimed) == 1 and claimed[0]["event_id"] == event["event_id"]
    assert not sentinel_present(sqlite_sink_text(tmp_path / "data-spool"))


@pytest.mark.parametrize(("status", "expected"), [
    (401, "credential_rejected"), (403, "credential_rejected"),
    (429, "rate_limited"), (503, "transport_failure"), (400, "transport_failure"),
])
def test_retry_rejections_store_fixed_codes_without_response_body(
    tmp_path, caplog, status, expected
):
    event = base_event()
    box = Outbox(tmp_path / "data")
    box.initialize()
    box.capture(event)
    settings = Settings(device_id=DEVICE_ID, api_url="http://127.0.0.1:1", environment="test")

    def handler(request: httpx.Request) -> httpx.Response:
        headers = {"Retry-After": "3"} if status == 429 else {}
        return httpx.Response(status, text="Bearer " + SENTINELS[2], headers=headers)

    with caplog.at_level("DEBUG"):
        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            delivered = sync_once(box, settings, "synthetic-upload-token", client=client, budget=10)
    assert delivered == 0
    with box.connection() as db:
        row = db.execute("SELECT state, last_error_code, payload_json FROM outbox").fetchone()
    assert row["state"] == "pending"
    assert row["last_error_code"] == expected and row["last_error_code"] in SAFE_CODES
    assert not sentinel_present(row["payload_json"])
    assert not sentinel_present(sqlite_sink_text(tmp_path / "data"))
    assert not sentinel_present(caplog.text)
    assert not list((tmp_path / "data" / "emergency-spool").glob("*"))


def test_unknown_fields_fail_closed_and_allowed_fields_persist(tmp_path):
    event = base_event()
    valid = validator("telemetry-event")
    valid.validate(event)
    with pytest.raises(ValidationError):
        valid.validate({**event, "prompt": SENTINELS[0]})
    with pytest.raises(ValidationError):
        valid.validate({**event, "usage": {**event["usage"], "prompt": SENTINELS[0]}})
    request_validator = validator("ingest-request")
    batch = {"schema_version": 1, "batch_id": "5e90db91-0fb0-4908-8b29-57238bfeb718",
             "events": [event]}
    request_validator.validate(batch)
    with pytest.raises(ValidationError):
        request_validator.validate({**batch, "prompt": SENTINELS[0]})

    box = Outbox(tmp_path / "data")
    box.initialize()
    for bad in ({**event, "prompt": SENTINELS[0]},
                {**event, "usage": {**event["usage"], "prompt": SENTINELS[0]}}):
        with pytest.raises((ValueError, ValidationError)):
            validate_event(bad)
        with pytest.raises((ValueError, ValidationError)):
            box.capture(bad)
    assert box.status()["counts"] == {}
    assert box.status()["spool_count"] == 0
    assert not sentinel_present(sqlite_sink_text(tmp_path / "data"))
    assert box.capture(event) == "sqlite"
    payload = box.existing_payload(event["event_id"])
    assert payload and "synthetic-project" in payload
    assert not sentinel_present(payload)
    assert sentinel_present({"detail": SENTINELS[0]})
