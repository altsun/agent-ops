"""Offline native schema and existing manifest/profile companion compatibility witnesses."""

import copy
import hashlib
import json
import runpy
from pathlib import Path

from jsonschema import Draft7Validator, FormatChecker

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def validator(path):
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft7Validator.check_schema(schema)
    return Draft7Validator(schema, format_checker=FormatChecker())


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def bytes_digest(v):
    # Canonical synthetic byte fixture, JSON is a YAML subset. Actual consumers
    # must provide digest of their exact verified saved manifest/profile bytes.
    return hashlib.sha256(
        json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    ).hexdigest()


def main():
    m = runpy.run_path(str(HERE / "check.py"))
    r = json.loads((HERE / "registry.v1.json").read_text(encoding="utf-8"))
    registry_schema = validator(
        ROOT / "schemas/prototypes/security-scanner-registry.v1.schema.json"
    )
    binding_schema = validator(ROOT / "schemas/prototypes/security-scanner-binding.v1.schema.json")
    require(registry_schema.is_valid(r), "registry schema")
    manifest = {
        "schema_version": 1,
        "project": {"id": "00000000-0000-0000-0000-000000000001", "slug": "synthetic-only"},
        "catalog": {"ref": "a" * 40, "profile": "backend-python"},
        "agents": {"enabled": ["codex"]},
    }
    profile = {
        "schema_version": 1,
        "repository": "altsun/synthetic-only",
        "base_branch": "main",
        "enforcement_mode": "WORKFLOW_READY",
        "gate_check_name": "agent-ops / quality-gate",
        "required_workflows": [
            {
                "id": "synthetic-checks",
                "workflow_id": 1,
                "name": "checks",
                "path": ".github/workflows/checks.yml",
                "file_sha256": "1" * 64,
                "required_jobs": ["synthetic-test"],
            }
        ],
        "required_review": {
            "enabled": True,
            "allowed_associations": ["OWNER"],
            "allow_same_account_reviewer": True,
        },
        "advisory_workflows": [],
        "local_profile": {"path": ".github/merge-gate/profile.v1.json", "required": True},
    }
    require(
        validator(ROOT / "schemas/project-manifest.v1.schema.json").is_valid(manifest), "manifest"
    )
    require(
        validator(ROOT / "merge-gate/schemas/profile.v1.schema.json").is_valid(profile), "profile"
    )
    v = m["fixture"]("semgrep-ce")
    v["binding"]["manifest_sha256"] = bytes_digest(manifest)
    v["binding"]["merge_profile_sha256"] = bytes_digest(profile)
    m["bind"](v)
    require(binding_schema.is_valid(v["binding"]), "binding schema")
    require(
        m["actual"](m["M"], v, "semgrep-ce") == ("ELIGIBLE_CANDIDATE", "SYNTHETIC_ONLY"),
        "companion",
    )
    old_trusted = m["trust"](v)
    profile["required_workflows"][0]["required_jobs"].append("new-synthetic-test")
    v["binding"]["merge_profile_sha256"] = bytes_digest(profile)
    require(
        m["actual"](m["M"], v, "semgrep-ce", old_trusted) == ("HOLD", "REVIEW_BINDING_MISMATCH"),
        "profile bytes drift",
    )
    # Independently known invalid schema shapes; all must reject.
    invalid = []
    c = copy.deepcopy(r)
    c["scanners"][0]["tool_version"] = "syn-1.0.0"
    invalid.append(c)
    c = copy.deepcopy(r)
    c["scanners"][1]["id"] = c["scanners"][0]["id"]
    invalid.append(c)
    c = copy.deepcopy(r)
    c["scanners"][0]["official_source"] = "file:///synthetic"
    invalid.append(c)
    c = copy.deepcopy(r)
    c["scanners"][0]["candidate_triggers"] = ["deploy"]
    invalid.append(c)
    c = copy.deepcopy(r)
    c["scanners"].pop()
    invalid.append(c)
    require(all(not registry_schema.is_valid(c) for c in invalid), "registry negative")
    invalid_binding = []
    for key, value in (
        ("catalog_commit", "main"),
        ("manifest_sha256", "0" * 64),
        ("visibility", "UNKNOWN"),
        ("tree", None),
    ):
        b = dict(v["binding"], **{key: value})
        invalid_binding.append(b)
    require(all(not binding_schema.is_valid(b) for b in invalid_binding), "binding negative")
    print(
        "PASS: registry/binding + existing manifest/profile schemas; "
        "9 negative shapes and exact profile drift"
    )


if __name__ == "__main__":
    main()
