# Offline Actions metrics/status axis audit (L3)

Audit base: c9d8d21aab07561be1bcc77f16ce3c0e4e2252e9 (tree
06c115f414cd8da0e3f1bae88f65f58c681d136c), observed 2026-12-28.
The existing #106 collector and #113 single-run Actions adapter remain unchanged.
This supplemental synthetic diagnostic checks that evidence completeness, a
verified terminal workflow outcome and an advisory result are independent.
It is not a new capture path, registry, scanner, production reporting gate,
or billing estimator.

## Evidence contract and independent oracle

- Workflow outcome is VERIFIED_SUCCESS or VERIFIED_FAILURE only when a
  trusted caller has established a completed success/failure for the exact
  run; unsupported, missing and cancelled inputs remain UNVERIFIED in this
  deliberately binary preview. It does not parse or authenticate actual APIs.
- Metrics receipt completeness requires the existing adapter's successful
  exact replay, including stable tip, attempts, timestamps, page coverage
  and identities. Failure of a required premise remains UNVERIFIED, even
  if the workflow outcome is verified success or failure.
- Advisory status uses exactly one recognized stable status observation under
  the [existing PyPI policy](../osv-report/pypi-main.md); absent, duplicated,
  conflicting or malformed status remains UNVERIFIED. The fixture supplies
  already projected status labels; it does not validate raw logs, the separate
  observed findings flag, or scanner provenance. VERIFIED_NO_MATCH is a
  scoped advisory label, not an overall security PASS.
- Always report no overall clean/security or billing inference. A duration
  is not billable minutes, spend, or provider invoice evidence.

The independent oracle is the Cartesian product of three separate literal
known-answer tables, not derived from the classifier output. For four workflow
observations, three metrics-completeness inputs and eight status-line lists
there are 96 states. Literal positive witnesses include verified failure with
UNVERIFIED metrics and advisory coverage, green workflow with missing metrics,
complete metrics with SCANNER_ERROR and scoped VERIFIED_NO_MATCH. Negative
controls include missing, invalid, duplicated and conflicting status messages;
four targeted mutations conflate failure with advisory coverage, green workflow
with metrics completeness, missing status with clean/no match and trust duplicate
status lines. The bounded result establishes only the specified finite
classification; it assumes trusted exact-run and adapter observations and
does not establish provider authenticity, billing, API correctness or arbitrary
input handling.

The companion audit_attempt_identity.py reuses the existing synthetic
capture/replay fixture and independent literal witness of 13 runner-seconds
and 10 union-seconds, no cost inference. It verifies exact error reasons
for a one-second attempt-created timestamp change, missing job timestamp,
missing attempt, missing page, conflicting duplicate job and unstable tip.
This is a directed regression witness for the observed timestamp discrepancy,
not a relaxation of the existing attempt equality or pagination gate. The
existing #113 bounded 64-state verifier and collector's 32,768 interval-set
proof remain the governing evidence; no duplicate arithmetic implementation.

## Historical read-only observations

Public altsun/agent-ops GitHub Actions metadata was projected using authorized
read-only GET and the existing adapter. Only allowlisted receipt fields were
used; actual projected receipts were retained outside the repository. The
per-second union oracle independently enumerated timestamps, without cost
or clock-truth inference.

| Run | Observed workflow result | Attempt/job census | Exact replay | Independent duration/union |
| --- | --- | --- | --- | --- |
| [52035529214](https://github.com/altsun/agent-ops/actions/runs/52035529214) | failure | 1 attempt, 5 jobs, one page; 3 failure/1 cancelled/1 success, no missing job timestamps | complete | 138 / 71 runner-seconds |
| [51834132761](https://github.com/altsun/agent-ops/actions/runs/51834132761) | failure | 1 attempt, 5 jobs, one page; 1 failure/4 success, no missing job timestamps | complete | 506 / 320 runner-seconds |
| [51940255442](https://github.com/altsun/agent-ops/actions/runs/51940255442) | failure | 1 attempt, 1 failed job, one page; no missing job timestamps | UNVERIFIED (attempt history mismatch) | not reported |

For 51940255442, the run tip and attempt endpoint differed by exactly one
second in created_at (2026-12-26T11:19:44Z versus 11:19:45Z); the other
projected fields agreed. The existing strict replay rejects this receipt.
Do not infer that the API is wrong or that these timestamp meanings are
interchangeable. A future field-specific identity change would require
authoritative endpoint semantics, separate stable observations and a new
reviewed contract. The exact job
[160588962652](https://github.com/altsun/agent-ops/actions/runs/51940255442/job/160588962652)
emitted one filtered stable status: UNVERIFIED; observed_findings=no.
This is a verified workflow failure plus unverified advisory coverage, not
a definitive finding or definitive clean result. The filter read only the
stable line; raw logs are not included. Multi-page and multi-attempt live
coverage remains unverified; synthetic controls cover those supported cases.
No attempt was made to alter or re-run any historical workflow.

## Reproduction and timing

From verification/engineering-metrics in the exact checkout, Windows
Python 3.12.0 (process wall-clock, one local run; not a CI or provider benchmark):

    py -3.12 -B verify.py
    py -3.12 -B verify_actions.py
    py -3.12 -B audit_attempt_identity.py
    py -3.12 -B audit_status_axes.py
    py -3.12 -B -O audit_status_axes.py

- verify.py exit 0 in 1,265 ms: 32,768 interval sets, 18 CLI negatives,
  2 arithmetic mutants and 24 provenance states plus three shape controls.
- verify_actions.py exit 0 in 551 ms: 64 states (one accepted), scoped
  links, GET, timeout, drift, binding and CLI controls.
- audit_attempt_identity.py exit 0: one valid literal witness, all six
  exact-reason negative controls rejected.
- audit_status_axes.py exits 0 normal/optimized in 63/66 ms respectively:
  96 worlds, 4 literal witnesses, FP=0/FN=0/wrong-result=0, 4/4 mutants.
  The existing verify scripts require assertions and intentionally reject
  optimized execution; this classification check uses explicit errors.

Current workflow setup-uv is immutably pinned to
36300bab3f61b84e19f32b6bd26b7897f3c7e951 (v10.4.2) in both jobs.
From repository root, py -3.12 -B verification/build-toolchain/check.py
exited 0 in 9,598 ms: 4,096 original build worlds and 1,296 setup-uv
migration worlds, no install or workflow change. This only verifies static
config gates; no native executable re-download/rebuild claim. No runtime,
schema, catalog, workflow, scanner, deployment or required-check changes.
