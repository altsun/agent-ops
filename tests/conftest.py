import json
from pathlib import Path

import pytest


@pytest.fixture
def event():
    fixture = json.loads(Path("tests/fixtures/event.json").read_text(encoding="utf-8"))
    assert fixture["synthetic"] is True
    return fixture["event"]


@pytest.fixture(autouse=True)
def isolated_user_state(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex-home"))
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.null.Keyring")
    monkeypatch.delenv("AGENTOPS_UPLOAD_TOKEN", raising=False)
    monkeypatch.delenv("AGENTOPS_REPORT_TOKEN", raising=False)
    monkeypatch.delenv("AGENTOPS_ADMIN_TOKEN", raising=False)
