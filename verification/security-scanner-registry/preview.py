"""Inactive synthetic scanner enrollment preview; never a scanner or gate authority."""
import hashlib
import json
import re
from pathlib import Path

MODE = "SYNTHETIC_SCANNER_ENROLLMENT_PREVIEW"
REGISTRY = Path(__file__).with_name("registry.v1.json")
REGISTRY_SHA256 = "592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f"
CAPABILITIES = frozenset({"source", "codeql_supported", "dependency_manifest", "git_tracked",
                          "actions", "container", "iac", "repository_metadata", "python",
                          "dockerfile", "local_web", "fuzz_harness"})
MAX_UTC = 253402300799
MAX_REVIEW_AGE = 604800
MAX_DB_AGE = 86400
MAX_ITEMS = 13
MAX_INPUT_BYTES = 131072


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode("ascii")).hexdigest()


def hex_string(value, size):
    return (type(value) is str and re.fullmatch(rf"[0-9a-f]{{{size}}}", value) is not None
            and value != "0" * size)


def utc(value):
    return type(value) is int and 0 <= value <= MAX_UTC


def fresh(value, tick, max_age):
    return utc(value) and 0 <= tick - value < max_age


def exact(value, fields):
    return type(value) is dict and set(value) == set(fields.split())


def primitives(value):
    stack = [(value, 0)]
    nodes = 0
    while stack:
        v, depth = stack.pop()
        nodes += 1
        if depth > 8 or nodes > 4096:
            return False
        if type(v) is dict:
            if len(v) > 36 or any(type(k) is not str or len(k) > 64 for k in v):
                return False
            stack.extend((item, depth + 1) for item in v.values())
        elif type(v) is list:
            if len(v) > MAX_ITEMS:
                return False
            stack.extend((item, depth + 1) for item in v)
        elif type(v) is str:
            if len(v) > 256:
                return False
        elif type(v) is int:
            if v.bit_length() > 54:
                return False
        elif v is not None and type(v) is not bool:
            return False
    return True


