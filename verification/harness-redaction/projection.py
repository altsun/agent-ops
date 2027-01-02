"""Inactive, synthetic-only harness diagnostic projection for issue #270."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass

MAX_INPUT = 4096
MAX_DEPTH = 8
MAX_NODES = 128
MAX_OUTPUT = 512
MAX_COUNT = 9007199254740991

SURFACES = frozenset(("local_capture", "diagnostic", "error_summary", "persistence"))
HARNESSES = frozenset(("codex", "deepseek_harness"))
STATUSES = frozenset(("completed", "failed", "cancelled", "unknown"))
EVENT_KINDS = frozenset((
    "model.request.finished", "session.started", "turn.stopped",
    "session.ended", "session.interrupted",
))
COUNTS = frozenset((
    "input_tokens", "cached_input_tokens", "output_tokens",
    "reasoning_output_tokens", "cache_write_input_tokens",
))
PRIVATE = frozenset((
    "secret", "password", "credential", "credentials", "api_key", "token",
    "authorization", "authorization_header", "headers", "prompt", "response",
    "transcript", "message", "error", "raw_error", "url", "endpoint", "path",
    "cwd", "user_id", "account_id", "account_alias", "device_id", "project_id",
    "project_slug", "event_id", "session_id", "request_id", "trace_id",
    "native_session_id", "native_turn_id", "native_agent_id", "native_attempt_id",
    "source_record_id", "model", "agent_version", "adapter_version",
))
ROOT_FIELDS = frozenset(("harness", "status", "event_kind", "http_status", "usage"))


@dataclass(frozen=True)
class Projection:
    code: str
    payload: bytes | None = None


def _pairs(items: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result


def _invalid_constant(_value: str) -> None:
    raise ValueError("nonfinite_number")


def _integer(value: str) -> int:
    # A signed 16-digit integer fits this lexical bound. Field policy is stricter.
    if len(value) > 17:
        raise ValueError("number_unsupported")
    return int(value)


def _shape(value: object) -> bool:
    stack: list[tuple[object, int]] = [(value, 0)]
    nodes = 0
    while stack:
        item, depth = stack.pop()
        nodes += 1
        if depth > MAX_DEPTH or nodes > MAX_NODES:
            return False
        if type(item) is dict:
            for key, child in item.items():
                stack.append((key, depth + 1))
                stack.append((child, depth + 1))
        elif type(item) is list:
            stack.extend((child, depth + 1) for child in item)
        elif type(item) is str:
            # JSON escape syntax can produce an unpaired surrogate.
            item.encode("utf-8", errors="strict")
        elif type(item) is float and not math.isfinite(item):
            raise ValueError("nonfinite_number")
    return True


def _member(value: object, choices: frozenset[str]) -> bool:
    return type(value) is str and value in choices


def _bounded_integer(value: object, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def _usage(value: object) -> tuple[dict[str, object] | None, bool, str | None]:
    if value is None:
        return None, False, None
    if type(value) is not dict:
        return None, False, "invalid_field"
    out: dict[str, object] = {}
    redacted = False
    for key, item in value.items():
        if key in PRIVATE:
            redacted = True
            continue
        if key not in COUNTS:
            return None, False, "unknown_field"
        if item is not None and not _bounded_integer(item, 0, MAX_COUNT):
            return None, False, "invalid_field"
        out[key] = item
    if not out:
        return None, False, "invalid_field"
    return out, redacted, None


def project(raw: object, surface: object) -> Projection:
    """Return only a finite code or a closed synthetic JSON record. No logging or I/O."""
    if not _member(surface, SURFACES):
        return Projection("unsupported_surface")
    if type(raw) is not bytes:
        return Projection("invalid_input")
    if len(raw) > MAX_INPUT:
        return Projection("input_limit")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_pairs,
            parse_constant=_invalid_constant,
            parse_int=_integer,
        )
        if not _shape(value):
            return Projection("input_limit")
    except (ValueError, UnicodeError, RecursionError, OverflowError):
        return Projection("invalid_input")
    if type(value) is not dict:
        return Projection("invalid_input")
    if set(value) - ROOT_FIELDS - PRIVATE:
        return Projection("unknown_field")
    if not _member(value.get("harness"), HARNESSES):
        return Projection("unsupported_harness")
    if not _member(value.get("status"), STATUSES):
        return Projection("invalid_field")

    out: dict[str, object] = {
        "contract_version": 1,
        "evidence": "synthetic_only",
        "surface": surface,
        "harness": value["harness"],
        "status": value["status"],
    }
    redacted = bool(set(value) & PRIVATE)
    if "event_kind" in value:
        if not _member(value["event_kind"], EVENT_KINDS):
            return Projection("invalid_field")
        out["event_kind"] = value["event_kind"]
    if "http_status" in value:
        http_status = value["http_status"]
        if http_status is not None and not _bounded_integer(http_status, 100, 599):
            return Projection("invalid_field")
        out["http_status"] = http_status
    if "usage" in value:
        usage, nested_redacted, error = _usage(value["usage"])
        if error is not None:
            return Projection(error)
        out["usage"] = usage
        redacted = redacted or nested_redacted
    out["redaction"] = "omitted_sensitive" if redacted else "none"
    payload = json.dumps(out, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode(
        "ascii"
    )
    if len(payload) > MAX_OUTPUT:
        return Projection("output_limit")
    return Projection("projected", payload)


def emit(raw: object, surface: object, sink: Callable[[bytes], None]) -> str:
    """Synthetic interface: send at most one projected record to an injected inert sink.

    A normal return from the sink is not a receipt of durable persistence. An
    ordinary exception leaves the outcome unconfirmed; do not retry or serialize
    the exception. Deliberate process cancellation/interrupt is not suppressed.
    """
    try:
        result = project(raw, surface)
    except Exception:
        return "projection_failed"
    if result.payload is None:
        return result.code
    try:
        sink(result.payload)
    except Exception:
        return "sink_unconfirmed"
    return result.code
