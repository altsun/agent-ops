"""Synthetic native entrypoint acceptance; never installs a Windows task."""

import json
import os
import runpy
import subprocess
import sys
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import pytest
from test_codex_callback_replay import queued_events, run_native_callback, setup_native_receiver

from agentops.settings import Settings, save_settings
from agentops.storage import Outbox
from agentops.transport import sync_once

CHECKER = Path(__file__).resolve().parents[1] / "verification/native-acceptance/check.py"
CONTAINS_MARKER = runpy.run_path(str(CHECKER))["contains_marker"]


def test_bounded_native_acceptance_model():
    subprocess.run([sys.executable, str(CHECKER)], check=True, timeout=10)


def test_native_receiver_leaves_existing_backlog_intact_when_input_is_malformed(tmp_path, event):
    root = tmp_path / "native callback thử"
    root.mkdir()
    box, raw = setup_native_receiver(root, event)
    run_native_callback(box, raw)
    before = queued_events(box)
    result = subprocess.run(
        [sys.executable, "-m", "agentops.capture", "codex"],
        input=b'{"prompt":"PRIVATE_INVALID_JSON"',
        env={**os.environ, "AGENTOPS_DATA_DIR": str(box.root)},
        capture_output=True,
        check=False,
        timeout=10,
    )
    assert result.returncode == 0 and result.stdout == result.stderr == b""
    assert queued_events(Outbox(box.root)) == before
    assert len(before) == 1


@pytest.mark.e2e
@pytest.mark.skipif(not os.environ.get("AGENTOPS_E2E_URL"), reason="use npm run test:e2e")
def test_native_replay_after_restart_preserves_sql_cost_and_usage(tmp_path, event, monkeypatch):
    endpoint = os.environ["AGENTOPS_E2E_URL"]
    url = urlsplit(endpoint)
    assert url.scheme == "http" and url.hostname == "127.0.0.1" and url.port
    root = tmp_path / "native callback thử"
    root.mkdir()
    project = str(uuid4())
    box, raw = setup_native_receiver(root, {**event, "project_id": project})
    settings = Settings(device_id=event["device_id"], api_url=endpoint, environment="test")
    save_settings(box.root, settings)
    (root / ".agentops.yaml").write_text(json.dumps({
        "schema_version": 1,
        "project": {"id": project, "slug": "native-acceptance-fixture"},
        "telemetry": {"billing_mode": "api_metered"},
    }), encoding="utf-8")
    raw["model"] = event["model"]
    raw["session_id"] = f"native-acceptance-{project}"
    codex_home = Path(os.environ["CODEX_HOME"])
    codex_home.mkdir()
    (codex_home / "config.toml").write_text(
        f'model = "{event["model"]}"\nmodel_provider = "openai"\n',
        encoding="utf-8",
    )
    start = datetime.now(UTC) - timedelta(minutes=1)
    run_native_callback(box, raw)
    # A separate attempt can have the exact same visible payload, even on the
    # same turn. Do not deduplicate across fresh capture invocations by payload.
    run_native_callback(box, deepcopy(raw))
    originals = queued_events(box)
    assert len(originals) == len({e["event_id"] for e in originals}) == 2
    assert all(e["native_attempt_id"] is None and e["source_record_id"] is None for e in originals)
    assert not CONTAINS_MARKER(originals, "PRIVATE_SYNTHETIC_PROMPT")
    assert not CONTAINS_MARKER(originals, str(root))

    upload = {"Authorization": "Bearer synthetic-upload-token"}
    telemetry = {
        "from": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "to": (start + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "metric": "api_estimate",
        "project_id": project,
    }

    def report(client):
        response = client.get(endpoint + "/v1/costs", params=telemetry, headers={
            "Authorization": "Bearer synthetic-report-token",
        })
        response.raise_for_status()
        row, = response.json()["rows"]
        return row

    claimed = box.claim("before-restart", lease=120)
    assert {e["event_id"] for e in claimed} == {e["event_id"] for e in originals}
    with httpx.Client(trust_env=False) as client:
        response = client.post(endpoint + "/v1/events/batch", headers=upload, json={
            "schema_version": 1, "batch_id": str(uuid4()), "events": claimed,
        })
        response.raise_for_status()
        assert {r["event_id"]: r["status"] for r in response.json()["results"]} == {
            e["event_id"]: "accepted" for e in originals
        }, response.json()["results"]
        before = report(client)
        assert int(before["usage_events"]) == 2
        assert int(before["input_tokens"]) == 24_000
        assert before["known_amount"] == "0.059200000000"

        # The original sync process never acks locally. Reopen the real DB and
        # drive lease expiry with a virtual clock before retrying against SQL.
        restarted = Outbox(box.root)
        with restarted.connection() as db:
            expiry = db.execute("SELECT MAX(lease_expires_at) FROM outbox").fetchone()[0]
        assert restarted.status()["counts"] == {"inflight": 2}
        monkeypatch.setattr("agentops.storage.time.time", lambda: expiry + 1)
        assert sync_once(restarted, settings, "synthetic-upload-token", client) == 2
        assert sync_once(restarted, settings, "synthetic-upload-token", client) == 0
        assert restarted.status()["counts"] == {"acked": 2}
        assert queued_events(restarted) == originals
        assert report(client) == before
