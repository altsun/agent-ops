import hashlib
import io
import json
import os
import sqlite3
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from agentops.cli import app
from agentops.management import backup_local, export_events
from agentops.storage import Outbox


def test_checked_in_openai_prices_preview_offline(monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("price preview used network")

    monkeypatch.setattr("httpx.Client", no_network)
    path = Path("config/pricing.openai.2026-11-08.json")
    result = CliRunner().invoke(app, ["pricing", "import", str(path)])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output) == {"valid": True, "dry_run": True}
    prices = json.loads(path.read_text(encoding="utf-8"))["prices"]
    assert len({p["price_id"] for p in prices}) == len(prices)
    assert len({p["model_id"] for p in prices}) == len(prices)
    for price in prices:
        assert price["verification_status"] == "verified"
        assert price["equivalent_verified"] is False
        assert price["effective_from"] == price["verified_at"]


def test_import_preview_needs_no_user_configuration_or_network(tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        pytest.fail("dry-run used network")
    monkeypatch.setattr("httpx.Client", no_network)
    fixture = tmp_path / "synthetic-expense.json"
    fixture.write_text(json.dumps({"schema_version": 1, "expenses": [{
        "external_id": "synthetic", "category": "subscription", "account_alias": "test",
        "currency": "VND", "amount": "500000", "paid_at": "2026-11-08T00:00:00Z",
        "period_start": "2026-11-01", "period_end": "2026-12-01", "source": "manual"}]}))
    runner = CliRunner()
    result = runner.invoke(app, ["expenses", "import", str(fixture)])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output) == {"valid": True, "dry_run": True}
    fixture.write_text('{"schema_version":1,"expenses":[{"amount":1}]}')
    assert runner.invoke(app, ["expenses", "import", str(fixture)]).exit_code != 0


def test_sqlite_backup_restore_preserves_canonical_ids(tmp_path, monkeypatch, event):
    root = tmp_path / "data"
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(root))
    box = Outbox(root)
    box.initialize()
    box.capture(event)
    output = tmp_path / "backup.db"
    backup_local(output)
    with sqlite3.connect(output) as restored:
        assert restored.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        row = restored.execute("SELECT event_id,payload_json FROM outbox").fetchone()
        assert row[0] == event["event_id"]
        assert json.loads(row[1]) == event
    with pytest.raises(ValueError):
        backup_local(output)


@pytest.mark.parametrize("backend", [
    pytest.param("posix", marks=pytest.mark.skipif(os.name != "posix", reason="POSIX only")),
    "windows-fixture",
])
def test_paginated_export_checksum_and_ids(tmp_path, monkeypatch, event, backend):
    # Pytest's Windows temp directory is not a private NTFS acceptance fixture.
    # Exercise the Windows publication boundary with synthetic bytes only; the
    # real NTFS backend is covered separately by the explicit native harness.
    if backend == "windows-fixture":
        class SyntheticWinStage(io.BytesIO):
            def __init__(self, target):
                super().__init__()
                self.target = target

            def publish(self):
                with self.target.open("xb") as destination:
                    destination.write(self.getvalue())

        monkeypatch.setattr("agentops.management.os", SimpleNamespace(name="nt"))
        monkeypatch.setattr("agentops.management.WindowsPrivateExport", SyntheticWinStage)
    calls = []

    def report(endpoint, params):
        calls.append(dict(params))
        if len(calls) <= 2:
            assert not output.exists(), "publication must follow the final page"
        return {"events": [event] if len(calls) == 1 else [],
                "as_of": "2026-11-08T00:00:00Z",
                "next_cursor": event["event_id"] if len(calls) == 1 else None}

    monkeypatch.setattr("agentops.management.read_report", report)
    output = tmp_path / "events.jsonl"
    result = export_events(output, "2026-11-01T00:00:00Z", "2026-12-01T00:00:00Z")
    if backend == "posix":
        assert stat.S_IMODE(output.stat().st_mode) & 0o077 == 0
    assert result["sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()
    assert json.loads(output.read_text())["event_id"] == event["event_id"]
    assert calls[1]["as_of"] == "2026-11-08T00:00:00Z"
    assert calls[1]["cursor"] == event["event_id"]
    before_retry = output.read_bytes()
    expected_collision = FileExistsError if backend == "windows-fixture" else ValueError
    with pytest.raises(expected_collision):
        export_events(output, "start", "end")
    assert output.read_bytes() == before_retry


def test_sqlite_backup_publishes_only_after_copy_and_preserves_racing_file(tmp_path, monkeypatch):
    root = tmp_path / "data"
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(root))
    box = Outbox(root)
    box.initialize()
    output = tmp_path / "backup.db"
    connect = sqlite3.connect

    class ObservedSource(sqlite3.Connection):
        def backup(self, target, *args, **kwargs):
            assert not output.exists()
            super().backup(target, *args, **kwargs)
            output.write_bytes(b"other writer")

    def connect_with_observer(database, *args, **kwargs):
        if database == box.path or str(database) == box.path.as_uri() + "?mode=ro":
            kwargs["factory"] = ObservedSource
        return connect(database, *args, **kwargs)

    monkeypatch.setattr("agentops.management.sqlite3.connect", connect_with_observer)
    result = CliRunner().invoke(app, ["telemetry", "backup", str(output)])
    assert result.exit_code != 0
    assert isinstance(result.exception, FileExistsError)
    assert output.read_bytes() == b"other writer"
    assert {item.name for item in tmp_path.iterdir()} == {"data", "backup.db"}


def test_sqlite_backup_does_not_recreate_a_disappearing_source(tmp_path, monkeypatch):
    root = tmp_path / "data"
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(root))
    box = Outbox(root)
    box.initialize()
    output = tmp_path / "backup.db"
    connect = sqlite3.connect

    def connect_after_source_removed(database, *args, **kwargs):
        if database == box.path or str(database) == box.path.as_uri() + "?mode=ro":
            box.path.unlink()
        return connect(database, *args, **kwargs)

    monkeypatch.setattr("agentops.management.sqlite3.connect", connect_after_source_removed)
    result = CliRunner().invoke(app, ["telemetry", "backup", str(output)])
    assert result.exit_code != 0
    assert not output.exists()
    assert not box.path.exists()
    assert {item.name for item in tmp_path.iterdir()} == {"data"}
