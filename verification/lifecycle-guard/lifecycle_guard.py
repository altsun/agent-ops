#!/usr/bin/env python3
"""Offline synthetic lifecycle inventory P0; not an availability or merge gate."""
import base64
import binascii
import hashlib
import json
import re
import sys
from collections import defaultdict
from datetime import date
from urllib.parse import urlsplit

KINDS = frozenset(("active", "deprecated", "eol", "eos", "shutdown", "archived"))
TERMINAL = frozenset(("eol", "eos", "shutdown", "archived"))
MAX_INPUT = 256 * 1024
MAX_RECEIPTS = 32
MAX_AGE_DAYS = 7  # synthetic acceptance window, not a production rule
ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,95}\Z", re.ASCII)
DIGEST = re.compile(r"[0-9a-f]{64}\Z", re.ASCII)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z", re.ASCII)
DOC_FIELDS = {"format", "synthetic", "as_of", "scope", "receipts"}
RECEIPT_FIELDS = {
    "scope", "kind", "precision", "effective", "published", "observed",
    "source_url", "source_sha256", "snapshot_b64", "lineage", "role",
}
ROLES = {"primary", "independent"}

def require(predicate):
    if not predicate:
        raise ValueError("invalid synthetic dossier")

def day(value):
    require(type(value) is str and DATE.fullmatch(value))
    return date.fromisoformat(value)

def scope(value):
    require(type(value) is list and len(value) == 4 and
            all(type(part) is str and ID.fullmatch(part) for part in value))
    return tuple(value)  # provider, exact entity ID, product/interface, region

def source(value):
    require(type(value) is str and 1 <= len(value) <= 512
            and all(33 <= ord(c) <= 126 for c in value) and "\\" not in value)
    uri = urlsplit(value)
    host = uri.hostname
    require(uri.scheme == "https" and host and host.endswith(".example")
            and uri.netloc == host
            and re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+example", host)
            and re.fullmatch(r"/(?:note|observation)/[a-z0-9._-]{1,96}", uri.path)
            and not uri.query and not uri.fragment)
    return value

def verify_record(r, as_of):
    require(type(r) is dict and r.keys() == RECEIPT_FIELDS)
    target = scope(r["scope"])
    kind, precision = r["kind"], r["precision"]
    require(type(kind) is str and kind in KINDS and type(precision) is str
            and precision in ("exact", "earliest", "ambiguous"))
    effective = r["effective"]
    when = None if precision == "ambiguous" else day(effective)
    if precision == "ambiguous":
        require(effective is None)
    published = day(r["published"])
    observed = day(r["observed"])
    require(published <= observed <= as_of and (as_of - observed).days <= MAX_AGE_DAYS
            and (kind != "active" or precision != "exact" or
                 (when <= observed and (as_of - when).days <= MAX_AGE_DAYS)))
    line = r["lineage"]
    role = r["role"]
    require(type(line) is str and ID.fullmatch(line)
            and type(role) is str and role in ROLES)
    url = source(r["source_url"])
    digest = r["source_sha256"]
    encoded = r["snapshot_b64"]
    require(type(digest) is str and DIGEST.fullmatch(digest)
            and type(encoded) is str and 1 <= len(encoded) <= 32768)
    raw = base64.b64decode(encoded, validate=True)
    require(bool(raw) and base64.b64encode(raw).decode("ascii") == encoded
            and hashlib.sha256(raw).hexdigest() == digest)
    return target, kind, precision, when, line, role, url, digest

def result(reason, *, states=("unknown",), upcoming=(), bounds=(), provenance=()):
    return {"attention": "observe" if reason == "affirmative-active" else "review",
            "classification": sorted(states), "scheduled": sorted(upcoming),
            "earliest_bounds": sorted(bounds), "reason": reason, "provenance": list(provenance)}

