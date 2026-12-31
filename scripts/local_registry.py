"""Provision local device tokens in OS keyring; print only the hashed registry.

No network, plaintext token file, or synthetic identities. Run after agentops setup.
"""
import hashlib
import json
import secrets

# keyring names its storage API "password"; these values are high-entropy device
# tokens, not user-chosen passwords, so the API's required SHA-256 digest is safe.
import keyring
from keyring import get_password as read_device_token

from agentops.settings import data_root, load_settings


def main(include_admin: bool = False, rotate: str | None = None) -> None:
    settings = load_settings(data_root())
    entries = []
    purposes = [
        ("upload", ["events:write", "projects:register"]),
        ("report", ["reports:read"]),
    ]
    if include_admin:
        purposes.append(("admin", ["admin:write"]))
    if rotate is not None and rotate not in {purpose for purpose, _ in purposes}:
        raise ValueError("rotation_purpose_not_enabled")
    for purpose, scopes in purposes:
        username = f"{settings.device_id}:{purpose}"
        value = read_device_token("agentops", username)
        if not value or purpose == rotate:
            value = secrets.token_urlsafe(32)
            keyring.set_password("agentops", username, value)
        entries.append({"hash": hashlib.sha256(value.encode()).hexdigest(),
                        "device_id": settings.device_id if purpose == "upload" else None,
                        "scopes": scopes, "revoked": False})
    print(json.dumps(entries))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-admin", action="store_true")
    parser.add_argument("--rotate", choices=["upload", "report", "admin"])
    args = parser.parse_args()
    main(include_admin=args.include_admin, rotate=args.rotate)
