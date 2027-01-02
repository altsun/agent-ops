"""Independent literal matrix and exact synthetic enrollment controls."""

import copy
import hashlib
import itertools
import json
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = (HERE / "preview.py").read_text(encoding="utf-8")
T = 1_000_000
# Independent declared scanner scope table, not extracted from evaluator output.
# priority, capabilities, rule pin, DB pin, advisory-only
TABLE = {
    "codeql": ("P0", ("codeql_supported",), True, False, False),
    "semgrep-ce": ("P0", ("source",), True, False, False),
    "osv": ("P0", ("dependency_manifest",), False, True, False),
    "gitleaks-cli": ("P0", ("git_tracked",), True, False, False),
    "zizmor": ("P0", ("actions",), True, False, False),
    "trivy": ("P1", ("container", "iac"), True, True, False),
    "scorecard": ("P1", ("repository_metadata",), True, False, True),
    "bandit": ("P1", ("python",), True, False, False),
    "hadolint": ("P1", ("dockerfile",), True, False, False),
    "zap-local": ("P1", ("local_web",), True, False, True),
    "checkov": ("P2", ("iac",), True, False, True),
    "devskim": ("P2", ("source",), True, False, True),
    "fuzzing": ("P2", ("fuzz_harness",), True, False, True),
}


def load(source):
    m = types.ModuleType("scanner_registry_under_test")
    m.__file__ = str(HERE / "preview.py")
    exec(compile(source, m.__file__, "exec"), m.__dict__)
    return m


M = load(SRC)
REGISTRY = json.loads((HERE / "registry.v1.json").read_text(encoding="utf-8"))
ROWS = {row["id"]: row for row in REGISTRY["scanners"]}


def require(ok, label):
    if not ok:
        raise AssertionError(label)


