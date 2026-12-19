"""Short durable local transactions; no network or pricing code."""

import json
import os
import random
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from agentops.contract import canonical, capture_validator, validate_event

DDL = """
CREATE TABLE IF NOT EXISTS outbox (
 event_id TEXT PRIMARY KEY, payload_json TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'pending'
 CHECK(state IN ('pending','inflight','acked','quarantined')),
 created_at REAL NOT NULL, next_attempt_at REAL NOT NULL,
 attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(attempt_count>=0),
 lease_owner TEXT, lease_expires_at REAL, acked_at REAL, last_error_code TEXT);
CREATE INDEX IF NOT EXISTS outbox_delivery_idx ON outbox(state,next_attempt_at,created_at);
CREATE TABLE IF NOT EXISTS local_sessions (
 session_key TEXT PRIMARY KEY, project_id TEXT NOT NULL, native_session_id TEXT NOT NULL,
 provider TEXT NOT NULL, usage_source TEXT NOT NULL, config_revision TEXT,
 first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS collector_checkpoints (
 collector_key TEXT PRIMARY KEY, state_json TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS local_diagnostics (
 diagnostic_id TEXT PRIMARY KEY, code TEXT NOT NULL, occurred_at REAL NOT NULL,
 safe_details_json TEXT NOT NULL);
PRAGMA user_version=1;
"""


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid4()}.tmp")
    try:
        with tmp.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class Outbox:
    def __init__(self, root: Path):
        self.root = root
        self.path = root / "events.db"
        self.spool = root / "emergency-spool"

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        # Rollback journal deliberately used until patched WAL runtimes are allowlisted.
        db = sqlite3.connect(self.path, timeout=0.05)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            with db:
                yield db
        finally:
            db.close()

    def initialize(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise ValueError("unsupported_local_schema")
            if version == 0:
                db.executescript(DDL)

    def insert(self, event: dict[str, Any]) -> None:
        payload = canonical(event)
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT payload_json FROM outbox WHERE event_id=?",
                             (event["event_id"],)).fetchone()
            if old and old[0] != payload:
                raise ValueError("local_event_id_conflict")
            db.execute("INSERT INTO outbox(event_id,payload_json,created_at,next_attempt_at) "
                       "VALUES(?,?,?,?) ON CONFLICT DO NOTHING",
                       (event["event_id"], payload, time.time(), time.time()))

    def capture(self, event: dict[str, Any]) -> str:
        validate_event(event)
        try:
            self.insert(event)
            return "sqlite"
        except sqlite3.Error:
            # Same ID even when commit outcome was uncertain. No raw provider payload.
            name = str(UUID(event["event_id"]))
            atomic_json(self.spool / f"{name}.json", event)
            return "spool"

    def existing_payload(self, event_id: str) -> str | None:
        """Return one stored payload for an explicit idempotent-import check."""
        with self.connection() as db:
            row = db.execute("SELECT payload_json FROM outbox WHERE event_id=?",
                             (event_id,)).fetchone()
        return str(row[0]) if row is not None else None

    def import_spool(self) -> None:
        from jsonschema import ValidationError
        for path in sorted(self.spool.glob("*.json")):
            try:
                event = json.loads(path.read_text(encoding="utf-8"))
                self.insert(event)
            except FileNotFoundError:
                continue
            except (ValueError, KeyError, ValidationError):
                # Preserve bad files for operator inspection, do not repeatedly block valid files.
                try:
                    path.rename(path.with_suffix(".quarantined"))
                except FileNotFoundError:
                    continue
            else:
                path.unlink(missing_ok=True)

    def claim(self, owner: str, limit: int = 25, lease: int = 120) -> list[dict[str, Any]]:
        from fastjsonschema import JsonSchemaException

        validate = capture_validator()
        now = time.time()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE outbox SET state='pending',lease_owner=NULL "
                       "WHERE state='inflight' AND lease_expires_at<=?", (now,))
            rows = db.execute("SELECT event_id,payload_json FROM outbox "
                              "WHERE state='pending' AND next_attempt_at<=? "
                              "ORDER BY created_at LIMIT ?", (now, limit)).fetchall()
            events: list[dict[str, Any]] = []
            for row in rows:
                try:
                    event = json.loads(row["payload_json"])
                    validate(event)
                except (ValueError, JsonSchemaException):
                    db.execute("UPDATE outbox SET state='quarantined',"
                               "last_error_code='invalid_event' WHERE event_id=?",
                               (row["event_id"],))
                    continue
                events.append(event)
                db.execute("UPDATE outbox SET state='inflight',lease_owner=?,lease_expires_at=?,"
                           "attempt_count=attempt_count+1 WHERE event_id=?",
                           (owner, now + lease, row["event_id"]))
            return events

    def finish(self, owner: str, outcomes: dict[str, dict[str, Any]],
               error: str = "missing_ack", retry_after: float = 0) -> None:
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT event_id,attempt_count FROM outbox "
                              "WHERE state='inflight' AND lease_owner=?", (owner,)).fetchall()
            for row in rows:
                result = outcomes.get(row["event_id"], {})
                status = result.get("status")
                state = "pending"
                if status in ("accepted", "duplicate"):
                    state = "acked"
                elif status == "rejected" and result.get("retryable") is False:
                    state = "quarantined"
                delay = max(retry_after, random.uniform(
                    0, min(3600, 5 * 2 ** min(row["attempt_count"], 10))))
                db.execute("UPDATE outbox SET state=?,lease_owner=NULL,lease_expires_at=NULL,"
                           "acked_at=?,next_attempt_at=?,last_error_code=? WHERE event_id=?",
                           (state, time.time() if state == "acked" else None,
                            time.time() + delay, None if state == "acked" else
                            result.get("code", error), row["event_id"]))

    def status(self) -> dict[str, Any]:
        with self.connection() as db:
            counts = dict(db.execute("SELECT state,count(*) FROM outbox GROUP BY state").fetchall())
        warning = self.root / "capture-warning.json"
        return {"counts": counts, "spool_count": len(list(self.spool.glob("*.json"))),
                "storage_warning": warning.exists(),
                "sqlite_version": sqlite3.sqlite_version, "journal_mode": "delete"}

    def diagnose(self, code: str) -> None:
        # Callers pass fixed codes only. Do not persist exception text or provider errors.
        try:
            with self.connection() as db:
                db.execute("INSERT INTO local_diagnostics VALUES(?,?,?,'{}')",
                           (str(uuid4()), code, time.time()))
        except (sqlite3.Error, OSError):
            try:
                atomic_json(self.root / "capture-warning.json", {"code": code})
            except OSError:
                pass
