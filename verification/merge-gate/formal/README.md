# Formal verification of the merge decision

## Scope and precise specification

For a non-empty inventory `R` of mandatory requirements, let `status(r)` be the
contract status of requirement `r`. The decision specification is:

```
BLOCK  iff R is empty
   or some r in R has status in {FAILURE, CANCELLED, TIMED_OUT,
                                 REQUIRED_SKIPPED, INVALID_EVIDENCE}
HOLD   iff not BLOCK and some r in R has status in
         {MISSING, PENDING, QUEUED, NEUTRAL, STALE, UNKNOWN,
          MISSING_REQUIRED_REVIEW}
ELIGIBLE otherwise.
```

`JUSTIFIED_NOT_APPLICABLE` is eligible only when its profile justification is
non-empty. A workflow requirement is eligible only when all expected exact job
names are present, unambiguous, bound to the same repository/PR/event/HEAD/run
attempt and the required workflow file digest matches. A review requirement is
eligible only when a current-HEAD `APPROVE` attestation exists for the exact
repository/PR, with an allowed commenter association and supported independence
attestation. `BLOCK` dominates `HOLD`; `HOLD` dominates `ELIGIBLE`.

This is a finite-state model of the pure `decision.py` function. The
implementation's network collector, GitHub API behavior and Actions execution
are outside this proof.

## Method, bounds and independent oracle

The checker is a bounded exhaustive model checker written in standard-library
Python, using explicit exceptions instead of optimized-away assertions.

- **Single-requirement raw model:** enumerates binding faults, missing/queued/
  in-progress/completed runs, run conclusions, 19 job/matrix cases (including
  missing legs, duplicate names, wrong job HEAD, pending/queued legs and an
  unrelated successful job), justification states and review states. The
  model checker counts **24,570** states after excluding dimensions that are
  semantically irrelevant for non-completed runs.
- **Two-requirement interaction model:** enumerates two workflow requirements
  with independent outcomes and four review states, checking **324** states.
- **Monotonicity controls:** **72** checks over outcome pairs verify that
  removing a required evidence leg cannot turn a non-ELIGIBLE full state into
  ELIGIBLE and that only all-success evidence is eligible.
- **Targeted controls:** **23** named positive/negative, revision, rerun,
  binding, draft, empty-inventory, advisory, matrix and review controls.

The oracle is separately written from the decision contract predicate in
`oracle_decision`, not from the implementation's aggregation function. Its
status-set derivation is listed explicitly in the checker. The expected result
is computed from raw state categories before the candidate module is called,
then compared differentially. Both implementation and oracle share the
contract mapping, which is an intentional common assumption; a mismatch is
reported with the exact state.

## Positive, negative and non-vacuity controls

Known-valid controls accepted: all required jobs successful, mixed SUCCESS/
JUSTIFIED_NOT_APPLICABLE requirements, review disabled or current-HEAD
APPROVE, and latest successful rerun attempt. Known-invalid controls rejected
for the intended reason include failure, skipped, cancelled, timed-out,
missing, stale HEAD, stale review, wrong repository/PR, wrong workflow digest,
duplicate job, unknown conclusion, draft, empty inventory, advisory-only
substitution and missing review.

Non-vacuity witnesses include reachable states for `SUCCESS` (ELIGIBLE),
`FAILURE` (BLOCK), `REQUIRED_SKIPPED` (BLOCK), `MISSING` (HOLD), `PENDING`
(HOLD), `QUEUED` (HOLD), `NEUTRAL` (HOLD), `UNKNOWN` (HOLD), stale revision
(HOLD), missing review (HOLD) and `JUSTIFIED_NOT_APPLICABLE` (ELIGIBLE). The
positive control is not an unreachable antecedent: the checker reports it and
the targeted suite accepts it.

## Mutation results

The mutation suite creates 20 one-site source mutants covering blocking/holding
status handling, review acceptance, repository/PR/revision binding, draft and
empty inventory, missing/duplicate/matrix jobs, workflow path/digest checks,
skipped/unknown conclusions, latest-attempt selection, pending and cancelled
runs. Results: **20 KILLED, 0 SURVIVORS**. Each mutant was run through the
full bounded model and targeted suite; a surviving mutant makes the checker
fail. See [`receipt.json`](receipt.json) for exact names and kill evidence.

## False-positive / false-negative assessment

Against the independent oracle, the current implementation reported **0
false ALLOW** and **0 false BLOCK/HOLD** mismatches across the enumerated
state space. This is a bounded statement about the model, not a guarantee
about GitHub outages, runner compromise or inputs outside the modeled
inventory/policy bounds. The model intentionally does not claim arbitrary
number-of-requirements exhaustiveness; the two-requirement domain and the
implementation's pointwise aggregation give the rollout's configured
inventories their applicable coverage. Larger future inventories should rerun
the checker with an expanded bound.

## Commands and receipt

```sh
python -B verification/merge-gate/formal/check.py --mutations \
  --output verification/merge-gate/formal/receipt.json
python -O -B verification/merge-gate/formal/check.py
```

The receipt records the tested counts, zero mismatches, all killed mutants and
the source-level bounds. The proof distinguishes:

1. **Specification verified:** the finite-state contract predicate and oracle.
2. **Implementation verified:** differential agreement of `decision.py` on the
   bounded model; mutation controls killed.
3. **GitHub integration:** verified separately against a real PR after merge.
4. **Server-side enforcement:** not verified and not claimed; native rulesets
   remain prepared but unapplied.
