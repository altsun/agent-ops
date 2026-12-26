"""Independent bounded contract check. No network, CLI or real repo scan."""

# Assertions are part of this standalone verification contract.
if not __debug__:
    raise SystemExit("Verification requires assertions; rerun without Python optimization.")
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from itertools import combinations, product
import json
import tomllib
from io import BytesIO
from zipfile import ZIP_STORED, ZipFile
from report import classify, database_accepted, expected_inventory, recent_database, scanner_manifest, verdict_exit

SCANNED, UNVERIFIED, UNKNOWN = "FINDINGS", "NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)", "NOT SCANNED"
# Receipt labels, stated independently of the scanner classifier.
for output, status in ((SCANNED, 0), (UNVERIFIED, 2), (UNKNOWN, 2), ("unexpected", 2)):
    assert verdict_exit(output) == status
print("Four exit-status controls passed.")
EXPECTED = {
    (0, True, True, True, True, False): UNVERIFIED,
    (1, True, True, True, True, True): SCANNED,
}
now = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
cases = 0
for case in product((0, 1, 2, 127), *([[False, True]] * 5)):
    code, rows, source, packages, valid, found = case
    entry = {"package": {"name": "synthetic", "version": "1.0", "ecosystem": "npm" if valid else "PyPI"}}
    if found:
        entry["vulnerabilities"] = [{"id": "TEST-ONLY"}]
    report = {"results": [{
        "source": {"path": "/locks/package-lock.json" if source else "/locks/unexpected"},
        "packages": [entry] if packages else [],
    }] if rows else []}
    expected = EXPECTED.get(case, UNKNOWN)
    assert classify("package-lock.json", code, report, {("synthetic", "1.0")}) == expected, case
    cases += 1

stamp = lambda days: "Last-Modified: " + format_datetime(now - timedelta(days=days), usegmt=True)
for headers, expected in [(stamp(0), True), (stamp(7), True), (stamp(8), False),
                          (stamp(-1), False), ("", False),
                          ("Last-Modified: bad", False),
                          (stamp(0) + "\n" + stamp(0), False)]:
    assert recent_database(headers, now) is expected, headers
    cases += 1
from copy import deepcopy
positive = {"results": [{
    "source": {"path": "/locks/uv.lock"},
    "packages": [{"package": {"name": "only-a-fixture", "version": "1.2.3", "ecosystem": "PyPI"}}],
}]}
assert classify("uv.lock", 0, positive, {("only-a-fixture", "1.2.3")}) == UNVERIFIED
warning = deepcopy(positive)
warning["errors"] = ["partial-scan"]
assert classify("uv.lock", 0, warning, {("only-a-fixture", "1.2.3")}) == UNKNOWN
assert classify("api/uv.lock", 0, positive, {("only-a-fixture", "1.2.3")}) == UNKNOWN
cases += 3
print(f"{cases} bounded policy cases passed (synthetic receipts and dates).")

# Independent gate oracle: exactly the fresh, nonempty, intact case is accepted.
def test_archive(content):
    out = BytesIO()
    with ZipFile(out, "w", compression=ZIP_STORED) as archive:
        if content:
            archive.writestr("fixture.json", content)
    return out.getvalue()


stamp_osv = "2026-12-17T12:00:00Z"
identity = {"id": "TEST-ONLY", "modified": stamp_osv}
pypi = {"package": {"ecosystem": "PyPI", "name": "fixture"}, "versions": ["1.2.3"]}
npm_advisory = {"package": {"ecosystem": "npm", "name": "@fixture/demo"}, "ranges": [
    {"type": "SEMVER", "events": [{"introduced": "0"}, {"fixed": "2.0.0"}]},
]}
git = {"ranges": [{"type": "GIT", "repo": "https://example.invalid/repo",
                   "events": [{"introduced": "0"}]}]}
literal = lambda record: json.dumps(record).encode("utf-8")
plain = literal({**identity, "affected": [pypi]})
valid_zip = test_archive(plain)
damaged_zip = valid_zip.replace(plain, plain.upper(), 1)
assert len(valid_zip) == len(damaged_zip) and valid_zip != damaged_zip
with ZipFile(BytesIO(damaged_zip)) as fixture:
    assert fixture.namelist() == ["fixture.json"]
