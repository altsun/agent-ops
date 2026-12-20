# Offline PyPI evidence adapter (L3, draft)

Stacked on #90. This is a second check of a previously authenticated bundle,
with no authority to set scanner coverage. No workflow, dispatch, new dependency,
registry request or production path. Original run 50589669380 remains INCOMPLETE.

## Trust boundary

A separate trusted reviewer must authenticate the exact archive and entry,
complete registry release and lock inventory, repository and complete Git
parent closure, build semantics and signer. Verify the certificate chain,
publisher identity, transparency evidence and time at signing independently
before pinning the leaf certificate and exact bundle bytes. Only then provide
Review out of band with the approved builder and build type, literal normalized
pin, archive digest, repository, certificate fingerprint, bundle digest and
verification timestamp. Never derive trust from a supplied bundle. No approved
production trust root or credential is shipped. The 24-hour review window is
an experimental maximum and does not replace archive freshness checks.

Call pypi_evidence.probe with the original uv.lock bytes, the prevalidated
affected entry, raw bundle bytes, Review, trusted UTC epoch seconds and the
existing_hit and other_gap booleans from independent checks. Pass None for a
missing review. The caller retains all scanner findings and the authoritative
coverage gap regardless of the shadow result. No CLI accepts untrusted paths.

Bundle fields are lock_sha256, archive_sha256, entry, registry (PyPI release
JSON), provenance (filename to PyPI Integrity response), and parents (full
commit ID to immediate parents in topological insertion order). Bound the
raw JSON at 8 MiB, inventory at 256 files and graph at 1024 nodes with up
to 16 parents each. The shared closure algorithm uses quadratic space in
the worst case. The lock and entry are already guarded by the caller.

The restricted profile requires a source archive and wheels, exact filename
and digest equality across lock and registry, one attestation per file,
one independently pinned P-256 leaf across files, DSSE signature verification,
one exact in-toto subject and SLSA v1 build statement with a single source
dependency. Only allow build types for which this dependency is the source
and whose remaining parameters have been independently reviewed. Require
literal repository identity and unanimous full Git revision. Missing inputs,
multiple candidates, publish-only evidence, unsupported ranges and disagreement
leave a gap. All nonempty explicit version lists conservatively retain a gap.
A certificate fingerprint check alone cannot validate publisher authority.
This adapter does not verify Fulcio chains, Rekor proofs or provenance freshness
by itself. Do not connect it to a reporting gate.

## Formal scope and reproducibility

For locked file set F, registry R and provenance P, passing requires
F = R = P, valid bindings for every f in F and a singleton revision set.
Any missing file violates set equality. A missing registry file fails the
length or dictionary check. A missing provenance file fails key equality.
A conflicting revision violates singleton cardinality. In each case the
shadow result preserves the original hit and sets the gap. Otherwise
membership uses the restricted ancestry relation in git-probe.md. A
preexisting gap is absorbing. The independent oracle labels only the middle
of three linear commits affected. It exhausts all 16 availability masks for
two files across two channels, three revisions and both prior bits, giving
192 states. Complete, partial, affected, fixed and unknown cases are reachable.
This proof covers that model under trusted inputs. It cannot verify upstream
claims or prove the parser correct on arbitrary data.

Run locally from verification/osv-report with Python 3.12 and cryptography
available. All five commands exited 0 on the tested overlay.

    python -B check-pypi-evidence.py
    python -B check-evidence-mutations.py
    python -B check-git-probe.py
    python -B check-probe-mutations.py
    python -B check-pypi-coverage.py

The new tests use an ephemeral self-signed fixture, synthetic transparency
placeholder and literal DSSE framing. Six mutations rejected, zero survivors.
Existing graph model passed 4096 states and five mutations. The real lock
smoke test binds both packaging 26.3 filenames and SHA-256 values at #90.
Update these known answers explicitly on lock changes. No inference that
this package was in the unresolved set. Local cryptography 50.0.0 and
packaging 26.4 differ from the lock. The baseline suite passed six and
skipped the exact 26.3 wheel runner. Original archive replay, real authenticated
build provenance, locked-environment acceptance and throughput remain untested.

References: [PEP 740](https://peps.python.org/pep-0740/),
[Integrity API](https://docs.pypi.org/api/integrity/),
[SLSA provenance](https://slsa.dev/spec/v1.1/provenance).
