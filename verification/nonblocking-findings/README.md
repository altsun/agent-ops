# Formal verification of non-blocking findings eligibility

Risk classification: **L3 (High)**. The pure findings evaluator is part of the
fail-closed merge gate and controls whether technical debt may be merged
without a fix. It does not touch production data, execute financial
transactions or publish releases, so L4 is not triggered by this source change.
Real-interface GitHub acceptance and independent exact-HEAD review remain
required for rollout.

## Scope and precise specification

Let `R` be the mandatory workflow requirements (unchanged by this feature) and
`G` be the existing review requirement. Each current-HEAD APPROVE review
attestation must declare a finite set of findings `F`. Each finding `f` has a
severity `sev(f)` and a disposition `disp(f)`. Let `B` be the policy's
`blocking_severities` (default P0, P1, P2), `C(f)` the set of linked follow-up
objects and `V(f, u)` the predicate that follow-up `u` validly covers `f`
(issue/PR exists, kind matches, author association trusted, repository allowed,
state acceptable, exactly one marker pair with strict JSON, source repository
and PR match, finding id listed, and for issues the required label, non-empty
description/source-review/acceptance-criteria and a severity not lower than
`sev(f)`).

The findings requirement status is:

```
INVALID_EVIDENCE  if the policy config, findings declaration, dispositions,
                  duplicates, labels, markers, bindings or coverage evidence
                  are malformed, untrusted, unrelated or partial
FAILURE           if some f with sev(f) in B has disp(f) = follow_up
                  (a follow-up never resolves a blocking finding)
MISSING           if not above and some non-blocking f with disp(f) = follow_up
                  has no linked follow-up object or its evidence is absent
SUCCESS           otherwise: every finding is fixed, validly covered, or
                  rejected/invalid/duplicate with rationale (duplicate needs
                  an existing target) and no blocking finding uses follow_up
```

Precedence is `INVALID_EVIDENCE > FAILURE > MISSING > SUCCESS`. The merge
decision is `ELIGIBLE` only when all mandatory requirements, including this
one, are eligible; otherwise the existing contract maps failures to `BLOCK`
and missing/stale evidence to `HOLD`. A missing `findings` declaration on a
current-HEAD APPROVE attestation when the profile enables the policy is
`MISSING` (HOLD), never a pass. The profile may opt out
(`required_review.findings_policy.enabled = false`), preserving prior
behaviour.

This is a finite-state model of `verification/merge-gate/findings.py` and its
integration into `decision.py`. GitHub's service, the collector's network
access, token availability, issue/PR author intent and whether a follow-up is
later completed are outside the proof.

## Method, bounds and independent oracle

The checker is a bounded exhaustive model checker in standard-library Python.
It generates synthetic raw GitHub metadata for every abstract state (review
attestation with findings, follow-up issue/PR bodies with markers, labels,
states and author associations) and runs the actual `findings.py` and
`decision.py` source loaded from the reviewed files.

- **States:** **550** exhaustive bounded states over two policies (default
  P0-P2 blocking and an alternate policy with P0-P1 blocking to exercise
  non-blocking P2 and severity downgrade checks):
  - single finding: severities P0-P3 x dispositions `fixed`, `rejected`,
    `invalid`, `duplicate` (rationale present/absent, duplicate target
    present/absent) and `follow_up` x 16 coverage categories;
  - two-finding interactions: P2/P3 pairs over valid, shared, partial,
    unrelated, missing-label, closed, fixed and rejected-bad cases.
- **Named controls:** **23** positive/negative scenarios, including all nine
  required cases: no finding; follow-up issue; follow-up PR; several findings
  covered by one shared follow-up; untracked non-blocking finding; unrelated
  or partial follow-up; blocking finding with only a follow-up issue;
  follow-up PR with a new untracked finding; and a substantiated rejection.
  Additional controls cover merged PR follow-ups, duplicate targets, missing
  labels/acceptance criteria, absent evidence, closed issues/PRs, untrusted
  authors, untrusted review attestations, severity downgrade in a follow-up
  and a missing findings declaration.
