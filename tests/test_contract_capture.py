import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from jsonschema import ValidationError

from agentops.capture import codex_model_provider, native_attempt_id, native_usage, normalize_native
from agentops.contract import canonical, validate_event
from agentops.settings import Settings, save_settings
from agentops.storage import Outbox


@pytest.mark.parametrize("field,value", [
    ("input_tokens", -1), ("output_tokens", 2**53),
    ("cached_input_tokens", 12001), ("reasoning_output_tokens", 2501),
    ("input_tokens", True), ("input_tokens", 1.5),
    ("cache_write_input_tokens", -1), ("cache_write_input_tokens", True),
    ("cache_write_input_tokens", 4001),
])
def test_invalid_usage(event, field, value):
    event["usage"][field] = value
    with pytest.raises((ValueError, ValidationError)):
        validate_event(event)


@pytest.mark.parametrize("change", [{"prompt": "secret"}, {"occurred_at": "now"},
    {"event_kind": "session.ended"}, {"synthetic": True}, {"project_id": "bad"}])
def test_invalid_envelope(event, change):
    with pytest.raises(ValidationError):
        validate_event({**event, **change})


@pytest.mark.parametrize("field,value", [
    ("project_slug", "/home/synthetic/private"),
    ("native_session_id", "C:/Users/synthetic/private"),
    ("account_alias", "synthetic@example.invalid"),
    ("model", "sk-synthetic-secret"),
    ("native_turn_id", "ghp_synthetic_secret"),
])
def test_unsafe_metadata_is_never_queued(tmp_path, event, field, value):
    box = Outbox(tmp_path)
    box.initialize()
    with pytest.raises(ValidationError):
        box.capture({**event, field: value})
    assert box.status()["counts"] == {}
    assert box.status()["spool_count"] == 0


def test_existing_unsafe_metadata_is_quarantined_before_sync(tmp_path, event):
    box = Outbox(tmp_path)
    box.initialize()
    box.insert(event)
    with box.connection() as db:
        db.execute("UPDATE outbox SET payload_json=?", (
            json.dumps({**event, "project_slug": "/home/synthetic/private"}),
        ))
    assert box.claim("synthetic-worker") == []
    assert box.status()["counts"] == {"quarantined": 1}


def test_nullable_values_preserved(event):
    event.update(usage=None, model=None)
    assert json.loads(canonical(event))["usage"] is None


def test_native_allowlist_usage_mapping(tmp_path, event):
    (tmp_path / ".agentops.yaml").write_text(
        f"schema_version: 1\nproject:\n  id: {event['project_id']}\n  slug: test\n",
        encoding="utf-8")
    raw = {"hook_event_name": "PostModelRequest", "cwd": str(tmp_path),
           "session_id": "session", "model": "example", "prompt": "PRIVATE_PROMPT",
           "response": "PRIVATE_RESPONSE", "error": "PRIVATE_KEY", "token_usage": {
               "input_tokens": 12000, "output_tokens": 2500}}
    normalized = normalize_native(raw, event["device_id"])
    assert normalized["usage"] == {
        "semantics": "attempt_delta", "quality": "reported", "input_tokens": 12000,
        "output_tokens": 2500, "cached_input_tokens": None, "reasoning_output_tokens": None,
        "cache_write_input_tokens": None}
    wire = canonical(normalized)
    assert "PRIVATE" not in wire and str(tmp_path) not in wire and "token_usage" not in wire
    raw["hook_event_name"] = "Stop"
    assert normalize_native(raw, event["device_id"])["usage"] is None


def _write_manifest(tmp_path, event):
    (tmp_path / ".agentops.yaml").write_text(
        f"schema_version: 1\nproject:\n  id: {event['project_id']}\n  slug: test\n",
        encoding="utf-8",
    )


