"""Provision locally generated device tokens; emit only the complete hashed registry.

No network, plaintext token file, or synthetic identities. Run after agentops setup.
"""
import base64
import hashlib
import hmac
import json
import secrets
from collections.abc import Iterable
from dataclasses import dataclass

import keyring

from agentops.settings import data_root, load_settings

TOKEN_SERVICE = "agentops"
# Nonsecret local provenance, stored in the same trusted OS keyring. This is
# not a second credential or a cryptographic attestation of entropy.
PROVENANCE_SERVICE = "agentops-provisioning-v1"


def _canonical_token(value: str | None) -> bool:
    if not isinstance(value, str) or len(value) != 43 or not value.isascii():
        return False
    try:
        raw = base64.b64decode(value + "=", altchars=b"-_", validate=True)
    except (ValueError, TypeError):
        return False
    return len(raw) == 32 and base64.urlsafe_b64encode(raw).decode().rstrip("=") == value


def _digest(value: str) -> str:
    # The API authenticates machine bearer tokens by this exact SHA-256 wire
    # digest. This is not a human-password hashing or password-enrollment API.
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _provenance(device_id: str, purpose: str, digest: str) -> str:
    return json.dumps(
        {"schema": 1, "device_id": device_id, "purpose": purpose,
         "generator": "secrets.token_urlsafe(32)", "sha256": digest},
        separators=(",", ":"), sort_keys=True,
    )


def _matches_provenance(value: str | None, marker: str | None,
                        device_id: str, purpose: str) -> bool:
    # Shape alone does not establish entropy. Admit only the exact marker
    # written alongside a generated token in this trusted local keyring.
    if not _canonical_token(value) or not isinstance(marker, str) or len(marker) > 512:
        return False
    if not marker.isascii() or value is None:
        return False
    return hmac.compare_digest(marker, _provenance(device_id, purpose, _digest(value)))


@dataclass(frozen=True, repr=False)
class _Write:
    service: str
    username: str
    prior: str | None
    desired: str


def _read(service: str, username: str) -> str | None:
    return keyring.get_password(service, username)


def _restore(writes: list[_Write]) -> bool:
    """Best-effort compensation; do not overwrite an unexpected other value."""
    restored = True
    for item in reversed(writes):
        try:
            current = _read(item.service, item.username)
            if current == item.prior:
                continue
            if current != item.desired:
                restored = False
                continue
            if item.prior is None:
                keyring.delete_password(item.service, item.username)
            else:
                keyring.set_password(item.service, item.username, item.prior)
            if _read(item.service, item.username) != item.prior:
                restored = False
        except Exception:
            # Backend exception bodies could contain secret material.
            restored = False
    return restored


def _registry(device_id: str, include_admin: bool,
              rotate: str | Iterable[str] | None) -> list[dict]:
    purposes = [
        ("upload", ["events:write", "projects:register"]),
        ("report", ["reports:read"]),
    ]
    if include_admin:
        purposes.append(("admin", ["admin:write"]))
    rotations = [rotate] if isinstance(rotate, str) else list(rotate or ())
    if len(set(rotations)) != len(rotations) or any(
        purpose not in {name for name, _ in purposes} for purpose in rotations
    ):
        raise ValueError("rotation_purpose_not_enabled_or_duplicate")
    entries = []
    observed: list[tuple[str, str | None, str | None]] = []
    writes: list[_Write] = []
    digests: set[str] = set()
    # Preflight every requested purpose. Missing/mismatched legacy credentials
    # block the complete registry before any write, unless that purpose was
    # explicitly selected for deliberate rotation.
    for purpose, scopes in purposes:
        username = f"{device_id}:{purpose}"
        old_token = _read(TOKEN_SERVICE, username)
        old_marker = _read(PROVENANCE_SERVICE, username)
        observed.append((username, old_token, old_marker))
        if purpose in rotations or (old_token is None and old_marker is None):
            value = secrets.token_urlsafe(32)
            if not _canonical_token(value) or value == old_token:
                raise ValueError("generated_credential_invalid")
            digest = _digest(value)
            marker = _provenance(device_id, purpose, digest)
            writes.extend([
                _Write(TOKEN_SERVICE, username, old_token, value),
                _Write(PROVENANCE_SERVICE, username, old_marker, marker),
            ])
        else:
            if not _matches_provenance(old_token, old_marker, device_id, purpose):
                raise ValueError("credential_provenance_required_explicit_rotation")
            # The preceding exact provenance check requires canonical nonempty bytes.
            if old_token is None:
                raise ValueError("credential_provenance_required_explicit_rotation")
            digest = _digest(old_token)
        if digest in digests:
            raise ValueError("duplicate_credential_digest")
        digests.add(digest)
        entries.append({"hash": digest, "device_id": device_id if purpose == "upload" else None,
                        "scopes": scopes, "revoked": False})

    attempted: list[_Write] = []
    try:
        # Refuse observed drift before writes. OS keyring has no portable
        # transaction/CAS; per-write and final readback catch observed drift,
        # not all concurrent writers or process death.
        for username, old_token, old_marker in observed:
            if (_read(TOKEN_SERVICE, username) != old_token
                    or _read(PROVENANCE_SERVICE, username) != old_marker):
                raise RuntimeError("provisioning_observation_changed")
        for item in writes:
            if _read(item.service, item.username) != item.prior:
                raise RuntimeError("provisioning_observation_changed")
            attempted.append(item)  # backend can fail after a side effect
            keyring.set_password(item.service, item.username, item.desired)
            if _read(item.service, item.username) != item.desired:
                raise RuntimeError("provisioning_readback_mismatch")
        for (purpose, _), entry in zip(purposes, entries, strict=True):
            username = f"{device_id}:{purpose}"
            value = _read(TOKEN_SERVICE, username)
            marker = _read(PROVENANCE_SERVICE, username)
            if (not _matches_provenance(value, marker, device_id, purpose)
                    or value is None or _digest(value) != entry["hash"]):
                raise RuntimeError("provisioning_final_readback_mismatch")
    except Exception:
        if not _restore(attempted):
            raise RuntimeError("credential_provisioning_recovery_required") from None
        raise RuntimeError("credential_provisioning_failed_no_registry") from None
    return entries


def main(include_admin: bool = False, rotate: str | Iterable[str] | None = None) -> None:
    try:
        settings = load_settings(data_root())
        entries = _registry(settings.device_id, include_admin, rotate)
    except ValueError as exc:
        # Only our declared admission codes may reach the operator; never
        # print underlying backend/settings exception messages or values.
        safe = {"rotation_purpose_not_enabled_or_duplicate", "generated_credential_invalid",
                "credential_provenance_required_explicit_rotation", "duplicate_credential_digest"}
        code = str(exc) if str(exc) in safe else "credential_provisioning_failed_no_registry"
        raise ValueError(code) from None
    except RuntimeError as exc:
        safe = {"credential_provisioning_recovery_required",
                "credential_provisioning_failed_no_registry"}
        code = str(exc) if str(exc) in safe else "credential_provisioning_failed_no_registry"
        raise RuntimeError(code) from None
    except Exception:
        raise RuntimeError("credential_provisioning_failed_no_registry") from None
    # No stdout until all requested entries and their local provenance verify.
    print(json.dumps(entries))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--include-admin", action="store_true")
    parser.add_argument("--rotate", choices=["upload", "report", "admin"], action="append")
    args = parser.parse_args()
    main(include_admin=args.include_admin, rotate=args.rotate)
