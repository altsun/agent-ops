# Agent Ops OSV minimum advisory-matching verification (L3)

Scope: the matching interface in altsun/agent-ops main
`8afce3b7cdc3c2e41379ba78233a6a59ad6f1728`, using only generated synthetic
lockfiles and offline advisory ZIPs. No advisory is real, and no GitHub
repository, CI, production service or live advisory feed was contacted by the
scanner. This is not permission to change report labels or enable a scanner.

## Replay

The official Linux amd64 release asset is
<https://github.com/google/osv-scanner/releases/download/v2.8.0/osv-scanner_linux_amd64>.
GitHub's release asset metadata publishes SHA-256
`8ef2f8645e489d8801cfa658c6e7baca2a51e8972170a09e80bedd4ccb768494`. The
harness checks that digest and runs the binary with Linux user/network
namespaces disjoint from the host and with a scratch HOME. Its Go build
metadata identifies OSV Scanner v2.8.0 at
`5c1b03db0f3b2748c69987dccbe5b360ed0135f7` and OSV-SCALIBR
`v0.5.5-0.20261215123619-5246807f6ff8`; the CLI banner's informational
SCALIBR string is 0.5.4. This is the release executable, not an assertion
that it is byte-identical to the container image.

```sh
python3 check-image.py                              # bounded model and controls only
python3 check-image.py --binary /path/to/osv-scanner_linux_amd64 --receipt-dir ./receipts
# Where the exact repository-pinned linux/amd64 Docker image has already been pulled:
(umask 077; python3 check-image.py --image --receipt-dir ./container-receipts)
# From the repository root, also exercise the actual workflow diff step:
python3 verification/osv-report/check-image.py --workflow .github/workflows/ci.yml
```

The image path uses an immutable pinned image argument and `--pull=never`
with network off, no capabilities or credentials, read-only mounts and UID
65534. The two generated bind trees normalize to `0755` directories and
`0644` files even under `umask 077`; the host scratch root and synthetic HOME
stay `0700`. A local mode control restores the original cache-only
normalization and proves all three lock/config paths then lack read access
for a different UID. Kernel read access by UID 65534 under `umask 077` is
exercised by the scoped image job. Exact GHCR container mode was not run locally because Docker is
not installed and the public GHCR manifest probe timed out. The release
binary case ran as the current worker UID mapped inside a user namespace.

## Oracle and observed evidence

The hand-authored expected inventory and exact advisory identity tuples are
in the script, independent of the scanner's algorithm and checked separately
from exit status. Known-answer inputs cover literal explicit versions in both
ecosystems, npm's lowercase-v tolerance, npm SEMVER and PyPI ECOSYSTEM start,
interior and exclusive-fixed boundaries, PyPI inclusive last_affected and a
prerelease, withdrawn and unrelated-ecosystem negatives, and multiple locked
versions of the same package. A separate negative case records the pinned
implementation's expected inability to match an explicit PyPI `1.0-7`
entry to the literal `1.0.post7` lock version. The [pinned comparison](https://github.com/google/osv-scalibr/blob/5246807f6ff8/enricher/vulnmatch/osvlocal/internal/vulns/vulnerability.go#L122-L135)
uses raw strings except for one lowercase-v prefix; the synthetic results do
not imply broader Python version normalization.

- Actual release: npm 7 exact inventory tuples, 3 exact match tuples.
- Actual release: PyPI 12 exact inventory tuples, 5 exact match tuples.
- Both actual processes returned 1 (findings) and empty stderr.
- Independent bounded verifier: all 4,224 inventory subsets and 40 expected
  advisory subsets across the two fixtures, with only each full set accepted
  while holding the other dimension fixed, and 18/18 targeted mutants rejected
  (foreign/missing/duplicate package, missing/out-of-range/wrong advisory,
  wrong or null source, inconsistent process status). Each domain has a demonstrated
  positive case. This is a proof for the enumerated verifier domain, not a
  proof of the executable's implementation.
- Synthetic receipts, command output and SHA-256 checksums can be retained
  alongside this script; no repository source is part of these outputs.

This establishes minimum coverage for the stated fixtures on the matching
engine. It does not establish whole-database decoding, matching coverage for
an arbitrary locked package, vulnerability absence for Agent Ops, operational
freshness, or matching parity of the OCI wrapper before its own positive and
negative controls are run. The real main report's status remains unchanged.

The same-repository PR-only job opts in for CI workflow changes, production
runner changes or two fixture files; unrelated diffs and non-PR runs do not
pull the image. A synthetic Git repository exercises the actual diff script
on four qualifying paths, two unrelated paths, an empty change, and a
missing-parent failure. The job's non-PR/fork guards are unchanged.

Besides checking the pin assignment, the verifier executes the checked-in
production shell runner with a sterile PATH and inert Git, curl, timeout and
Docker adapters. The real report parser uses generated locks and database
ZIPs, and the Docker spy returns synthetic known-answer results and records
the actual argument vectors. Run from repository root:

```sh
python3 verification/osv-report/check-image.py --runner scripts/report-osv.sh
```

Require the exact digest on the unique pull and both scans, plus the expected
in-scope lockfile arguments and offline/read-only flags. Three negative
controls retain the expected shell assignment while overriding only the pull,
only the npm scan, or only the PyPI scan; each rejected for the changed image
argument after otherwise successful synthetic execution. This is evidence for
these real shell paths under the supplied inputs. Fake Docker does not prove
image execution, coverage with arbitrary runner edits, the freshness or
matching completeness of real DBs, or live scanner success. The image job
separately runs the real immutable GHCR container with synthetic fixtures.