expected_db = {("fresh", "valid")}
for date, archive in product(("fresh", "stale"), ("valid", "damaged", "empty", "missing")):
    data = {
        "valid": BytesIO(valid_zip),
        "damaged": BytesIO(damaged_zip),
        "empty": BytesIO(test_archive(b"")),
        "missing": BytesIO(),
    }[archive]
    assert database_accepted(stamp(0 if date == "fresh" else 8), now, data, "PyPI") is (
        (date, archive) in expected_db
    ), (date, archive)
assert recent_database(stamp(0), now)  # The old gate alone accepted the damaged case.
assert not database_accepted(stamp(0), now, BytesIO(valid_zip), "PyPI", max_members=0)
assert not database_accepted(stamp(0), now, BytesIO(valid_zip), "PyPI", max_size=len(plain) - 1)
print("10 synthetic archive/freshness cases passed.")
# Independent negative fixtures retain valid directory metadata and CRC. The
# old freshness/CRC gate accepted them, but the pinned ZIP loader silently
# drops malformed advisories before producing a receipt.
bad_advisories = (
    b'{"id":"TEST-ONLY",',
    b'{"id":"TEST-ONLY","modified":"not-a-time"}',
    b'{"id":"TEST-ONLY","modified":"2026-12-17T12:00:00Z","extra":NaN}',
)
for advisory in bad_advisories:
    archive = test_archive(advisory)
    with ZipFile(BytesIO(archive)) as fixture:
        assert fixture.testzip() is None
    assert not database_accepted(stamp(0), now, BytesIO(archive), "PyPI")
only_metadata = BytesIO()
with ZipFile(only_metadata, "w", compression=ZIP_STORED) as fixture:
    fixture.writestr("metadata.txt", b"not an advisory")
assert not database_accepted(stamp(0), now, BytesIO(only_metadata.getvalue()), "PyPI")
print("Four CRC-valid malformed/non-advisory database controls passed.")

# Independent labels for archive content and selected ecosystem. Retain a
# valid timestamp and CRC throughout so failures cannot be explained by age,
# corrupted bytes, or the ZIP fixture itself.
entries = {"PyPI": pypi, "npm": npm_advisory}
archive_cases = 0
for target, active, python_present, npm_present in product(
    ("PyPI", "npm"), (False, True), (False, True), (False, True)
):
    record = dict(identity)
    record["affected"] = [git] + (
        [entries["PyPI"]] if python_present else []
    ) + ([entries["npm"]] if npm_present else [])
    if not active:
        record["withdrawn"] = stamp_osv
    raw = test_archive(literal(record))
    with ZipFile(BytesIO(raw)) as fixture:
        assert fixture.testzip() is None
    expected = active and (python_present if target == "PyPI" else npm_present)
    assert database_accepted(stamp(0), now, BytesIO(raw), target) is expected, (
        target, active, python_present, npm_present
    )
    archive_cases += 1

for wrong in (
    identity,  # No affected information, even though the identity is valid.
    {**identity, "affected": [pypi], "withdrawn": stamp_osv},
    {**identity, "affected": [npm_advisory]},
    {**identity, "affected": [{**pypi, "versions": "1.2.3"}]},
    {**identity, "affected": [pypi, {"package": None}]},
    {**identity, "affected": [pypi, {**npm_advisory, "ranges": None}]},
    {**identity, "affected": [{**pypi, "versions": [], "ranges": git["ranges"]}]},
    {**identity, "affected": [pypi], "withdrawn": "not-a-time"},
    {**identity, "affected": [pypi, {"ranges": [
        {"type": "ECOSYSTEM", "events": [{"fixed": "1.2.3"}]},
    ]}]},
):
    raw = test_archive(literal(wrong))
    with ZipFile(BytesIO(raw)) as fixture:
        assert fixture.testzip() is None
    assert not database_accepted(stamp(0), now, BytesIO(raw), "PyPI"), wrong
    archive_cases += 1

# An inactive/foreign record alongside usable target data is allowed.
# A malformed record, even following one valid record, is not.
for valid, expected in ((True, True), (False, False)):
    multiple = BytesIO()
    with ZipFile(multiple, "w", compression=ZIP_STORED) as archive:
        archive.writestr("pypi.json", plain)
        archive.writestr("other.json", literal({
            **identity, "id": "TEST-OTHER", "affected": [npm_advisory],
        }) if valid else b'{"id":"malformed"')
    assert database_accepted(stamp(0), now, BytesIO(multiple.getvalue()), "PyPI") is expected
    archive_cases += 1
