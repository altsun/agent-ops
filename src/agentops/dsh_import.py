"""Offline DeepSeek Harness v4 session-log import into the local outbox.

Only allowlisted usage metadata crosses from the Node reader into Python. The
session log is read locally, the outbox is local, and this module never uploads.
"""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeGuard
from uuid import NAMESPACE_URL, uuid5

from agentops.capture import project_at, revision_at
from agentops.contract import validate_event

AGENT_PROVIDER = "deepseek_harness"
ADAPTER_VERSION = "0.1.0"
SOURCE = "normalized_import"
MAX_TOKENS = 2**53 - 1
READER_TIMEOUT_SECONDS = 120
SESSION_FILE_PATTERN = re.compile(r"^session(?:\.v[0-9]+)?\.jsonl(?:\.zstd)?$")

# Route ids pinned to the inspected DeepSeek Harness 0.3.0-rc.4 packages.
DSH_MODEL_PROVIDERS = {
    "deepseek-account": "deepseek",
    "deepseek-official": "deepseek",
    "openai": "openai",
}
DSH_EFFORTS = {
    "off": "none",
    "none": "none",
    "minimal": "minimal",
    "low": "low",
    "medium": "medium",
    "high": "high",
    "xhigh": "xhigh",
}


def _is_count(value: Any) -> TypeGuard[int]:
    return type(value) is int and 0 <= value <= MAX_TOKENS


def map_dsh_usage(raw: Any) -> dict[str, Any] | None:
    """Map one DSH TokenUsage into canonical attempt-delta accounting.

    DSH counts are disjoint: inputTokens is uncached input, and cache reads and
    writes are separate buckets. Canonical input_tokens is the complete prompt,
    so cached counts are only added when their own fields establish the sum.
    Missing fields remain unknown instead of being filled with zero.
    """
    if not isinstance(raw, dict):
        return None
    uncached = raw.get("inputTokens")
    output = raw.get("outputTokens")
    if not _is_count(uncached) or not _is_count(output):
        return None
    cache_read = raw.get("cacheReadTokens")
    cache_write = raw.get("cacheWriteTokens")
    reasoning = raw.get("reasoningTokens")
    if cache_read is not None and not _is_count(cache_read):
        return None
    if cache_write is not None and not _is_count(cache_write):
        return None
    if reasoning is not None and (not _is_count(reasoning) or reasoning > output):
        return None

    known_prompt = uncached + (cache_read if cache_read is not None else 0) + (
        cache_write if cache_write is not None else 0)
    if known_prompt > MAX_TOKENS:
        return None
    total = raw.get("totalTokens")
    if total is not None:
        if not _is_count(total):
            return None
        exact_prompt = total - output
        if exact_prompt < 0 or exact_prompt < known_prompt:
            return None
        if cache_read is not None and cache_write is not None and exact_prompt != known_prompt:
            return None
    else:
        if cache_read is None or cache_write is None:
            return None
        if known_prompt + output > MAX_TOKENS:
            return None
        exact_prompt = known_prompt

    if cache_read is not None and cache_read > exact_prompt:
        return None
    return {
        "semantics": "attempt_delta",
        "input_tokens": exact_prompt,
        "cached_input_tokens": cache_read,
        "cache_write_input_tokens": cache_write,
        "output_tokens": output,
        "reasoning_output_tokens": reasoning,
        "quality": "reported",
    }


def _timestamp(milliseconds: Any) -> str:
    if type(milliseconds) is not int or not 0 <= milliseconds <= 9007199254740991:
        raise ValueError("invalid_source_time")
    try:
        return datetime.fromtimestamp(milliseconds / 1000, UTC).isoformat(
            timespec="milliseconds").replace("+00:00", "Z")
    except (OverflowError, OSError, ValueError):
        raise ValueError("invalid_source_time") from None


