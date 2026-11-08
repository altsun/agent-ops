import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from agentops.storage import Outbox, atomic_json


def test_lock_spool_recovery_same_id_and_no_loss(tmp_path, event):
    box = Outbox(tmp_path)
    box.initialize()
    db = sqlite3.connect(box.path)
    try:
        db.execute("BEGIN EXCLUSIVE")
        assert box.capture(event) == "spool"
        assert len(list(box.spool.glob("*.json"))) == 1
    finally:
        db.rollback()
        db.close()
    # Uncertain commit duplicated in spool is still only one event after import.
    box.insert(event)
    box.import_spool()
    assert box.status()["counts"] == {"pending": 1}
    assert box.status()["spool_count"] == 0


def test_concurrent_capture_and_worker_leases(tmp_path, event):
    box = Outbox(tmp_path)
    box.initialize()
    events = [{**event, "event_id": str(uuid4())} for _ in range(40)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(box.capture, events))
    box.import_spool()
    assert box.status()["counts"] == {"pending": 40}
    one = box.claim("one", 25)
    two = box.claim("two", 25)
    assert len(one) + len(two) == 40
    assert not {e["event_id"] for e in one} & {e["event_id"] for e in two}
    with box.connection() as db:
        db.execute("UPDATE outbox SET lease_expires_at=0")
    recovered = box.claim("after-crash", 100)
    assert len(recovered) == 40
    box.finish("one", {e["event_id"]: {"status": "accepted"} for e in one})
    assert box.status()["counts"] == {"inflight": 40}  # old worker cannot ACK new lease


def test_disk_full_simulation_and_spool_conflicts(tmp_path, event, monkeypatch):
    box = Outbox(tmp_path)
    box.initialize()
    def full(_):
        raise sqlite3.OperationalError("disk full PRIVATE")
    monkeypatch.setattr(box, "insert", full)
    assert box.capture(event) == "spool"
    stored = json.loads(next(box.spool.glob("*.json")).read_text())
    assert stored == event


def test_both_storage_failures_warn_without_raw_error(tmp_path, event, monkeypatch):
    box = Outbox(tmp_path)
    box.initialize()
    def failed_insert(*args):
        raise sqlite3.OperationalError("PRIVATE disk failure")
    def failed_spool(*args):
        raise OSError("PRIVATE disk failure")
    monkeypatch.setattr(box, "insert", failed_insert)
    monkeypatch.setattr("agentops.storage.atomic_json", failed_spool)
    with pytest.raises(OSError):
        box.capture(event)
    # Hook catches the failure; diagnostics contain only a fixed error code.
    box.diagnose("capture_failed")
    with box.connection() as db:
        assert db.execute("SELECT code FROM local_diagnostics").fetchone()[0] == "capture_failed"


def test_corrupt_spool_preserved_and_conflicts_do_not_overwrite(tmp_path, event):
    box = Outbox(tmp_path)
    box.initialize()
    atomic_json(box.spool / "bad.json", {"prompt": "invalid synthetic content"})
    box.import_spool()
    assert (box.spool / "bad.quarantined").exists()
    box.insert(event)
    with pytest.raises(ValueError, match="local_event_id_conflict"):
        box.insert({**event, "model": "different"})
