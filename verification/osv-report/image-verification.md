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
python3 check-image.py --image --receipt-dir ./container-receipts
```

The image path uses an immutable pinned image argument and `--pull=never`
with network off, no capabilities or credentials, read-only mounts and a
non-root UID. Exact GHCR container mode was not run locally because Docker is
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
  while holding the other dimension fixed, and 16/16 targeted mutants rejected
  (foreign/missing/duplicate package, missing/out-of-range/wrong advisory,
  wrong source, inconsistent process status). Each domain has a demonstrated
  positive case. This is a proof for the enumerated verifier domain, not a
  proof of the executable's implementation.
- Synthetic receipts, command output and SHA-256 checksums can be retained
  alongside this script; no repository source is part of these outputs.

This establishes minimum coverage for the stated fixtures on the matching
engine. It does not establish whole-database decoding, matching coverage for
an arbitrary locked package, vulnerability absence for Agent Ops, operational
freshness, or matching parity of the OCI wrapper before its own positive and
negative controls are run. The real main report's status remains unchanged.