def normalize_dsh_record(raw: dict[str, Any], device_id: str) -> dict[str, Any]:
    """Build one canonical import event from a sanitized DSH reader record."""
    if not isinstance(raw, dict):
        raise ValueError("invalid_dsh_record")
    record_type = raw.get("record_type")
    if record_type not in ("assistant/message", "assistant/attempt"):
        raise ValueError("unsupported_dsh_record")
    session_id = raw.get("session_id")
    sequence = raw.get("seq")
    cwd = raw.get("cwd")
    if not isinstance(session_id, str) or not session_id:
        raise ValueError("invalid_dsh_session")
    if type(sequence) is not int or sequence < 0:
        raise ValueError("invalid_dsh_sequence")
    if not isinstance(cwd, str) or not cwd:
        raise ValueError("project_unregistered")

    try:
        project = project_at(Path(cwd).resolve())
        revision = revision_at(Path(cwd).resolve())
    except (OSError, ValueError):
        raise ValueError("project_unregistered") from None
    telemetry = project.get("telemetry", {})
    if not isinstance(telemetry, dict):
        raise ValueError("invalid_manifest")

    provider_route = raw.get("provider")
    model = raw.get("model")
    if not isinstance(provider_route, str):
        provider_route = ""
    if not isinstance(model, str) or not model:
        model = None
    raw_effort = raw.get("observed_effort")
    effort = DSH_EFFORTS.get(raw_effort) if isinstance(raw_effort, str) else None
    turn = raw.get("turn")
    native_turn = (f"{turn}.{raw['step']}"
                   if type(turn) is int and type(raw.get("step")) is int
                   and 0 <= turn <= MAX_TOKENS and raw["step"] >= 0 else None)
    status = raw.get("status")
    if status not in ("completed", "failed", "cancelled", "unknown"):
        status = "unknown"
    occurred_at = _timestamp(raw.get("time_ms"))
    captured_at = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    source_record_id = f"{session_id}.{sequence}"
    event_id = str(uuid5(NAMESPACE_URL,
                         f"https://github.com/altsun/agent-ops/dsh/v1/{device_id}/"
                         f"{session_id}/{sequence}"))
    event: dict[str, Any] = {
        "schema_version": 1,
        "event_id": event_id,
        "event_kind": "model.request.finished",
        "device_id": device_id,
        "project_id": project["project"]["id"],
        "project_slug": project["project"]["slug"],
        "agent_provider": AGENT_PROVIDER,
        "model_provider": DSH_MODEL_PROVIDERS.get(provider_route),
        "account_alias": telemetry.get("account_alias"),
        "native_session_id": session_id,
        "native_turn_id": native_turn,
        "native_agent_id": None,
        "native_attempt_id": None,
        "source_record_id": source_record_id,
        "source": SOURCE,
        "adapter_version": ADAPTER_VERSION,
        "agent_version": None,
        "model": model,
        "observed_effort": effort,
        "billing_mode": telemetry.get("billing_mode", "unknown"),
        "billing_mode_source": "user_config" if "billing_mode" in telemetry else "unknown",
        "status": status,
        "occurred_at": occurred_at,
        "captured_at": captured_at,
        "time_source": "provider",
        "usage": map_dsh_usage(raw.get("usage")),
        "config_revision": revision,
        "task_id": None,
    }
    validate_event(event)
    return event


def default_sessions_root() -> Path:
    home = os.environ.get("DSH_HOME")
    return (Path(home) if home else Path.home() / ".dsh") / "sessions"


def discover_session_files(root: Path) -> list[Path]:
    """Return DSH session-log candidates under one explicit sessions root only."""
    root = root.resolve()
    if not root.is_dir():
        raise ValueError("dsh_sessions_not_found")
    found: list[Path] = []
    for directory, names, files in os.walk(root, followlinks=False):
        names.sort()
        for name in sorted(files):
            if SESSION_FILE_PATTERN.match(name):
                found.append(Path(directory) / name)
    return found


