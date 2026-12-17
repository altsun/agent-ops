"""Independent bounded contract check. No network, CLI or real repo scan."""
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from itertools import product
from report import classify, recent_database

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
