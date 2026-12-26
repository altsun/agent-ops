# GHSA package-version corroboration (offline sidecar)

## Scope and risk

L3: interpretation of supplemental security evidence. This adapter independently
checks reviewed package-version ranges from a preacquired GitHub Advisory
Database record. It has no network client, workflow integration, publishing
authority or merge-gate output. It does not establish equivalence to an OSV
Git range, artifact build provenance, or an existing mandatory scanner. It
must not be connected in place of an enforced check.

The caller must obtain a reviewed, bounded acquisition receipt through an
independent trusted route and bind the exact original lock digest, OSV archive
digest, public GHSA/CVE alias pair, normalized package name, locked version,
receipt digest and retrieval time. A digest only binds bytes, not authenticity.
The fixture models that trust boundary; this adapter does not authenticate
the registry, certificate, transport or caller.

Two outputs remain independent: a supported GitHub package-version result
(MATCH, NO_MATCH, or UNVERIFIED), and the original finding/provenance-gap bits.
A favorable result does not clear either bit. An unknown source, missing or
stale receipt, wrong advisory/package, incomplete/malformed range, withdrawn
record, wrong bound lock/archive or contradictory alias remains UNVERIFIED.
No raw advisory descriptions or finding details are emitted by the library.

Use the project's pinned PEP 440 comparator from the existing OSV provenance
verification. The supported profile uses comma-delimited standard comparison
operators, multiple applicable rows as a union, and explicit version literals.
Unsupported syntax intentionally fails closed. Metadata merely describes
version ranges; it cannot authenticate an artifact-to-Git build mapping.

## Verification

```sh
python3 check.py
python3 -O check.py
python3 check_mutations.py
```

Bounded oracle: five stable release ranks and ten independent Boolean dimensions
(identity, reviewed status, withdrawal, package, raw digest, lock identity,
archive identity, freshness, prior finding, provenance gap). Valid metadata
requires eight independent admission conditions; the range predicate is
(1 \le v < 3). Of 5 * 2^10 = 5120 states, 5100 are unverified, eight
are matches, and twelve are no-match results. The two original evidence bits
must remain unchanged in all states. Positive/no-match witnesses prove
non-vacuity. Eight malformed-metadata controls test unsupported versions,
duplicate keys, missing withdrawal state, alias conflicts and chronology.
Eight deliberate mutations test actual implementation behavior; a crash or
unrelated exception is not an accepted detection.

Local Linux Python 3.12.16/packaging 26.4: normal and optimized model passed,
eight targeted semantic mutants rejected. The mutation runner launches only
known local synthetic source variants, with an explicit isolated interpreter,
no shell, bounded time, closed stdin, minimal environment, and no raw child
stderr output. This is not a sandbox for untrusted source.

Native Linux/WSL Python 3.15.3 with the existing verified pinned packaging 26.3
wheel: the same fixture model passed. A separate read-only public metadata
replay returned ten corroborated version NO_MATCH results on the ten identified
entries; all ten original Git provenance gaps remained true. The acquisition
receipt and raw public records are retained outside this PR for inspection;
no live data is embedded in this public synthetic fixture.

See verification.txt for recorded output. No scanner or repository policy was
changed, no CI workflow was enabled, and no result authorizes release or merge.

References: [GitHub security advisories REST API](https://docs.github.com/en/rest/security-advisories/global-advisories),
[PyPI Integrity API](https://docs.pypi.org/api/integrity/).
