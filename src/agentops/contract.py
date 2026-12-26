"""The JSON Schema is the only wire contract; subset invariants are semantic checks."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from jsonschema import Draft7Validator


def _schema_formats(value: Any) -> set[str]:
    """Collect format names from the local wire schema."""
    if isinstance(value, dict):
        formats = {value["format"]} if isinstance(value.get("format"), str) else set()
        for child in value.values():
            formats.update(_schema_formats(child))
        return formats
    if isinstance(value, list):
        formats = set()
        for child in value:
            formats.update(_schema_formats(child))
        return formats
    return set()


@lru_cache
def validator(name: str) -> Draft7Validator:
    from jsonschema import Draft7Validator, FormatChecker

    contract = schema(name)
    checker = FormatChecker()
    required = _schema_formats(contract)
    missing = required - checker.checkers.keys()
    if missing:
        raise RuntimeError(f"missing_format_checkers: {', '.join(sorted(missing))}")
    if "uri" in required:
        upstream, raises = checker.checkers["uri"]

        def ascii_uri(value: Any) -> bool:
            # RFC 3986 URI syntax uses visible ASCII, unlike an RFC 3987
            # IRI. Reject raw whitespace/control characters before delegation.
            # Preserve the upstream check for visible ASCII and non-strings.
            if isinstance(value, str) and any(not 0x21 <= ord(ch) <= 0x7E for ch in value):
                return False
            return bool(upstream(value))

        checker.checks("uri", raises=raises)(ascii_uri)
    return Draft7Validator(contract, format_checker=checker)


def schema(name: str) -> dict[str, Any]:
    root = Path(__file__).parent / "schemas"
    if not root.exists():
        root = Path(__file__).parents[2] / "schemas"
    return dict(json.loads((root / f"{name}.v1.schema.json").read_text(encoding="utf-8")))


@lru_cache
def _wire_identifier_pattern() -> re.Pattern[str]:
    pattern = schema("telemetry-event")["properties"]["native_attempt_id"]["anyOf"][0]["pattern"]
    return re.compile(pattern)


def is_wire_identifier(value: object) -> bool:
    """Whether a value satisfies the canonical nullable identifier string pattern."""
    return isinstance(value, str) and _wire_identifier_pattern().fullmatch(value) is not None


@lru_cache
def capture_validator() -> Callable[[Any], Any]:
    import fastjsonschema
    return fastjsonschema.compile(
        schema("telemetry-event"), use_default=False,
        formats={"uuid": r"^[a-fA-F0-9]{8}-(?:[a-fA-F0-9]{4}-){3}[a-fA-F0-9]{12}\Z"})


def validate_event(event: dict[str, Any]) -> None:
    import fastjsonschema
    try:
        capture_validator()(event)
    except fastjsonschema.JsonSchemaException:
        # Preserve the public validation exception type, paying for the rich validator
        # only on rejected input. Both validators use the exact same schema file.
        validator("telemetry-event").validate(event)
        raise ValueError("invalid_event") from None
    usage = event["usage"]
    if usage is not None:
        for subset, total in [("cached_input_tokens", "input_tokens"),
                              ("reasoning_output_tokens", "output_tokens")]:
            if usage[subset] is not None and usage[total] is not None:
                if usage[subset] > usage[total]:
                    raise ValueError("invalid_token_subset")
        if usage["input_tokens"] is not None and sum(
            usage.get(field) or 0 for field in ("cached_input_tokens", "cache_write_input_tokens")
        ) > usage["input_tokens"]:
            raise ValueError("invalid_token_subset")


def canonical(event: dict[str, Any]) -> str:
    validate_event(event)
    return json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
