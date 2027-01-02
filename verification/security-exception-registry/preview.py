"""Inactive synthetic exception preview. No runtime authority, IO, or issuance."""
import hashlib
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone

MODE = "SYNTHETIC_SECURITY_EXCEPTION_PREVIEW"
MAX_BYTES = 32768
BIND_KEYS = "catalog_commit manifest_sha256 merge_profile_sha256 registry_sha256 visibility head tree"
FIND_KEYS = "repository scanner scope_sha256 fingerprint_sha256 evidence_sha256 severity kind origin coverage execution paid secret protection"
EX_KEYS = "exception_id binding_sha256 finding_sha256 author rationale remediation issue created_at expires_at"
APP_KEYS = "approval_id exception_sha256 actor approved_at decision"
TRUST_KEYS = "binding_sha256 finding_sha256 scanner_ids owner author approval_sha256 consumed_ids"
REASONS = {"LEGACY_DEBT", "REVIEWED_FALSE_POSITIVE", "TEMPORARY_MITIGATION"}
PLANS = {"FIX_DEPENDENCY", "FIX_SOURCE", "REVIEW_RULE", "REMOVE_UNSAFE_CONFIGURATION"}


def exact(value, keys):
    return type(value) is dict and set(value) == set(keys.split())


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def hex_id(value, length):
    return (type(value) is str and re.fullmatch(r"[0-9a-f]{%d}" % length, value)
            is not None and value != "0" * length)


def synthetic(value, prefix):
    return type(value) is str and re.fullmatch(prefix + r"-[a-z0-9]{1,24}", value) is not None


def timestamp(value):
    if type(value) is not str or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value) is None:
        raise ValueError("timestamp")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def binding_valid(b):
    return (exact(b, BIND_KEYS) and b["visibility"] in ("PUBLIC", "PRIVATE") and
            all(hex_id(b[key], 40) for key in ("catalog_commit", "head", "tree")) and
            all(hex_id(b[key], 64) for key in ("manifest_sha256", "merge_profile_sha256", "registry_sha256")))


