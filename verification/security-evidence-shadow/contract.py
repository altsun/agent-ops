from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

# Offline fixture vocabulary only. No live adapter or authority.
SCHEMA = "synthetic-security-evidence.v1"
SEVERITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL", "UNKNOWN")
STATES = ("COMPLETE", "INCOMPLETE", "ERROR", "TIMEOUT", "SKIPPED")
FORMATS = ("JSON", "SARIF")
SCANNERS = ("semgrep-ce", "codeql")
# Canonical registry identifier; old fixture alias semgrep is rejected.
SCANNER_FORMATS = {"semgrep-ce": ("JSON", "SARIF"), "codeql": ("SARIF",)}
FINDING_MAP = {
    ("semgrep-ce", "fixture-rule-a", "fixture-a.py", 7): "fixture-shared",
    ("codeql", "fixture-rule-b", "fixture-a.py", 7): "fixture-shared",
    ("semgrep-ce", "fixture-rule-a", "fixture-b.py", 7): "fixture-distinct",
    ("codeql", "fixture-rule-b", "fixture-a.py", 8): "fixture-other",
}
CATALOG_COMMIT = "379d47e6b6e3199d1ed0564f61616ea4ef243a40"
REGISTRY_SHA256 = "592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f"
REPO = "fixture/only"
BINDING = {
    "catalog_commit": CATALOG_COMMIT, "manifest_sha256": "d" * 64,
    "merge_profile_sha256": "e" * 64, "registry_sha256": REGISTRY_SHA256,
    "visibility": "PUBLIC",
}
REVISIONS = {"old": ("a" * 40, "b" * 40), "new": ("1" * 40, "2" * 40)}
SCOPE = "fixture-source"
INVENTORY = "3" * 64
POLICY = "4" * 64
PIN = {"semgrep-ce": ("fixture-1", "5" * 64, "6" * 64),
       "codeql": ("fixture-2", "7" * 64, "8" * 64)}
NOW = 1000
MAX_AGE = 100
MAX_BYTES = 16384


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def registry_ok(registry):
    # Caller supplies canonical registry bytes; compare against merged #301 pin.
    # No file or network access in this module. Exact digest binds the known schema/pairs.
    return (type(registry) is bytes and 0 < len(registry) <= MAX_BYTES
            and digest(registry) == REGISTRY_SHA256)


def pairs(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError("duplicate")
        obj[key] = value
    return obj


def bad_number(_value):
    raise ValueError("number")


def integer(value):
    if len(value) > 10:
        raise ValueError("integer")
    return int(value)


def bounded(value, depth=0):
    if depth > 10:
        raise ValueError("depth")
    if type(value) is dict:
        return 1 + sum(1 + bounded(v, depth + 1) for v in value.values())
    if type(value) is list:
        return 1 + sum(bounded(v, depth + 1) for v in value)
    if type(value) not in (str, int, bool, type(None)):
        raise ValueError("type")
    if type(value) is str and (len(value) > 1024 or any(0xD800 <= ord(ch) <= 0xDFFF for ch in value)):
        raise ValueError("string")
    return 1


def decode(raw):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("bytes")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_int=integer,
                       parse_float=bad_number, parse_constant=bad_number)
    if type(value) is not dict or bounded(value) > 512:
        raise ValueError("shape")
    return value


def exact(obj, keys):
    if type(obj) is not dict or set(obj) != set(keys):
        raise ValueError("keys")


def eq(actual, expected):
    # JSON boolean is not integer (Python bool subclasses int).
    if type(actual) is not type(expected) or actual != expected:
        raise ValueError("binding")


@dataclass(frozen=True)
class Slot:
    scanner: str
    fmt: str
    run: int
    attempt: int
    artifact_sha256: str


def slot_ok(slot):
    return (type(slot) is Slot and type(slot.scanner) is str and slot.scanner in SCANNERS
            and type(slot.fmt) is str and slot.fmt in FORMATS
            and slot.fmt in SCANNER_FORMATS[slot.scanner]
            and type(slot.run) is int and 1 <= slot.run <= 999
            and type(slot.attempt) is int and 1 <= slot.attempt <= 9
            and type(slot.artifact_sha256) is str and len(slot.artifact_sha256) == 64
            and all(c in "0123456789abcdef" for c in slot.artifact_sha256))


def header(revision, slot):
    head, tree = REVISIONS[revision]
    version, tool, rules = PIN[slot.scanner]
    return {"repository": REPO, "binding": {**BINDING, "head": head, "tree": tree},
            "scope": SCOPE, "inventory_sha256": INVENTORY, "policy_sha256": POLICY,
            "scanner": slot.scanner, "scanner_version": version, "tool_sha256": tool,
            "rules_sha256": rules, "run": slot.run, "attempt": slot.attempt, "format": slot.fmt}