- **Non-vacuity:** witnesses are recorded for each reachable
  status/decision path: SUCCESS/ELIGIBLE, MISSING/HOLD, FAILURE/BLOCK and
  INVALID_EVIDENCE/BLOCK. The witnesses are concrete generated states, not
  unreachable antecedents.

`oracle.py` is derived from the specification above, not from the
implementation. It consumes the abstract state (severity, resolution,
rationale/target existence, coverage category) and computes the expected
status with an explicit precedence order; it never parses generated markers,
labels or GitHub objects. The test generator and oracle intentionally share the
abstract vocabulary and policy constants (blocking severities, valid coverage
categories). They do not share implementation logic. Common sources of error
are a mistaken policy interpretation or an abstract category that does not map
faithfully to generated raw evidence; the named controls and mutation results
guard against those.

## Positive, negative and non-vacuity controls

Known-valid controls accepted for the intended reason include: no findings;
non-blocking finding with a valid issue follow-up; with a valid open or merged
PR follow-up; several findings covered by one shared follow-up; fixed,
rejected/invalid with rationale; duplicate with an existing target; and a
substantiated rejection of a P2 finding.

Known-invalid controls rejected for the intended reason include: non-blocking
finding with no follow-up (MISSING/HOLD); unrelated, partial, wrong-source,
missing-label, missing-acceptance, closed-not-planned or closed-unmerged
follow-ups (INVALID_EVIDENCE/BLOCK); missing or untrusted follow-up evidence;
untrusted review attestations; blocking P0-P2 finding with only a follow-up
issue/PR (FAILURE/BLOCK); untracked new finding on a follow-up PR
(MISSING/HOLD); rejected/fixed/duplicate without required rationale or target;
and a severity-downgraded follow-up issue under alternate policy
(INVALID_EVIDENCE/BLOCK).

## Mutation results

The mutation suite creates 17 one-site source mutants across `findings.py`
and `decision.py` (severity classification, blocking follow-up rejection,
rationale requirement, required labels, acceptance criteria, source/finding
binding, duplicate target, PR state, missing-follow-up status, severity
downgrade, aggregation, author trust, issue state, review trust, and skipping
or omitting the findings requirement). Results: **17 KILLED, 0 SURVIVORS**.
Every mutant was run through the full bounded model and named controls; a
surviving mutant or invalid anchor makes the checker fail. Exact mutant names
and kill evidence are in the platform receipts.

## False-positive / false-negative assessment

Against the independent oracle the implementation reported **0 false ALLOW**
(eligible while the oracle is not eligible), **0 false DENY/HOLD** (not eligible
while the oracle is eligible) and **0 status mismatches** across all 550
enumerated states. This is a bounded statement about the pure model, not a
guarantee about GitHub outages, token permissions, forged trusted comments or
inputs outside the modeled bounds.

Windows/Linux regression (same source, Python 3.12 on Windows 11 and Python
3.10 on WSL Linux) produced identical results: 550 states, 23 controls, 4
non-vacuity paths, 0 mismatches, 17 mutants killed, 0 survivors. Receipts:
[`receipt.windows.json`](receipt.windows.json) and
[`receipt.linux.json`](receipt.linux.json).

## Commands and receipt

```sh
python -B verification/nonblocking-findings/check.py --mutations
python -B verification/nonblocking-findings/check.py --mutations \
  --output verification/nonblocking-findings/receipt.windows.json
python -m pytest tests/test_nonblocking_findings.py tests/test_merge_gate.py -q
```

The receipts record source SHA-256 digests, tested state counts, oracle
mismatches, non-vacuity witnesses and mutation results. The proof distinguishes:

1. **Specification verified:** the bounded eligibility contract and oracle.
2. **Implementation verified:** differential agreement of `findings.py` and
   `decision.py` on the bounded model; all targeted mutants killed.
3. **GitHub integration:** the collector's read-only follow-up fetching and
   end-to-end check publication require real-interface observation after merge.
4. **Follow-up completion:** not verified and not claimed; the policy proves
   tracking before merge, not eventual remediation.
