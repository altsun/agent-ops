"""Synthetic-only verification of local registry admission and compensation.

No real keyring, settings data, network, credential, registry or production
access. The loaded script receives only in-memory module doubles.
"""
import base64
import hashlib
import io
import itertools
import json
import os
import re
import subprocess
import sys
import types
from contextlib import redirect_stdout
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "scripts/local_registry.py").read_text(encoding="utf-8")
DEVICE = "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c"
OTHER = "4606a77c-61e8-49d5-b2f2-48cbb670e2dd"
TOKEN = "agentops"
MARKER = "agentops-provisioning-v1"
PURPOSES = ("upload", "report")


def require(ok, reason="oracle mismatch"):
    if not ok:
        raise AssertionError(reason)


def fixed(n):
    return base64.urlsafe_b64encode(bytes([n]) * 32).decode("ascii").rstrip("=")


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def marker(value, purpose, device=DEVICE):
    # Independent canonical expected literal schema; not the script helper.
    return json.dumps({"device_id": device, "generator": "secrets.token_urlsafe(32)",
                       "purpose": purpose, "schema": 1, "sha256": digest(value)},
                      sort_keys=True, separators=(",", ":"))


def key(service, purpose):
    return (service, DEVICE + ":" + purpose)


def fixture_state(kind, purpose, n):
    value = fixed(n)
    if kind == "absent":
        return {}
    if kind == "marked":
        return {key(TOKEN, purpose): value, key(MARKER, purpose): marker(value, purpose)}
    if kind == "unmarked":
        return {key(TOKEN, purpose): value}
    if kind == "weak":
        return {key(TOKEN, purpose): "synthetic-low-entropy"}
    if kind == "weak-marked":
        return {key(TOKEN, purpose): "synthetic-low-entropy",
                key(MARKER, purpose): marker("synthetic-low-entropy", purpose)}
    if kind == "mismatch":
        return {key(TOKEN, purpose): value, key(MARKER, purpose): marker(fixed(n+1), purpose)}
    if kind == "wrong-purpose":
        return {key(TOKEN, purpose): value, key(MARKER, purpose): marker(value, "admin")}
    if kind == "wrong-device":
        return {key(TOKEN, purpose): value, key(MARKER, purpose): marker(value, purpose, OTHER)}
    if kind == "stale-marker":
        return {key(MARKER, purpose): marker(value, purpose)}
    if kind == "empty":
        return {key(TOKEN, purpose): ""}
    if kind == "noncanonical":
        return {key(TOKEN, purpose): value[:-1]+"B",  # last char has nonzero padding bits
                key(MARKER, purpose): marker(value[:-1]+"B", purpose)}
    raise AssertionError("unknown fixture class")


class Memory:
    def __init__(self, initial, *, fail_at=0, after=False, restore_fail=False,
                 silent_at=0, foreign=False, drift=False, final_drift=False):
        self.state = dict(initial)
        self.calls = []
        self.writes = 0
        self.reads = 0
        self.fail_at = fail_at
        self.after = after
        self.restore_fail = restore_fail
        self.failed = False
        self.silent_at = silent_at
        self.foreign = foreign
        self.drift = drift
        self.final_drift = final_drift

    def get_password(self, service, user):
        self.reads += 1
        k = (service, user)
        if self.drift and self.reads == 5:
            self.state[k] = "externally-changed-synthetic"
        # Two purposes all absent: initial 4, pre-write 4, 4x(verify-before
        # and after) = 16 reads. First final marker read is #18.
        if self.final_drift and self.reads == 18:
            return "synthetic-observation-mismatch"
        return self.state.get(k)

    def set_password(self, service, user, value):
        self.writes += 1
        k = (service, user)
        self.calls.append(("set", k))
        if self.failed and self.restore_fail:
            raise RuntimeError("SYNTHETIC-BACKEND-DETAIL-DO-NOT-PRINT")
        if self.writes == self.fail_at:
            self.failed = True
            if self.after:
                self.state[k] = value
            if self.foreign:
                self.state[k] = "externally-changed-synthetic"
            raise RuntimeError("SYNTHETIC-BACKEND-DETAIL-DO-NOT-PRINT")
        if self.writes == self.silent_at:
            return
        self.state[k] = value

    def delete_password(self, service, user):
        self.calls.append(("delete", (service, user)))
        if self.failed and self.restore_fail:
            raise RuntimeError("SYNTHETIC-BACKEND-DETAIL-DO-NOT-PRINT")
        self.state.pop((service, user), None)


@lru_cache(maxsize=16)
def compiled(source):
    return compile(source, "synthetic-local-registry", "exec")


