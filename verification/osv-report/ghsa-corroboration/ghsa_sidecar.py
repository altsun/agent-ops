"""Read-only, supplemental GHSA package-version assessment; never a merge gate."""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import re

HEX = re.compile(r"[0-9a-f]{64}")
GHSA = re.compile(r"GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}")
CVE = re.compile(r"CVE-[0-9]{4}-[0-9]+")
PKG = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,199}", re.ASCII)
CLAUSE = re.compile(r"(<=|>=|==|<|>)\s*([a-zA-Z0-9][a-zA-Z0-9.+!_-]{0,255})", re.ASCII)
MAX_AGE = 24 * 3600
MAX_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class ReviewedInput:
    """Only a trusted acquisition path may bind these fields; not self-authentication."""
    lock_sha256: str
    archive_sha256: str
    raw_sha256: str
    ghsa: str
    cve: str
    package: str
    version: str
    retrieved_at: int


@dataclass(frozen=True)
class Result:
    supplemental_status: str
    observed_match: bool | None
    prior_finding: bool
    original_provenance_gap: bool


def normalize(name):
    if not isinstance(name, str) or not PKG.fullmatch(name):
        raise ValueError("unsupported package identity")
    return re.sub(r"[-_.]+", "-", name).lower()


def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate field")
        out[key] = value
    return out


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("invalid timestamp")
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("timezone required")
    return stamp.astimezone(timezone.utc).timestamp()


def evaluate(raw, binding, lock_digest, archive_digest, now, parse_version, specifier_set,
             *, prior_finding, original_provenance_gap):
    """Return separate axes. Any source coverage gap remains exactly as supplied."""
    unknown = Result("UNVERIFIED", None, prior_finding, original_provenance_gap)
    if not isinstance(binding, ReviewedInput):
        return unknown
    try:
        if (type(now) is not int or type(binding.retrieved_at) is not int
                or not 0 <= now - binding.retrieved_at <= MAX_AGE):
            return unknown
        if (not HEX.fullmatch(binding.lock_sha256) or not HEX.fullmatch(binding.archive_sha256)
                or not HEX.fullmatch(binding.raw_sha256)
                or binding.lock_sha256 != lock_digest
                or binding.archive_sha256 != archive_digest
                or not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES
                or sha256(raw).hexdigest() != binding.raw_sha256):
            return unknown
        if not GHSA.fullmatch(binding.ghsa) or not CVE.fullmatch(binding.cve):
            return unknown
        package = normalize(binding.package)
        if not isinstance(binding.version, str) or not 0 < len(binding.version) <= 256:
            return unknown
        locked = parse_version(binding.version)
        d = json.loads(raw, object_pairs_hook=unique)
        if (not isinstance(d, dict) or d.get("ghsa_id") != binding.ghsa
                or "withdrawn_at" not in d or d["withdrawn_at"] is not None):
            return unknown
        ids = d.get("identifiers")
        if not isinstance(ids, list) or not 1 <= len(ids) <= 32:
            return unknown
        identifiers = [(x.get("type"), x.get("value")) for x in ids]
        if (len(identifiers) != len(set(identifiers))
                or {v for t, v in identifiers if t == "GHSA"} != {binding.ghsa}
                or {v for t, v in identifiers if t == "CVE"} != {binding.cve}):
            return unknown
        reviewed = timestamp(d.get("github_reviewed_at"))
        updated = timestamp(d.get("updated_at"))
        if reviewed > updated or updated > binding.retrieved_at:
            return unknown
        rows = d.get("vulnerabilities")
        if not isinstance(rows, list) or not 0 < len(rows) <= 512:
            return unknown
        relevant = []
        for row in rows:
            pkg = row.get("package")
            if not isinstance(pkg, dict) or not isinstance(pkg.get("ecosystem"), str):
                return unknown
            if pkg["ecosystem"] != "pip":
                continue
            if normalize(pkg.get("name")) != package:
                continue
            raw_range = row.get("vulnerable_version_range")
            if not isinstance(raw_range, str) or not 0 < len(raw_range) <= 2048:
                return unknown
            clauses = raw_range.split(",")
            if not 1 <= len(clauses) <= 16:
                return unknown
            for clause in clauses:
                match = CLAUSE.fullmatch(clause.strip())
                if not match:
                    return unknown
                parse_version(match.group(2))
            relevant.append(specifier_set(raw_range))
        if not relevant:
            return unknown
        match = any(spec.contains(locked, prereleases=True) for spec in relevant)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError):
        return unknown
    return Result("GHSA_VERSION_MATCH" if match else "GHSA_VERSION_NO_MATCH",
                  match, prior_finding, original_provenance_gap)