def sha(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def fixture(
    scanner,
    capability="PRESENT",
    visibility="PUBLIC",
    budget="FREE",
    licensed=True,
    pin_ok=True,
    role="ADVISORY_CANDIDATE",
):
    _, caps, rules, db, _ = TABLE[scanner]
    b = {
        "catalog_commit": "a" * 40,
        "head": "b" * 40,
        "tree": "c" * 40,
        "manifest_sha256": "a" * 64,
        "merge_profile_sha256": "b" * 64,
        "registry_sha256": sha(REGISTRY),
        "visibility": visibility,
    }
    inventory = {
        "binding_sha256": sha(b),
        "checked_at": T - 1,
        "complete": True,
        "capabilities": {k: "ABSENT" for c in TABLE.values() for k in c[1]},
        "codeql_build": "REQUIRED" if scanner == "codeql" else "NONE",
        "existing": [],
    }
    for cap in caps:
        inventory["capabilities"][cap] = capability
    local = scanner in ("zap-local", "checkov", "devskim", "fuzzing")
    execution = (
        ("LOCAL_ISOLATED" if scanner in ("zap-local", "fuzzing") else "LOCAL_CLI")
        if local
        else ("PUBLIC_STANDARD_CI" if visibility == "PUBLIC" else "PRIVATE_INCLUDED_CI")
    )
    runner, storage = (
        ("EXISTING_LOCAL", "EXISTING_LOCAL")
        if local
        else (
            ("PUBLIC_STANDARD_FREE", "VERIFIED_FREE_STORAGE")
            if visibility == "PUBLIC"
            else ("VERIFIED_INCLUDED_NO_OVERAGE", "VERIFIED_INCLUDED_NO_OVERAGE")
        )
    )
    if budget != "FREE":
        runner = budget
    sarif = scanner == "codeql"
    destination = "GITHUB_CODE_SCANNING" if sarif else "LOCAL_ARTIFACT"
    service = (
        (
            "PUBLIC_CODE_SCANNING_FREE"
            if visibility == "PUBLIC"
            else "VERIFIED_EXISTING_ZERO_INCREMENT"
        )
        if sarif
        else ("VERIFIED_FREE_API_QUOTA" if scanner == "scorecard" else "NONE")
    )
    pin = {
        "version": "syn-1.2.3",
        "artifact_sha256": "1" * 64,
        "rules_sha256": "2" * 64 if rules else None,
        "database_sha256": "3" * 64 if db else None,
        "scope_sha256": "4" * 64,
    }
    request = {
        "scanner": scanner,
        "execution": execution,
        "format": "SARIF" if sarif or scanner == "devskim" else "JSON",
        "destination": destination,
        "role": role,
        "trigger": "SYNTHETIC_MANUAL"
        if scanner == "zap-local"
        else "WEEKLY"
        if scanner == "scorecard"
        else "PR",
        "pin": pin,
    }
    review = {
        "scanner": scanner,
        "binding_sha256": sha(b),
        "inventory_sha256": sha(inventory),
        "request_sha256": sha(request),
        "official_source": ROWS[scanner]["official_source"],
        "source_verified": True,
        "checked_at": T - 1,
        "expires_at": T + 1,
        **pin,
        "tool_license": "VERIFIED_FREE",
        "license_checked_at": T - 1,
        "rules_license": "VERIFIED_FREE" if rules else "NOT_APPLICABLE",
        "database_checked_at": T - 1 if db else None,
        "scope_complete": True,
        "output_schema_verified": True,
        "runner_entitlement": runner,
        "storage_entitlement": storage,
        "service_entitlement": service,
        "build_dependencies": "VERIFIED" if scanner == "codeql" else "NOT_REQUIRED",
        "isolation": "SYNTHETIC_LOOPBACK_ONLY"
        if scanner == "zap-local"
        else "SYNTHETIC_OFFLINE_SCOPE",
    }
    if not licensed:
        review["license_checked_at"] = T - 604800
    if not pin_ok:
        review["artifact_sha256"] = "9" * 64
    return {
        "schema_version": 1,
        "mode": "SYNTHETIC_SCANNER_ENROLLMENT_PREVIEW",
        "binding": b,
        "inventory": inventory,
        "requests": [request],
        "reviews": [review],
    }


def trust(v):
    return {k + "_sha256": sha(v[k]) for k in ("binding", "inventory", "requests", "reviews")}


def bind(v):
    v["inventory"]["binding_sha256"] = sha(v["binding"])
    for r in v["reviews"]:
        r["binding_sha256"] = sha(v["binding"])
        r["inventory_sha256"] = sha(v["inventory"])
        match = next((q for q in v["requests"] if q["scanner"] == r["scanner"]), None)
        if match is not None:
            r["request_sha256"] = sha(match)
    return v


def actual(m, v, scanner, trusted=None):
    original = copy.deepcopy(v)
    got = m.preview(v, tick=T, trusted=trust(v) if trusted is None else trusted)
    require(
        v == original
        and got["authority"] is False
        and got["existing_gates_unchanged"] is True
        and got["actual_verification"] == "NOT_RUN",
        "non-operational invariant",
    )
    require(all(r["actual_verification"] == "NOT_RUN" for r in got["decisions"]), "actual evidence")
    require(
        len({r["scanner"] for r in got["decisions"]}) == len(got["decisions"]), "duplicate output"
    )
    row = next((r for r in got["decisions"] if r["scanner"] == scanner), None)
    return (row["decision"], row["reason"]) if row else ("HOLD", got["reason"])


def expected(scanner, cap, budget, licensed, pinned, role):
    # Literal semantic partition: lack of capability is separate from all
    # execution properties; optional tools cannot enroll; any required fact
    # absent excludes admission. Priority and exact reason precedence defined here.
    priority, _, _, _, advisory = TABLE[scanner]
    if cap == "UNKNOWN":
        return "HOLD", "CAPABILITY_UNKNOWN"
    if cap == "ABSENT":
        return "NOT_APPLICABLE", "CAPABILITY_ABSENT"
    if priority == "P2":
        return "HOLD", "OPTIONAL_SEPARATE_SCOPE"
    if advisory and role == "MANDATORY_CANDIDATE":
        return "HOLD", "PATH_OR_ROLE_UNSUPPORTED"
    if not pinned:
        return "HOLD", "PIN_OR_SCOPE_DRIFT"
    if not licensed:
        return "HOLD", "PIN_LICENSE_OR_SCOPE_UNVERIFIED"
    if budget != "FREE":
        return "HOLD", "EXECUTION_OR_ENTITLEMENT_UNVERIFIED"
    return "ELIGIBLE_CANDIDATE", "SYNTHETIC_ONLY"


def worlds():
    # All thirteen families, 3 capability, 2 visibility, 3 budget, 2 license,
    # 2 pin, 2 role states. No decisions are read back to construct the oracle.
    counts = dict(
        worlds=0, eligible=0, not_applicable=0, FP=0, FN=0, wrong_decision=0, wrong_reason=0
    )
    for scanner, cap, vis, budget, licensed, pinned, role in itertools.product(
        TABLE,
        ("PRESENT", "ABSENT", "UNKNOWN"),
        ("PUBLIC", "PRIVATE"),
        ("FREE", "PAID", "UNKNOWN"),
        (True, False),
        (True, False),
        ("ADVISORY_CANDIDATE", "MANDATORY_CANDIDATE"),
    ):
        want = expected(scanner, cap, budget, licensed, pinned, role)
        got = actual(M, fixture(scanner, cap, vis, budget, licensed, pinned, role), scanner)
        counts["worlds"] += 1
        counts["eligible"] += want[0] == "ELIGIBLE_CANDIDATE"
        counts["not_applicable"] += want[0] == "NOT_APPLICABLE"
        counts["FP"] += got[0] == "ELIGIBLE_CANDIDATE" and want[0] != got[0]
        counts["FN"] += want[0] == "ELIGIBLE_CANDIDATE" and want[0] != got[0]
        counts["wrong_decision"] += want[0] != got[0]
        counts["wrong_reason"] += want[1] != got[1]
    require(0 < counts["eligible"] < counts["worlds"] and counts["not_applicable"] > 0, "vacuity")
    require(not any(counts[k] for k in ("FP", "FN", "wrong_decision", "wrong_reason")), str(counts))
    return counts


def controls():
    cases = []

    def add(name, v, scanner, wanted, rebind=True):
        cases.append((name, bind(v) if rebind else v, scanner, wanted))

    v = fixture("codeql", visibility="PRIVATE")
    v["reviews"][0]["service_entitlement"] = "UNKNOWN"
    add("private_sarif_unknown", v, "codeql", ("HOLD", "EXECUTION_OR_ENTITLEMENT_UNVERIFIED"))
    v = fixture("codeql")
    v["reviews"][0]["build_dependencies"] = "NOT_REQUIRED"
    add("build_omitted", v, "codeql", ("HOLD", "BUILD_UNVERIFIED"))
    v = fixture("zizmor", visibility="PRIVATE")
    v["requests"][0].update(format="SARIF", destination="GITHUB_CODE_SCANNING")
    add(
        "private_upload_without_entitlement",
        v,
        "zizmor",
        ("HOLD", "EXECUTION_OR_ENTITLEMENT_UNVERIFIED"),
    )
    v = fixture("osv")
    v["reviews"][0]["database_checked_at"] = T - 86400
    add("db_stale", v, "osv", ("HOLD", "DATABASE_UNVERIFIED"))
    v = fixture("semgrep-ce")
    v["reviews"][0]["rules_license"] = "UNKNOWN"
    add("rule_license", v, "semgrep-ce", ("HOLD", "RULES_UNVERIFIED"))
    v = fixture("semgrep-ce")
    v["reviews"][0]["checked_at"] = T - 604800
    add("review_stale", v, "semgrep-ce", ("HOLD", "REVIEW_UNVERIFIED"))
    v = fixture("codeql")
    v["reviews"][0]["source_verified"] = False
    add("unverified_source", v, "codeql", ("HOLD", "REVIEW_UNVERIFIED"))
    v = fixture("codeql")
    v["reviews"][0]["artifact_sha256"] = "9" * 64
    add("pin_drift", v, "codeql", ("HOLD", "PIN_OR_SCOPE_DRIFT"))
    v = fixture("zizmor")
    v["requests"][0]["format"] = "UNSUPPORTED"
    add("unsupported_output", v, "zizmor", ("HOLD", "PATH_OR_ROLE_UNSUPPORTED"))
    v = fixture("zizmor")
    v["reviews"][0]["output_schema_verified"] = False
    add("unverified_sarif_schema", v, "zizmor", ("HOLD", "PIN_LICENSE_OR_SCOPE_UNVERIFIED"))
    v = fixture("zizmor")
    v["inventory"]["complete"] = False
    add("incomplete_inventory", v, "zizmor", ("HOLD", "INVENTORY_UNVERIFIED"))
    v = fixture("zizmor")
    v["inventory"]["capabilities"].pop("actions")
    add("missing_capability", v, "zizmor", ("HOLD", "INVENTORY_UNVERIFIED"))
    v = fixture("zizmor", "UNKNOWN")
    add("unknown_capability", v, "zizmor", ("HOLD", "CAPABILITY_UNKNOWN"))
    v = fixture("zizmor")
    v["requests"].append(copy.deepcopy(v["requests"][0]))
    add("duplicate_scanner", v, "zizmor", ("HOLD", "SCANNER_CENSUS_UNVERIFIED"))
    v = fixture("zizmor")
    v["reviews"].append(copy.deepcopy(v["reviews"][0]))
    add("duplicate_review", v, "zizmor", ("HOLD", "SCANNER_CENSUS_UNVERIFIED"))
    v = fixture("semgrep-ce")
    v["requests"][0]["execution"] = "PUBLIC_STANDARD_CI"
    v["reviews"][0]["runner_entitlement"] = "TRIAL"
    add("trial", v, "semgrep-ce", ("HOLD", "EXECUTION_OR_ENTITLEMENT_UNVERIFIED"))
    v = fixture("semgrep-ce", budget="UNKNOWN")
    add("unknown_runner", v, "semgrep-ce", ("HOLD", "EXECUTION_OR_ENTITLEMENT_UNVERIFIED"))
    v = fixture("semgrep-ce", visibility="PRIVATE")
    v["reviews"][0]["storage_entitlement"] = "UNKNOWN"
    add("private_storage_unknown", v, "semgrep-ce", ("HOLD", "EXECUTION_OR_ENTITLEMENT_UNVERIFIED"))
    v = fixture("zap-local")
    v["reviews"][0]["isolation"] = "PRODUCTION"
    add("production_dast", v, "zap-local", ("HOLD", "ISOLATION_UNVERIFIED"))
    v = fixture("scorecard", role="MANDATORY_CANDIDATE")
    add("advisory_not_gate", v, "scorecard", ("HOLD", "PATH_OR_ROLE_UNSUPPORTED"))
    v = fixture("checkov")
    add("optional_not_automatic", v, "checkov", ("HOLD", "OPTIONAL_SEPARATE_SCOPE"))
    v = fixture("gitleaks-cli")
    q = v["requests"][0]
    e = {k: q[k] for k in ("scanner", "execution", "format", "destination", "role", "trigger")}
    e["role"] = "ADVISORY"
    e["scope_sha256"] = q["pin"]["scope_sha256"]
    v["inventory"]["existing"] = [e]
    add("reuse_exact", v, "gitleaks-cli", ("ELIGIBLE_CANDIDATE", "SYNTHETIC_ONLY"))
    v = copy.deepcopy(v)
    v["inventory"]["existing"][0]["role"] = "REQUIRED"
    add("existing_no_downgrade", v, "gitleaks-cli", ("HOLD", "EXISTING_SCOPE_CONFLICT"))
    v = copy.deepcopy(v)
    v["inventory"]["existing"].append(copy.deepcopy(v["inventory"]["existing"][0]))
    add("duplicate_existing", v, "gitleaks-cli", ("HOLD", "SCANNER_CENSUS_UNVERIFIED"))
    v = fixture("semgrep-ce")
    v["reviews"][0]["scope_complete"] = False
    add("scope_omitted", v, "semgrep-ce", ("HOLD", "PIN_LICENSE_OR_SCOPE_UNVERIFIED"))
    v = fixture("semgrep-ce")
    v["reviews"][0]["license_checked_at"] = T - 604800
    add("stale_license", v, "semgrep-ce", ("HOLD", "PIN_LICENSE_OR_SCOPE_UNVERIFIED"))
    v = fixture("semgrep-ce")
    v["binding"]["merge_profile_sha256"] = "9" * 64
    v["reviews"][0]["binding_sha256"] = sha(v["binding"])
    add("profile_drift", v, "semgrep-ce", ("HOLD", "INVENTORY_UNVERIFIED"), False)
    v = fixture("semgrep-ce")
    v["reviews"][0]["binding_sha256"] = "9" * 64
    add("stale_profile_review", v, "semgrep-ce", ("HOLD", "REVIEW_UNVERIFIED"), False)
    v = fixture("semgrep-ce")
    v["requests"] = []
    v["reviews"] = []
    add("unselected", v, "semgrep-ce", ("HOLD", "NOT_SELECTED"))
    v = fixture("trivy")
    v["inventory"]["capabilities"]["iac"] = "UNKNOWN"
    add("partially_unknown_scope", v, "trivy", ("HOLD", "CAPABILITY_UNKNOWN"))
    v = fixture("semgrep-ce")
    v["requests"][0]["execution"] = "LOCAL_CLI"
    v["reviews"][0].update(
        runner_entitlement="EXISTING_LOCAL", storage_entitlement="EXISTING_LOCAL"
    )
    add("local_cli_free", v, "semgrep-ce", ("ELIGIBLE_CANDIDATE", "SYNTHETIC_ONLY"))
    v = fixture("semgrep-ce", role="MANDATORY_CANDIDATE")
    v["requests"][0]["trigger"] = "WEEKLY"
    add("weekly_not_pr_gate", v, "semgrep-ce", ("HOLD", "PATH_OR_ROLE_UNSUPPORTED"))
    v = fixture("zap-local")
    v["requests"][0]["trigger"] = "MAIN"
    add("zap_no_auto_trigger", v, "zap-local", ("HOLD", "PATH_OR_ROLE_UNSUPPORTED"))
    v = fixture("semgrep-ce")
    v["requests"][0]["equivalent_to"] = "codeql"
    add("no_equivalence_override", v, "semgrep-ce", ("HOLD", "SCANNER_CENSUS_UNVERIFIED"))
    v = fixture("semgrep-ce")
    v["registry_alias"] = "not-enrolled"
    add("unknown_contract_field", v, "semgrep-ce", ("HOLD", "MALFORMED_INPUT"))
    for name, v, scanner, wanted in cases:
        got = actual(M, v, scanner)
        require(got == wanted, f"{name}: {got} != {wanted}")
        if name == "reuse_exact":
            got = M.preview(v, tick=T, trusted=trust(v))
            selected = next(r for r in got["decisions"] if r["scanner"] == scanner)
            require(selected["existing_action"] == "REUSE_EXISTING_CANDIDATE", "existing reuse")
    v = fixture("semgrep-ce")
    trusted = trust(v)
    v["binding"]["head"] = "e" * 40
    require(
        actual(M, v, "semgrep-ce", trusted) == ("HOLD", "REVIEW_BINDING_MISMATCH"), "head drift"
    )
    cyclic = {}
    cyclic["cycle"] = cyclic
    require(M.preview(cyclic, tick=T, trusted={})["reason"] == "MALFORMED_INPUT", "cycle")
    v = fixture("zizmor")
    raw = json.dumps(v, separators=(",", ":")).encode("ascii")
    positive = M.preview_bytes(raw, tick=T, trusted=trust(v))
    require(positive == M.preview(v, tick=T, trusted=trust(v)), "actual parser positive")
    duplicate = raw.replace(b'"actions":"PRESENT"', b'"actions":"ABSENT","actions":"PRESENT"')
    require(
        duplicate != raw
        and M.preview_bytes(duplicate, tick=T, trusted=trust(v))["reason"] == "MALFORMED_INPUT",
        "duplicate capability bytes",
    )
    require(
        M.preview_bytes(b" " * 131073, tick=T, trusted={})["reason"] == "MALFORMED_INPUT",
        "byte bound",
    )
    # Simulated registry-byte drift, no actual registry file rewritten.
    altered = copy.deepcopy(REGISTRY)
    altered["scanners"][0]["priority"] = "P2"
    changed = load(SRC)
    changed.REGISTRY = types.SimpleNamespace(read_bytes=lambda: json.dumps(altered).encode("utf-8"))
    require(actual(changed, v, "zizmor") == ("HOLD", "MODEL_OR_INPUT_UNVERIFIED"), "registry drift")
    return cases


def mutants(cases):
    indexed = {name: (v, scanner, wanted) for name, v, scanner, wanted in cases}
    witnesses = (
        ('review["runner_entitlement"] != runner', "False", "unknown_runner"),
        (
            'return row_result(scanner, "UNKNOWN", "HOLD", "CAPABILITY_UNKNOWN")',
            'return row_result(scanner, "ABSENT", "NOT_APPLICABLE", "CAPABILITY_ABSENT")',
            "unknown_capability",
        ),
        ('and inventory["binding_sha256"] == digest(binding)', "and True", "profile_drift"),
        ('review["binding_sha256"] != digest(binding)', "False", "stale_profile_review"),
        (
            'or any(request["pin"][key] != review[key] for key in request["pin"])',
            "or False",
            "pin_drift",
        ),
        (
            'or not fresh(review["license_checked_at"], tick, MAX_REVIEW_AGE)',
            "or False",
            "stale_license",
        ),
        ('or not fresh(review["database_checked_at"], tick, MAX_DB_AGE)', "or False", "db_stale"),
        (
            'or (build == "REQUIRED" and review["build_dependencies"] != "VERIFIED")',
            "or False",
            "build_omitted",
        ),
        ('or row["scanner"] in rows', "or False", "duplicate_scanner"),
        ('review["service_entitlement"] == entitlement', "True", "private_sarif_unknown"),
        (
            'or (request["role"] == "MANDATORY_CANDIDATE" and request["trigger"] != "PR")',
            "or False",
            "weekly_not_pr_gate",
        ),
        (
            'or request["trigger"] not in meta["candidate_triggers"]',
            "or False",
            "zap_no_auto_trigger",
        ),
        ('or existing["role"] != observed_role', "or False", "existing_no_downgrade"),
    )
    for old, new, name in witnesses:
        require(SRC.count(old) == 1, f"anchor {name}")
        v, scanner, wanted = indexed[name]
        got = actual(load(SRC.replace(old, new, 1)), v, scanner)
        require(got != wanted and got[1] != "MODEL_OR_INPUT_UNVERIFIED", f"survived {name}: {got}")
    # Separate role and cadence fences are both necessary. Removing only one
    # still correctly rejects an advisory weekly result as a PR requirement.
    combined = SRC
    for old in (
        'or meta["advisory_only"] and request["role"] != "ADVISORY_CANDIDATE"',
        'or (request["role"] == "MANDATORY_CANDIDATE" and request["trigger"] != "PR")',
    ):
        require(combined.count(old) == 1, "combined advisory anchor")
        combined = combined.replace(old, "or False", 1)
    v, scanner, wanted = indexed["advisory_not_gate"]
    got = actual(load(combined), v, scanner)
    require(got == ("ELIGIBLE_CANDIDATE", "SYNTHETIC_ONLY") and got != wanted, "advisory mutant")
    v = fixture("zizmor")
    raw = json.dumps(v, separators=(",", ":")).encode("ascii")
    duplicate = raw.replace(b'"actions":"PRESENT"', b'"actions":"ABSENT","actions":"PRESENT"')
    anchor = 'value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)'
    require(SRC.count(anchor) == 1, "duplicate parser anchor")
    mutant = load(SRC.replace(anchor, 'value = json.loads(raw.decode("utf-8"))', 1))
    got = mutant.preview_bytes(duplicate, tick=T, trusted=trust(v))
    require(got["reason"] == "SYNTHETIC_PREVIEW_ONLY", "duplicate parser mutant")
    anchor = "if digest(registry) != REGISTRY_SHA256:"
    require(SRC.count(anchor) == 1, "registry pin anchor")
    mutant = load(SRC.replace(anchor, "if False:", 1))
    changed = copy.deepcopy(REGISTRY)
    changed["scanners"][0]["priority"] = "P2"
    mutant.REGISTRY = types.SimpleNamespace(read_bytes=lambda: json.dumps(changed).encode("utf-8"))
    require(
        actual(mutant, v, "zizmor") == ("ELIGIBLE_CANDIDATE", "SYNTHETIC_ONLY"),
        "registry pin mutant",
    )
    return len(witnesses) + 3


if __name__ == "__main__":
    require(len(REGISTRY["scanners"]) == len(TABLE) == len(ROWS), "registry identity")
    for scanner, row in ROWS.items():
        require(
            (
                row["priority"],
                tuple(row["capabilities"]),
                row["requires_rules"],
                row["requires_db"],
                row["advisory_only"],
            )
            == TABLE[scanner],
            scanner,
        )
        require(
            row["pin_state"] == "UNRESOLVED"
            and all(
                row[k] is None
                for k in ("tool_version", "artifact_sha256", "rules_sha256", "database_sha256")
            ),
            "fabricated pin",
        )
    totals = worlds()
    cases = controls()
    print(totals, "literal_controls", len(cases) + 6, "mutants", mutants(cases))
