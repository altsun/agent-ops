# Zizmor candidate metadata preview (#305A)

Risk L3 because incorrect provenance claims could later affect security
enrollment. This separate, inactive finite model is not a scanner, scanner
adapter, approval gate, or integration. It accepts only fictional metadata
strings and never outputs real authority. Actual enrollment is HOLD.

## Public candidate metadata (reviewed 2027-01-02)

Existing registry on main fa378c6240bd8dd8bc6d0d5e10e27e3c65c0effa:
`verification/security-scanner-registry/registry.v1.json`, Git blob
c6bfc9adba9e3d454c9653dd48d4fe92cf2241d7. Its zizmor row has unresolved
pins, Actions capability, JSON/SARIF output, required rules/no database,
candidate local/public-standard/private-included paths. This preview does
not change that registry or the existing evidence normalizer.

Candidate upstream stable immutable release v1.34.0, release ID 502865634,
published 2026-12-29T20:08:14Z; tag direct commit
f5ced1a65273421fd535a4d5ff03e963f16b0747, GitHub's commit verification
reported valid. MIT license blob 491f2b2c09f25968b9554948aa7f9b33708aa23a.
Release metadata for Linux x86_64 artifact 966938639, 10,230,636 bytes,
SHA256 00033f081cb32597a3b65c1eb127d463fa2ea3a568ff3f0c0a0b7eeb4c0fed50;
Windows x86_64 artifact 966938651, 9,261,953 bytes,
SHA256 c80588cb3a9e2babd751f8eb0af2952b1e678b663ad35b0e75a67042514b76ba.
Two attestation metadata entries per candidate were observed. These are
metadata, not verification of downloaded bytes, signer, or rule content.
No download, attestation verification, execution, scan or upload occurred.

References: [release](https://github.com/zizmorcore/zizmor/releases/tag/v1.34.0),
[installation](https://docs.zizmor.sh/installation/),
[usage](https://docs.zizmor.sh/usage/),
[Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage).
Public standard hosted runner eligibility does not establish private,
larger-runner or storage entitlement. Offline scanner coverage excludes
network-dependent audits. SARIF success exit alone cannot establish zero
findings. No-input and tool errors do not establish coverage.

## Bounded specification and verification

For each of two candidate platforms, a complete fictional record with
exact typed fields is consistent if and only if all independently chosen
12 binary intervention flags are zero; every other world must HOLD.
All outputs, including fictional consistency, carry NO_AUTHORITY. The
oracle is the independently labeled bitmask, rather than the modeled
comparison. Known-answer controls exercise extra/missing/type/asset and
scope fields. Mutate each of 12 actual predicates to omit one check; the
corresponding independently labeled contradiction must become consistent.
This demonstrates non-vacuity and sensitivity, not exhaustive unbounded
input behavior. Common assumptions: candidate public metadata is supplied
as literal observations, and the two platform keys are the modeled domain.
No actual signer, trusted receipt transport, rule content, inventory,
source scan, OS junction/symlink execution, privilege, entitlement, or
coverage is established. Those facts remain unknown and would require
separate evidence and owner approval; actual enrollment remains HOLD.
No workflow or operational gate changes, no scan or paid use.

Run this isolated stdlib-only model, with no input arguments:
```
python -I -B verification/zizmor-metadata-preview/check.py
python -I -B -O verification/zizmor-metadata-preview/check.py
```
Expected: 8,192 worlds, two fictional-consistent witnesses, FP/FN zero,
14 literal negative controls, 12 causal source omissions. Actual platform
results belong in the verification receipt. No real scanner invocation is
part of these commands.

## Native verification receipt (2027-01-02)

Windows native CPython 3.12.0 and Ubuntu 22.04 (WSL) native CPython
3.10.12, normal and optimized (-O) mode: all four exited 0 and printed
exact expected counts above. Ubuntu used an isolated network namespace.
The tested model is the versioned check.py in this directory; only these
two new text files are in the candidate. No hosted CI, actual tool,
artifact, runtime trust, real workflow scope, or enrollment was exercised.
