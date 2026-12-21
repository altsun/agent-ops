"""Explicit administration and report operations, never imported by capture."""

import hashlib
import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import mkstemp
from typing import Any, BinaryIO

import httpx
import yaml

from agentops.contract import validate_event, validator
from agentops.report_response import ReportUnavailable, report_json
from agentops.settings import data_root, load_settings, token
from agentops.windows_private_export import WindowsPrivateExport

IMPORTS = {"pricing": ("pricing-import", "/v1/pricing/import"),
           "deepseek-pricing": ("deepseek-scheduled-pricing-import",
                                "/v1/pricing/deepseek/import"),
           "deepseek-billing": ("deepseek-billing-mode-declaration",
                                "/v1/pricing/deepseek/declare-billing"),
           "expenses": ("expense-import", "/v1/expenses/import"),
           "budgets": ("budget-import", "/v1/budgets/import")}


def import_file(kind: str, path: Path, dry_run: bool = True) -> dict[str, Any]:
    schema, endpoint = IMPORTS[kind]
    if path.stat().st_size > 131072:
        raise ValueError("import_too_large")
    body = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not validator(schema).is_valid(body):
        raise ValueError("invalid_import_schema")
    if dry_run:
        return {"valid": True, "dry_run": True}
    settings = load_settings(data_root())
    with httpx.Client(timeout=30, follow_redirects=False) as client:
        response = client.post(settings.api_url + endpoint, json=body,
                               headers={"Authorization": f"Bearer {token(settings, 'admin')}"})
        if response.status_code != 200:
            raise ValueError(f"admin_http_{response.status_code}")
        return dict(response.json())


def read_report(endpoint: str, params: dict[str, str] | None = None) -> dict[str, Any]:
    settings = load_settings(data_root())
    try:
        with httpx.Client(timeout=30, follow_redirects=False) as client:
            response = client.get(settings.api_url + endpoint, params=params,
                                  headers={"Authorization": f"Bearer {token(settings, 'report')}"})
            if response.status_code != 200:
                raise ReportUnavailable(f"report_http_{response.status_code}")
            return report_json(response)
    except httpx.HTTPError:
        raise ReportUnavailable("report_transport_failure") from None


@contextmanager
def _event_output(output: Path) -> Iterator[BinaryIO | WindowsPrivateExport]:
    if os.name == "nt":
        with WindowsPrivateExport(output) as stage:
            yield stage
            stage.publish()
        return
    if output.exists():
        raise ValueError("export_output_exists")
    # The POSIX publication path and permission/cleanup behavior are unchanged.
    fd, name = mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


def export_events(output: Path, start: str, end: str) -> dict[str, Any]:
    params = {"from": start, "to": end}
    count = 0
    checksum = hashlib.sha256()
    seen: set[str] = set()
    with _event_output(output) as stream:
        while True:
            page = read_report("/v1/events/export", params)
            params["as_of"] = page["as_of"]
            for event in page["events"]:
                validate_event(event)
                line = (json.dumps(event, sort_keys=True,
                                   separators=(",", ":")) + "\n").encode()
                checksum.update(line)
                stream.write(line)
                count += 1
            cursor = page["next_cursor"]
            if cursor is None:
                break
            if cursor in seen:
                raise ValueError("repeated_export_cursor")
            seen.add(cursor)
            params["cursor"] = cursor
    return {"events": count, "sha256": checksum.hexdigest(), "as_of": params["as_of"]}


def backup_local(output: Path) -> None:
    source = data_root() / "events.db"
    if output.exists() or not source.is_file():
        raise ValueError("backup_requires_existing_database_and_new_output")
    # SQLite backup API provides a coherent copy; never copy a live .db file.
    fd, name = mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    temporary = Path(name)
    try:
        os.close(fd)
        source_uri = source.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(source_uri, uri=True)) as database, closing(
            sqlite3.connect(temporary)
        ) as destination:
            database.backup(destination)
        # Expose only a finished SQLite file and never replace an existing output.
        os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
