# Security evidence completeness: synthetic shadow prototype

## Purpose and risk

Security evidence should be reproducible and portable across complementary
tools, independently of provider quotas. This proposal is an offline,
synthetic L4 model of evidence completeness, not a security check, scanner,
merge decision, or release authorization. It does not change existing gates,
workflows, rules, provider settings, or required checks. No existing check is
waived or replaced. A quota error or unavailable evidence is not success.

## Complementary coverage

| Domain | Candidate approach | Evidence needed before adoption |
|---|---|---|
| JavaScript package dependencies | OSV Scanner | Verified direct/transitive inventory, ecosystem/version interpretation, advisory database provenance, freshness and completeness |
| Python package dependencies | OSV with validated registry/provenance receipts | Equivalent independent inventory and advisory evaluation, including unresolved Git ranges and undecodable entries |
| Source | Semgrep CE | Reviewed language and rule coverage, exact tracked-file inventory, scan diagnostics, known-answer rule controls |
| Container/OS | Trivy | Exact built image digest and inventory, advisory provenance, freshness, correct package attribution, outstanding finding disposition |
| Secrets and infrastructure | Separately evaluated tools | Explicit applicability, independent scope inventory and coverage; never assume these areas are covered by a different tool |

A finding-free scan is not proof of an absence of vulnerabilities. This document
contains no live result, package inventory, project-specific identifier, private
source, scanner receipt, or historical security finding. It does not establish
equivalence to any configured scanner.

## Additive evaluation process

1. Independently inventory applicable scopes and currently required security
   controls. Missing or unclear applicability is unresolved.
2. In isolated read-only evaluations, pin the scanner and its rules and verify
   artifact and advisory provenance. Bind each evidence record to the exact
   repository, source revision, tree, input inventory and scanner identity.
   Keep package, path, image, diagnostic and finding completeness explicit.
   Verify resulting evidence independently rather than trusting a caller's
   assertion. Keep private code and credentials outside network operations.
3. Review controls with benign synthetic data, failure and missing-evidence
   cases, and representative isolated environments. Preserve confirmed
   findings independently of evidence completeness.
4. Assess actual coverage against all currently enforced requirements. Any
   proposed additive shadow workflow is a separate reviewed change. Retain
   existing gates and report uncovered cases. This prototype cannot authorize
   changes to enforcement, CI dispatch, merge, or release.

Reuse existing versioned OSV report and provenance verifiers in
`verification/osv-report/`. Do not substitute this model for them.

## Formal specification, scope, and limits

The model conservatively assumes six required abstract scopes: npm, PyPI,
source, image, secrets, and infrastructure. It intentionally cannot infer actual
repository applicability. For each scope, a synthetic observation is one of
missing, incomplete, no match, or finding. The bounded valid world requires an
exact revision, one complete and independently bound fresh receipt per scope,
and distinct evidence identifiers. Identifiers and binding flags are synthetic
fixtures, not cryptographic attestations or live provenance checks.

There are two independent results: completeness and whether a trustworthy
finding was observed. Even when completeness is insufficient, an observed
finding is retained. Neither result is a merge approval.

Independent oracle: in a Cartesian product of six slots with four possible
states, 4^6 = 4096 worlds. Exactly 2^6 = 64 contain only no-match/finding
states, so 1 complete world has no finding and 63 have a finding. Among
incomplete worlds, 3^6 - 1 = 728 have no finding; 3304 have a finding.
The executable implementation groups eligible receipts by scope, while the
oracle counts independently from state cardinality. This proves the partition
of this bounded model under its assumptions, **not** real scanner coverage.

The positive and finding witnesses make the proof non-vacuous. Targeted
negative controls challenge missing, stale, conflicting, duplicate, wrong-revision
and incomplete evidence. Mutations are evaluated against the actual executable
model and must fail through the intended counterexample, not an unrelated
exception.

## Reproduction

From this directory:

```sh
python3 check.py
python3 -O check.py
python3 check_mutations.py
```

Observed with Python 3.12.16: 4096 bounded states, 11 negative controls,
3 non-vacuity witnesses, 9/9 targeted mutations rejected, and identical
results in optimized Python. See `verification.txt`.

Not verified: real receipt parsing or signatures, actual scope enumeration,
scanner equivalence, integrated CI, deployment, or authorization. No real
evidence is emitted or considered equivalent to an existing required check.

## Local mutation-runner isolation

The mutation harness intentionally launches only locally generated, synthetic
Python variants. Broad static audit rules may still report its subprocess calls;
these are expected review targets, not automatic proof of a vulnerability. Do not
suppress the rules. The production runner uses an explicit interpreter, no shell,
isolated/no-site/no-bytecode flags, a temporary working directory, closed stdin,
bounded execution time and a minimal environment (Windows SYSTEMROOT only when
required; nothing inherited on POSIX). Unexpected failures do not emit raw child
stderr. No untrusted source or real secret is a test input.

The independent environment-set oracle covers all 32 combinations of two
platforms and four synthetic keys, including missing mandatory Windows system
directory. A real benign child probe corroborates flag, environment, stdin and
working-directory behavior. Six intentionally relaxed single-guard probe
configurations must produce the corresponding contrary observation; a crash
does not satisfy a control. This validates the stated local harness contract,
not a sandbox for malicious code. Linux native evidence and explicit Windows
model bounds are distinct; native Windows evidence is listed separately if run.

Native Windows CPython 3.12.0: the exact two Python files were independently
hashed before acceptance; both mutation modes and the bounded model passed.
The local outputs in verification.txt distinguish platform and optimization mode.
