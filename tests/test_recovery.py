import json
import sqlite3
import subprocess
import sys

import httpx
import pytest
from test_transport import ack, setup

from agentops.storage import Outbox, atomic_json
from agentops.transport import sync_once


def crash_worker(root, event, body):
    preamble = """
import json
import os
import sys
from pathlib import Path

from agentops.storage import Outbox, atomic_json

root = Path(sys.argv[1])
event = json.loads(sys.argv[2])
box = Outbox(root)
"""
    completed = subprocess.run(
        [sys.executable, "-c", preamble + body, str(root), json.dumps(event)],
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 91, completed.stderr.decode(errors="replace")


def test_abrupt_exit_rolls_back_uncommitted_claim(tmp_path, event):
    box, _ = setup(tmp_path, event)
    box.capture(event)
    crash_worker(tmp_path, event, """
with box.connection() as db:
    db.execute("BEGIN IMMEDIATE")
    db.execute("UPDATE outbox SET state='inflight', lease_owner='crashed'")
    os._exit(91)
""")
    assert Outbox(tmp_path).claim("next-worker") == [event]


def test_spool_replay_after_exit_between_commit_and_unlink(tmp_path, event):
    setup(tmp_path, event)
    crash_worker(tmp_path, event, """
with box.connection() as db:
    db.execute("BEGIN IMMEDIATE")
    assert box.capture(event) == "spool"
box.insert(event)
os._exit(91)
""")
    restarted = Outbox(tmp_path)
    assert restarted.status()["spool_count"] == 1
    restarted.import_spool()
    assert restarted.status()["spool_count"] == 0
    assert restarted.claim("next-worker") == [event]


def test_spool_import_survives_concurrent_unlink(tmp_path, event, monkeypatch):
    box, _ = setup(tmp_path, event)
    path = box.spool / f"{event['event_id']}.json"
    atomic_json(path, event)

    def insert_then_other_worker_removes_file(value):
        Outbox(tmp_path).insert(value)
        path.unlink()

    monkeypatch.setattr(box, "insert", insert_then_other_worker_removes_file)
    box.import_spool()
    assert box.claim("next-worker") == [event]


def test_finish_serializes_ownership_check_with_update(tmp_path, event, monkeypatch):
    box, _ = setup(tmp_path, event)
    box.capture(event)
    assert box.claim("previous", lease=0) == [event]

    def attempt_reclaim(_minimum, _maximum):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            Outbox(tmp_path).claim("replacement")
        return 0

    monkeypatch.setattr("agentops.storage.random.uniform", attempt_reclaim)
    box.finish("previous", {})
    assert Outbox(tmp_path).claim("replacement") == [event]
    box.finish("previous", {event["event_id"]: {"status": "accepted"}})
    assert box.status()["counts"] == {"inflight": 1}


def test_lost_ack_after_restart_retries_same_event_and_drains_backlog(
    tmp_path, event, monkeypatch
):
    box, settings = setup(tmp_path, event)
    box.capture(event)
    second = {**event, "event_id": "e10b79ad-d7b0-4d03-a7a9-38ede596ecce"}
    box.capture(second)
    crash_worker(tmp_path, event, """
claimed = box.claim("crashed", limit=1, lease=120)
assert claimed == [event]
# Model a durable server commit before the worker receives its ACK.
atomic_json(root / "mock-server.json", {event["event_id"]: event})
os._exit(91)
""")
    restarted = Outbox(tmp_path)
    assert restarted.status()["counts"] == {"inflight": 1, "pending": 1}
    assert restarted.claim("probe", limit=0) == []
    assert restarted.status()["counts"] == {"inflight": 1, "pending": 1}

    with restarted.connection() as db:
        expiry = db.execute(
            "SELECT lease_expires_at FROM outbox WHERE event_id=?", (event["event_id"],)
        ).fetchone()[0]
    now = expiry + 1
    monkeypatch.setattr("agentops.storage.time.time", lambda: now)
    monkeypatch.setattr("agentops.storage.random.uniform", lambda _low, _high: 5)

    def unavailable(request):
        raise httpx.ConnectError("offline", request=request)

    with httpx.Client(transport=httpx.MockTransport(unavailable)) as client:
        assert sync_once(restarted, settings, "synthetic", client) == 0
    assert restarted.status()["counts"] == {"pending": 2}

    ledger = json.loads((tmp_path / "mock-server.json").read_text(encoding="utf-8"))
    calls = []

    def receive(request):
        calls.append(request)
        results = []
        for item in json.loads(request.content)["events"]:
            event_id = item["event_id"]
            status = "duplicate" if event_id in ledger else "accepted"
            assert ledger.setdefault(event_id, item) == item
            results.append({"event_id": event_id, "status": status})
        return ack(request, results)

    with httpx.Client(transport=httpx.MockTransport(receive)) as client:
        assert sync_once(Outbox(tmp_path), settings, "synthetic", client) == 0
        assert calls == []
        now += 6
        assert sync_once(Outbox(tmp_path), settings, "synthetic", client) == 2
        assert sync_once(Outbox(tmp_path), settings, "synthetic", client) == 0
    assert len(calls) == 1
    assert ledger == {item["event_id"]: item for item in (event, second)}
    assert restarted.status()["counts"] == {"acked": 2}
