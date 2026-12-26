"""Bounded format oracle and registration model against the actual contract.
Run with the Agent Ops wheel installed in an isolated environment.
"""
import collections
import datetime
import itertools
import json
import pathlib
import sys
from unittest.mock import patch

from jsonschema import FormatChecker

from agentops import contract

REQUIRED = {"uuid", "date", "date-time", "uri"}
COUNTS = {"uuid": 19, "date-time": 14, "uri": 3, "date": 4}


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


def main():
    cases = fixtures()
    require(ord(cases["uri"][8][0][-1]) == 233, "Unicode fixture transport")
    root = pathlib.Path(contract.__file__).parent / "schemas"
    if not root.exists():
        root = pathlib.Path(contract.__file__).parents[2] / "schemas"
    paths = sorted(root.glob("*.v1.schema.json"))
    require(len(paths) == 16, "schema inventory")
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
    require(counts == COUNTS and tested == 1711, "format coverage")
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
                      "implementation": implementation,
                      "result": "PASS"}, sort_keys=True))


if __name__ == "__main__":
    main()
