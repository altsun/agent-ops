# PR snapshots versus single-run Actions receipts

Two existing engineering-intelligence artifacts describe different evidence about
the same repository. They are not alternatives for the same question and neither
one substitutes for the other. This note is a reading aid only: it changes no
contract, metric, verifier, workflow, dashboard or receipt format.

| | PR status snapshot v1 | Single-run Actions receipt |
| --- | --- | --- |
| Document | [docs/engineering-intelligence.md](engineering-intelligence.md), "Snapshot v1 contract" | [ACTIONS.md](../verification/engineering-metrics/ACTIONS.md) |
| Inputs | One hand-built JSON snapshot that a producer already collected from open pull requests, plus optional workflow run rows the producer filtered to a HEAD | Live GitHub REST responses for one run ID: run tip, ordered attempts, jobs and artifacts, captured by the offline preview adapter |
| Output scope | Current state of open pull requests at `as_of`: HEAD, draft, mergeable, per-workflow latest run number and normalized status, optional declared evidence | One run's attempt, job and artifact page streams with a second tip observation, replayed through the collector |
| Time behavior | Point-in-time snapshot; "now" is the snapshot timestamp, never the viewer clock | Two reads of the same run tip must agree in count, status, projected SHA and timestamps before the receipt is accepted |
| Missing or stale evidence | A stale HEAD makes that CI or evidence value `unknown`; empty run lists are unknown, not pass; partial coverage is declared by the producer and is not an audit | Any timeout, permission failure, exhausted budget, unsupported pagination or attempt mismatch yields no result at all |
| Evidence it never establishes | Required checks, branch protection, review state or merge readiness are not inferred from an observed success | Run duration or counted seconds are not billed minutes, spend, cost or provider invoice evidence |

## What each artifact can answer

A snapshot can be read as a triage ordering across open pull requests: declared
rollout blocker, then latest CI failure, then non-draft before draft, then
descending whole-day age. That ordering describes only the supplied sample. Its
`ci` and `evidence` objects are producer declarations, not proof.

A receipt can be read as a per-run audit of evidence completeness and counted
job seconds. Exact replay requires a stable tip, distinct attempt identities, no
conflict between declared totals and the rows actually projected, and complete
page coverage for every stream. It says nothing about any other run, about
whether the workflow should pass, or about the review state of a pull request.

## Verified outcome versus advisory coverage

The [status-axis audit](../verification/engineering-metrics/AUDIT-STATUS.md)
keeps three axes separate. A workflow outcome is verified success or a verified
failure only for the exact run a trusted caller observed; the metrics receipt is
separate and can stay unverified even when the outcome is verified. Advisory
status is a further axis: a recognized stable status line such as a scoped
`VERIFIED_NO_MATCH` is an advisory label, never an overall clean or security
PASS. A green workflow plus complete metrics plus a scoped advisory label is
three facts, not one verdict, and no combination authorizes a merge.

## Three fictional known-answer examples

These three examples are invented for this document. They are not captured
receipts, snapshots or provider data and must not be treated as telemetry.

1. **Incomplete receipt.** A workflow finished successfully on the current HEAD.
   The receipt stream for that run has three declared job pages but only two
   projected pages, so the collector cannot reconcile the declared total with the
   observed rows. Expected reading: workflow outcome VERIFIED_SUCCESS with
   UNVERIFIED metrics completeness and no duration total. The workflow outcome
   does not repair the missing page, and the missing page is not a failure.
2. **Stale HEAD.** A pull request snapshot at `as_of` records CI runs whose
   `head_sha` is an older commit than the pull request HEAD in the same snapshot.
   Expected reading: `unknown` CI with no run totals for that PR, even though each
   row in the stale list looks green. The snapshot is not silently repaired and
   the PR is not marked as passing; a producer that omits the runs entirely
   records zero matching observations, which is also not a pass.
3. **UNVERIFIED advisory.** A run reproduces exactly and its workflow outcome is a
   verified failure. The single stable status line the filter read records
   `UNVERIFIED; observed_findings=no`, the scoped advisory label with no observed
   findings. Expected reading: verified workflow failure plus unverified advisory
   coverage. Neither earlier
   fact converts the advisory label into a clean result, and duration for the run
   is still not a cost.

## Scope and limits

This comparison is documentation only. It uses no telemetry, private snapshot or
receipt, paid API, scanner, runtime, CI, deployment or merge-gate change, and it
does not restate or extend either contract. The local checker is a lexical link,
heading and wording check, not semantic proof of this note's claims. Where this
note and a linked document disagree, the linked document governs. Related but
separate issues cover the contributor quickstart and the local-development
documentation.