def _node_executable(override: str | None) -> str:
    candidate = override or os.environ.get("AGENTOPS_NODE") or "node"
    located = shutil.which(candidate)
    if not located:
        raise ValueError("node_unavailable")
    try:
        executable = Path(located).resolve(strict=True)
    except OSError:
        raise ValueError("node_unavailable") from None
    if not executable.is_file() or (os.name == "nt" and executable.suffix.casefold() != ".exe"):
        raise ValueError("node_unavailable")
    return str(executable)


def _reader_environment(source: Mapping[str, str]) -> dict[str, str]:
    """Only OS bootstrap values needed by the offline Node child; no ambient secrets."""
    if os.name != "nt":
        return {"PATH": os.defpath}
    system_root = source.get("SYSTEMROOT")
    if not system_root or not Path(system_root).is_absolute():
        raise ValueError("node_reader_system_root_required")
    return {"SYSTEMROOT": system_root, "WINDIR": system_root,
            "PATH": str(Path(system_root) / "System32")}


def _reader_script() -> Path:
    return Path(__file__).with_name("dsh_session_reader.mjs")


def _reader_error_code(returncode: int, stderr: bytes) -> str:
    try:
        first = stderr.decode("utf-8", "replace").strip().splitlines()[0]
    except IndexError:
        first = ""
    if re.fullmatch(r"[a-z0-9_]{1,64}", first):
        return f"dsh_{first}"
    return f"dsh_reader_exit_{returncode}"


def read_session_metadata(path: Path, node: str | None = None) -> list[dict[str, Any]]:
    """Run the bounded Node reader for one session and return its sanitized records."""
    environment = _reader_environment(os.environ)
    try:
        result = subprocess.run(
            [_node_executable(node), str(_reader_script()), str(path)],
            capture_output=True, timeout=READER_TIMEOUT_SECONDS, check=False, env=environment)
    except subprocess.TimeoutExpired:
        raise ValueError("dsh_reader_timeout") from None
    except OSError:
        raise ValueError("dsh_reader_unavailable") from None
    if result.returncode != 0:
        raise ValueError(_reader_error_code(result.returncode, result.stderr))
    records: list[dict[str, Any]] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            raise ValueError("dsh_reader_invalid_output") from None
        if not isinstance(value, dict):
            raise ValueError("dsh_reader_invalid_output")
        records.append(value)
    return records


def import_dsh_sessions(outbox: Any, device_id: str, root: Path, *,
                        dry_run: bool = False, node: str | None = None) -> dict[str, Any]:
    """Import usage records from v4 DSH session logs into the local outbox."""
    files = discover_session_files(root)
    summary: dict[str, Any] = {
        "sessions_scanned": len(files), "sessions_skipped": 0, "records_seen": 0,
        "events_ready": 0, "events_captured": 0, "events_duplicate": 0, "events_skipped": 0,
        "diagnostics": {},
    }

    def note(code: str) -> None:
        diagnostics: dict[str, int] = summary["diagnostics"]
        diagnostics[code] = diagnostics.get(code, 0) + 1
        if not dry_run:
            outbox.diagnose(code)

    for path in files:
        try:
            records = read_session_metadata(path, node)
        except ValueError as error:
            summary["sessions_skipped"] += 1
            note(str(error))
            continue
        for raw in records:
            summary["records_seen"] += 1
            try:
                event = normalize_dsh_record(raw, device_id)
            except Exception:
                # Deliberately drop exception details: they can include paths or content.
                summary["events_skipped"] += 1
                note("dsh_record_rejected")
                continue
            summary["events_ready"] += 1
            if dry_run:
                continue
            existing = outbox.existing_payload(event["event_id"])
            if existing is not None:
                previous = json.loads(existing)
                old_rest = {key: value for key, value in previous.items() if key != "captured_at"}
                new_rest = {key: value for key, value in event.items() if key != "captured_at"}
                if old_rest == new_rest:
                    summary["events_duplicate"] += 1
                else:
                    summary["events_skipped"] += 1
                    note("dsh_event_id_conflict")
                continue
            try:
                outbox.capture(event)
            except Exception:
                summary["events_skipped"] += 1
                note("dsh_capture_failed")
            else:
                summary["events_captured"] += 1
    return summary
