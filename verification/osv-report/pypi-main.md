# PyPI advisory report on main

**Risk L3 (coverage integrity).** The path-filtered main-only workflow scans the
official registry pins in the committed `uv.lock`, including each marker-specific
version. It does not scan the editable local package, installed environments,
or npm. The existing npm main report and manual two-lock report keep their
prior verdicts, credentials and permissions.

The same pinned OSV container runs offline with read-only mounts. The runner
seals and fingerprints the original lock, the scanner's projected registry
inventory, and the official PyPI advisory snapshot. The independent verifier
checks that the projection exactly matches the original registry inventory,
metadata is fresh, scanner diagnostics are empty, and that exact
(ecosystem, normalized package, locked version, advisory ID) tuples agree.
Observed findings remain visible if independent evidence is incomplete;
incomplete or unsupported evidence exits nonzero rather than showing a pass.

The verifier uses the [PyPA PEP 440 comparator](https://packaging.pypa.io/en/latest/version.html)
from the exact `packaging==26.3` wheel originally pinned in the repository's
UV lock, using its fixed URL, size and SHA-256. It imports directly from
that verified wheel in isolated Python, not via pip install or dependency
resolution. Apart from the pinned OSV image and official public advisory
ZIP, this fixed public wheel is the only network input. No repository
inventory is posted to a service.

The independent predicate handles explicit PEP 440 versions and ordered
`ECOSYSTEM` intervals (`introduced` through exclusive `fixed` or inclusive
`last_affected`) in the [OSV schema](https://ossf.github.io/osv-schema/).
Unsupported relevant GIT/SEMVER/limit ranges, opaque legacy versions,
wildcards, or conflicting package identity cause an incomplete verdict.
An unresolved entry can coexist with known positive matches; it is
never ignored for a zero-finding verdict. Package-less Git ranges are
not mapped speculatively to registry artifacts. This verifies coverage only
for the given archive, not upstream advisory completeness, applicability to
a deployed environment, or the absence of vulnerabilities.

## Reproduce

```sh
uv sync --locked
uv run --locked --no-sync python -B verification/osv-report/check-pypi-coverage.py
bash -n scripts/report-osv.sh
```

The rerunnable policy checks enumerate 2,760 event/repository/ref/path cases for
exact main, one lane, read-only permissions and pre-checkout guard; they also
execute the real Bash guard across 63 contexts and reject eight mutated
policies. A separately specified literal version-rank oracle checks 1,536
bounded PEP 440 membership states including exclusive/inclusive edges, plus
equivalent prerelease/post-release spellings. Known positive/empty receipts
and controls for missing or wrong advisory tuples, stale metadata, closed
archive inputs, unsupported relevant data and changed projections are included.

To exercise the actual Bash runner plus isolated verifier against inert
synthetic Git, download, and Docker adapters, provide a local copy of the
exact wheel (`d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c`):

```sh
OSV_PINNED_TEST_WHEEL=/path/to/packaging-26.3-py3-none-any.whl \
  uv run --locked --no-sync python -B verification/osv-report/check-pypi-coverage.py
```

GitHub's path-diff limits and scheduling are not modeled; a missed report can
still be investigated through the existing manual workflow. Local tests use
synthetic advisories, not a live hosted scan or production environment. The
first actual default-branch report must be checked and reported separately.