def finding(scanner, rule, path, line, severity, exception):
    if type(line) is not int or type(rule) is not str or type(path) is not str:
        raise ValueError("finding")
    identity = FINDING_MAP.get((scanner, rule, path, line))
    if identity is None or severity not in SEVERITIES or type(severity) is not str:
        raise ValueError("finding")
    if exception not in (None, "fixture-exception-unverified"):
        raise ValueError("exception")
    # Fingerprint derives from explicitly reviewed comparable fixture semantics,
    # not tool-provided hashes or paths. Exception never changes assessment.
    return (digest(canonical([SCOPE, identity])), identity, rule, path, line, severity, exception)


def projected_payload(fmt, scanner, payload):
    if fmt == "JSON":
        exact(payload, ("results",))
        rows = payload["results"]
        if type(rows) is not list or len(rows) > 32:
            raise ValueError("results")
        out = []
        for row in rows:
            exact(row, ("rule", "path", "line", "severity", "exception"))
            out.append(finding(scanner, row["rule"], row["path"], row["line"],
                               row["severity"], row["exception"]))
        return tuple(out)
    # Deliberately limited SARIF 2.1.0 subset, not a generic SARIF engine.
    exact(payload, ("version", "runs"))
    eq(payload["version"], "2.1.0")
    runs = payload["runs"]
    if type(runs) is not list or len(runs) != 1:
        raise ValueError("runs")
    run = runs[0]
    exact(run, ("tool", "results"))
    exact(run["tool"], ("driver",))
    exact(run["tool"]["driver"], ("name", "version"))
    eq(run["tool"]["driver"]["name"], scanner)
    eq(run["tool"]["driver"]["version"], PIN[scanner][0])
    rows = run["results"]
    if type(rows) is not list or len(rows) > 32:
        raise ValueError("results")
    out = []
    for row in rows:
        exact(row, ("ruleId", "level", "message", "locations", "properties"))
        # No message text ever projected; even known text has no authority.
        exact(row["message"], ("text",))
        if type(row["message"]["text"]) is not str:
            raise ValueError("message")
        locs = row["locations"]
        if type(locs) is not list or len(locs) != 1:
            raise ValueError("locations")
        exact(locs[0], ("physicalLocation",))
        physical = locs[0]["physicalLocation"]
        exact(physical, ("artifactLocation", "region"))
        exact(physical["artifactLocation"], ("uri",))
        exact(physical["region"], ("startLine",))
        exact(row["properties"], ("severity", "exception"))
        sev = row["properties"]["severity"]
        if type(sev) is not str or sev not in SEVERITIES:
            raise ValueError("severity")
        expected_level = {"LOW": "note", "MEDIUM": "warning", "HIGH": "error",
                          "CRITICAL": "error", "UNKNOWN": "none"}[sev]
        eq(row["level"], expected_level)
        out.append(finding(scanner, row["ruleId"], physical["artifactLocation"]["uri"],
                           physical["region"]["startLine"], sev, row["properties"]["exception"]))
    return tuple(out)


def normalize(revision, slot, raw, *, registry=None):
    """Only known synthetic expected receipts. No exception text/raw data returned."""
    try:
        if not registry_ok(registry):
            raise ValueError("registry")
        if type(revision) is not str or revision not in REVISIONS or not slot_ok(slot):
            raise ValueError("slot")
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
            raise ValueError("bytes")
        if digest(raw) != slot.artifact_sha256:
            raise ValueError("artifact")
        obj = decode(raw)
        exact(obj, ("schema", "mode", "header", "measurement", "payload"))
        eq(obj["schema"], SCHEMA)
        eq(obj["mode"], "SYNTHETIC_ONLY")
        # Compare canonical bytes to preserve strict nested bool/int type.
        if canonical(obj["header"]) != canonical(header(revision, slot)):
            raise ValueError("header")
        m = obj["measurement"]
        exact(m, ("state", "start", "end", "database_at", "rules_at", "inventory_complete", "exception_refs"))
        if type(m["state"]) is not str or m["state"] not in STATES:
            raise ValueError("state")
        if any(type(m[k]) is not int for k in ("start", "end", "database_at", "rules_at")):
            raise ValueError("time")
        if not (0 <= m["database_at"] <= m["start"] <= m["end"] <= NOW
                and 0 <= m["rules_at"] <= m["start"]):
            raise ValueError("time")
        if type(m["inventory_complete"]) is not bool:
            raise ValueError("complete")
        if m["exception_refs"] not in ([], ["fixture-exception-unverified"]):
            raise ValueError("exception")
        findings = projected_payload(slot.fmt, slot.scanner, obj["payload"])
        fresh = max(NOW - m["database_at"], NOW - m["rules_at"]) <= MAX_AGE
        complete = m["state"] == "COMPLETE" and m["inventory_complete"] is True and fresh
        return {"slot": [slot.scanner, slot.fmt, slot.run, slot.attempt],
                "artifact_sha256": slot.artifact_sha256, "state": m["state"],
                "start": m["start"], "end": m["end"], "database_at": m["database_at"],
                "rules_at": m["rules_at"],
                "coverage": "COMPLETE_SYNTHETIC" if complete else "UNKNOWN",
                "exception_refs": m["exception_refs"], "findings": findings}
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError, UnicodeError):
        return None


