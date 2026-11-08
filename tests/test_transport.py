import json
import time
from uuid import uuid4

import httpx
import pytest

from agentops.settings import Settings
from agentops.storage import Outbox, atomic_json
from agentops.transport import sync_once


def setup(tmp_path, event):
    box = Outbox(tmp_path)
    box.initialize()
    return box, Settings(device_id=event["device_id"], api_url="http://127.0.0.1:8787",
                         environment="test")


def ack(request, results=None):
    body = json.loads(request.content)
    return httpx.Response(200, json={"schema_version": 1, "batch_id": body["batch_id"],
        "received_at": "2026-11-08T06:45:00Z", "results": results if results is not None else [
            {"event_id": e["event_id"], "status": "accepted"} for e in body["events"]]})


def test_empty_queue_no_network_and_spool_only_uploads(tmp_path, event):
    box, settings = setup(tmp_path, event)
    calls = []
    def handler(request):
        calls.append(request)
        return ack(request)
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        def no_credential_needed():
            raise AssertionError("empty queue must not access credentials")
        assert sync_once(box, settings, no_credential_needed, http) == 0
        assert calls == []
        atomic_json(box.spool / f"{event['event_id']}.json", event)
        assert sync_once(box, settings, "test", http) == 1
        assert box.status()["counts"] == {"acked": 1}


@pytest.mark.parametrize("case", ["offline", "500", "429", "401", "bad_ack", "extra_id",
                                  "wrong_batch", "malformed"])
def test_errors_preserve_backlog(tmp_path, event, case):
    box, settings = setup(tmp_path, event)
    box.insert(event)
    def handler(request):
        if case == "offline":
            raise httpx.ConnectError("PRIVATE URL", request=request)
        if case.isdigit():
            return httpx.Response(int(case), headers={"Retry-After": "60"})
        if case == "malformed":
            return httpx.Response(200, json={"results": "bad PRIVATE"})
        response = ack(request, [] if case == "bad_ack" else [
            {"event_id": str(uuid4()), "status": "accepted"}])
        if case == "wrong_batch":
            body = response.json()
            body["batch_id"] = str(uuid4())
            return httpx.Response(200, json=body)
        return response
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        assert sync_once(box, settings, "secret", http, budget=1) == 0
    assert box.status()["counts"] == {"pending": 1}
    with box.connection() as db:
        row = db.execute("SELECT * FROM outbox").fetchone()
        assert "PRIVATE" not in str(dict(row))
        if case == "429":
            assert row["next_attempt_at"] >= time.time() + 50


def test_partial_ack_and_permanent_reject(tmp_path, event):
    box, settings = setup(tmp_path, event)
    b, c = ({**event, "event_id": str(uuid4())} for _ in range(2))
    for e in (event, b, c):
        box.insert(e)
    results = [{"event_id": event["event_id"], "status": "duplicate"},
               {"event_id": b["event_id"], "status": "rejected",
                "code": "event_id_conflict", "retryable": False}]
    with httpx.Client(transport=httpx.MockTransport(lambda r: ack(r, results))) as http:
        assert sync_once(box, settings, "test", http, budget=1) == 1
    assert box.status()["counts"] == {"acked": 1, "quarantined": 1, "pending": 1}


def test_413_splits_batch_preserving_ids(tmp_path, event):
    box, settings = setup(tmp_path, event)
    events = [{**event, "event_id": str(uuid4())} for _ in range(4)]
    for e in events:
        box.insert(e)
    received = []
    def handler(request):
        batch = json.loads(request.content)
        if len(batch["events"]) > 1:
            return httpx.Response(413)
        received.append(batch["events"][0]["event_id"])
        return ack(request)
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        assert sync_once(box, settings, "test", http) == 4
    assert set(received) == {e["event_id"] for e in events}
    assert box.status()["counts"] == {"acked": 4}


def test_uppercase_event_id_ack_preserves_stored_identity(tmp_path, event):
    box, settings = setup(tmp_path, event)
    event["event_id"] = event["event_id"].upper()
    box.insert(event)
    def handler(request):
        return ack(request, [{"event_id": event["event_id"].lower(), "status": "duplicate"}])
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        assert sync_once(box, settings, "synthetic", http) == 1
    assert box.status()["counts"] == {"acked": 1}
    with box.connection() as db:
        assert db.execute("SELECT event_id FROM outbox").fetchone()[0] == event["event_id"]
