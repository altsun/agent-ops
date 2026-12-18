# Offline npm snapshot coverage companion

Property: for exact npm registry pins and attested ZIP bytes, independently
compute the set of `(ecosystem, name, version, advisory ID)` tuples within the
supported format. A provided OSV JSON must identify the correct lock path and
match both the exact package inventory and the expected tuples. It must also
have scanner exit 0 for an empty tuple list or 1 for a nonempty one. A zero
scanner finding receipt hiding an expected match is rejected even if its exact
package inventory passes; equal counts with a swapped advisory ID are rejected.

Run from the repository root (Python 3.11+ standard library only):

```sh
PYTHONDONTWRITEBYTECODE=1 python3 verification/osv-report/test-npm-coverage.py
python3 verification/osv-report/npm-coverage.py \
  --lock package-lock.json --archive /path/to/npm/all.zip \
  --archive-sha256 independently-attested-zip-sha256 \
  --receipt /path/to/same-run.json --engine-exit 0
```

Omit both receipt and exit together for inventory-only research. Exit 2 means
not compared, unsupported, invalid, or mismatched; inspect the JSON state.
Exit 0 means **tuple agreement for the supplied snapshot and receipt only**.
A correct nonempty finding set can also agree. No outcome means clean.
The companion does not authenticate a caller-supplied receipt or contact a
network, run Docker/OSV, mutate a dependency, or change production labels.

## Oracle, controls and evidence

- A set-slicing reference enumerates 1,512 bounded interval/list-membership
  states (six ordered releases, fixed versus last-affected, every singleton
  explicit list or no explicit list). The oracle never calls the comparator.
- Independently stated endpoint and prerelease witnesses cover inclusive/
  exclusive endpoints, below range, minimum sentinel, numeric prereleases
  and a malformed interval. Synthetic fixture identifiers are made up.
- Negative controls cover a false-clean full inventory, same count but wrong
  advisory ID/alias, partial inventory, null source, inconsistent status,
  opaque or missing relevant applicability, case-fold-only identity,
  non-semver relevant range, duplicate JSON keys, duplicate advisory IDs, empty
  corpus, a wrong digest, and no scanner receipt. Withdrawn/foreign/unlocked
  advisories are separately excluded in the test's literal expected set.
- Frozen npm snapshot SHA256
  `e645798f0b91db0568982d05ef7d1d165c0441cebba88cb086eb15fb7ea2584b`
  with package-lock Git blob `c84e2a1dc00a2bb903c9fffddb9684370d53aa50`
  (unchanged at Agent Ops main `a65d0e80d38da5bb6f57676f9146d21af9699202`):
  234,545 archive records, 137 exact pairs / 136 distinct names, 75 relevant
  active IDs, 229 comparisons, 2 distinct relevant withdrawn IDs, 0 expected
  tuples and 0 unsupported entries. A separate local npm semver 7.8.6
  comparison corroborated that count. No real scanner receipt from these bytes
  was available; comparison correctly returned 2 / NOT RUN.

## Limits and production evidence still needed

This is a bounded check for exact, case-sensitive npm package identities,
not a complete OSV specification implementation or proof of extraction or
engine advisory decoding in general. Strict SemVer without build metadata is
supported, either literal explicit entries or one introduced/fixed or
introduced/last-affected interval per range. Unsupported relevant evidence
fails closed rather than normalizing it. We do not infer package identities
from GIT-only/repository paths or expand aliases, apply PyPI rules, assert
publisher completeness/freshness, or assume incidental file reordering or
mutation attacks are covered. The archive is read from the same open file
used for hashing; the caller must ensure its copy cannot change mid-run.
Only advisory IDs (not untrusted advisory prose) form the tuple identity.

A later integration must deliberately bind both tools to the **same** frozen
npm ZIP and exported lock bytes: hash an independently attested download,
verify it and retain it in a write-protected staged directory, mount a
read-only copy of those exact bytes into the pinned offline scanner and
consume its JSON, error channel and exit directly in the same isolated run.
Record repo commit, lock/blob SHA256, ZIP SHA256/freshness and immutable image
digest with the resulting counts (do not upload raw advisory/receipt contents
unless independently authorized). A separate coverage decision is needed for
PyPI and for aliases/GIT or other formats if applicable.

## Manual-report integration (local candidate)

The production workflow definition and its main-only guard are unchanged.
After the existing successful freshness gate the runner validates the npm
export still equals the tracked npm bytes, seals that config/lock/ZIP in
private scratch and fingerprints the two input artifacts before the existing
networkless image invocation. Read-only mounts and a pinned digest still
apply. Immediately afterwards the companion rechecks lock/archive digests,
freshness, stderr and scanner status, and compares the captured stdout file.
This is runner-local provenance, not a publisher-signed ZIP or proof that
an untrusted host cannot rewrite files. Its 45-second, no-network check emits
only counts and full digests, never the archived records or captured scanner
JSON. All original report statuses and exit conditions, including the
qualified no-match state and PyPI behavior, are unchanged. No outputs are
persisted beyond ordinary safe console summary text.

Replay the joined routing proof using inert Git/curl/Docker adapters only:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 verification/osv-report/check-image.py --runner scripts/report-osv.sh
```

Expected: fixture proves three tuples against the exact seven pins and same
lock/ZIP/receipt digests used by the mocked process. Seven negative controls:
missing download, stale on arrival, stale before comparison, ZIP changed
between staging and verdict, scanner diagnostics, opaque relevant npm
version, and false-clean exact inventory. All eight preserve the original
report exit/state and PyPI lane. The existing #80 check re-verifies exact
Docker argv under three independent retained-pin override negatives;
the adapters never pull an image or call a scanner.
Actual immutable image + real same-run receipt and npm/PyPI current
production validation remain **not run** in this local candidate.


## CI admission regression

The existing same-repository PR image gate watches both the npm companion
and its transitive Python report validator (as well as the original runner,
image verifier and workflow paths). No new workflow, job or trigger is added.
Ordinary Linux client CI executes the standalone npm suite; a test-only or
companion-note-only change need not pull the image.

Re-run the actual YAML shell path gate and the regular Linux check route
with inert commands (no Docker, network, or live advisory input):

```sh
PYTHONDONTWRITEBYTECODE=1 python3 verification/osv-report/check-image.py --workflow .github/workflows/ci.yml --runner scripts/report-osv.sh
```

Expected: six single-path opt-ins, five no-op diffs including empty,
and one missing-parent failure. Three executable counterexamples (remove
either watched runtime dependency, or accidentally watch unrelated source)
show the gate produces the wrong result if regressed. The same check verifies
syntax plus both legacy and companion standalone command routes; each of three
omission controls completes with precisely the corresponding check absent.
This is bounded to the listed paths and actual embedded shell snippets, not
a full model of GitHub Actions event scheduling.