def test_native_attempt_identity_uses_generation_and_attempt_pair(tmp_path, event):
    _write_manifest(tmp_path, event)
    raw = json.loads(
        Path("tests/fixtures/codex-post-model-request.json").read_text()
    )["payload"]
    raw = {**raw, "cwd": str(tmp_path), "session_id": "session", "turn_id": "turn",
           "request_id": "07f1f538-d904-4bca-bb6f-6f9322b5ce67", "attempt_number": 1,
           "prompt": "PRIVATE_PROMPT"}
    normalized = normalize_native(raw, event["device_id"])
    assert normalized["native_attempt_id"] == "07f1f538-d904-4bca-bb6f-6f9322b5ce67.1"
    assert "PRIVATE_PROMPT" not in canonical(normalized)
    validate_event(normalized)
    # A retry keeps the generation but names a different attempt.
    retry = normalize_native({**raw, "attempt_number": 2}, event["device_id"])
    assert retry["native_attempt_id"] == "07f1f538-d904-4bca-bb6f-6f9322b5ce67.2"
    assert retry["native_attempt_id"] != normalized["native_attempt_id"]
    # A second sampling request in the same turn gets its own generation ID.
    other = normalize_native({**raw, "request_id": "ae0c668b-b0cf-4e4e-9136-917dccd3a924"},
                             event["device_id"])
    assert other["native_attempt_id"] == "ae0c668b-b0cf-4e4e-9136-917dccd3a924.1"


@pytest.mark.parametrize("change", [
    {"request_id": None}, {"attempt_number": None}, {"request_id": ""},
    {"request_id": "has space"}, {"request_id": "C:/Users/synthetic/private"},
    {"attempt_number": 0}, {"attempt_number": -1}, {"attempt_number": True},
    {"attempt_number": "1"}, {"attempt_number": 1.0}, {"request_id": "r" * 127},
])
def test_native_attempt_identity_unknown_when_missing_or_malformed(change):
    raw = {"request_id": "request-1", "attempt_number": 1, **change}
    assert native_attempt_id(raw) is None


def test_native_attempt_identity_is_unknown_without_observed_fields():
    assert native_attempt_id({}) is None
    assert native_attempt_id(None) is None
    assert native_attempt_id([]) is None
    assert native_attempt_id({"request_id": "request-1"}) is None
    assert native_attempt_id({"attempt_number": 1}) is None
    assert native_attempt_id({"request_id": "request-1", "attempt_number": 1}) == "request-1.1"


@pytest.mark.parametrize("request_id", [
    "sk-test", "ghp_synthetic", "github_pat_synthetic", "xoxb-1",
    "AKIA1234567890ABCDEF", "eyJabc.eyJdef", "ya29.synthetic",
])
def test_native_attempt_identity_must_pass_wire_identifier_constraint(request_id):
    assert native_attempt_id({"request_id": request_id, "attempt_number": 1}) is None


def test_rejected_attempt_identity_does_not_drop_an_otherwise_valid_callback(tmp_path, event):
    _write_manifest(tmp_path, event)
    raw = json.loads(
        Path("tests/fixtures/codex-post-model-request.json").read_text()
    )["payload"]
    raw = {**raw, "cwd": str(tmp_path), "session_id": "session", "turn_id": "turn",
           "request_id": "sk-synthetic-secret", "attempt_number": 1}
    normalized = normalize_native(raw, event["device_id"])
    assert normalized["native_attempt_id"] is None
    assert normalized["usage"]["input_tokens"] == 12000
    validate_event(normalized)


def test_lifecycle_events_never_get_attempt_identity(tmp_path, event):
    _write_manifest(tmp_path, event)
    raw = {"hook_event_name": "Stop", "cwd": str(tmp_path), "session_id": "session",
           "request_id": "request-1", "attempt_number": 1, "model": "example"}
    assert normalize_native(raw, event["device_id"])["native_attempt_id"] is None


def test_native_callback_fixture(tmp_path, event):
    fixture = json.loads(Path("tests/fixtures/codex-post-model-request.json").read_text())
    assert fixture["synthetic"] is True
    (tmp_path / ".agentops.yaml").write_text(
        f"schema_version: 1\nproject:\n  id: {event['project_id']}\n  slug: test\n")
    raw = {**fixture["payload"], "cwd": str(tmp_path)}
    for status in ("completed", "failed", "cancelled"):
        normalized = normalize_native({**raw, "status": status}, event["device_id"])
        assert normalized["status"] == status
        assert normalized["usage"] == {**event["usage"], "reasoning_output_tokens": 1000}
        validate_event(normalized)


