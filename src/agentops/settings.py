import json
import os
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from platformdirs import user_data_path
from pydantic import BaseModel, ConfigDict, field_validator


def data_root() -> Path:
    override = os.environ.get("AGENTOPS_DATA_DIR")
    return Path(override) if override else user_data_path("agentops", appauthor=False)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: str
    api_url: str
    environment: Literal["development", "test", "production"] = "production"

    @field_validator("api_url")
    @classmethod
    def secure_url(cls, value: str) -> str:
        url = urlparse(value)
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("API URL must not contain credentials/query/fragment")
        if url.scheme != "https" and not (
            url.scheme == "http" and url.hostname in ("127.0.0.1", "localhost", "::1")
        ):
            raise ValueError("HTTPS required except loopback development")
        return value.rstrip("/")

    @field_validator("device_id")
    @classmethod
    def valid_uuid(cls, value: str) -> str:
        from uuid import UUID
        return str(UUID(value))


def load_settings(root: Path) -> Settings:
    return Settings.model_validate_json((root / "config.json").read_text(encoding="utf-8"))


def token(settings: Settings, purpose: str = "upload") -> str:
    import keyring
    # Environment token is explicit and process-local; never persisted as plaintext.
    explicit = os.environ.get(f"AGENTOPS_{purpose.upper()}_TOKEN")
    value = explicit or keyring.get_password("agentops", f"{settings.device_id}:{purpose}")
    if not value:
        raise ValueError("credential_required")
    return value


def save_settings(root: Path, settings: Settings) -> None:
    from agentops.storage import atomic_json
    atomic_json(root / "config.json", json.loads(settings.model_dump_json()))