def run(source, initial, rotations=(), *, include_admin=False, generated=None, **fault):
    backend = Memory(initial, **fault)
    kr = types.ModuleType("keyring")
    for name in ("get_password", "set_password", "delete_password"):
        setattr(kr, name, getattr(backend, name))
    package = types.ModuleType("agentops")
    settings = types.ModuleType("agentops.settings")
    settings.data_root = lambda: None
    settings.load_settings = lambda _: types.SimpleNamespace(device_id=DEVICE)
    module = types.ModuleType("local_registry_under_test")
    # Deliberate deterministic byte fixtures, never entropy or actual keys.
    generated = iter(generated if generated is not None else [fixed(201), fixed(202), fixed(203)])
    out = io.StringIO()
    error = None
    with patch.dict(sys.modules, {"keyring": kr, "agentops": package,
                                  "agentops.settings": settings, module.__name__: module}):
        exec(compiled(source), module.__dict__)
        def generator(n):
            require(n == 32, "wrong CSPRNG byte count")
            return next(generated)
        with patch.object(module.secrets, "token_urlsafe", generator), redirect_stdout(out):
            try:
                module.main(include_admin=include_admin, rotate=rotations)
            except (ValueError, RuntimeError) as exc:
                error = str(exc)
    output = out.getvalue()
    if error:
        require(not output, "partial registry stdout")
        require(error in {
            "rotation_purpose_not_enabled_or_duplicate", "generated_credential_invalid",
            "credential_provenance_required_explicit_rotation", "duplicate_credential_digest",
            "credential_provisioning_failed_no_registry",
            "credential_provisioning_recovery_required",
        }, "unsafe error")
    else:
        require(output, "missing registry")
        for (service, _), value in backend.state.items():
            if service == TOKEN:
                require(value not in output, "raw synthetic bearer in stdout")
    return backend, error, json.loads(output) if output else None


KINDS = ("absent", "marked", "unmarked", "weak", "weak-marked", "mismatch",
         "wrong-purpose", "wrong-device", "stale-marker", "empty", "noncanonical")


def oracle(source):
    admitted = fp = fn = 0
    for a, b, rotate_a, rotate_b in itertools.product(KINDS, KINDS, (False, True), (False, True)):
        choices = (a, b)
        rotations = tuple(p for p, r in zip(PURPOSES, (rotate_a, rotate_b), strict=True) if r)
        initial = fixture_state(a, "upload", 11) | fixture_state(b, "report", 23)
        # Independent literal admission: missing-both, exact marked, or explicit
        # requested replacement. Any unselected invalid purpose blocks the
        # complete registry with zero attempted writes.
        allowed = all(kind in ("absent", "marked") or purpose in rotations
                      for kind, purpose in zip(choices, PURPOSES, strict=True))
        backend, error, output = run(source, initial, rotations)
        actual = output is not None
        admitted += actual
        fp += actual and not allowed
        fn += allowed and not actual
        if not allowed:
            require(not backend.calls and backend.state == initial,
                    "invalid preflight mutated keyring")
            continue
        require(error is None and len(output) == 2)
        created = iter((fixed(201), fixed(202)))
        for index, (kind, purpose) in enumerate(zip(choices, PURPOSES, strict=True)):
            expected = (next(created) if kind == "absent" or purpose in rotations
                        else initial[key(TOKEN, purpose)])
            require(backend.state[key(TOKEN, purpose)] == expected, "unexpected token")
            require(backend.state[key(MARKER, purpose)] == marker(expected, purpose),
                    "marker mismatch")
            require(output[index] == {
                "hash": digest(expected), "device_id": DEVICE if purpose == "upload" else None,
                "scopes": (["events:write", "projects:register"] if purpose == "upload"
                           else ["reports:read"]),
                "revoked": False,
            }, "wire protocol mismatch")
    require(fp == fn == 0, "bounded classification")
    return {"worlds": len(KINDS)**2*4, "admitted": admitted, "FP": fp, "FN": fn}