print(f"{archive_cases} active/compatible advisory archive controls passed.")

# Literal independent labels: weird-but-valid PyPI spellings remain usable,
# and unrecognized legacy tags never become coverage evidence on their own.
version_cases = [
    (["v1.0", "legacy-build"], True), (["V1!2.0RC1.post2.dev1+linux"], True),
    (["1.0-7"], True), ([" 1.2_preview-3 "], True), (["1.0rev4"], True),
    (["not a version"], False), (["1.2-anything"], False), (["1.0++local"], False),
    (["1.0.*"], False), (["1.0.dev1.post1"], False), (["1!"], False),
]
def archive_accept(record, target="PyPI"):
    return database_accepted(stamp(0), now, BytesIO(test_archive(literal(record))), target)

for versions, expected in version_cases:
    assert archive_accept({**identity, "affected": [{**pypi, "versions": versions}]}) is expected
boundary_cases = [
    ([{"introduced": "0"}, {"fixed": "v2.0"}], True),
    ([{"introduced": "1!2.0rc1"}, {"last_affected": "2!1.0"}, {"limit": "*"}], True),
    ([{"introduced": "legacy"}, {"fixed": "2.0"}], False),
    ([{"introduced": "0"}, {"fixed": "not a version"}], False),
    ([{"introduced": "0"}, {"last_affected": "1.0.anything"}], False),
    ([{"introduced": "0"}, {"limit": "bad-tag"}], False),
]
for points, expected in boundary_cases:
    review_entry = {"package": pypi["package"], "ranges": [{"type": "ECOSYSTEM", "events": points}]}
    assert archive_accept({**identity, "affected": [review_entry]}) is expected
    # Uncounted legacy material must not poison independent modern evidence.
    assert archive_accept({**identity, "affected": [review_entry, pypi]})

publication_cases = [
    (stamp_osv, True), ("2026-12-17T12:00:00.123456789Z", True),
    ("2026-12-17T19:00:00+07:00", True), (123, False), (None, False),
    ("2026-12-17T12:00:00", False), ("2026-12-17T12:00:00+07:60", False),
    ("2026-12-17T12:00:00.1234567890Z", False), ("2026-02-30T12:00:00Z", False),
]
for published, expected in publication_cases:
    for target, entry in (("PyPI", pypi), ("npm", npm_advisory)):
        assert archive_accept({**identity, "affected": [entry], "published": published}, target) is expected
print("41 timestamp and Python version known-answer checks passed.")

# Independently labeled versions: exact matching permits the scanner's one
# lower-case v prefix, not trimming, case folding, aliases, tags or ranges.
npm_versions = (
    ("1.2.3", True), ("v1.2.3", True), ("1.2.3-rc.1+build.7", True),
    ("0.0.0", True), ("latest", False), ("not-a-version", False),
    ("^1.2.3", False), ("npm:other@1.2.3", False), ("V1.2.3", False),
    ("vv1.2.3", False), (" 1.2.3", False), ("1.2.3 ", False),
    ("01.2.3", False), ("1.2", False),
)
for version, answer in npm_versions:
    candidate = {"package": npm_advisory["package"], "versions": [version]}
    row = {**identity, "affected": [candidate]}
    assert archive_accept(row, "npm") is answer, version
    # Arbitrary strings do not poison a structurally valid matching candidate.
    assert archive_accept({**row, "affected": [candidate, npm_advisory]}, "npm"), version
    assert archive_accept({**row, "affected": [candidate, pypi]}, "PyPI"), version
assert archive_accept({**identity, "affected": [{
    **npm_advisory, "versions": ["legacy-tag"],
}]}, "npm")  # A non-GIT version range is an independent evidence path.
assert not archive_accept({**identity, "affected": [{
    "package": npm_advisory["package"], "versions": ["legacy-tag"], "ranges": git["ranges"],
}]}, "npm")  # A Git-only range is not an npm pin witness.
print("44 npm explicit-version and range controls passed.")




