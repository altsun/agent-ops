"""Finite known-answer controls. Uses the locked project's packaging comparator."""
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from packaging.specifiers import SpecifierSet
from packaging.version import Version
from ghsa_sidecar import ReviewedInput, evaluate

NOW = int(datetime(2026, 1, 2, tzinfo=timezone.utc).timestamp())
GHSA = "GHSA-aaaa-bbbb-cccc"
CVE = "CVE-2026-999999"
LOCK, ARCHIVE = "a" * 64, "b" * 64


def fixture(version, exact_id=True, reviewed=True, withdrawn=False, proper_package=True):
    doc = {
        "ghsa_id": GHSA if exact_id else "GHSA-dddd-eeee-ffff",
        "identifiers": [{"type": "GHSA", "value": GHSA}, {"type": "CVE", "value": CVE}],
        "github_reviewed_at": "2025-12-30T00:00:00+00:00" if reviewed else None,
        "updated_at": "2025-12-30T01:00:00+00:00",
        "withdrawn_at": "2025-12-30T02:00:00+00:00" if withdrawn else None,
        "vulnerabilities": [{"package": {"ecosystem": "pip", "name": "synthetic-fixture" if proper_package else "other"},
                             "vulnerable_version_range": ">= 1.0, < 3.0"}],
    }
    raw = json.dumps(doc).encode()
    binding = ReviewedInput(LOCK, ARCHIVE, sha256(raw).hexdigest(), GHSA, CVE,
                            "synthetic-fixture", version, NOW - 60)
    return raw, binding


def require(got, expected, label):
    if got != expected:
        raise RuntimeError(f"{label}: unexpected result")


def main():
    states = 0
    counts = {"UNVERIFIED": 0, "GHSA_VERSION_MATCH": 0, "GHSA_VERSION_NO_MATCH": 0}
    for version, exact_id, reviewed, withdrawn, proper_package, good_digest, good_lock, good_archive, fresh, finding, gap in product(
        range(5), *[(False, True)] * 10
    ):
        raw, binding = fixture(f"{version}.0", exact_id, reviewed, withdrawn, proper_package)
        binding = replace(binding, raw_sha256=binding.raw_sha256 if good_digest else "c"*64,
                          retrieved_at=binding.retrieved_at if fresh else NOW-86401)
        out = evaluate(raw, binding, LOCK if good_lock else "d"*64,
                       ARCHIVE if good_archive else "e"*64, NOW, Version, SpecifierSet,
                       prior_finding=finding, original_provenance_gap=gap)
        # Oracle: direct boolean admission and integer interval arithmetic.
        trusted = all((exact_id, reviewed, not withdrawn, proper_package, good_digest,
                       good_lock, good_archive, fresh))
        expected_match = 1 <= version < 3 if trusted else None
        expected_status = ("UNVERIFIED" if not trusted else
                           "GHSA_VERSION_MATCH" if expected_match else "GHSA_VERSION_NO_MATCH")
        require((out.supplemental_status, out.observed_match, out.prior_finding,
                 out.original_provenance_gap),
                (expected_status, expected_match, finding, gap), "bounded oracle")
        counts[expected_status] += 1
        states += 1
    require(counts, {"UNVERIFIED": 5100, "GHSA_VERSION_MATCH": 8,
                     "GHSA_VERSION_NO_MATCH": 12}, "cardinality oracle")
    raw, binding = fixture("3.0")
    # A favorable GHSA range must not erase a historical finding or gap.
    out = evaluate(raw, binding, LOCK, ARCHIVE, NOW, Version, SpecifierSet,
                   prior_finding=True, original_provenance_gap=True)
    require((out.supplemental_status, out.prior_finding, out.original_provenance_gap),
            ("GHSA_VERSION_NO_MATCH", True, True), "no-match cannot clear existing evidence")
    invalid = [
        raw.replace(b'">= 1.0, < 3.0"', b'"~= 1.0"'),
        raw.replace(b'">= 1.0, < 3.0"', b'"<= 3.*"'),
        raw.replace(b'">= 1.0, < 3.0"', b'null'),
        raw.replace(b'"withdrawn_at": null', b'"withdrawn_at": null, "withdrawn_at": null'),
        raw.replace(b'"CVE", "value": "CVE-2026-999999"', b'"CVE", "value": "CVE-2026-999998"'),
        raw.replace(b'2025-12-30T01:00:00+00:00', b'2026-01-03T01:00:00+00:00'),
        raw.replace(b'"withdrawn_at": null, ', b''),
        raw.replace(b'"CVE", "value": "CVE-2026-999999"}]', b'"CVE", "value": "CVE-2026-999999"}, {"type": "CVE", "value": "CVE-2026-999998"}]'),
    ]
    for item in invalid:
        require(item != raw, True, "nonvacuous mutation input")
        adjusted = replace(binding, raw_sha256=sha256(item).hexdigest())
        out = evaluate(item, adjusted, LOCK, ARCHIVE, NOW, Version, SpecifierSet,
                       prior_finding=True, original_provenance_gap=True)
        require((out.supplemental_status, out.observed_match, out.prior_finding,
                 out.original_provenance_gap), ("UNVERIFIED", None, True, True), "invalid receipt")
    print(states, "bounded states:", counts)
    print("8 invalid metadata controls and prior-finding/gap preservation witness PASS")
    print("Supplemental evidence only; no Git-range provenance or gate authority")


if __name__ == "__main__":
    main()