def controls(source):
    count = 0
    # Every write position fails before and after side effect from an empty
    # synthetic vault; exact initial state restored and no output.
    for fail_at, after in itertools.product(range(1, 5), (False, True)):
        backend, error, output = run(source, {}, fail_at=fail_at, after=after)
        require(error == "credential_provisioning_failed_no_registry"
                and not backend.state and output is None)
        count += 1
    # Existing marked rotation compensation restores both old records.
    initial = fixture_state("marked", "upload", 11) | fixture_state("marked", "report", 23)
    for fail_at, after in itertools.product((1, 2), (False, True)):
        backend, error, output = run(source, initial, "upload", fail_at=fail_at, after=after)
        require(error and backend.state == initial and output is None)
        count += 1
    # An observed other writer must never be overwritten by compensation.
    backend, error, _ = run(source, {}, fail_at=2, after=True, foreign=True)
    require(error == "credential_provisioning_recovery_required" and
            backend.state.get(key(MARKER, "upload")) == "externally-changed-synthetic")
    count += 1
    backend, error, _ = run(source, {}, fail_at=2, after=True, restore_fail=True)
    require(error == "credential_provisioning_recovery_required" and backend.state)
    count += 1
    backend, error, _ = run(source, {}, drift=True)
    require(error and not backend.calls
            and backend.state.get(key(TOKEN, "upload")) == "externally-changed-synthetic")
    count += 1
    backend, error, _ = run(source, {}, silent_at=1)
    require(error and not backend.state and backend.writes == 1)
    count += 1
    backend, error, _ = run(source, {}, final_drift=True)
    require(error and not backend.state)
    count += 1
    # Duplicate same token across purposes with two matching local markers.
    duplicate = fixture_state("marked", "upload", 11) | fixture_state("marked", "report", 11)
    backend, error, _ = run(source, duplicate)
    require(error == "duplicate_credential_digest" and not backend.calls)
    count += 1
    for rotations in (("admin",), ("upload", "upload")):
        backend, error, _ = run(source, {}, rotations)
        require(error == "rotation_purpose_not_enabled_or_duplicate" and not backend.calls)
        count += 1
    backend, error, _ = run(source, {}, generated=["bad"])
    require(error == "generated_credential_invalid" and not backend.calls)
    count += 1
    # A deliberate owner selection can replace both legacy values; a later
    # reuse of the exact generated markers performs zero writes.
    old = fixture_state("weak", "upload", 11) | fixture_state("unmarked", "report", 23)
    backend, error, output = run(source, old, ("upload", "report"))
    require(not error and len(output) == 2 and backend.writes == 4)
    reuse, error, again = run(source, backend.state)
    require(not error and not reuse.calls and again == output)
    count += 2
    # Admin selection does not change existing enabled credentials.
    backend, error, output = run(source, initial, include_admin=True)
    require(not error and len(output) == 3 and backend.writes == 2
            and output[2]["scopes"] == ["admin:write"])
    count += 1
    # Explicitly bound the trust limitation: a local actor able to fabricate
    # both records can create a syntactically matching marker for low-entropy
    # bytes. This is NOT an entropy proof and never native authorization.
    marked_zero = fixture_state("marked", "upload", 0) | fixture_state("marked", "report", 23)
    backend, error, _ = run(source, marked_zero)
    require(not error and not backend.calls)
    count += 1
    return count


def parity():
    # Extract and execute the *actual* pure TypeScript API digest function
    # body with its single type annotation stripped; no API module import,
    # network, database, token registry or provider execution.
    ts = (ROOT / "services/api/src/index.ts").read_text(encoding="utf-8")
    match = re.search(
        r"export async function digest\(token: string\): Promise<string> \{([^}]+)\}", ts
    )
    require(match is not None, "API digest source anchor drift")
    script = "async function digest(token) {" + match.group(1) + "}\n" + """
import fs from 'node:fs';
const rows=JSON.parse(fs.readFileSync(0,'utf8'));
console.log(JSON.stringify(await Promise.all(rows.map(digest))));
"""
    values = [fixed(x) for x in (0, 11, 23, 201, 202, 255)]
    proc = subprocess.run(
        [os.environ.get("REGISTRY_CHECK_NODE", "node"), "--input-type=module", "-e", script],
        input=json.dumps(values), text=True, capture_output=True, timeout=15, check=True,
    )
    require(json.loads(proc.stdout) == [digest(x) for x in values], "Python/TS digest parity")
    return len(values)


def check():
    result = oracle(SOURCE)
    result["fault_controls"] = controls(SOURCE)
    mutations = [
        ('if not _matches_provenance(old_token, old_marker, device_id, purpose):', 'if False:'),
        ('if not _canonical_token(value) or not isinstance(marker, str)',
         'if not isinstance(marker, str)'),
        ('return hmac.compare_digest(marker, _provenance(device_id, purpose, _digest(value)))',
         'return True'),
        ('purpose in rotations or (old_token is None and old_marker is None)',
         'purpose in rotations or old_token is None'),
        ('purpose in rotations or (old_token is None and old_marker is None)', 'True'),
        ('if digest in digests:', 'if False:'),
        ('if _read(item.service, item.username) != item.desired:', 'if False:'),
        ('if not _restore(attempted):', 'if False:'),
        ('if current != item.desired:', 'if False:'),
        ('if (not _matches_provenance(value, marker, device_id, purpose)', 'if (False'),
    ]
    killed = 0
    for old, new in mutations:
        require(SOURCE.count(old) == 1, "mutation anchor drift")
        variant = SOURCE.replace(old, new, 1)
        try:
            oracle(variant)
            controls(variant)
        except AssertionError:
            killed += 1
    require(killed == len(mutations), "mutation survived")
    result.update(mutants_killed=killed, digest_parity=parity(), actual_keyring_calls=0,
                  provider_calls=0, cryptographic_entropy_proven=False, atomic_vault=False)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    check()
