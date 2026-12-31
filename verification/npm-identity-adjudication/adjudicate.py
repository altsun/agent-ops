"""Offline identity-adjudication preview, never a scanner/coverage gate."""
import hashlib
import json
import re
from collections import Counter
from urllib.parse import quote

HOLD = "HOLD"
DELEGATE = "DELEGATE_COMPARATOR"
DISJOINT = "IDENTITY_DISJOINT"
ID = re.compile(r"(?:GHSA-[23456789cfghjmpqrvwx]{4}-[23456789cfghjmpqrvwx]{4}-[23456789cfghjmpqrvwx]{4}|CVE-[0-9]{4}-[0-9]{4,19})")
HEX = re.compile(r"[0-9a-f]{64}")
NPM = re.compile(r"(?:@[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*|[A-Za-z0-9][A-Za-z0-9_.-]*)")
# Only exact forms seen in the matched evidence, not a general PURL parser.
FOREIGN = {
    "Maven": ("maven", re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*:[A-Za-z0-9][A-Za-z0-9_.-]*")),
    "Go": ("golang", re.compile(r"github\.com/[A-Za-z0-9][A-Za-z0-9_.-]*(?:/[A-Za-z0-9][A-Za-z0-9_.-]*)+")),
    "NuGet": ("nuget", re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")),
    "RubyGems": ("gem", re.compile(r"[a-z][a-z0-9_.-]*")),
    "crates.io": ("cargo", re.compile(r"[a-z][a-z0-9_-]*")),
    "Packagist": ("composer", re.compile(r"[a-z0-9][a-z0-9_.-]*/[a-z0-9][a-z0-9_.-]*")),
    "PyPI": ("pypi", re.compile(r"[a-z0-9][a-z0-9-]*")),
    "Hex": ("hex", re.compile(r"[a-z][a-z0-9_]*")),
    "Pub": ("pub", re.compile(r"[a-z][a-z0-9_]*")),
    "SwiftURL": ("swift", re.compile(r"github\.com/[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_.-]*")),
}
ACTIONS = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_.-]*")
SCOPES = frozenset(("root", "uploader", "nested"))

def need(ok, reason):
    if not ok:
        raise ValueError(reason)

def packed(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def public_id(value):
    return value if isinstance(value, str) and ID.fullmatch(value) else None

def valid_name(name):
    return (isinstance(name, str) and 0 < len(name) <= 214 and NPM.fullmatch(name) is not None
            and all(part not in (".", "..") for part in name.lstrip("@").split("/")))

def exact_purl(kind, name):
    return "pkg:" + kind + "/" + quote(name, safe="/-._~")

def scope_names(by_scope):
    need(type(by_scope) is dict and 1 <= len(by_scope) <= 2 and set(by_scope) <= SCOPES, "scope topology")
    need(set(by_scope) in ({"root"}, {"nested"}, {"root", "uploader"}), "scope topology")
    for names in by_scope.values():
        need(type(names) in (set, frozenset) and 0 < len(names) <= 10000, "inventory shape")
        need(all(valid_name(name) and name == name.lower() for name in names), "inventory identity")
    return {scope: (names, {name.casefold() for name in names}) for scope, names in by_scope.items()}

def classify_entry(entry, names, folded):
    if type(entry) is not dict or type(entry.get("package")) is not dict:
        return HOLD, "unscoped-or-malformed"
    package = entry["package"]
    eco, name = package.get("ecosystem"), package.get("name")
    if not isinstance(eco, str) or not isinstance(name, str) or not 0 < len(name) <= 214:
        return HOLD, "malformed-package"
    has = "purl" in package
    purl = package.get("purl")
    if eco == "npm":
        if not valid_name(name):
            return HOLD, "malformed-npm-name"
        if has and purl != exact_purl("npm", name):
            return HOLD, "npm-purl-conflict"
        if name == name.lower():
            return (DELEGATE, "ordinary-locked") if name in names else (DISJOINT, "ordinary-disjoint")
        if not has:
            return HOLD, "legacy-purl-missing"
        if name.casefold() in folded:
            return HOLD, "legacy-casefold-alias"
        return DISJOINT, "legacy-casefold-disjoint"
    if eco in FOREIGN:
        kind, grammar = FOREIGN[eco]
        identity = name.replace(":", "/", 1) if eco == "Maven" else name
        if grammar.fullmatch(name) is None or not has or purl != exact_purl(kind, identity):
            return HOLD, "foreign-identity-conflict"
        return DISJOINT, "foreign-exact"
    if eco == "GitHub Actions":
        # OSV's package name is owner/repo; no PURL mapping in its helper.
        # Literal missing field is allowed; explicit null/other PURL is not.
        if ACTIONS.fullmatch(name) is None or has:
            return HOLD, "foreign-identity-conflict"
        return DISJOINT, "foreign-exact"
    return HOLD, "foreign-unmodeled"

def classify(record, by_scope):
    scopes = scope_names(by_scope)
    affected = record.get("affected") if type(record) is dict else None
    if type(affected) is not list or not 0 < len(affected) <= 4096 or "withdrawn" in record:
        return {scope: {"status": HOLD, "reasons": ["record-shape-or-withdrawal"]} for scope in scopes}
    results = {}
    for scope, (names, folded) in scopes.items():
        states = [classify_entry(entry, names, folded) for entry in affected]
        statuses = {status for status, _ in states}
        verdict = HOLD if HOLD in statuses else DELEGATE if DELEGATE in statuses else DISJOINT
        results[scope] = {"status": verdict, "reasons": sorted({reason for _, reason in states})}
    return results

def bound_rows(rows):
    need(type(rows) is list and len(rows) <= 250000, "rows cap")
    ordered = sorted(rows, key=packed)
    shown, used = [], 2
    for row in ordered[:128]:
        size = len(packed(row)) + 1
        if used + size > 65536:
            break
        shown.append(row)
        used += size
    return {"count": len(ordered), "sha256": sha(packed(ordered)),
            "truncated": len(shown) != len(ordered), "rows": shown}

def unique_object(items):
    result = {}
    for key, value in items:
        need(key not in result, "duplicate JSON member")
        result[key] = value
    return result

def reject_constant(value):
    raise ValueError("non-JSON constant")

def decode_record(raw):
    need(type(raw) is bytes and 0 < len(raw) <= 16 * 1024**2, "record bytes")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)

def preview_row(raw, scopes):
    record = decode_record(raw)
    aid = record.get("id") if type(record) is dict else None
    need(isinstance(aid, str) and 0 < len(aid.encode("utf-8")) <= 4096, "record identity")
    return {"id": public_id(aid), "id_sha256": sha(aid.encode("utf-8")),
            "record_sha256": sha(raw), "scopes": classify(record, scopes)}

def receipt(rows, archive_sha256, lock_sha256, commit):
    # Not a source/authentication verifier; caller must bind these identities.
    need(type(commit) is str and re.fullmatch(r"[0-9a-f]{40}", commit) and commit != "0"*40, "commit")
    need(type(archive_sha256) is str and HEX.fullmatch(archive_sha256), "archive")
    need(type(lock_sha256) is dict and set(lock_sha256) in ({"root"}, {"nested"}, {"root", "uploader"})
         and all(type(v) is str and HEX.fullmatch(v) for v in lock_sha256.values()), "lock identity")
    need(type(rows) is list and 0 < len(rows) <= 250000, "rows cap")
    counts = {scope: Counter() for scope in lock_sha256}
    seen = set()
    for row in rows:
        need(type(row) is dict and set(row) == {"id", "id_sha256", "record_sha256", "scopes"}
             and (row["id"] is None or public_id(row["id"]) == row["id"])
             and all(type(row[key]) is str and HEX.fullmatch(row[key]) for key in ("id_sha256", "record_sha256"))
             and row["id_sha256"] not in seen, "row identity")
        need(row["id"] is None or sha(row["id"].encode("utf-8")) == row["id_sha256"], "display id mismatch")
        seen.add(row["id_sha256"])
        need(type(row["scopes"]) is dict and set(row["scopes"]) == set(counts), "row scopes")
        for scope, state in row["scopes"].items():
            need(type(state) is dict and set(state) == {"status", "reasons"} and state["status"] in (HOLD, DELEGATE, DISJOINT)
                 and type(state["reasons"]) is list and 0 < len(state["reasons"]) <= 16
                 and all(type(reason) is str and reason in REASON_STATUS for reason in state["reasons"]), "row state")
            reasons = state["reasons"]
            need(reasons == sorted(set(reasons)), "row reason order or duplicate")
            need("record-shape-or-withdrawal" not in reasons or len(reasons) == 1, "row envelope contradiction")
            statuses = {REASON_STATUS[reason] for reason in reasons}
            derived = HOLD if HOLD in statuses else DELEGATE if DELEGATE in statuses else DISJOINT
            need(state["status"] == derived, "row status/reason contradiction")
            counts[scope][state["status"]] += 1
    result = {"kind": "offline-identity-preview-only", "commit": commit,
              "archive_sha256": archive_sha256, "lock_sha256": lock_sha256,
              "counts": {scope: dict(counter) for scope, counter in counts.items()},
              "identity_rows": bound_rows(rows), "coverage_verified": False,
              "security_pass": False, "gate_authority": False}
    need(len(packed(result)) <= 98304, "receipt byte cap")
    return result

REASON_STATUS = {
    "unscoped-or-malformed": HOLD, "malformed-package": HOLD, "malformed-npm-name": HOLD,
    "npm-purl-conflict": HOLD, "ordinary-locked": DELEGATE, "ordinary-disjoint": DISJOINT,
    "legacy-purl-missing": HOLD, "legacy-casefold-alias": HOLD, "legacy-casefold-disjoint": DISJOINT,
    "foreign-identity-conflict": HOLD, "foreign-exact": DISJOINT, "foreign-unmodeled": HOLD,
    "record-shape-or-withdrawal": HOLD,
}