def finding_valid(f):
    return (exact(f, FIND_KEYS) and f["repository"] == "fixture/only" and
            type(f["scanner"]) is str and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", f["scanner"]) is not None and
            hex_id(f["scope_sha256"], 64) and hex_id(f["fingerprint_sha256"], 64) and hex_id(f["evidence_sha256"], 64) and
            f["severity"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL") and
            f["kind"] in ("SOURCE", "DEPENDENCY", "SECRET", "WORKFLOW") and
            f["origin"] in ("EXISTING_DEBT", "NEW", "UNKNOWN") and
            f["coverage"] in ("COMPLETE", "MISSING", "SKIPPED", "PARTIAL", "UNKNOWN") and
            f["execution"] in ("FINDING", "ERROR", "TIMEOUT", "MISSING", "SKIPPED", "CLEAN") and
            type(f["paid"]) is bool and type(f["secret"]) is bool and type(f["protection"]) is bool)


def record_valid(e):
    return (exact(e, EX_KEYS) and synthetic(e["exception_id"], "synthetic-exception") and
            hex_id(e["binding_sha256"], 64) and hex_id(e["finding_sha256"], 64) and
            synthetic(e["author"], "synthetic-actor") and e["rationale"] in REASONS and
            e["remediation"] in PLANS and type(e["issue"]) is int and 0 < e["issue"] <= 10**9)


def approval_valid(a):
    return (exact(a, APP_KEYS) and synthetic(a["approval_id"], "synthetic-approval") and
            hex_id(a["exception_sha256"], 64) and synthetic(a["actor"], "synthetic-actor") and
            a["decision"] in ("APPROVE", "REJECT"))


def trusted_valid(t):
    return (exact(t, TRUST_KEYS) and hex_id(t["binding_sha256"], 64) and hex_id(t["finding_sha256"], 64) and
            type(t["scanner_ids"]) is list and 1 <= len(t["scanner_ids"]) <= 32 and
            all(type(x) is str and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", x) for x in t["scanner_ids"]) and
            len(set(t["scanner_ids"])) == len(t["scanner_ids"]) and
            synthetic(t["owner"], "synthetic-actor") and synthetic(t["author"], "synthetic-actor") and
            hex_id(t["approval_sha256"], 64) and type(t["consumed_ids"]) is list and
            len(t["consumed_ids"]) <= 128 and
            all(synthetic(x, "synthetic-approval") for x in t["consumed_ids"]) and
            len(set(t["consumed_ids"])) == len(t["consumed_ids"]))


def result(reason, proposal="HOLD", finding_sha256=None):
    # Never output record contents or promote a modeled exception into authority.
    return {"schema_version": 2, "mode": MODE, "authority": False,
            "disposition": "HOLD", "modeled_disposition": proposal,
            "reason": reason, "finding_sha256": finding_sha256}


def _record_decision(value, *, now, trusted=None):
    try:
        if (not exact(value, "schema_version mode binding finding exceptions approvals") or
                type(value["schema_version"]) is not int or value["schema_version"] != 2 or value["mode"] != MODE or
                not binding_valid(value["binding"]) or not finding_valid(value["finding"])):
            return result("INVALID_INPUT", "BLOCK")
        tick = timestamp(now)
        b, f = value["binding"], value["finding"]
        bh, fh = digest(b), digest(f)
        if f["paid"] or f["secret"] or f["kind"] == "SECRET" or not f["protection"]:
            return result("HARD_PROHIBITION", "BLOCK", fh)
        if (f["origin"] == "NEW" and f["severity"] in ("HIGH", "CRITICAL")) or (f["kind"] == "WORKFLOW" and f["severity"] == "CRITICAL"):
            return result("NONEXEMPTIBLE_FINDING", "BLOCK", fh)
        if f["origin"] == "UNKNOWN":
            return result("UNKNOWN_BASELINE", "HOLD", fh)
        if f["coverage"] != "COMPLETE" or f["execution"] != "FINDING":
            return result("NOT_COMPLETE_FINDING", "BLOCK", fh)
        es, apps = value["exceptions"], value["approvals"]
        if type(es) is not list or type(apps) is not list or len(es)>32 or len(apps)>32:
            return result("INVALID_REGISTRY", "BLOCK", fh)
        if not es or not apps:
            return result("MISSING_EXCEPTION_OR_APPROVAL", "HOLD", fh)
        if not all(record_valid(e) for e in es) or not all(approval_valid(a) for a in apps):
            return result("INVALID_REGISTRY", "BLOCK", fh)
        for e in es:
            timestamp(e["created_at"]); timestamp(e["expires_at"])
        for a in apps:
            timestamp(a["approved_at"])
        if (len({e["exception_id"] for e in es}) != len(es) or
                len({a["approval_id"] for a in apps}) != len(apps) or
                len({(e["binding_sha256"],e["finding_sha256"]) for e in es}) != len(es)):
            return result("CONFLICT", "BLOCK", fh)
        if len(es)!=1 or len(apps)!=1:
            return result("UNSUPPORTED_REGISTRY_SCOPE", "BLOCK", fh)
        e, a = es[0], apps[0]
        if not trusted_valid(trusted):
            return result("UNKNOWN_AUTHORITY", "HOLD", fh)
        if (trusted["binding_sha256"] != bh or trusted["finding_sha256"] != fh or
                f["scanner"] not in trusted["scanner_ids"]):
            return result("UNTRUSTED_BINDING", "BLOCK", fh)
        if e["binding_sha256"] != bh or e["finding_sha256"] != fh:
            return result("SCOPE_MISMATCH", "BLOCK", fh)
        if (a["exception_sha256"] != digest(e) or trusted["approval_sha256"] != digest(a)):
            return result("APPROVAL_MISMATCH", "BLOCK", fh)
        if (a["actor"] != trusted["owner"] or e["author"] != trusted["author"] or a["actor"] == e["author"]):
            return result("INVALID_AUTHORITY", "BLOCK", fh)
        if a["decision"] != "APPROVE":
            return result("OWNER_REJECTED", "BLOCK", fh)
        if a["approval_id"] in trusted["consumed_ids"]:
            return result("REPLAY", "BLOCK", fh)
        created, approved, expires = map(timestamp, (e["created_at"], a["approved_at"], e["expires_at"]))
        if not created <= approved <= tick or not approved < expires or (expires-created).days >= 30:
            return result("INVALID_CHRONOLOGY", "BLOCK", fh)
        if tick >= expires:
            return result("EXPIRED", "HOLD", fh)
        return result("SYNTHETIC_EXACT_EXCEPTION", "EXEMPTED", fh)
    except (ValueError, TypeError, KeyError, OverflowError):
        return result("INVALID_INPUT", "BLOCK")



# Exact merged #302 fixture adapter, not an alternate live approval service.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "security-evidence-shadow"))
try:
    import contract as evidence_contract
finally:
    sys.path.pop(0)

CATALOG = "379d47e6b6e3199d1ed0564f61616ea4ef243a40"
REGISTRY = "592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f"
FIXTURE_OWNER = "synthetic-actor-owner"
FIXTURE_AUTHOR = "synthetic-actor-author"
FIXTURE_BINDING = {"catalog_commit": CATALOG, "registry_sha256": REGISTRY,
                   "manifest_sha256": "d"*64, "merge_profile_sha256": "e"*64,
                   "visibility": "PUBLIC", "head": "1"*40, "tree": "2"*40}


def comparable(registry, evidence, fingerprint, scanner):
    # Only raw canonical registry and independently supplied synthetic expected
    # slots; caller-assembled normalized reports cannot enter this seam.
    if not (type(registry) is bytes and hashlib.sha256(registry).hexdigest() == REGISTRY):
        return "REGISTRY_UNBOUND", None
    if type(evidence) is not tuple or len(evidence) != 4:
        return "EVIDENCE_UNKNOWN", None
    comparison = evidence_contract.compare(*evidence, registry=registry)
    previous, current = comparison["previous"], comparison["current"]
    if previous["coverage"] != "COMPLETE_SYNTHETIC" or current["coverage"] != "COMPLETE_SYNTHETIC":
        return "EVIDENCE_INCOMPLETE", None
    # Receipt-level exception references are independently retained by #302.
    # Reject even a clean scanner's reference: coverage completeness is not
    # proof that every prior/current observation was free of an unknown waiver.
    if any(receipt["exception_refs"] for report in (previous, current) for receipt in report["receipts"]):
        return "EVIDENCE_RECEIPT_EXCEPTION_REF", None
    curr = [x for x in current["findings"] if x["fingerprint"] == fingerprint]
    old = [x for x in previous["findings"] if x["fingerprint"] == fingerprint]
    if not curr or fingerprint not in comparison["existing_debt"] or not old:
        return "EVIDENCE_NOT_EXISTING_DEBT", None
    if curr[0]["severity_conflict"] or old[0]["severity_conflict"]:
        return "SEVERITY_CONFLICT", None
    # A single scanner's identical comparable observation only. Multi-source,
    # changed or unknown severity remains HOLD; no severity downgrade or waiver.
    cp, op = curr[0]["provenance"], old[0]["provenance"]
    if len(cp) != 1 or len(op) != 1:
        return "EVIDENCE_AMBIGUOUS", None
    c, o = cp[0], op[0]
    if c["severity"] == "UNKNOWN" or o["severity"] == "UNKNOWN" or c["severity"] != o["severity"]:
        return "SEVERITY_UNKNOWN_OR_CHANGED", None
    if c["scanner"] != scanner or o["scanner"] != scanner or scanner not in ("codeql", "semgrep-ce"):
        return "SCANNER_MISMATCH", None
    if c["exception"] is not None or o["exception"] is not None:
        return "EVIDENCE_PREEXISTING_EXCEPTION", None
    # Complete receipt and provenance digests, including run/attempt, artifact,
    # format, version/rules, exact inventory/policy, old/new HEAD/tree.
    # Do not accept a caller-provided digest as the independent observation.
    f = {"repository": "fixture/only", "scanner": scanner,
         "scope_sha256": digest(["fixture-source", "3"*64, "4"*64]),
         "fingerprint_sha256": fingerprint, "evidence_sha256": digest(comparison),
         "severity": c["severity"], "kind": "SOURCE", "origin": "EXISTING_DEBT",
         "coverage": "COMPLETE", "execution": "FINDING", "paid": False,
         "secret": False, "protection": True}
    return "COMPARABLE_SYNTHETIC_ONLY", f


def preview(value, *, now, trusted=None, registry=None, evidence=None):
    try:
        if not exact(value, "schema_version mode binding finding exceptions approvals") or not finding_valid(value["finding"]):
            return result("INVALID_INPUT", "BLOCK")
        if value["binding"] != FIXTURE_BINDING or not binding_valid(value["binding"]):
            return result("CANONICAL_BINDING_MISMATCH", "BLOCK")
        f = value["finding"]
        if f["paid"] or f["secret"] or f["kind"] == "SECRET" or not f["protection"]:
            return result("HARD_PROHIBITION", "BLOCK", digest(f))
        if f["origin"] == "NEW" and f["severity"] in ("HIGH", "CRITICAL") or f["kind"] == "WORKFLOW" and f["severity"] == "CRITICAL":
            return result("NONEXEMPTIBLE_FINDING", "BLOCK", digest(f))
        reason, observed = comparable(registry, evidence, f["fingerprint_sha256"], f["scanner"])
        if observed is None:
            return result(reason, "HOLD", digest(f))
        if observed != f:
            return result("COMPARABLE_FINDING_MISMATCH", "BLOCK", digest(f))
        # Trust is a separately supplied synthetic fixture, not authentic proof.
        # Fix the designated roles and registry-supported scanner list; do not
        # accept caller-created role or scanner aliases even as a modeled waiver.
        if not trusted_valid(trusted):
            return result("UNKNOWN_AUTHORITY", "HOLD", digest(f))
        if (trusted["owner"] != FIXTURE_OWNER or trusted["author"] != FIXTURE_AUTHOR
                or trusted["scanner_ids"] != ["semgrep-ce", "codeql"]):
            return result("FIXTURE_AUTHORITY_MISMATCH", "BLOCK", digest(f))
        return _record_decision(value, now=now, trusted=trusted)
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        return result("INVALID_INPUT", "BLOCK")


def preview_bytes(raw, *, now, trusted=None, registry=None, evidence=None):
    try:
        if type(raw) is not bytes or len(raw)>MAX_BYTES:
            return result("INVALID_ENCODING", "BLOCK")
        def unique(pairs):
            out = {}
            for key, val in pairs:
                if key in out:
                    raise ValueError("duplicate")
                out[key] = val
            return out
        def refuse(_):
            raise ValueError("noninteger number")
        data = json.loads(raw.decode("utf-8", errors="strict"), object_pairs_hook=unique,
                          parse_float=refuse, parse_constant=refuse)
        return preview(data, now=now, trusted=trusted, registry=registry, evidence=evidence)
    except (UnicodeError, ValueError, TypeError, RecursionError, OverflowError):
        return result("INVALID_ENCODING", "BLOCK")


if __name__ == "__main__":
    # No CLI can accept a production record, authority, or live credentials.
    print(json.dumps(result("LIVE_INTEGRATION_UNAVAILABLE"), sort_keys=True))
    raise SystemExit(2)
