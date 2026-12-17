# Manual OSV dependency report (pilot)

Risk: L3 for reporting integrity. This checks only Agent Ops' tracked root
`uv.lock` and `package-lock.json`, against fresh official PyPI and npm advisory
ZIPs. Run **Actions → OSV dependency report (advisory) → Run workflow** on
`main` only. Snyk, required status checks and deploy configuration are not
changed. No automatic scans, SARIF, external credentials, artifact upload or
package installation. The scanner container runs offline after fetching only
the pinned image and public advisory data. A published timestamp no older
than seven days and a readable, bounded ZIP with valid member CRCs are required.
CRC validates transfer integrity, not authenticity or advisory completeness.

- **NO KNOWN FINDINGS** means a valid completed receipt with detected packages
  and no recorded advisories, not that the repository is vulnerability-free.
- **FINDINGS** keeps the job advisory. The workflow does not retain the database
  snapshot or raw receipt. A private rerun from the same commit uses the data
  then available and is a new assessment, not an exact reproduction.
- **NOT SCANNED** means an operational/data failure, unreadable or empty
  results or stale database, never a clean result. An incomplete manual run
  returns nonzero without changing any merge gate.

```sh
bash -n scripts/report-osv.sh
python3 verification/osv-report/check.py
```

The bounded checks run against an independent outcome table and synthetic
dates, not the network, a scanner or the vulnerability database. Positive
witnesses accept both verified advisory presence and absence. Negative
witnesses reject empty inventory, alternate path/ecosystem, contradictory
exit status, malformed freshness evidence, and scanner failure. This does not
prove lockfile completeness, OSV parser correctness, public database
availability, cloud runner execution, or disclosure of missing vulnerabilities.

The archive check uses only synthetic ZIP files and checks the fresh/stale ×
valid/damaged combinations, missing and empty archives, and validation limits.
The damaged fixture keeps a readable archive directory; a freshness-only check
would accept it. Neither hosted downloads nor the real scanner are exercised.