def unique_object(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate key")
        result[k] = v
    return result


def read_registry():
    raw = REGISTRY.read_bytes()
    if len(raw) > 32768:
        raise ValueError("registry bound")
    registry = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    if digest(registry) != REGISTRY_SHA256:
        raise ValueError("registry drift")
    return {row["id"]: row for row in registry["scanners"]}


def receipt(reason, *, rows=(), tick=None, input_sha256=None):
    return {"schema_version": 1, "mode": MODE, "reason": reason, "decisions": list(rows),
            "evaluated_at": tick, "input_sha256": input_sha256, "authority": False,
            "actual_verification": "NOT_RUN", "existing_gates_unchanged": True}


def row_result(scanner, applicability, decision, reason, role=None, existing_action=None):
    return {"scanner": scanner, "applicability": applicability, "decision": decision,
            "reason": reason, "intended_role": role, "existing_action": existing_action,
            "actual_verification": "NOT_RUN"}


def binding_ok(b):
    return (exact(b, "catalog_commit manifest_sha256 merge_profile_sha256 registry_sha256 "
                  "visibility head tree")
            and hex_string(b["catalog_commit"], 40) and hex_string(b["head"], 40)
            and hex_string(b["tree"], 40) and hex_string(b["manifest_sha256"], 64)
            and hex_string(b["merge_profile_sha256"], 64)
            and b["registry_sha256"] == REGISTRY_SHA256
            and b["visibility"] in ("PUBLIC", "PRIVATE"))


def unique_rows(values, fields, registry):
    if type(values) is not list or len(values) > MAX_ITEMS:
        return None
    rows = {}
    for row in values:
        if not exact(row, fields) or row["scanner"] not in registry or row["scanner"] in rows:
            return None
        rows[row["scanner"]] = row
    return rows


def inventory_ok(inventory, binding, tick):
    return (exact(inventory, "binding_sha256 checked_at complete capabilities "
                  "codeql_build existing")
            and inventory["binding_sha256"] == digest(binding)
            and fresh(inventory["checked_at"], tick, MAX_REVIEW_AGE)
            and inventory["complete"] is True
            and type(inventory["capabilities"]) is dict
            and set(inventory["capabilities"]) == CAPABILITIES
            and all(v in ("PRESENT", "ABSENT", "UNKNOWN")
                    for v in inventory["capabilities"].values())
            and inventory["codeql_build"] in ("NONE", "REQUIRED", "UNKNOWN"))


def cost_ok(request, review, binding):
    execution = request["execution"]
    if execution in ("LOCAL_CLI", "LOCAL_ISOLATED"):
        runner, storage = "EXISTING_LOCAL", "EXISTING_LOCAL"
    elif execution == "PUBLIC_STANDARD_CI" and binding["visibility"] == "PUBLIC":
        runner, storage = "PUBLIC_STANDARD_FREE", "VERIFIED_FREE_STORAGE"
    elif execution == "PRIVATE_INCLUDED_CI" and binding["visibility"] == "PRIVATE":
        runner, storage = "VERIFIED_INCLUDED_NO_OVERAGE", "VERIFIED_INCLUDED_NO_OVERAGE"
    else:
        return False
    if review["runner_entitlement"] != runner or review["storage_entitlement"] != storage:
        return False
    if request["destination"] == "GITHUB_CODE_SCANNING":
        entitlement = ("PUBLIC_CODE_SCANNING_FREE" if binding["visibility"] == "PUBLIC"
                       else "VERIFIED_EXISTING_ZERO_INCREMENT")
        return request["format"] == "SARIF" and review["service_entitlement"] == entitlement
    if request["scanner"] == "codeql":
        return False
    return (request["destination"] == "LOCAL_ARTIFACT"
            and review["service_entitlement"] == ("VERIFIED_FREE_API_QUOTA"
                if request["scanner"] == "scorecard" else "NONE"))


def assess_scanner(meta, binding, inventory, request, review, existing, tick):
    scanner = meta["id"]
    states = [inventory["capabilities"][cap] for cap in meta["capabilities"]]
    if "UNKNOWN" in states:
        return row_result(scanner, "UNKNOWN", "HOLD", "CAPABILITY_UNKNOWN")
    if all(state == "ABSENT" for state in states):
        if existing is not None:
            return row_result(scanner, "UNKNOWN", "HOLD", "EXISTING_SCOPE_CONFLICT")
        return row_result(scanner, "ABSENT", "NOT_APPLICABLE", "CAPABILITY_ABSENT")
    if meta["priority"] == "P2":
        return row_result(scanner, "PRESENT", "HOLD", "OPTIONAL_SEPARATE_SCOPE")
    if request is None:
        return row_result(scanner, "PRESENT", "HOLD", "NOT_SELECTED")
    if (request["execution"] not in meta["paths"] or request["format"] not in meta["outputs"]
            or request["trigger"] not in meta["candidate_triggers"]
            or (request["role"] == "MANDATORY_CANDIDATE" and request["trigger"] != "PR")
            or request["role"] not in ("ADVISORY_CANDIDATE", "MANDATORY_CANDIDATE")
            or meta["advisory_only"] and request["role"] != "ADVISORY_CANDIDATE"):
        return row_result(scanner, "PRESENT", "HOLD", "PATH_OR_ROLE_UNSUPPORTED")
    if (review is None or review["binding_sha256"] != digest(binding)
            or review["inventory_sha256"] != digest(inventory)
            or review["request_sha256"] != digest(request)
            or review["official_source"] != meta["official_source"]
            or review["source_verified"] is not True
            or not fresh(review["checked_at"], tick, MAX_REVIEW_AGE)
            or not utc(review["expires_at"]) or not tick < review["expires_at"]
            <= review["checked_at"] + MAX_REVIEW_AGE):
        return row_result(scanner, "PRESENT", "HOLD", "REVIEW_UNVERIFIED")
    if (not exact(request["pin"], "version artifact_sha256 rules_sha256 "
                  "database_sha256 scope_sha256")
            or any(request["pin"][key] != review[key] for key in request["pin"])):
        return row_result(scanner, "PRESENT", "HOLD", "PIN_OR_SCOPE_DRIFT")
    # Fictional pins are never copied into the canonical unresolved registry.
    if (type(review["version"]) is not str
            or re.fullmatch(r"syn-[0-9]+\.[0-9]+\.[0-9]+", review["version"]) is None
            or not hex_string(review["artifact_sha256"], 64)
            or review["tool_license"] != "VERIFIED_FREE"
            or not fresh(review["license_checked_at"], tick, MAX_REVIEW_AGE)
            or review["license_checked_at"] > review["checked_at"]
            or review["scope_complete"] is not True
            or not hex_string(review["scope_sha256"], 64)
            or review["output_schema_verified"] is not True):
        return row_result(scanner, "PRESENT", "HOLD", "PIN_LICENSE_OR_SCOPE_UNVERIFIED")
    if meta["requires_rules"]:
        if (not hex_string(review["rules_sha256"], 64)
                or review["rules_license"] != "VERIFIED_FREE"):
            return row_result(scanner, "PRESENT", "HOLD", "RULES_UNVERIFIED")
    elif review["rules_sha256"] is not None or review["rules_license"] != "NOT_APPLICABLE":
        return row_result(scanner, "PRESENT", "HOLD", "RULES_UNVERIFIED")
    if meta["requires_db"]:
        if (not hex_string(review["database_sha256"], 64)
                or not fresh(review["database_checked_at"], tick, MAX_DB_AGE)
                or review["database_checked_at"] > review["checked_at"]):
            return row_result(scanner, "PRESENT", "HOLD", "DATABASE_UNVERIFIED")
    elif review["database_sha256"] is not None or review["database_checked_at"] is not None:
        return row_result(scanner, "PRESENT", "HOLD", "DATABASE_UNVERIFIED")
    if not cost_ok(request, review, binding):
        return row_result(scanner, "PRESENT", "HOLD", "EXECUTION_OR_ENTITLEMENT_UNVERIFIED")
    if scanner == "codeql":
        build = inventory["codeql_build"]
        if (build == "UNKNOWN"
                or (build == "REQUIRED" and review["build_dependencies"] != "VERIFIED")
                or (build == "NONE" and review["build_dependencies"] != "NOT_REQUIRED")):
            return row_result(scanner, "PRESENT", "HOLD", "BUILD_UNVERIFIED")
    elif review["build_dependencies"] != "NOT_REQUIRED":
        return row_result(scanner, "PRESENT", "HOLD", "BUILD_UNVERIFIED")
    if (review["isolation"] != ("SYNTHETIC_LOOPBACK_ONLY" if scanner == "zap-local"
                                else "SYNTHETIC_OFFLINE_SCOPE")):
        return row_result(scanner, "PRESENT", "HOLD", "ISOLATION_UNVERIFIED")
    # Existing scanner is reused only when exact scoped execution and role match.
    action = "NEW_ADDITIVE_CANDIDATE"
    if existing is not None:
        observed_role = "REQUIRED" if request["role"] == "MANDATORY_CANDIDATE" else "ADVISORY"
        if (existing["execution"] != request["execution"] or existing["format"] != request["format"]
                or existing["destination"] != request["destination"]
                or existing["trigger"] != request["trigger"]
                or existing["scope_sha256"] != review["scope_sha256"]
                or existing["role"] != observed_role):
            return row_result(scanner, "PRESENT", "HOLD", "EXISTING_SCOPE_CONFLICT")
        action = "REUSE_EXISTING_CANDIDATE"
    return row_result(scanner, "PRESENT", "ELIGIBLE_CANDIDATE", "SYNTHETIC_ONLY",
                      request["role"], action)


def preview(value, *, tick, trusted):
    """The synthetic review tuple is a model assumption, not cryptographic authority."""
    try:
        if not primitives(value) or not primitives(trusted) or not utc(tick):
            return receipt("MALFORMED_INPUT")
        registry = read_registry()
        if (not exact(value, "schema_version mode binding inventory requests reviews")
                or type(value["schema_version"]) is not int or value["schema_version"] != 1
                or value["mode"] != MODE
                or not exact(trusted, "binding_sha256 inventory_sha256 "
                             "requests_sha256 reviews_sha256")):
            return receipt("MALFORMED_INPUT")
        for field in ("binding", "inventory", "requests", "reviews"):
            if trusted[field + "_sha256"] != digest(value[field]):
                return receipt("REVIEW_BINDING_MISMATCH")
        b, inventory = value["binding"], value["inventory"]
        if not binding_ok(b):
            return receipt("PROFILE_BINDING_UNVERIFIED")
        if not inventory_ok(inventory, b, tick):
            return receipt("INVENTORY_UNVERIFIED")
        req = unique_rows(value["requests"],
                          "scanner execution format destination role pin trigger", registry)
        rev = unique_rows(value["reviews"], "scanner binding_sha256 inventory_sha256 "
                          "request_sha256 official_source source_verified checked_at expires_at "
                          "version artifact_sha256 tool_license license_checked_at rules_sha256 "
                          "rules_license database_sha256 database_checked_at scope_complete "
                          "scope_sha256 output_schema_verified runner_entitlement "
                          "storage_entitlement "
                          "service_entitlement build_dependencies isolation", registry)
        existing = unique_rows(inventory["existing"],
                               "scanner execution format destination scope_sha256 role trigger",
                               registry)
        if (req is None or rev is None or existing is None or set(rev) - set(req)
                or any(not hex_string(row["scope_sha256"], 64) for row in existing.values())):
            return receipt("SCANNER_CENSUS_UNVERIFIED")
        rows = [assess_scanner(meta, b, inventory, req.get(scanner), rev.get(scanner),
                               existing.get(scanner), tick)
                for scanner, meta in sorted(registry.items())]
        return receipt("SYNTHETIC_PREVIEW_ONLY", rows=rows, tick=tick,
                       input_sha256=digest({"value": value, "tick": tick}))
    except Exception:
        return receipt("MODEL_OR_INPUT_UNVERIFIED")


def preview_bytes(raw, *, tick, trusted):
    """Synthetic JSON boundary; duplicate capability or review fields refuse."""
    if type(raw) is not bytes or len(raw) > MAX_INPUT_BYTES:
        return receipt("MALFORMED_INPUT")
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except (ValueError, RecursionError):
        return receipt("MALFORMED_INPUT")
    return preview(value, tick=tick, trusted=trusted)