@pytest.mark.parametrize("raw", [None, [], {}, {"total_tokens": 123},
    {"input_tokens": True}, {"input_tokens": -1}, {"input_tokens": 2**53},
    {"input_tokens": 1.5}, {"input_tokens": "12"},
    {"input_tokens": 1, "cached_input_tokens": 2},
    {"output_tokens": 1, "reasoning_output_tokens": 2},
    {"input_tokens": 12, "cache_write_input_tokens": 13},
    {"input_tokens": 12, "cached_input_tokens": 10, "cache_write_input_tokens": 3},
    {"input_tokens": 12, "cache_write_input_tokens": False}])
def test_unknown_or_invalid_native_usage(raw):
    assert native_usage(raw) is None


def test_native_zero_and_partial_usage():
    assert native_usage({"input_tokens": 0}) == {
        "semantics": "attempt_delta", "quality": "reported", "input_tokens": 0,
        "cached_input_tokens": None, "output_tokens": None, "reasoning_output_tokens": None,
        "cache_write_input_tokens": None}


def test_native_cache_write_preserves_other_usage(event):
    raw = {"input_tokens": 12000, "cached_input_tokens": 8000,
           "cache_write_input_tokens": 3000, "output_tokens": 2500}
    usage = native_usage(raw)
    assert usage is not None
    assert all(usage[key] == value for key, value in raw.items())
    event["usage"] = usage
    validate_event(event)


def test_legacy_usage_without_writes_remains_valid(event):
    del event["usage"]["cache_write_input_tokens"]
    validate_event(event)


def test_capture_setup_fails_open(monkeypatch):
    from agentops import capture

    def unavailable():
        raise OSError("PRIVATE")

    monkeypatch.setattr(capture, "data_root", unavailable)
    capture.main()


def test_unregistered_project_rejected(tmp_path, event):
    with pytest.raises(ValueError, match="project_unregistered"):
        normalize_native({"hook_event_name": "PostModelRequest", "cwd": str(tmp_path)},
                         event["device_id"])


def capture_process(root: Path, body: bytes, mode="canonical-test"):
    return subprocess.run([sys.executable, "-m", "agentops.capture", mode], input=body,
                          capture_output=True, env={**os.environ, "AGENTOPS_DATA_DIR": str(root)},
                          timeout=10)