def classify(document):
    # Invalid-input errors are intentionally canonical across record permutations.
    try:
        require(type(document) is dict and document.keys() == DOC_FIELDS
                and document["format"] == "agent-ops/lifecycle-fixture-v1"
                and document["synthetic"] is True)
        as_of = day(document["as_of"])
        target = scope(document["scope"])
        records = document["receipts"]
        require(type(records) is list and len(records) <= MAX_RECEIPTS)
        parsed = [verify_record(r, as_of) for r in records]
    except (ValueError, TypeError, OverflowError, binascii.Error):
        return result("malformed-or-stale-evidence")
    clusters = defaultdict(lambda: defaultdict(set))
    url_binding, digest_binding, provenance = defaultdict(set), defaultdict(set), {}
    for info, record in zip(parsed, records):
        provided_scope, kind, precision, when, lineage, role, url, digest = info
        if provided_scope != target:
            continue
        url_binding[url].add((digest, lineage, role))
        digest_binding[digest].add(lineage)
        clusters[kind][(precision, when)].add((lineage, role, url, digest))
        citation = {k: v for k, v in record.items() if k != "snapshot_b64"}
        provenance[json.dumps(citation, sort_keys=True)] = citation
    p = [provenance[k] for k in sorted(provenance)]
    def hold(reason, **kwargs):
        return result(reason, provenance=p, **kwargs)
    if not clusters:
        return hold("no-in-scope-evidence")
    if any(len(x) != 1 for x in (*url_binding.values(), *digest_binding.values())):
        return hold("inconsistent-source")
    if any(len(claims) != 1 for claims in clusters.values()):
        return hold("conflicting-claims")
    effective, upcoming, bounds = {}, [], []
    missing, ambiguous = False, False
    for kind, claims in sorted(clusters.items()):
        (precision, when), sources = next(iter(claims.items()))
        primary = {x[0] for x in sources if x[1] == "primary"}
        independent = {x[0] for x in sources if x[1] == "independent"}
        primary_urls = {x[2] for x in sources if x[1] == "primary"}
        primary_digests = {x[3] for x in sources if x[1] == "primary"}
        corroborates = any(role == "independent" and line in independent - primary
                           and url not in primary_urls and digest not in primary_digests
                           for line, role, url, digest in sources)
        if not primary or not corroborates:
            missing = True
        elif precision == "ambiguous":
            ambiguous = True
        elif precision == "earliest":
            bounds.append((kind, when.isoformat()))
        elif when > as_of:
            upcoming.append((kind, when.isoformat()))
        else:
            effective[kind] = when
    if missing:
        return hold("unconfirmed")
    if ambiguous:
        return hold("ambiguous-date", bounds=bounds, upcoming=upcoming)
    if bounds:
        return hold("earliest-not-confirmed", bounds=bounds, upcoming=upcoming)
    terminal = TERMINAL & effective.keys()
    if "active" in effective and any(effective["active"] >= effective[k] for k in terminal):
        return hold("active-terminal-conflict")
    states = effective.keys() - ({"active"} if terminal else set())
    if not states:
        return hold("future-only", upcoming=upcoming)
    if states == {"active"} and not upcoming:
        return hold("affirmative-active", states=states)
    return hold("classified-for-review", states=states, upcoming=upcoming)

def no_duplicates(items):
    obj = {}
    for key, val in items:
        require(key not in obj)
        obj[key] = val
    return obj

def no_constants(_value):
    raise ValueError("non-JSON constant")

def main():
    data = None
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT + 1)
        require(len(raw) <= MAX_INPUT)
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=no_duplicates,
                          parse_constant=no_constants)
        report = classify(data)
    except (ValueError, TypeError, RecursionError):
        report = result("malformed-or-stale-evidence")
    report["schema"] = "agent-ops/lifecycle-report-v1"
    report["scope"] = data["scope"] if report["provenance"] else None
    report["as_of"] = data["as_of"] if report["provenance"] else None
    print(json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
    return 0 if report["attention"] == "observe" else 2

if __name__ == "__main__":
    sys.exit(main())
