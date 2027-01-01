import hashlib
import json
import runpy

import keyring

from agentops.settings import Settings, save_settings


def test_local_registry_reuses_keyring_tokens_without_printing_secrets(tmp_path, monkeypatch,
                                                                     capsys):
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(tmp_path))
    # Synthetic identity and an in-memory keyring, never the user's credentials.
    device = "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c"
    save_settings(tmp_path, Settings(device_id=device, api_url="http://127.0.0.1:8787"))
    credentials = {}
    monkeypatch.setattr(
        keyring, "get_password", lambda service, user: credentials.get((service, user))
    )
    monkeypatch.setattr(
        keyring, "set_password",
        lambda service, user, value: credentials.__setitem__((service, user), value),
    )
    monkeypatch.setattr(keyring, "delete_password",
                        lambda service, user: credentials.pop((service, user), None))
    script = runpy.run_path("scripts/local_registry.py")
    script["main"]()
    first = capsys.readouterr().out
    assert len(credentials) == 4
    assert all(secret not in first for secret in credentials.values())
    registry = json.loads(first)
    assert registry[0]["device_id"] == device
    assert registry[1]["device_id"] is None
    expected = hashlib.sha256(credentials[("agentops", f"{device}:upload")].encode()).hexdigest()
    assert registry[0]["hash"] == expected
    assert registry[1]["scopes"] == ["reports:read"]
    marker = json.loads(credentials[("agentops-provisioning-v1", f"{device}:upload")])
    assert marker["sha256"] == expected
    assert marker["device_id"] == device and marker["purpose"] == "upload"
    script["main"]()
    assert capsys.readouterr().out == first
    script["main"](include_admin=True)
    registry = json.loads(capsys.readouterr().out)
    assert len(credentials) == 6
    assert registry[2]["scopes"] == ["admin:write"]
    assert registry[2]["device_id"] is None
    old_upload = credentials[("agentops", f"{device}:upload")]
    script["main"](include_admin=True, rotate="upload")
    output = capsys.readouterr().out
    assert credentials[("agentops", f"{device}:upload")] != old_upload
    assert all(secret not in output for secret in credentials.values())

def test_runtime_existing_unmarked_token_read_unchanged(monkeypatch):
    from agentops.settings import token

    device = "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c"
    settings = Settings(device_id=device, api_url="http://127.0.0.1:8787")
    calls = []

    def get(service, username):
        calls.append((service, username))
        return "synthetic-legacy-operational-token"

    monkeypatch.delenv("AGENTOPS_UPLOAD_TOKEN", raising=False)
    monkeypatch.setattr(keyring, "get_password", get)
    assert token(settings, "upload") == "synthetic-legacy-operational-token"
    assert calls == [("agentops", f"{device}:upload")]
