# OSV dependency reports (advisory)

Risk: L3 for reporting integrity. This checks only official npm registry package
and version pairs from the tracked root `package-lock.json` (v3) and official
PyPI registry package and version pairs from `uv.lock` (v1), against fresh
public OSV advisory ZIPs. npm scanner input is unchanged. The UV scanner input
is a temporary projection of exactly those pins (including all marker-specific
versions); the local editable/virtual root is explicitly not a PyPI package.
Other sources and unsupported manifest shapes cause **NOT SCANNED**, not silent
exclusions. The tracked lockfiles are not modified.

Run **Actions → OSV dependency report (advisory) → Run workflow** on `main`
only. Snyk, required status checks and deployment are unchanged. No SARIF,
external credentials, artifact upload or package installation.
The scanner container runs offline after fetching only the pinned image and
public advisory data. A published timestamp no older than seven days and a
readable, bounded ZIP with valid member CRCs are required. Each advisory must
also be valid UTF-8 JSON with a nonempty ID and a timezone-aware modification
timestamp and structurally valid affected entries. The archive needs at least
one non-withdrawn record with an affected package in its downloaded ecosystem
and a version or non-GIT range. npm explicit versions must match the lock
guard's version grammar after removing at most one lowercase `v`; opaque
historical values remain in the archive but cannot establish evidence alone.
This does not validate npm range semantics or prove any match to a locked pair.
Mixed ecosystem records are allowed; foreign,
identity-only, and withdrawn entries do not establish usable coverage. This
addresses the pinned loader silently skipping malformed JSON. CRC and the envelope check do
not prove authenticity, full OSV schema validity or advisory completeness.

- **NO MATCHES (ADVISORY MATCH COVERAGE UNVERIFIED)** means the receipt
  contained the exact locked inventory but the pinned scanner reported no
  matches. This deliberately exits nonzero: package extraction completeness
  is not advisory decode or matching completeness.
- **FINDINGS** also requires complete inventory coverage. Reported findings
  remain advisory, not a comprehensive list. No raw receipt or database
  snapshot is saved.
- **NOT SCANNED** includes unreadable/empty/partial/foreign inventories, scanner
  errors or stale data. It also exits nonzero without changing any merge gate.
  No package names or raw diagnostics are reported.

The [pinned matcher](https://github.com/google/osv-scalibr/blob/5246807f6ff8/enricher/vulnmatch/osvlocal/internal/vulns/vulnerability.go#L122-L135)
compares explicit version strings literally apart from a lowercase `v` prefix;
range matching is separate. A historical PyPI spelling such as `1.0-7` can be
valid in an archive yet not match the literal pin `1.0.post7`. The envelope
checks allow historical records but do not claim scanner equivalence or
rewrite public advisory data.

```sh
bash -n scripts/report-osv.sh
python3 verification/osv-report/check.py
```

The bounded verifier compares synthetic receipts to independent labels for the
literal known inventories: all subsets/supersets over fixture keys, including
one unknown key and alternate version, across supported and unsupported exit
statuses. In the legacy manual lane, a zero-match scanner receipt alone is not enough;
only reported findings can exit successfully. Independent
manifest fixtures cover npm aliases, scope, nested versions, exact bytes, and
UV normalization, multiple versions and editable-root exclusion. Negative
controls cover partial, foreign, empty and malformed evidence, registry and
artifact mismatch, unknown sources, and stale, corrupt or CRC-valid malformed
archives. The archive controls also vary ecosystem, active status, and presence
of usable version information independently. This is a bounded property of the reporting gate, not proof of analyzer/parser internals,
resolution or runtime reachability, database completeness or availability.

## Automatic npm-only report on main

A push to the exact canonical `main` branch runs the existing pinned OSV image
against `package-lock.json` when that lockfile or a watched scanner input changes.
Unrelated pushes and PRs do not run the automatic report. Before checkout,
a case-sensitive shell guard checks the exact repository, ref and event, even
if the provider's job expression matches ignoring case. The automatic checkout
uses the triggering SHA, not the mutable branch ref. Python is printed as
**NOT SCANNED (automatic report covers npm only)**; the manual two-lock report
is unchanged. Separate concurrency groups preserve manual serialization and
keep an automatic push from displacing a manual run. The OSV report is not a
required check or a deployment signal.

The automatic npm report requires the same-run independent tuple comparison
to agree on exact locked identity, advisory applicability and receipt against
the same staged lockfile and database. It requires the existing inventory
verdict and engine exit to agree too. **NO KNOWN FINDINGS** is scoped only to
those npm identities and advisory snapshot; **FINDINGS** is advisory, not proof
of absence elsewhere. Incomplete or inconclusive evidence exits nonzero. If the
engine emitted findings but applicability coverage is unverified the job still
shows the advisory observation and exits nonzero. No scanner error or missing
coverage is converted into a passing check.

```sh
python3 verification/osv-report/check-main-policy.py
python3 verification/osv-report/check-image.py --workflow .github/workflows/ci.yml --runner scripts/report-osv.sh
```

The finite routing checker reads the checked-in advisory workflow and compares
every case in its event, repository, ref and changed-path domain with an
independent literal authorization oracle. It exercises 6,030 combinations,
executes the extracted Bash guard with 94 synthetic contexts, and rejects
18 deliberately widened or altered policies, including changed case, a wrong
event, an early checkout and a mutable checkout ref. CI's ordinary Linux
client runs the bounded routing check before any reliance on the automatic
report. The runner verifier executes the actual Bash entry point with inert
Git, download and Docker tools, checking both report modes, observed fetches
and manifest reads, and negative evidence controls. These models verify
selected event cases and tested runner behavior, not GitHub delivery or the
database's current completeness. GitHub's own changed-path limits can skip a
matching file in a very large push, or admit a push whose diff cannot be
computed; the manual workflow remains available to reconcile a missed report.
The fixture does not write real lockfiles, fetch a live database, run Docker,
or deploy.