def report(revision, expected, submitted, *, registry=None):
    """No I/O. Expected slots are independent synthetic trusted metadata."""
    empty = {"schema": SCHEMA, "mode": "SYNTHETIC_ONLY", "authority": False,
             "actual_verification": "NOT_RUN", "revision": None, "coverage": "UNKNOWN",
             "finding_status": "UNKNOWN", "findings": [], "receipts": []}
    if not registry_ok(registry):
        return empty
    if (type(revision) is not str or revision not in REVISIONS
            or type(expected) is not tuple or type(submitted) is not tuple):
        return empty
    # This fixture requires exactly one result for each scanner, separate producer runs.
    if (len(expected) != 2 or not all(slot_ok(s) for s in expected)
            or {s.scanner for s in expected} != set(SCANNERS)
            or len({(s.run, s.attempt) for s in expected}) != 2):
        return empty
    if len(submitted) > 64:
        return empty
    accepted = {}
    unknown = False
    for item in submitted:
        if type(item) is not tuple or len(item) != 2:
            unknown = True
            continue
        slot, raw = item
        if not slot_ok(slot) or slot not in expected:
            unknown = True
            continue
        value = normalize(revision, slot, raw, registry=registry)
        if value is None:
            unknown = True
            continue
        accepted[slot] = value
    complete = not unknown and len(accepted) == len(expected) and all(
        r["coverage"] == "COMPLETE_SYNTHETIC" for r in accepted.values())
    groups = {}
    receipts = []
    for slot, value in sorted(accepted.items(), key=lambda pair: tuple(pair[1]["slot"])):
        receipts.append({**header(revision, slot), **{k: v for k, v in value.items() if k != "findings"}})
        for fp, identity, rule, path, line, severity, exception in value["findings"]:
            group = groups.setdefault(fp, {"fingerprint": fp, "identity": identity, "provenance": []})
            proof = {"scanner": slot.scanner, "format": slot.fmt, "run": slot.run,
                     "attempt": slot.attempt, "artifact_sha256": slot.artifact_sha256,
                     "rule": rule, "path": path, "line": line, "severity": severity, "exception": exception}
            if proof not in group["provenance"]:
                group["provenance"].append(proof)
    findings = []
    for fp, group in sorted(groups.items()):
        group["provenance"].sort(key=canonical)
        group["severity_conflict"] = len({p["severity"] for p in group["provenance"]}) > 1
        findings.append(group)
    return {**empty, "revision": revision, "coverage": "COMPLETE_SYNTHETIC" if complete else "UNKNOWN",
            "finding_status": "FINDINGS" if findings else ("NO_KNOWN_FIXTURE_FINDINGS" if complete else "UNKNOWN"),
            "findings": findings, "receipts": receipts}


def compare(old_expected, old_submitted, new_expected, new_submitted, *, registry=None):
    # Recompute rather than trust caller-created report, same exact fixture policy/scope/inventory.
    previous = report("old", old_expected, old_submitted, registry=registry)
    current = report("new", new_expected, new_submitted, registry=registry)
    old_ids = {f["fingerprint"] for f in previous["findings"]}
    new_ids = {f["fingerprint"] for f in current["findings"]}
    old_complete = previous["coverage"] == "COMPLETE_SYNTHETIC"
    new_complete = current["coverage"] == "COMPLETE_SYNTHETIC"
    return {"schema": SCHEMA, "authority": False, "mode": "SYNTHETIC_ONLY",
            "actual_verification": "NOT_RUN", "previous": previous, "current": current,
            "existing_debt": sorted(old_ids & new_ids),
            "new_findings": sorted(new_ids - old_ids) if old_complete else [],
            "previous_unknown": sorted(new_ids - old_ids) if not old_complete else [],
            "not_observed_current": sorted(old_ids - new_ids) if new_complete else [],
            "current_unknown": sorted(old_ids - new_ids) if not new_complete else []}
