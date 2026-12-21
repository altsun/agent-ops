# Engineering Metrics Collector (offline proof of concept)

This sidecar does not activate a collector, alter workflows, update the dashboard,
access a database, use network, or write telemetry. It does not measure developer
effort, chargeable compute, or productivity. Existing `agentops review-report`
continues to measure separately recorded, anonymous human active-review effort.

## Source contract and scope

Provide a privacy-minimized JSON receipt on stdin. Use read-only official
[workflow runs](https://docs.github.com/en/rest/actions/workflow-runs),
[attempt jobs](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt),
[run artifacts](https://docs.github.com/en/rest/actions/artifacts#list-workflow-run-artifacts)
and [submitted reviews](https://docs.github.com/en/rest/pulls/reviews#list-reviews-for-a-pull-request).
Use numeric repository identity, never mutable repository slug for cross-snapshot
analysis. Do not retain API credentials, log/patch/comment bodies, reviewer names,
artifact download links or contents. Do not upload receipts without separate consent.

The receipt has schema_version=1, repository_id, created_from, created_before,
run_partitions ([from,before) interval objects), attempts (each exact
/runs/{run_id}/attempts/{attempt_number} object), review_prs (explicit PR numbers)
and streams (arrays of page receipts). The cohort counts runs created in this
window; a rerun of an older run is outside it, and jobs of included runs can end
after the window. It is not all computation occurring in a calendar week.

Each page receipt has cursor, next, total, and items. Name entry cursor "first".
The capturing client maps GitHub [rel=next links](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api)
to opaque tokens scoped to the exact query/endpoint, and uses null for next only
when no next link is present. Numeric total is GitHub's total_count; PR reviews
return an array, so total is null. Use keys runs:<zero-based-partition-index>,
jobs:<run-id>:<attempt-number>, artifacts:<run-id>, and reviews:<PR-number>. Filtered
run enumeration caps at 1,000 search results: split such windows until each
partition completes below the cap and bind returned rows to that partition.
The actual HTTP adapter, cursor extraction, acquisition partitioning loop, tip
revalidation, credential handling and race-free GitHub snapshot are **not shipped**:
the prototype checks completeness relative to the supplied receipt. Review
completeness specifically relies on correct upstream Link capture. A GitHub
permission error, timeout, changing total, retention deletion, or absent field
must never be converted to an empty successful page. API examples and one
representative read-only #100 receipt support the field contracts; live end-to-end
acquisition and heterogeneous repositories are NOT RUN.

## Measurement

- Attempt identity is (repository_id, workflow_id, run_id, run_attempt).
  REST includes a numeric job ID; validate run/SHA and the attempt field when
  present, otherwise rely on the attempt-specific endpoint. Repeated exact
  receipts count once; conflicting, cross-linked, incomplete or orphan evidence
  fails closed with no totals. Never replace an earlier attempt with the latest.
- The runner-duration sum adds observed job interval lengths. The union counts a
  second once even when jobs overlap. An attempt-span observation is from
  run_started_at to the last reported non-skipped job's completion, not to run
  updated_at; it is null when no timed jobs exist. Skipped jobs contribute no
  execution interval. Neither clock total is billed minutes or money.
- Same workflow/head/event across multiple run IDs is only a repeat candidate.
  Source changes, required checks, reruns after upstream failure, and valid matrix
  fan-out can make repeated observations useful. Do not auto-label them waste.
- Review evidence uses review ID, PR number, commit SHA and submission timestamp;
  old commit reviews are retained without representing a fresh head approval.
  A pending review has no submitted timestamp. No activity-time inference.
- Artifact digest is provider metadata, not verified bytes or attestation, and
  the REST record only binds to run ID and SHA; attempt remains null. No artifact
  bytes are opened. Telemetry events have no GitHub event IDs or commit identities:
  join only through independently controlled repository-to-project mapping for
  scoped aggregate reports first; exact run-to-agent correlation needs separately
  captured exact source identities. This prototype does not perform either join.

## Verification

L3 because identity/dedup, incomplete evidence and duration accounting are key
invariants. Run `python -B verification/engineering-metrics/verify.py` (Python 3.12,
stdlib only). Invoke `collector.py` separately with a JSON receipt via stdin.
Fixtures and negative controls are constructed synthetically in the verifier.
`fixtures.metadata.json` marks the generated fixture and all derived controls as
synthetic outside the production receipt. The CLI test harness validates this
sidecar before serialization and sends only receipt data to the collector. No
raw GitHub receipt is included in source.

The provenance check has one accepted combination in 24 bounded states varying
marker value, fixture identity and field placement. Three more negative controls
reject missing or extra sidecar fields. The accepted witness round-trips to the
unchanged fixture envelope. This verifies the test boundary, not source identity
for live receipts.

- Coverage oracle treats each bounded half-open integer interval as a set of
  seconds. Exhaustively enumerate all subsets of the 15 intervals on domain
  0–4 seconds (32,768); assert equality and duplicate/reversal invariance for
  the actual union function. Induction: after sorting, the maximum stop is the
  right boundary of all preceding intervals; either the next interval is
  disjoint or only its suffix after that boundary is newly covered. Test reachable
  overlap, touching, silence/zero, gap and nonempty states. Two deliberately wrong
  formulas (sum lengths and whole outer span) have witnessed counterexamples.
- Identity argument: the first value projected for a key is inserted once; only
  equal-value replays may be accepted thereafter. The endpoint traversal grows
  the visited set once per next step and terminates only at an explicit terminal
  page after consuming all pages. Declared count must equal distinct projected
  keys. This does not prove the truth of page metadata or the absence of any
  unreported data.
- Native stdin CLI positive includes two runs, three attempts, five jobs,
  three reviews (one pending), one artifact, overlapping jobs, reversed order,
  replayed transport pages, and job/review records repeated across pages.
  Observed 20 aggregate job-seconds vs 14 union-seconds.
- Eighteen stdin CLI negative controls cover cap, truncated/cyclic/contradictory
  pagination, row conflicts, wrong job identities, impossible timestamp order,
  missing/nonterminal attempts, mismatched artifact, incomplete/conflicting
  reviews, and run partition gaps/overlap. They return code 2 with no totals and
  a specific controlled reason. Formal scope is the finite duration domain and
  above invariants, not GitHub history, token permissions, costs, Windows, storage
  durability or a production collector.
