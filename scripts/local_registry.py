"""Provision local device tokens in OS keyring; print only the hashed registry.

No network, plaintext token file, or synthetic identities. Run after agentops setup.
"""
import hashlib
import json
import secrets

import keyring

from agentops.settings import data_root, load_settings


def main() -> None:
    settings = load_settings(data_root())
    entries = []
    for purpose, scopes in (
        ("upload", ["events:write", "projects:register"]),
        ("report", ["reports:read"]),
    ):
        username = f"{settings.device_id}:{purpose}"
        value = keyring.get_password("agentops", username)
        if not value:
            value = secrets.token_urlsafe(32)
            keyring.set_password("agentops", username, value)
        entries.append({"hash": hashlib.sha256(value.encode()).hexdigest(),
                        "device_id": settings.device_id if purpose == "upload" else None,
                        "scopes": scopes, "revoked": False})
    print(json.dumps(entries))


if __name__ == "__main__":
    main()
