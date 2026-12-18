# Manual OSV dependency report (pilot)

Risk: L3 for reporting integrity. This checks only official npm registry package
and version pairs from the tracked root `package-lock.json` (v3) and official
PyPI registry package and version pairs from `uv.lock` (v1), against fresh
public OSV advisory ZIPs. npm scanner input is unchanged. The UV scanner input
is a temporary projection of exactly those pins (including all marker-specific
versions); the local editable/virtual root is explicitly not a PyPI package.
Other sources and unsupported manifest shapes cause **NOT SCANNED**, not silent
exclusions. The tracked lockfiles are not modified.

Run **Actions → OSV dependency report (advisory) → Run workflow** on `main`
only. Snyk, required status checks and deployment are unchanged. No automatic
scans, SARIF, external credentials, artifact upload or package installation.
The scanner container runs offline after fetching only the pinned image and
public advisory data. A published timestamp no older than seven days and a
readable, bounded ZIP with valid member CRCs are required. Each advisory must
also be valid UTF-8 JSON with a nonempty ID and a timezone-aware modification
timestamp; an archive containing no advisories is rejected. This addresses the
pinned loader silently skipping malformed JSON. CRC and the envelope check do
not prove authenticity, full OSV schema validity or advisory completeness.

- **NO KNOWN FINDINGS** requires complete exact coverage of distinct in-scope
  `(name, version)` pairs and no recorded advisories; it does not mean the
  repository is vulnerability-free.
- **FINDINGS** also requires complete coverage. Findings remain advisory. No
  database snapshot or raw receipt is saved; a later run is a new assessment.
- **NOT SCANNED** includes unreadable/empty/partial/foreign inventories, scanner
  errors or stale data. An incomplete manual run returns nonzero without
  changing any merge gate. No package names or raw diagnostics are reported.

```sh
bash -n scripts/report-osv.sh
python3 verification/osv-report/check.py
```

The bounded verifier compares synthetic receipts to independent labels for the
literal known inventories: all subsets/supersets over fixture keys, including
one unknown key and alternate version, across supported and unsupported exit
statuses. Complete clean and complete findings cases are reachable. Independent
manifest fixtures cover npm aliases, scope, nested versions, exact bytes, and
UV normalization, multiple versions and editable-root exclusion. Negative
controls cover partial, foreign, empty and malformed evidence, registry and
artifact mismatch, unknown sources, and stale, corrupt or CRC-valid malformed
archives. This is a bounded property of the reporting gate, not proof of analyzer/parser internals,
resolution or runtime reachability, database completeness or availability.
Standard Linux CI runs the synthetic and shell syntax checks only. The pinned
engine and real public database are not exercised automatically.
