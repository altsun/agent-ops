"""Actual entrypoint -> durable outbox -> HTTP TypeScript API -> PostgreSQL -> CLI."""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest

from agentops.settings import Settings, save_settings
from agentops.storage import Outbox
from agentops.transport import sync_once

pytestmark = [pytest.mark.e2e, pytest.mark.skipif(
    not os.environ.get("AGENTOPS_E2E_URL"), reason="use npm run test:e2e")]


def test_capture_to_cost_report_and_lost_ack_replay(tmp_path, event, monkeypatch):
    root = tmp_path / "data"
    endpoint = os.environ["AGENTOPS_E2E_URL"]
    settings = Settings(device_id=event["device_id"], api_url=endpoint, environment="test")
    save_settings(root, settings)
    box = Outbox(root)
    box.initialize()
    inputs = [event, {**event, "event_id": str(uuid4()), "model": "unpriced-model"},
              {**event, "event_id": str(uuid4()), "usage": None},
              {**event, "event_id": str(uuid4()),
               "usage": {**event["usage"], "cache_write_input_tokens": 3000}}]
    env = {**os.environ, "AGENTOPS_DATA_DIR": str(root)}
    for payload in inputs:
        result = subprocess.run([sys.executable, "-m", "agentops.capture", "canonical-test"],
                                input=json.dumps(payload).encode(), env=env,
                                capture_output=True, timeout=10)
        assert result.returncode == 0 and result.stdout == b"" and result.stderr == b""
    assert box.status()["counts"] == {"pending": 4}
    # Real server commits; simulate process death / missing ACK before local ACK transaction.
    with httpx.Client() as http:
        events = box.claim("crash")
        response = http.post(endpoint + "/v1/events/batch", json={
            "schema_version": 1, "batch_id": str(uuid4()), "events": events},
            headers={"Authorization": "Bearer synthetic-upload-token"})
        assert response.status_code == 200
        assert all(r["status"] == "accepted" for r in response.json()["results"])
    with box.connection() as db:
        db.execute("UPDATE outbox SET lease_expires_at=0")
    assert sync_once(box, settings, "synthetic-upload-token") == 4
    assert box.status()["counts"] == {"acked": 4}
    env["AGENTOPS_REPORT_TOKEN"] = "synthetic-report-token"
    report = subprocess.run([sys.executable, "-m", "agentops.cli", "cost",
                             "--from", "2026-11-01", "--to", "2026-12-01", "--format", "json"],
                            env=env, capture_output=True, text=True, timeout=20)
    assert report.returncode == 0, report.stderr
    data = json.loads(report.stdout)
    assert data["metric"] == "api_equivalent" and data["coverage"] == "received_events_only"
    assert sum(int(r["usage_events"]) for r in data["rows"]) == 4
    assert sum(int(r["cache_write_input_tokens"] or 0) for r in data["rows"]) == 3000
    assert sum(int(r["cached_input_tokens"] or 0) for r in data["rows"]) == 24000
    assert sum(int(r["cache_write_available_events"]) for r in data["rows"]) == 3
    known = [r for r in data["rows"] if r["currency"] == "USD"]
    assert known[0]["known_amount"] == "0.029600000000"
    assert sum(int(r["unpriced_events"]) for r in data["rows"]) == 3
    assert "subscription expense" in data["note"]
    csv_report = subprocess.run([sys.executable, "-m", "agentops.cli", "cost",
        "--from", "2026-11-01", "--to", "2026-12-01", "--format", "csv"],
        env=env, capture_output=True, text=True, timeout=20)
    assert csv_report.returncode == 0
    assert "0.029600000000" in csv_report.stdout and "api_equivalent" in csv_report.stdout
    assert "cache_write_input_tokens" in csv_report.stdout

def test_failed_native_api_requests_without_usage_do_not_accrue_cost(tmp_path, event):
    root = tmp_path / "data"
    endpoint = os.environ["AGENTOPS_E2E_URL"]
    save_settings(
        root,
        Settings(device_id=event["device_id"], api_url=endpoint, environment="test"),
    )
    box = Outbox(root)
    box.initialize()
    project_id = str(uuid4())
    (tmp_path / ".agentops.yaml").write_text(json.dumps({
        "schema_version": 1,
        "project": {"id": project_id, "slug": "synthetic-failed-api"},
        "telemetry": {"billing_mode": "api_metered"},
    }), encoding="utf-8")

    # Synthetic callbacks for two distinct failures. Codex exposes error text
    # here; the collector must discard it and preserve missing usage.
    started = datetime.now(UTC)
    messages = {
        "synthetic-spend-limit": "Your API project has reached its spend limit.",
        "synthetic-rate-limit": "Rate limit reached for requests.",
    }
    for turn_id, message in messages.items():
        payload = {
            "hook_event_name": "PostModelRequest",
            "cwd": str(tmp_path),
            "session_id": "synthetic-failed-api",
            "turn_id": turn_id,
            "model": event["model"],
            "status": "failed",
            "token_usage": None,
            "error": message,
        }
        result = subprocess.run(
            [sys.executable, "-m", "agentops.capture", "codex"],
            input=json.dumps(payload).encode(),
            env={**os.environ, "AGENTOPS_DATA_DIR": str(root)},
            capture_output=True,
            timeout=10,
        )
        assert result.returncode == 0 and result.stdout == b"" and result.stderr == b""

    captured = box.claim("synthetic-failed-api")
    assert len(captured) == len(messages)
    assert {row["native_turn_id"] for row in captured} == messages.keys()
    for row in captured:
        assert row["status"] == "failed"
        assert row["usage"] is None
        assert "error" not in row
        assert messages[row["native_turn_id"]] not in json.dumps(row)

    with httpx.Client() as http:
        response = http.post(
            endpoint + "/v1/events/batch",
            json={"schema_version": 1, "batch_id": str(uuid4()), "events": captured},
            headers={"Authorization": "Bearer synthetic-upload-token"},
        )
        assert response.status_code == 200
        assert {row["event_id"]: row["status"] for row in response.json()["results"]} == {
            row["event_id"]: "accepted" for row in captured
        }
        report = http.get(
            endpoint + "/v1/costs",
            params={
                "from": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "to": (datetime.now(UTC) + timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "metric": "api_estimate",
                "project_id": project_id,
            },
            headers={"Authorization": "Bearer synthetic-report-token"},
        )
        assert report.status_code == 200
    row, = report.json()["rows"]
    assert row["usage_events"] == "2"
    assert row["unpriced_events"] == "2"
    assert row["known_amount"] is None
    assert row["reasons"]["insufficient_usage"] == "2"
