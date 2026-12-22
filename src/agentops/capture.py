"""Minimal fail-open hook entrypoint: bounded stdin, sanitization, local durability only."""

import json
import os
import re
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml

from agentops.capture_settings import load_settings
from agentops.contract import validate_event
from agentops.paths import data_root
from agentops.storage import Outbox

MAX_INPUT = 1024 * 1024
MAX_CODEX_CONFIG = 65536
MODEL_PROVIDERS = frozenset({"openai", "deepseek"})
KINDS = {"SessionStart": "session.started", "PostModelRequest": "model.request.finished",
         "Stop": "turn.stopped", "SessionEnd": "session.ended",
         "Interrupt": "session.interrupted"}


def codex_model_provider(model: Any) -> str | None:
    """Resolve only an exact model/provider pair from bounded local Codex config."""
    if not isinstance(model, str):
        return None
    home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    try:
        with (home / "config.toml").open("rb") as stream:
            body = stream.read(MAX_CODEX_CONFIG + 1)
        if len(body) > MAX_CODEX_CONFIG:
            return None
        config = tomllib.loads(body.decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    if not isinstance(config, dict):
        return None
    root_model, root_provider = config.get("model"), config.get("model_provider")
    pairs = [(root_model, root_provider)]
    profiles = config.get("profiles")
    if isinstance(profiles, dict):
        for profile in profiles.values():
            if isinstance(profile, dict):
                pairs.append((profile.get("model", root_model),
                              profile.get("model_provider", root_provider)))
    matches = {
        provider for candidate, provider in pairs
        if candidate == model and isinstance(provider, str)
    }
    provider = matches.pop() if len(matches) == 1 else None
    return provider if provider in MODEL_PROVIDERS else None


def native_usage(raw: Any) -> dict[str, Any] | None:
    """Map the attempt shape observed on Codex 0.164.0-alpha.11.1."""
    if not isinstance(raw, dict):
        return None
    fields = ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens",
              "cache_write_input_tokens")
    values = {field: raw.get(field) for field in fields}
    if all(value is None for value in values.values()):
        return None
    if any(value is not None and (type(value) is not int or not 0 <= value <= 2**53 - 1)
           for value in values.values()):
        return None
    for subset, total in (("cached_input_tokens", "input_tokens"),
                          ("reasoning_output_tokens", "output_tokens")):
        subset_value, total_value = values[subset], values[total]
        if subset_value is not None and total_value is not None:
            if subset_value > total_value:
                return None
    if values["input_tokens"] is not None and sum(
        values[field] or 0 for field in ("cached_input_tokens", "cache_write_input_tokens")
    ) > values["input_tokens"]:
        return None
    return {"semantics": "attempt_delta", **values, "quality": "reported"}


def native_attempt_id(raw: Any) -> str | None:
    """Return Codex's provider-supplied generation/attempt pair, if present.

    Observed on Codex 0.177.4: ``request_id`` is stable across retries of one
    generation, while ``attempt_number`` is a one-based attempt index within
    that generation. Neither field alone identifies an attempt. Older builds
    omit both fields, so missing or malformed values remain unknown.
    """
    if not isinstance(raw, dict):
        return None
    request_id = raw.get("request_id")
    attempt = raw.get("attempt_number")
    if (not isinstance(request_id, str) or not request_id
            or not re.fullmatch(r"[A-Za-z0-9_.-]+", request_id)):
        return None
    if type(attempt) is not int or not 1 <= attempt <= 2**31 - 1:
        return None
    value = f"{request_id}.{attempt}"
    return value if len(value) <= 128 else None


def project_at(cwd: Path) -> dict[str, Any]:
    for parent in [cwd, *cwd.parents]:
        path = parent / ".agentops.yaml"
        if path.is_file():
            if path.stat().st_size > 65536:
                raise ValueError("invalid_manifest")
            manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
            if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
                raise ValueError("invalid_manifest")
            if not manifest.get("telemetry", {}).get("enabled", True):
                raise ValueError("telemetry_disabled")
            # Only project identity and declared billing are read. No executable/endpoint keys.
            return manifest
    raise ValueError("project_unregistered")


def revision_at(cwd: Path) -> str | None:
    """A distributed revision is metadata, never proof the agent used its skills."""
    for parent in [cwd, *cwd.parents]:
        if (parent / ".agentops.yaml").is_file():
            lock = parent / ".agentops.lock.json"
            if lock.is_symlink() or not lock.is_file() or lock.stat().st_size > 65536:
                return None
            try:
                value = json.loads(lock.read_text(encoding="utf-8")).get("config_revision")
                return value if isinstance(value, str) and re.fullmatch(
                    r"sha256:[a-f0-9]{64}", value) else None
            except (ValueError, OSError, AttributeError):
                return None
    return None


def normalize_native(raw: dict[str, Any], device_id: str) -> dict[str, Any]:
    kind = KINDS.get(raw.get("hook_event_name", ""))
    if kind is None:
        raise ValueError("unsupported_hook")
    project = project_at(Path(raw.get("cwd", ".")).resolve())
    telemetry = project.get("telemetry", {})
    model = raw.get("model")
    stamp = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    event: dict[str, Any] = {
        "schema_version": 1, "event_id": str(uuid4()), "event_kind": kind,
        "device_id": device_id, "project_id": project["project"]["id"],
        "project_slug": project["project"]["slug"], "agent_provider": "codex",
        "model_provider": codex_model_provider(model),
        "account_alias": telemetry.get("account_alias"),
        "native_session_id": raw.get("session_id"), "native_turn_id": raw.get("turn_id"),
        "native_agent_id": raw.get("agent_id"),
        "native_attempt_id": (native_attempt_id(raw) if kind == "model.request.finished"
                              else None),
        "source_record_id": None, "source": "codex_native_hook", "adapter_version": "0.1.0",
        "agent_version": None, "model": model, "observed_effort": None,
        "billing_mode": telemetry.get("billing_mode", "unknown"),
        "billing_mode_source": "user_config" if "billing_mode" in telemetry else "unknown",
        "status": raw.get("status", "unknown") if kind == "model.request.finished" else "unknown",
        "occurred_at": stamp, "captured_at": stamp, "time_source": "capture_clock",
        "usage": native_usage(raw.get("token_usage")) if kind == "model.request.finished" else None,
        "config_revision": revision_at(Path(raw.get("cwd", ".")).resolve()),
        "task_id": None,
    }
    validate_event(event)
    return event


def main() -> None:
    outbox = None
    try:
        root = data_root()
        outbox = Outbox(root)
        body = sys.stdin.buffer.read(MAX_INPUT + 1)
        if len(body) > MAX_INPUT:
            outbox.diagnose("capture_input_too_large")
            return
        raw = json.loads(body)
        settings = load_settings(root)
        mode = sys.argv[1] if len(sys.argv) > 1 else "codex"
        if mode == "canonical-test":
            if settings.environment != "test":
                raise ValueError("test_capture_disabled")
            event = raw
            if event["device_id"] != settings.device_id:
                raise ValueError("device_mismatch")
            validate_event(event)
        elif mode == "codex":
            event = normalize_native(raw, settings.device_id)
        else:
            raise ValueError("unsupported_capture_mode")
        # Setup creates schema. A hook never performs migrations.
        outbox.capture(event)
    except Exception:
        if outbox is not None:
            outbox.diagnose("capture_failed")
    # No stdout/stderr, no nonzero status, no network imports.


if __name__ == "__main__":
    main()
