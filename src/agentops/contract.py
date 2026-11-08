"""The JSON Schema is the only wire contract; subset invariants are semantic checks."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator, FormatChecker


@lru_cache
def validator(name: str) -> Draft7Validator:
    root = Path(__file__).parent / "schemas"
    if not root.exists():
        root = Path(__file__).parents[2] / "schemas"
    schema = json.loads((root / f"{name}.v1.schema.json").read_text(encoding="utf-8"))
    return Draft7Validator(schema, format_checker=FormatChecker())


def validate_event(event: dict[str, Any]) -> None:
    validator("telemetry-event").validate(event)
    usage = event["usage"]
    if usage is not None:
        for subset, total in [("cached_input_tokens", "input_tokens"),
                              ("reasoning_output_tokens", "output_tokens")]:
            if usage[subset] is not None and usage[total] is not None:
                if usage[subset] > usage[total]:
                    raise ValueError("invalid_token_subset")


def canonical(event: dict[str, Any]) -> str:
    validate_event(event)
    return json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