def test_native_provider_requires_an_exact_codex_config_pair(tmp_path, monkeypatch):
    home = tmp_path / "codex-home"
    home.mkdir(exist_ok=True)
    (home / "config.toml").write_text(
        'model = "deepseek-flash"\n'
        'model_provider = "deepseek"\n'
        '[profiles.openai]\n'
        'model = "gpt-6.2-sol"\n'
        'model_provider = "openai"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("CODEX_HOME", str(home))
    assert codex_model_provider("deepseek-flash") == "deepseek"
    assert codex_model_provider("gpt-6.2-sol") == "openai"
    assert codex_model_provider("deepseek") is None
    assert codex_model_provider(None) is None


def test_native_provider_rejects_a_supported_unsupported_ambiguity(tmp_path, monkeypatch):
    home = tmp_path / "codex-home"
    home.mkdir()
    (home / "config.toml").write_text(
        'model = "shared-model"\n'
        'model_provider = "openai"\n'
        '[profiles.local]\n'
        'model = "shared-model"\n'
        'model_provider = "local"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("CODEX_HOME", str(home))
    assert codex_model_provider("shared-model") is None


def test_native_deepseek_provider_reaches_outbox(tmp_path, event):
    root = tmp_path / "data"
    box = Outbox(root)
    box.initialize()
    save_settings(root, Settings(device_id=event["device_id"], api_url="https://example.invalid",
                                 environment="production"))
    (tmp_path / ".agentops.yaml").write_text(
        f"schema_version: 1\nproject:\n  id: {event['project_id']}\n  slug: test\n",
        encoding="utf-8")
    codex_home = Path(os.environ["CODEX_HOME"])
    codex_home.mkdir()
    (codex_home / "config.toml").write_text(
        'model = "deepseek-flash"\nmodel_provider = "deepseek"\n',
        encoding="utf-8")
    raw = {"hook_event_name": "PostModelRequest", "cwd": str(tmp_path),
           "session_id": "synthetic-deepseek", "turn_id": "synthetic-turn",
           "model": "deepseek-flash", "status": "completed",
           "token_usage": {"input_tokens": 12000, "cached_input_tokens": 8000,
                           "output_tokens": 2500}}
    result = capture_process(root, json.dumps(raw).encode(), mode="codex")
    assert result.returncode == 0 and result.stdout == result.stderr == b""
    with box.connection() as db:
        stored = db.execute("SELECT payload_json FROM outbox").fetchone()[0]
    payload = json.loads(stored)
    assert payload["model"] == "deepseek-flash"
    assert payload["model_provider"] == "deepseek"
    assert payload["usage"]["input_tokens"] == 12000
    assert os.environ["CODEX_HOME"] not in stored


@pytest.mark.parametrize("writes", [0, 3000])
def test_native_usage_reaches_outbox(tmp_path, event, writes):
    root = tmp_path / "data"
    box = Outbox(root)
    box.initialize()
    save_settings(root, Settings(device_id=event["device_id"], api_url="https://example.invalid",
                                 environment="production"))
    (tmp_path / ".agentops.yaml").write_text(
        f"schema_version: 1\nproject:\n  id: {event['project_id']}\n  slug: test\n")
    fixture = json.loads(Path("tests/fixtures/codex-post-model-request.json").read_text())
    assert fixture["synthetic"] is True
    raw = {**fixture["payload"], "cwd": str(tmp_path), "prompt": "PRIVATE"}
    raw["token_usage"] = {**raw["token_usage"], "cache_write_input_tokens": writes}
    result = capture_process(root, json.dumps(raw).encode(), mode="codex")
    assert result.returncode == 0 and result.stdout == result.stderr == b""
    assert box.status()["counts"] == {"pending": 1}
    with box.connection() as db:
        row = db.execute("SELECT * FROM outbox").fetchone()
        serialized = str(tuple(row))
    assert "PRIVATE" not in serialized and str(tmp_path) not in serialized
    assert '"reasoning_output_tokens":1000' in serialized
    assert f'"cache_write_input_tokens":{writes}' in serialized


def test_entrypoint_fail_open_bounded_and_test_mode_gate(tmp_path, event):
    root = tmp_path / "data"
    box = Outbox(root)
    box.initialize()
    save_settings(root, Settings(device_id=event["device_id"], api_url="http://localhost:8787",
                                 environment="test"))
    result = capture_process(root, json.dumps(event).encode())
    assert result.returncode == 0 and result.stdout == b"" and result.stderr == b""
    assert box.status()["counts"] == {"pending": 1}
    for body in (b"not json PRIVATE", b"x" * (1024*1024+1)):
        result = capture_process(root, body)
        assert result.returncode == 0 and result.stdout == b"" and result.stderr == b""
    save_settings(root, Settings(device_id=event["device_id"], api_url="https://example.invalid",
                                 environment="production"))
    result = capture_process(root, json.dumps(event).encode())
    assert result.returncode == 0
    assert box.status()["counts"] == {"pending": 1}
    with box.connection() as db:
        values = [tuple(row) for row in db.execute("SELECT * FROM local_diagnostics")]
        assert "PRIVATE" not in str(values)


def test_capture_has_no_network_stack():
    result = subprocess.run([sys.executable, "-c", "import agentops.capture,sys; "
                             "from agentops.contract import capture_validator; "
                             "capture_validator(); "
                             "assert 'httpx' not in sys.modules; "
                             "assert 'pydantic' not in sys.modules; "
                             "assert 'jsonschema' not in sys.modules; "
                             "assert 'agentops.cli' not in sys.modules"], capture_output=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("field,value", [
    ("project_id", "bad"), ("device_id", "a" * 32),
    ("event_id", "1a90db91-0fb0-4908-8b29-57238bfeb714\n"),
    ("occurred_at", "2026-02-30T00:00:00Z"),
    ("occurred_at", "2026-11-08T06:43:00+07:00"),
    ("schema_version", True), ("model", None), ("usage", None),
])
def test_capture_validator_matches_reference_schema(event, field, value):
    from agentops.contract import capture_validator, validator
    event[field] = value
    reference_valid = validator("telemetry-event").is_valid(event)
    try:
        capture_validator()(event)
        fast_valid = True
    except Exception:
        fast_valid = False
    assert fast_valid == reference_valid
