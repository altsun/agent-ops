"""Minimal trusted settings projection for local-only capture, no Pydantic startup."""

import json
from pathlib import Path
from typing import NamedTuple
from uuid import UUID


class CaptureSettings(NamedTuple):
    device_id: str
    environment: str


def load_settings(root: Path) -> CaptureSettings:
    path = root / "config.json"
    if path.stat().st_size > 16384:
        raise ValueError("local_configuration_too_large")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or set(value) - {"device_id", "environment", "api_url"}:
        raise ValueError("invalid_local_configuration")
    device = str(UUID(value["device_id"]))
    environment = value.get("environment", "production")
    if environment not in {"development", "test", "production"}:
        raise ValueError("invalid_environment")
    # api_url is deliberately unused: capture cannot connect to it.
    return CaptureSettings(device, environment)
