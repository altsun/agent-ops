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
Both the declared name and a bounded explicit PyPI package URL are checked
for lock relevance before an advisory can be ignored. A supported locator
uses the unversioned PyPI form and normalized ASCII package name from the
[PyPI Package URL definition](https://github.com/package-url/purl-spec/blob/main/types/pypi-definition.json).
An invalid version, qualifier or subpath does not erase its name hint.
An explicitly typed PyPI locator that cannot yield a bounded name stays
unresolved; a pair of known out-of-lock names does not affect coverage.
Type classification strips leading/trailing whitespace before checking the
512-character locator cap, so overlong padding cannot hide an explicit
PyPI type. The decoded input is already capped by the 16 MiB advisory
entry limit. Classification is linear in the field length; name parsing
and decoding remain subject to the original locator cap. An oversized
locator of another known type does not itself implicate a PyPI pin. An
explicitly relevant PyPI locator on a foreign ecosystem record is treated
as conflicting evidence, not as a PyPI finding or eligible omission.
An unresolved entry can coexist with known positive matches; it is
never ignored for a zero-finding verdict. Package-less Git ranges are
not mapped speculatively to registry artifacts. This verifies coverage only
for the given archive, not upstream advisory completeness, applicability to
a deployed environment, or the absence of vulnerabilities.

The PyPI verifier logs a fixed line of aggregate diagnostics whenever it
verifies an intact archive and receipt, including when all counts are zero.
The ten categories cover wildcard/opaque/conflicting identity, GIT/SEMVER/
limit/timeline/range-version handling, explicit-version format and absent
selectors. These count distinct advisory records per category, not affected
entries, packages or raw advisory IDs. A record can contribute to multiple
categories, but the same category across its affected entries counts only
once. The existing `unresolved` total still counts unresolved affected entries.
An explicit null, non-string, blank or unparseable locator is opaque,
as is a same-name locator with an unsupported selector. A missing locator
is not evidence of a problem. Conflict requires a different bounded PyPI
name or a bounded, syntactically identifiable incompatible package type.
A generic locator does not identify an incompatible ecosystem by itself.
This conservative classification is diagnostic only; it does not accept
unsupported locators or change the independent matching rules. The diagnostic includes no advisory IDs,
package names, versions, exception text or other input-derived strings.
Archive/receipt integrity checks, tuple matching, exit status and coverage
claims are unchanged; seeing zero matches or a nonzero reason count does not
imply a clean scan.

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
Twenty-seven independently labelled identity controls include name/PURL
conflicts in both directions, normalized names, encoded characters,
malformed/oversized locators, foreign ecosystem conflicts and unrelated
packages. A separate positive scanner match plus three deliberate mutations
(early name-only filtering, early ecosystem-only filtering, and slicing
before recognizing a padded type) verify the guard against false agreement.
Every diagnostic category has a literal known answer independent of the
verifier. Multi-entry and multi-record fixtures verify category deduplication
per advisory, same-name unsupported selectors remain opaque, and receipt and
verdict stay unchanged with diagnostics enabled or disabled. Known positive
tuples are retained in an incomplete scan. The synthetic shell runner also
verifies exit 2 and its exact aggregate reason without exposing input
markers. A 72-case literal archive matrix varies locator shape and declared
package name or ecosystem independently, including explicit null/malformed
values, bounded foreign types, known match controls, and absent locators.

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

## Stable PyPI status receipt (L3)

The automatic PyPI-only path emits one `uv.lock status: <STATE>;
observed_findings=<yes|no|unknown>` line in addition to the legacy messages.
Workflow routing, advisory-only behavior, and legacy exit codes do not change.
Consumers must treat a missing, malformed or repeated status line as unverified.

| State | Evidence |
| --- | --- |
| MATCH | Usable findings receipt, complete independent tuple agreement for the exact snapshot. |
| VERIFIED_NO_MATCH | Usable zero-findings receipt, complete independent tuple agreement for the exact snapshot. Not a claim beyond that snapshot or inventory. |
| UNVERIFIED | Missing manifest/database evidence, or independent verification incomplete. A valid observed hit is retained separately. |
| SCANNER_ERROR | Failed scanner startup/execution, unusable/inconsistent receipt, or unexpected terminal state. Findings remain unknown. |

Verification: `bash -n scripts/report-osv.sh` and
`OSV_PINNED_TEST_WHEEL=/path/to/packaging-26.3-py3-none-any.whl python3 -B verification/osv-report/check-pypi-coverage.py`.
The independent model treats the five specified terminal tuples as a relation;
all others must be scanner errors. It checks the 48-state product of scanner
validity, agreement and observed-findings labels, including invalid labels.
Witnesses reach all outcomes; five targeted mutants catch conflated states and
dropped observed hits. Ten synthetic entrypoint cases substitute isolated
Git/download/Docker adapters, preserving the existing fail-closed exit mutation.
This bounds status selection and its integration, not all Bash/OSV behavior,
publisher trust, Git ancestry, or historic snapshot reproduction.
