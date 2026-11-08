"""At-least-once delivery: only validated per-event committed ACKs change durable state."""

import json
import time
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import httpx
from jsonschema import ValidationError

from agentops.contract import validator
from agentops.settings import Settings
from agentops.storage import Outbox


def sync_once(outbox: Outbox, settings: Settings, secret: str | Callable[[], str],
              client: httpx.Client | None = None, budget: float = 45) -> int:
    outbox.import_spool()
    owns = client is None
    http = client or httpx.Client(timeout=20, follow_redirects=False)
    deadline = time.monotonic() + budget
    delivered = 0
    try:
        while time.monotonic() < deadline:
            owner = str(uuid4())
            events = outbox.claim(owner)
            if not events:
                break
            try:
                credential = secret() if callable(secret) else secret
                delivered += send(http, outbox, settings, credential, owner, events, deadline)
            except (httpx.HTTPError, ValueError, KeyError, TypeError, ValidationError):
                outbox.finish(owner, {}, error="transport_failure")
                break
    finally:
        if owns:
            http.close()
    return delivered


def send(http: httpx.Client, outbox: Outbox, settings: Settings, secret: str,
         owner: str, events: list[dict[str, Any]], deadline: float) -> int:
    batch_id = str(uuid4())
    body = {"schema_version": 1, "batch_id": batch_id, "events": events}
    payload = json.dumps(body, separators=(",", ":")).encode()
    if time.monotonic() >= deadline:
        outbox.finish(owner, {}, error="time_budget")
        return 0
    response = None
    if len(payload) <= 131072:
        response = http.post(settings.api_url + "/v1/events/batch", content=payload,
                             headers={"Authorization": f"Bearer {secret}",
                                      "Content-Type": "application/json"})
    if response is None or response.status_code == 413:
        if len(events) == 1:
            outbox.finish(owner, {events[0]["event_id"]: {
                "status": "rejected", "retryable": False, "code": "event_too_large"}})
            return 0
        # Separate owners so completing one half never releases the other half.
        outbox.finish(owner, {}, error="batch_split", retry_after=0)
        return split_retry(http, outbox, settings, secret, events, deadline)
    if response.status_code in (401, 403):
        outbox.diagnose("credential_rejected")
        outbox.finish(owner, {}, error="credential_rejected", retry_after=3600)
        return 0
    if response.status_code == 429:
        try:
            retry = min(3600, max(0, float(response.headers.get("Retry-After", "5"))))
        except ValueError:
            retry = 5
        outbox.finish(owner, {}, error="rate_limited", retry_after=retry)
        return 0
    response.raise_for_status()
    result = response.json()
    validator("ingest-response").validate(result)
    sent = {str(UUID(e["event_id"])): e["event_id"] for e in events}
    ids = [str(UUID(r["event_id"])) for r in result["results"]]
    if result["batch_id"] != batch_id or len(ids) != len(set(ids)) or not set(ids) <= sent.keys():
        raise ValueError("invalid_ack")
    outcomes = {sent[str(UUID(r["event_id"]))]: r for r in result["results"]}
    outbox.finish(owner, outcomes)
    return sum(r["status"] in ("accepted", "duplicate") for r in outcomes.values())


def split_retry(http: httpx.Client, outbox: Outbox, settings: Settings, secret: str,
                events: list[dict[str, Any]], deadline: float) -> int:
    # Reclaim exactly the split IDs with lease protection, even with concurrent workers.
    delivered = 0
    for half in (events[:len(events)//2], events[len(events)//2:]):
        owner = str(uuid4())
        with outbox.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            claimed = []
            for event in half:
                changed = db.execute("UPDATE outbox SET state='inflight',lease_owner=?,"
                                     "lease_expires_at=? WHERE event_id=? AND state='pending'",
                                     (owner, time.time()+120, event["event_id"])).rowcount
                if changed:
                    claimed.append(event)
        if claimed:
            try:
                delivered += send(http, outbox, settings, secret, owner, claimed, deadline)
            except Exception:
                outbox.finish(owner, {}, error="transport_failure")
                raise
    return delivered
