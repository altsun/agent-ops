"""Regression evidence: transport replay differs from duplicate native Codex callbacks.

Synthetic, offline tests. They do not invoke Codex, install hooks or send usage.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from agentops.capture import normalize_native
from agentops.settings import Settings, save_settings
from agentops.storage import Outbox


def setup_native_receiver(tmp_path: Path, event: dict) -> tuple[Outbox, dict]:
    data = tmp_path / "data"
    box = Outbox(data)
    box.initialize()
    save_settings(
        data,
        Settings(
            device_id=event["device_id"],
            api_url="https://example.invalid",
            environment="production",
        ),
    )
    (tmp_path / ".agentops.yaml").write_text(
        f"schema_version: 1\nproject:\n  id: {event['project_id']}\n  slug: test\n",
        encoding="utf-8",
    )
    fixture = json.loads(
        Path("tests/fixtures/codex-post-model-request.json").read_text(encoding="utf-8")
    )
    assert fixture["synthetic"] is True
    raw = {
        **fixture["payload"],
        "cwd": str(tmp_path),
        "session_id": "synthetic-session",
        "turn_id": "synthetic-turn",
        "agent_id": "synthetic-agent",
        "prompt": "PRIVATE_SYNTHETIC_PROMPT",
    }
    return box, raw


def run_native_callback(box: Outbox, raw: dict) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "agentops.capture", "codex"],
        input=json.dumps(raw).encode("utf-8"),
        capture_output=True,
        timeout=10,
        env={**os.environ, "AGENTOPS_DATA_DIR": str(box.root)},
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout == result.stderr == b""


def queued_events(box: Outbox) -> list[dict]:
    with box.connection() as db:
        return [
            json.loads(row[0])
            for row in db.execute("SELECT payload_json FROM outbox ORDER BY event_id")
        ]


def test_repeated_native_callback_creates_two_usage_events(tmp_path, event):
    """Known risk: two invocations produce two IDs even if native fields match."""
    box, raw = setup_native_receiver(tmp_path, event)
    run_native_callback(box, raw)
    run_native_callback(box, raw)

    events = queued_events(box)
    assert len(events) == 2
    assert len({e["event_id"] for e in events}) == 2
    assert all(e["native_attempt_id"] is None for e in events)
    assert all(e["source_record_id"] is None for e in events)
    assert all(e["native_turn_id"] == "synthetic-turn" for e in events)
    assert all(e["usage"]["semantics"] == "attempt_delta" for e in events)
    assert sum(e["usage"]["input_tokens"] for e in events) == 24_000
    assert sum(e["usage"]["output_tokens"] for e in events) == 5_000
    assert "PRIVATE_SYNTHETIC_PROMPT" not in json.dumps(events)
    assert str(tmp_path) not in json.dumps(events)
    assert box.status()["counts"] == {"pending": 2}


def test_replay_of_same_canonical_event_does_not_duplicate(tmp_path, event):
    """Storage dedupes transport retry when the original event ID is preserved."""
    box, raw = setup_native_receiver(tmp_path, event)
    normalized = normalize_native(raw, event["device_id"])
    assert box.capture(normalized) == "sqlite"
    assert box.capture(normalized) == "sqlite"

    events = queued_events(box)
    assert [e["event_id"] for e in events] == [normalized["event_id"]]
    assert box.status()["counts"] == {"pending": 1}


def test_repeated_callback_with_unknown_usage_does_not_invent_zero(tmp_path, event):
    """Unknown native token_usage remains null even when two callbacks arrive."""
    box, raw = setup_native_receiver(tmp_path, event)
    raw.pop("token_usage")
    run_native_callback(box, raw)
    run_native_callback(box, raw)

    events = queued_events(box)
    assert len(events) == 2
    assert all(e["usage"] is None for e in events)
    assert box.status()["counts"] == {"pending": 2}
