"""Independent bounded contract check. No network, CLI or real repo scan."""
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from itertools import product
from io import BytesIO
from zipfile import ZIP_STORED, ZipFile
from report import classify, database_accepted, recent_database

SCANNED, CLEAN, UNKNOWN = "FINDINGS", "NO KNOWN FINDINGS", "NOT SCANNED"
# The only two business-success outcomes, stated independently as fixtures.
EXPECTED = {
    (0, True, True, True, True, False): CLEAN,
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
    assert classify("package-lock.json", code, report) == expected, case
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
assert classify("uv.lock", 0, positive) == CLEAN
warning = deepcopy(positive)
warning["errors"] = ["partial-scan"]
assert classify("uv.lock", 0, warning) == UNKNOWN
assert classify("api/uv.lock", 0, positive) == UNKNOWN
cases += 3
print(f"{cases} bounded policy cases passed (synthetic receipts and dates).")

# Independent gate oracle: exactly the fresh, nonempty, intact case is accepted.
def test_archive(content):
    out = BytesIO()
    with ZipFile(out, "w", compression=ZIP_STORED) as archive:
        if content:
            archive.writestr("fixture.json", content)
    return out.getvalue()


plain = b'{"fixture": "ordinary synthetic content"}'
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
    assert database_accepted(stamp(0 if date == "fresh" else 8), now, data) is (
        (date, archive) in expected_db
    ), (date, archive)
assert recent_database(stamp(0), now)  # The old gate alone accepted the damaged case.
assert not database_accepted(stamp(0), now, BytesIO(valid_zip), max_members=0)
assert not database_accepted(stamp(0), now, BytesIO(valid_zip), max_size=len(plain) - 1)
print("10 synthetic archive/freshness cases passed.")