# Known-answer fixture: name from the registry alias, both lock versions,
# and scoped names must survive. Input bytes for npm are never rewritten.
npm = {
    "lockfileVersion": 3,
    "packages": {
        "": {"name": "fixture"},
        "node_modules/a": {"version": "1.0.0", "resolved": "https://registry.npmjs.org/a/-/a-1.0.0.tgz"},
        "node_modules/a/node_modules/a": {
            "version": "2.0.0", "resolved": "https://registry.npmjs.org/a/-/a-2.0.0.tgz",
        },
        "node_modules/local-alias": {
            "name": "@scope/b", "version": "1.3.0-rc.1",
            "resolved": "https://registry.npmjs.org/@scope/b/-/b-1.3.0-rc.1.tgz",
        },
    },
}
npm_raw = json.dumps(npm).encode()
npm_answer = {("a", "1.0.0"), ("a", "2.0.0"), ("@scope/b", "1.3.0-rc.1")}
assert expected_inventory("package-lock.json", npm_raw) == npm_answer
assert scanner_manifest("package-lock.json", npm_raw) == npm_raw

uv_raw = b"""
version = 1
revision = 5
[[package]]
name = "local-root"
version = "0.1.0"
source = { editable = "." }
[[package]]
name = "Fixture_Package"
version = "2.4.0"
source = { registry = "https://pypi.org/simple" }
[[package]]
name = "fixture.package"
version = "2.5.0"
source = { registry = "https://pypi.org/simple" }
"""
uv_answer = {("fixture-package", "2.4.0"), ("fixture-package", "2.5.0")}
assert expected_inventory("uv.lock", uv_raw) == uv_answer
projected = tomllib.loads(scanner_manifest("uv.lock", uv_raw).decode())["package"]
assert {(item["name"], item["version"]) for item in projected} == uv_answer
assert all(item["source"] == {"registry": "https://pypi.org/simple"} for item in projected)

# Independent bounded oracle: only the literal, complete expected set can
# receive a verdict. Enumerate all subsets, including decoy/old versions.
for manifest, ecosystem, wanted, extra in (
    ("package-lock.json", "npm", npm_answer, ("a", "9.9.9")),
    ("uv.lock", "PyPI", uv_answer, ("local-root", "0.1.0")),
):
    candidates = sorted(wanted | {extra})
    counts = 0
    for width in range(len(candidates) + 1):
        for collection in combinations(candidates, width):
            for code, vulnerability in product((0, 1, 2), (False, True)):
                entries = [{"package": {"name": name, "version": version, "ecosystem": ecosystem}}
                           for name, version in collection]
                if entries and vulnerability:
                    entries[0]["vulnerabilities"] = [{"id": "TEST-ONLY-PRESENT"}]
                receipt = {"results": [{"source": {"path": "/locks/" + manifest}, "packages": entries}]}
                oracle = UNKNOWN
                if set(collection) == wanted:
                    if (code, vulnerability) == (0, False):
                        oracle = UNVERIFIED
                    if (code, vulnerability) == (1, True):
                        oracle = SCANNED
                assert classify(manifest, code, receipt, wanted) == oracle, (manifest, collection, code)
                counts += 1
    print(f"{manifest}: {counts} bounded complete/partial/foreign/empty receipt cases passed.")

invalid_locks = (
    ("uv.lock", b''),
    ("uv.lock", uv_raw.replace(b'https://pypi.org/simple', b'https://private.invalid/simple')),
    ("uv.lock", uv_raw.replace(b'{ editable = "." }', b'{ git = "https://example.invalid/local" }')),
    ("uv.lock", uv_raw.split(b'name = "Fixture_Package"')[0].rsplit(b"[[package]]", 1)[0]),
    ("package-lock.json", npm_raw.replace(b'3, "packages"', b'2, "packages"')),
    ("package-lock.json", npm_raw.replace(b'https://registry.npmjs.org/a', b'https://example.invalid/a')),
    ("package-lock.json", npm_raw.replace(b'/a-1.0.0.tgz', b'/unrelated-1.0.0.tgz')),
    ("package-lock.json", b'{"lockfileVersion": 3, "packages": {"": {}}}'),
    ("package-lock.json", b'{"lockfileVersion": 3, "packages": {"": {}, "": {}}}'),
)
for manifest, invalid in invalid_locks:
    try:
        scanner_manifest(manifest, invalid)
    except ValueError:
        continue
    raise AssertionError(f"unsupported manifest survived: {manifest}")
print(f"Two manifest known answers and {len(invalid_locks)} malformed/unsupported controls passed.")
