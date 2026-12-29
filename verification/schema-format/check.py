"""Bounded format oracle and registration model against the actual contract.
Run with the Agent Ops wheel installed in an isolated environment.
"""
import collections
import copy
import datetime
import itertools
import json
import pathlib
import sys
from unittest.mock import patch

from jsonschema import FormatChecker

from agentops import contract

REQUIRED = {"uuid", "date", "date-time", "uri"}
COUNTS = {"uuid": 19, "date-time": 16, "uri": 3, "date": 6}
SCHEMAS = {
    "budget-import", "dashboard-response", "dashboard-snapshot",
    "deepseek-billing-attestation", "deepseek-billing-mode-declaration",
    "deepseek-price-activation", "deepseek-pricing-storage-import",
    "deepseek-scheduled-pricing-import", "expense-import", "ingest-request",
    "ingest-response", "pricing-attestation", "pricing-import", "project-manifest",
    "repository-size-budget", "repository-size-history", "repository-size-inventory-readiness",
    "reprice-request", "telemetry-event",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fixtures():
    cases = {
        "uuid": [
            ("12345678-1234-5678-9abc-def012345678", True),
            ("00000000-0000-0000-0000-000000000000", True),
            ("12345678-1234-5678-9ABC-DEF012345678", True),
            ("12345678123456789abcdef012345678", False),
            ("not-a-uuid", False), ("", False),
            ("12345678-1234-5678-9abc-def01234567g", False),
        ],
        "date": [
            ("2024-02-29", True), ("2000-02-29", True),
            ("1900-02-29", False), ("2023-02-29", False),
            ("2027-01-01", True), ("2027-1-1", False),
            ("2027-13-01", False), ("", False),
        ],
        "date-time": [
            ("2024-02-29T12:34:56Z", True),
            ("2026-12-25T07:00:00+07:00", True),
            ("2026-12-25T00:00:00.123Z", True),
            ("2026-12-25T00:00:00", False),
            ("2026-13-25T00:00:00Z", False),
            ("2026-12-25T25:00:00Z", False), ("", False),
        ],
        "uri": [
            ("https://example.invalid/", True),
            ("https://example.invalid/a%20b?x=1#part", True),
            ("urn:example:book", True), ("mailto:sample@example.invalid", True),
            ("https://example.invalid/a b", False),
            ("relative/path", False), ("", False),
            ("https://example.invalid/%ZZ", False),
            ("https://example.invalid/caf\u00e9", False),
            # The first nine URI answers are the frozen pilot; this is an
            # additional positive control for a percent-encoded Unicode path.
            ("https://example.invalid/caf%C3%A9", True),
            ("http://[v1.a]/", True), ("http://[vF.a]/", True),
            ("http://[::1]/", True), ("https://example.invalid:443/", True),
            ("https://example.invalid/\n", False),
            ("https://example.invalid/\t", False),
        ],
    }
    for year, month, day in itertools.product(
        (1899, 1900, 1999, 2000, 2023, 2024, 2026, 2027, 2100, 2400),
        (1, 2, 4, 12, 13), (0, 1, 28, 29, 30, 31, 32)
    ):
        try:
            datetime.date(year, month, day)
        except ValueError:
            valid = False
        else:
            valid = True
        cases["date"].append((f"{year:04d}-{month:02d}-{day:02d}", valid))
    return cases


def walk(value):
    if isinstance(value, dict):
        if isinstance(value.get("format"), str):
            yield value["format"]
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def repository_budget_controls():
    # Full-schema independent witnesses, not merely evolved format fragments.
    name = "repository-size-budget"
    validator = contract.validator(name)
    require(list(walk(validator.schema)) == ["date", "date"], "budget format inventory")
    authority = {
        "repository_id": 123456, "reason": "synthetic", "approved_by": "synthetic",
        "expires_on": "2024-02-29",
    }
    override = authority | {"limits": {"blob_warning_bytes": 10485760}}
    exception = authority | {
        "metric": "new_blob", "ceiling": 10485760,
        "base": "a" * 40, "head": "b" * 40,
    }
    config = {"schema_version": 1, "overrides": [override], "exceptions": [exception]}
    repository_exception = authority | {"metric": "repository_size", "ceiling": 500000}
    require(validator.is_valid(config), "valid leap-date budget declaration")
    require(validator.is_valid(config | {"exceptions": [repository_exception]}),
            "valid repository-only scope")
    bad_override = config | {"overrides": [override | {"expires_on": "2023-02-29"}]}
    bad_exception = config | {"exceptions": [exception | {"expires_on": "2023-02-29"}]}
    missing_head = config | {"exceptions": [{k: v for k, v in exception.items() if k != "head"}]}
    wrong_scope = config | {"exceptions": [repository_exception | {"base": "a" * 40}]}
    for payload, collection in ((bad_override, "overrides"), (bad_exception, "exceptions")):
        errors = list(validator.iter_errors(payload))
        require(
            len(errors) == 1 and errors[0].validator == "format"
            and list(errors[0].absolute_path) == [collection, 0, "expires_on"],
            f"budget {collection} invalid date exact format guard",
        )
    require(not validator.is_valid(missing_head), "Git exception missing head")
    require(not validator.is_valid(wrong_scope), "repository exception unexpected Git scope")

    # The existing full registration model stays unchanged. The new schema
    # must also refuse a registry missing the newly exercised date checker.
    registry = {k: v for k, v in FormatChecker.checkers.items() if k != "date"}
    contract.validator.cache_clear()
    with patch.object(FormatChecker, "checkers", registry):
        try:
            contract.validator(name)
        except RuntimeError as exc:
            require(str(exc) == "missing_format_checkers: date", "budget missing date guard")
        else:
            raise ValueError("budget accepted missing date checker")
    contract.validator.cache_clear()

    # Targeted in-memory schema mutants: actual contract.validator must admit
    # precisely the known-invalid witness when its corresponding guard is removed.
    original = contract.schema(name)
    mutants = []
    for collection, invalid in (("overrides", bad_override), ("exceptions", bad_exception)):
        changed = copy.deepcopy(original)
        changed["properties"][collection]["items"]["properties"]["expires_on"].pop("format")
        with patch.object(contract, "schema", return_value=changed):
            contract.validator.cache_clear()
            require(contract.validator(name).is_valid(invalid),
                    f"budget {collection} date mutant not demonstrated")
        contract.validator.cache_clear()
        mutants.append(collection + "_date_format")
    changed = copy.deepcopy(original)
    changed["properties"]["exceptions"]["items"].pop("allOf")
    with patch.object(contract, "schema", return_value=changed):
        contract.validator.cache_clear()
        require(contract.validator(name).is_valid(missing_head)
                and contract.validator(name).is_valid(wrong_scope),
                "budget Git scope mutant not demonstrated")
    contract.validator.cache_clear()
    mutants.append("conditional_git_scope")
    return {"positive": 2, "negative": 5, "mutants": mutants}


def repository_history_controls():
    name = "repository-size-history"
    v = contract.validator(name)
    require(list(walk(v.schema)) == ["date-time"], "history format inventory")
    page = {
        "page": 1, "next_page": None, "total_count": 0,
        "source": "synthetic:fixture", "owner_id": 123,
        "scope": {"visibility": "all", "archived": "all"},
        "unit": "github_reported_kb_decimal", "observed_at": "2024-02-29T12:34:56Z",
        "repositories": [],
    }
    config = {"schema_version": 1, "mode": "SYNTHETIC_FIXTURE", "pages": [page]}
    require(v.is_valid(config), "history complete empty UTC fixture")
    invalid = config | {"pages": [page | {"observed_at": "2023-02-29T12:34:56Z"}]}
    errors = list(v.iter_errors(invalid))
    require(len(errors) == 1 and errors[0].validator == "format"
            and list(errors[0].absolute_path) == ["pages", 0, "observed_at"],
            "history invalid leap timestamp exact format guard")
    for value in ("2024-02-29", "2024-02-29T12:34:56+00:00", "2024-02-29T12:34:56.1Z"):
        require(not v.is_valid(config | {"pages": [page | {"observed_at": value}]}),
                "history requires exact UTC seconds")
    require(not v.is_valid(config | {"mode": "REAL"}), "history synthetic marker")
    changed = copy.deepcopy(contract.schema(name))
    changed["properties"]["pages"]["items"]["properties"]["observed_at"].pop("format")
    contract.validator.cache_clear()
    with patch.object(contract, "schema", return_value=changed):
        require(contract.validator(name).is_valid(invalid), "history format mutant")
    contract.validator.cache_clear()
    return {"positive": 1, "negative": 5, "mutants": ["observed_at_date_time_format"]}


def repository_inventory_controls():
    name = "repository-size-inventory-readiness"
    v = contract.validator(name)
    require(list(walk(v.schema)) == ["date-time"], "inventory format inventory")
    mode = "SYNTHETIC_INVENTORY_READINESS"
    scope = "OWNER_AFFILIATION_ALL_PUBLIC_PRIVATE_INCLUDING_ARCHIVED"
    common = {"schema_version": 1, "mode": mode}
    approval = common | {
        "kind": "synthetic_expected_scope", "approval_ref": "synthetic:fixture",
        "approved": True, "owner_id": 123, "owner_type": "User", "scope": scope,
        "approved_at": "2024-02-29T00:00:00Z", "expires_at": "2024-03-01T00:00:00Z",
        "expected_count": 0, "expected_private_count": 0, "expected_repositories": [],
    }
    source = {
        "kind": "github_rest_user_repos", "endpoint": "/user/repos",
        "auth_source": "synthetic_authenticated_owner_connector",
        "unit": "github_reported_kb_decimal", "scope": scope,
    }
    query = {"endpoint": "/user/repos", "affiliation": "owner",
             "visibility": "all", "per_page": 100}
    approval = approval | {"source": source, "query": query}
    capture = common | {
        "kind": "synthetic_connector_capture", "approval_sha256": "a" * 64,
        "source": source, "principal": {
            "id": 123, "type": "User", "auth_state": "SYNTHETIC_OWNER_AUTHENTICATED",
            "observed_at": "2024-02-29T00:00:01Z",
        },
        "started_at": "2024-02-29T00:00:00Z", "completed_at": "2024-02-29T00:00:02Z",
        "anchor_request": None, "pages": [{
            "page": 1, "http_status": 200, "query": query, "principal_id": 123,
            "received_at": "2024-02-29T00:00:02Z", "repositories": [],
            "link_next": {"observed": True, "next_page": None},
        }],
    }
    require(v.is_valid(approval) and v.is_valid(capture), "inventory full declaration witnesses")
    invalid = approval | {"approved_at": "2023-02-29T00:00:00Z"}
    require(not v.is_valid(invalid), "inventory invalid leap timestamp")
    require(not v.is_valid(capture | {"completed_at": "2024-02-29"}),
            "inventory date-only capture")
    require(not v.is_valid(capture | {"source": source | {"auth_source": "github_actions_token"}}),
            "inventory source class")
    page = capture["pages"][0]
    require(not v.is_valid(capture | {"pages": [page | {"query": query | {
        "affiliation": "collaborator"}}]}), "inventory owner query")
    require(not v.is_valid(capture | {"pages": [page | {"link_next": {
        "observed": False, "next_page": None}}]}), "inventory unknown terminal metadata")
    changed = copy.deepcopy(contract.schema(name))
    changed["definitions"]["utc"].pop("format")
    contract.validator.cache_clear()
    with patch.object(contract, "schema", return_value=changed):
        require(contract.validator(name).is_valid(invalid), "inventory timestamp mutant")
    contract.validator.cache_clear()
    return {"positive": 2, "negative": 5, "mutants": ["utc_date_time_format"]}


def main():
    cases = fixtures()
    require(ord(cases["uri"][8][0][-1]) == 233, "Unicode fixture transport")
    root = pathlib.Path(contract.__file__).parent / "schemas"
    if not root.exists():
        root = pathlib.Path(contract.__file__).parents[2] / "schemas"
    paths = sorted(root.glob("*.v1.schema.json"))
    require({p.name.removesuffix(".v1.schema.json") for p in paths} == SCHEMAS,
            "schema inventory")
    counts = collections.Counter()
    tested = 0
    for path in paths:
        name = path.name.removesuffix(".v1.schema.json")
        v = contract.validator(name)
        for fmt in walk(v.schema):
            counts[fmt] += 1
            for i, (sample, expected) in enumerate(cases[fmt]):
                actual = v.evolve(schema={"type": "string", "format": fmt}).is_valid(sample)
                require(actual == expected, f"oracle disagreement {name}/{fmt}/{i}")
                tested += 1
    require(counts == COUNTS and tested == 2441, "format coverage")
    budget = repository_budget_controls()
    history = repository_history_controls()
    inventory = repository_inventory_controls()
    # Model: all four required names are present iff the configuration is
    # admissible. Exercise actual contract.validator against the entire state
    # space via a fresh checker registry; do not edit library files.
    original = dict(FormatChecker.checkers)
    states = accepted = 0
    name = "deepseek-pricing-storage-import"
    require(set(walk(contract.schema(name))) == REQUIRED, "all formats reachable")
    # A single missing non-URI checker first is a direct non-vacuity
    # witness; removing the missing-checker guard must not be credited
    # merely because the later URI registration happens to raise KeyError.
    vectors = list(itertools.product((False, True), repeat=4))
    witness = (False, True, True, True)
    vectors.remove(witness)
    for bits in [witness, *vectors]:
        present = {fmt for fmt, bit in zip(sorted(REQUIRED), bits, strict=True) if bit}
        registry = {
            k: value for k, value in original.items()
            if k not in REQUIRED or k in present
        }
        contract.validator.cache_clear()
        with patch.object(FormatChecker, "checkers", registry):
            try:
                v = contract.validator(name)
            except RuntimeError as exc:
                expected_error = "missing_format_checkers: " + ", ".join(
                    sorted(REQUIRED - present)
                )
                require(str(exc) == expected_error, "wrong configuration failure")
                allowed = False
            else:
                allowed = True
                require(all(bits), "registration model disagreement")
                require(v.evolve(schema={"format": "uri"}).is_valid("https://example.invalid/"),
                        "known valid witness")
                require(not v.evolve(schema={"format": "uri"}).is_valid("https://example.invalid/caf\u00e9"),
                        "known invalid witness")
            require(allowed == all(bits), "registration model disagreement")
            states += 1
            accepted += allowed
    contract.validator.cache_clear()
    require((states, accepted) == (16, 1), "registration nonvacuity")
    # Independent synthetic backend accepts every string. The URI boundary
    # must still reject non-ASCII while preserving ASCII backend acceptance.
    def permissive_backend(value):
        return True

    registry = dict(original)
    registry["uri"] = (permissive_backend, ())
    with patch.object(FormatChecker, "checkers", registry):
        v = contract.validator("pricing-import").evolve(schema={"format": "uri"})
        require(v.is_valid("https://example.invalid/caf%C3%A9"), "ASCII forwarding witness")
        require(not v.is_valid(cases["uri"][8][0]), "ASCII URI guard witness")
        require(not v.is_valid("https://example.invalid/\n"), "URI newline guard witness")
        require(not v.is_valid("https://example.invalid/\t"), "URI tab guard witness")
    contract.validator.cache_clear()
    implementation = (
        "packaged schemas" if (pathlib.Path(contract.__file__).parent / "schemas").is_dir()
        else "source tree"
    )
    print(json.dumps({"python": sys.version.split()[0], "format_positions": sum(counts.values()),
                      "oracle_cases": tested, "registration_states": states,
                      "accepted": accepted, "rejected": states - accepted, "uri_guard_controls": 4,
                      "repository_budget_controls": budget, "repository_history_controls": history,
                      "repository_inventory_controls": inventory,
                      "implementation": implementation,
                      "result": "PASS"}, sort_keys=True))


if __name__ == "__main__":
    main()
