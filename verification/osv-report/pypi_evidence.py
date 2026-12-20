"""Offline second check of independently authenticated PyPI evidence. Shadow only."""
import base64
import json
import re
import tomllib
from dataclasses import dataclass
from hashlib import sha256

from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

import report
from git_probe import membership, shadow

SLSA = "https://slsa.dev/provenance/v1"
STATEMENT = "https://in-toto.io/Statement/v1"
OID = re.compile(r"(?!0{40}$)[0-9a-f]{40}")


@dataclass(frozen=True)
class Review:
    """Trusted caller input. Never construct this from the supplied bundle."""
    bundle_sha256: str
    archive_sha256: str
    name: str
    version: str
    repo: str
    builder: str
    build_type: str
    checked_at: int
    certificate_sha256: str


def require(condition):
    if not condition:
        raise ValueError("unsupported evidence")


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def decode(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                      parse_constant=lambda _: require(False))


def inventory(lock, name, version):
    require((name, version) in report.expected_inventory("uv.lock", lock))
    row, = [p for p in tomllib.loads(lock.decode())["package"]
            if report._pypi_name(p["name"]) == name and p["version"] == version
            and p["source"] == {"registry": report.PYPI_REGISTRY}]
    files = {}
    artifacts = [row["sdist"], *row["wheels"]]
    require(2 <= len(artifacts) <= 256)
    for item in artifacts:
        url = item["url"]
        require(re.fullmatch(r"https://files\.pythonhosted\.org/packages/"
                             r"[a-f0-9]{2}/[a-f0-9]{2}/[a-f0-9]{60}/[\w.+-]{1,255}", url, re.ASCII))
        filename = url.rsplit("/", 1)[1]
        require(filename not in files and re.fullmatch("sha256:[a-f0-9]{64}", item["hash"]))
        files[filename] = item["hash"][7:]
    return files


def source(provenance, filename, digest, review):
    bundle, = provenance["attestation_bundles"]
    att, = bundle["attestations"]
    require(type(att["version"]) is int and att["version"] == 1)
    material = att["verification_material"]
    require(isinstance(material["transparency_entries"], list)
            and len(material["transparency_entries"]) > 0)
    cert = x509.load_der_x509_certificate(base64.b64decode(material["certificate"], validate=True))
    require(cert.fingerprint(hashes.SHA256()).hex() == review.certificate_sha256)
    key = cert.public_key()
    require(isinstance(key, ec.EllipticCurvePublicKey) and isinstance(key.curve, ec.SECP256R1))
    raw = base64.b64decode(att["envelope"]["statement"], validate=True)
    signature = base64.b64decode(att["envelope"]["signature"], validate=True)
    payload_type = b"application/vnd.in-toto+json"
    pae = b" ".join([b"DSSEv1", str(len(payload_type)).encode(), payload_type,
                     str(len(raw)).encode(), raw])
    key.verify(signature, pae, ec.ECDSA(hashes.SHA256()))
    statement = decode(raw)
    require(statement["_type"] == STATEMENT and statement["predicateType"] == SLSA)
    require(statement["subject"] == [{"name": filename, "digest": {"sha256": digest}}])
    predicate = statement["predicate"]
    require(predicate["runDetails"]["builder"]["id"] == review.builder)
    definition = predicate["buildDefinition"]
    require(definition["buildType"] == review.build_type)
    dependency, = definition["resolvedDependencies"]
    require(dependency["uri"] == review.repo and set(dependency["digest"]) == {"gitCommit"})
    revision = dependency["digest"]["gitCommit"]
    require(OID.fullmatch(revision))
    return revision


def evaluate(lock, entry, raw, review, now):
    require(isinstance(review, Review) and type(now) is int and type(review.checked_at) is int)
    require(0 <= now - review.checked_at <= 86400)
    require(type(raw) is bytes and 0 < len(raw) <= 8 * 1024**2)
    require(sha256(raw).hexdigest() == review.bundle_sha256)
    data = decode(raw)
    require(re.fullmatch("[a-f0-9]{64}", review.archive_sha256))
    require(data["archive_sha256"] == review.archive_sha256)
    require(data["lock_sha256"] == sha256(lock).hexdigest())
    require(isinstance(entry.get("versions", []), list))
    require(data["entry"] == entry and set(entry) <= {"package", "ranges", "versions"})
    require(entry["package"] == {"ecosystem": "PyPI", "name": review.name})
    span, = entry["ranges"]
    require(set(span) == {"repo", "type", "events"} and span["type"] == "GIT")
    require(review.builder and review.build_type)
    require(span["repo"] == review.repo and review.repo.startswith("https://"))
    start, stop = span["events"]
    require(set(start) == {"introduced"} and set(stop) == {"fixed"})
    first, last = start["introduced"], stop["fixed"]
    require(OID.fullmatch(first) and OID.fullmatch(last))
    files = inventory(lock, review.name, review.version)
    registry = data["registry"]
    require(registry["info"]["name"] == review.name and registry["info"]["version"] == review.version)
    require(len(registry["urls"]) == len(files))
    require({r["filename"]: r["digests"]["sha256"] for r in registry["urls"]} == files)
    require(data["provenance"].keys() == files.keys())
    revisions = {source(data["provenance"][f], f, h, review) for f, h in files.items()}
    require(len(revisions) == 1)
    parents = data["parents"]
    require(isinstance(parents, dict) and 0 < len(parents) <= 1024)
    graph = {}
    for node, edges in parents.items():
        require(OID.fullmatch(node) and isinstance(edges, list) and len(edges) <= 16)
        require(all(p in graph for p in edges))
        graph[node] = (edges, None)
    return membership(first, last, revisions.pop(), graph)


def probe(lock, entry, raw, review, now, *, existing_hit, other_gap):
    """Return (observed hit, shadow gap). Cannot authorize a clean report."""
    try:
        answer = evaluate(lock, entry, raw, review, now)
    except (InvalidSignature, UnsupportedAlgorithm, ValueError, KeyError, IndexError,
            TypeError, AttributeError, RecursionError, OverflowError):
        answer = None
    explicit = isinstance(entry, dict) and bool(entry.get("versions"))
    gap = other_gap is not False or explicit or type(existing_hit) is not bool
    return shadow(answer, gap, existing_hit is True)
