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
    monkeypatch.setattr(keyring, "get_password", lambda service, user: credentials.get(user))
    monkeypatch.setattr(keyring, "set_password",
                        lambda service, user, value: credentials.__setitem__(user, value))
    script = runpy.run_path("scripts/local_registry.py")
    script["main"]()
    first = capsys.readouterr().out
    assert len(credentials) == 2
    assert all(secret not in first for secret in credentials.values())
    registry = json.loads(first)
    assert registry[0]["device_id"] == device
    assert registry[1]["device_id"] is None
    expected = hashlib.sha256(credentials[f"{device}:upload"].encode()).hexdigest()
    assert registry[0]["hash"] == expected
    assert registry[1]["scopes"] == ["reports:read"]
    script["main"]()
    assert capsys.readouterr().out == first
    script["main"](include_admin=True)
    registry = json.loads(capsys.readouterr().out)
    assert len(credentials) == 3
    assert registry[2]["scopes"] == ["admin:write"]
    assert registry[2]["device_id"] is None
    old_upload = credentials[f"{device}:upload"]
    script["main"](include_admin=True, rotate="upload")
    output = capsys.readouterr().out
    assert credentials[f"{device}:upload"] != old_upload
    assert all(secret not in output for secret in credentials.values())
