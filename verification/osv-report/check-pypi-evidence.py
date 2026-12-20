"""Offline controls. Only the inventory smoke test reads the repository lock."""
import itertools
import json
import sys
from base64 import b64encode
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from pypi_evidence import Review, inventory, probe

if not __debug__:
    sys.exit("Assertions required")

name = "synthetic"
repo = "https://example.invalid/demo"
builder = "https://example.invalid/builder"
kind = "https://example.invalid/one-source"
a, b, c = (ch * 40 for ch in "abc")
files = {"synthetic-1.tar.gz": "1" * 64, "synthetic-1-py3-none-any.whl": "2" * 64}
root = "https://files.pythonhosted.org/packages/aa/bb/" + "c" * 60 + "/"


def artifact(f):
    return '{ url = "' + root + f + '", hash = "sha256:' + files[f] + '" }'


sdist, wheel = files
lock = f'''version = 1
[[package]]
name = "synthetic"
version = "1"
source = {{ registry = "https://pypi.org/simple" }}
sdist = {artifact(sdist)}
wheels = [{artifact(wheel)}]
'''.encode()
entry = {"package": {"name": name, "ecosystem": "PyPI"},
         "ranges": [{"type": "GIT", "repo": repo, "events": [{"introduced": b}, {"fixed": c}]}]}
key = ec.generate_private_key(ec.SECP256R1())
dn = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "fixture.invalid")])
date = datetime(2026, 1, 1, tzinfo=UTC)
cert = (x509.CertificateBuilder().subject_name(dn).issuer_name(dn).public_key(key.public_key())
        .serial_number(1).not_valid_before(date).not_valid_after(date + timedelta(days=1))
        .sign(key, hashes.SHA256()))


def enc(raw):
    return b64encode(raw).decode()


def provenance(filename, revision, predicate_type="https://slsa.dev/provenance/v1"):
    definition = {"buildType": kind, "externalParameters": {},
                  "resolvedDependencies": [{"uri": repo, "digest": {"gitCommit": revision}}]}
    statement = {"_type": "https://in-toto.io/Statement/v1", "predicateType": predicate_type,
                 "subject": [{"name": filename, "digest": {"sha256": files[filename]}}],
                 "predicate": {"buildDefinition": definition, "runDetails": {"builder": {"id": builder}}}}
    raw = json.dumps(statement).encode()
    signed = b"DSSEv1 28 application/vnd.in-toto+json %d " % len(raw) + raw
    signature = key.sign(signed, ec.ECDSA(hashes.SHA256()))
    material = {"certificate": enc(cert.public_bytes(serialization.Encoding.DER)),
                "transparency_entries": [{"synthetic": True}]}
    att = {"version": 1, "verification_material": material,
           "envelope": {"statement": enc(raw), "signature": enc(signature)}}
    return {"attestation_bundles": [{"attestations": [att]}]}


def fixture(revision):
    return {"lock_sha256": sha256(lock).hexdigest(), "archive_sha256": "d" * 64,
            "entry": deepcopy(entry), "parents": {a: [], b: [a], c: [b]},
            "registry": {"info": {"name": name, "version": "1"},
                         "urls": [{"filename": f, "digests": {"sha256": h}} for f, h in files.items()]},
            "provenance": {f: provenance(f, revision) for f in files}}


def run(data, *, hit=False, gap=False, age=0, raw=None, **changes):
    original = json.dumps(data).encode()
    review = Review(sha256(original).hexdigest(), "d" * 64, name, "1", repo, builder, kind, 100000,
                    sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest())
    return probe(lock, data["entry"], original if raw is None else raw, replace(review, **changes),
                 100000 + age, existing_hit=hit, other_gap=gap)


def check():
    assert inventory(lock, name, "1") == files
    good = fixture(b)
    unknown = (False, True)
    assert run(good) == (True, False)
    assert run(good, age=86400) == (True, False)
    assert run(good, age=86401) == unknown
    assert run(good, age=-1) == unknown
    assert run(good, raw=json.dumps(good).encode() + b" ") == unknown
    assert run(good, certificate_sha256="0"*64) == unknown
    assert run(good, builder="wrong") == unknown
    assert run(good, build_type="wrong") == unknown
    assert run(good, archive_sha256="0"*64) == unknown
    assert run(good, version="1.0") == unknown
    assert run(good, repo=repo + "/fork") == unknown
    assert probe(lock, entry, b"", None, 0, existing_hit=True, other_gap=False) == (True, True)
    bad = deepcopy(good)
    bad["provenance"][wheel]["attestation_bundles"][0]["attestations"][0]["envelope"]["signature"] = "AA=="
    assert run(bad) == unknown
    for replacement in [provenance(wheel, c), provenance(sdist, b), provenance(wheel, "v1"),
                        provenance(wheel, b, "https://docs.pypi.org/attestations/publish/v1")]:
        changed = deepcopy(good)
        changed["provenance"][wheel] = replacement
        assert run(changed) == unknown
    changed = deepcopy(good)
    changed["parents"][b] = ["e" * 40]
    assert run(changed) == unknown
    changed = deepcopy(good)
    changed["registry"]["urls"][0]["digests"]["sha256"] = "f" * 64
    assert run(changed) == unknown
    changed = deepcopy(good)
    changed["entry"]["versions"] = ["opaque!"]
    assert run(changed) == (True, True)
    changed = deepcopy(good)
    changed["entry"]["ranges"][0]["events"][0] = {"introduced": "0"}
    assert run(changed) == unknown
    print("Signed fixture controls passed")
    # Literal oracle: only the middle commit is affected. All proper subsets lack evidence.
    count = 0
    for revision in (a, b, c):
        base = fixture(revision)
        for mask, hit, gap in itertools.product(range(16), (False, True), (False, True)):
            data = deepcopy(base)
            data["registry"]["urls"] = [r for i, r in enumerate(data["registry"]["urls"])
                                        if mask & (1 << i)]
            for i, f in enumerate(files):
                if not mask & (4 << i):
                    del data["provenance"][f]
            expected = (hit, True) if mask < 15 else (hit or revision == b, gap)
            assert run(data, hit=hit, gap=gap) == expected
            count += 1
    print("Completeness product", count)
    actual = Path(__file__).resolve().parents[2].joinpath("uv.lock").read_bytes()
    assert inventory(actual, "packaging", "26.3") == {
        "packaging-26.3.tar.gz": "94edc256424af38762eb31306eed28beb9f0efc50a8837492c9d6fd6004aed79",
        "packaging-26.3-py3-none-any.whl": "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c",
    }
    print("Locked artifact inventory checked. No live provenance. Coverage INCOMPLETE.")


check()
