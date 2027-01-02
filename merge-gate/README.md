# Agent Ops Merge Gate

This directory is the canonical, version-controlled source for the fail-closed
GitHub merge gate. The implementation is workflow-ready; installation and
enforcement are separate, repository-specific claims. A dated read-only
[public ruleset observation](native/OBSERVED-20270102.md) records the nine
original public rollout repositories with active additive rulesets on their
default branches. It is not a blanket claim of runtime acceptance, stronger
producer provenance, or enforcement for other repositories. Administrative
changes still require separate owner approval under
[`native/ACTIVATION.md`](native/ACTIVATION.md).

## Decision contract

The gate's final decision is `ELIGIBLE`, `HOLD` or `BLOCK`.

| Requirement status | Decision contribution |
| --- | --- |
| `SUCCESS` | eligible |
| `JUSTIFIED_NOT_APPLICABLE` | eligible only with an explicit non-empty justification |
| `FAILURE`, `CANCELLED`, `TIMED_OUT`, `REQUIRED_SKIPPED`, `INVALID_EVIDENCE` | BLOCK |
| `MISSING`, `PENDING`, `QUEUED`, `NEUTRAL`, `STALE`, `UNKNOWN`, `MISSING_REQUIRED_REVIEW` | HOLD |

Any blocking mandatory requirement produces `BLOCK`; otherwise any holding
mandatory requirement produces `HOLD`; only an all-eligible non-empty inventory
produces `ELIGIBLE`. Advisory checks never satisfy a mandatory requirement and
never replace one. A missing mandatory check is not a pass.

When a profile enables `required_review.findings_policy.enabled`, the gate adds
a `non-blocking-findings` requirement. Every current-HEAD APPROVE attestation
must declare a `findings` array (possibly empty). Each non-blocking finding
must be `fixed`, covered by at least one valid linked follow-up issue or PR, or
closed as `rejected`, `invalid` or `duplicate` with a rationale (and a duplicate
target). A blocking finding (P0-P2 under the default policy) must be fixed or
closed with a valid disposition; a follow-up issue or PR never substitutes for
resolving it. A missing follow-up is `MISSING` (HOLD); malformed, unrelated,
untrusted, closed-uncompleted or partial tracking is `INVALID_EVIDENCE` (BLOCK);
a blocking finding carrying only a follow-up is `FAILURE` (BLOCK). The canonical
policy is in [`catalog/rules/core/verification.md`](../catalog/rules/core/verification.md).

## Architecture

The implementation is a hybrid distribution architecture:

- **Agent Ops owns** the canonical policy, JSON schemas, pure reference
  evaluator, network collector, reusable workflow, public repository profiles,
  drift auditor, native activation templates and the formal verification suite.
- **Public consumers own** their local additive profile, test commands and
  coverage statements, and a bridge workflow pinned to a full merged Agent Ops
  commit SHA.
- **Private consumers own** a private canonical profile in their own repository
  (`.github/merge-gate/canonical-profile.v1.json`) plus their local additive
  profile. No private repository name, job list or test inventory is placed in
  this public canonical repository.

The trusted producer is a bridge workflow on the consumer's protected default
branch. It runs after a required workflow completes
(`workflow_run: completed`) and on pull-request `issue_comment`
create/edit/delete events so adding, editing or removing the required review
attestation cannot leave a stale successful check behind. GitHub restricts
`pull_request_target` on public repositories by default; public bridges
therefore omit that trigger. A public draft-to-ready transition is re-evaluated
when a required workflow runs for the transition or a trusted review comment
triggers it. An owner may separately approve the repository Actions event
policy and add `pull_request_target` for immediate lifecycle re-evaluation;
the canonical evaluator supports that event. Private or policy-enabled
repositories may add the lifecycle trigger.
Issue-comment triggers are limited to OWNER, MEMBER and COLLABORATOR
associations; untrusted commenters cannot drive the gate. It
never checks out or executes pull-request code or artifacts. It calls
`.github/workflows/merge-gate.yml` at the pinned Agent Ops SHA, which checks out
only the trusted canonical policy and evaluator.

The bridge first resolves the event's PR HEAD in a read-only job and immediately
publishes an `in_progress` `agent-ops / quality-gate` check on that exact HEAD.
Only then does the trusted reusable workflow run the evaluator. Failure behavior
depends on when the failure occurs:

- **Before the in-progress publication** (resolve-job failure or cancellation,
  runner failure before the resolver publishes, or GitHub API
  unavailability while creating the check): the bridge does not replace the
  previous check. A previous completed `success` on that HEAD can therefore
  remain the latest check until the next evaluation; that API availability
  window is an explicit limitation of the GitHub check API. Once the
  in-progress publication succeeds, no later failure path restores an older
  success.
- **After the in-progress publication but before terminal publication** (early
  evaluator validation or policy-consistency exit in `run.py`, reusable-workflow
  checkout/runner failure, or cancellation): no terminal check is posted and
  the in-progress check remains pending as the latest check. Pending still
  blocks a required check, but it is not completed as HOLD/BLOCK.
- **Collection, evidence and decision evaluation** (after the evaluator has
  loaded its validated policy and created the GitHub client): collection,
  evidence and decision-policy errors publish a terminal `HOLD` or `BLOCK`
  check on the same resolved head. If publishing that terminal check itself
  fails or is cancelled, the in-progress check remains pending.

The evaluator:

1. resolves the open pull request from GitHub metadata;
2. reads the canonical profile and the consumer's additive profile from the
   trusted base revision;
3. reads Actions runs and job metadata for the exact required workflow IDs;
4. verifies the workflow file content digest, repository, PR, event, HEAD SHA,
   run identity and required job names;
5. selects the latest run attempt deterministically and rejects ambiguous
   duplicates;
6. reads structured reviewer attestations and binds repository, PR, HEAD SHA,
   reviewer, GitHub commenter association and verdict;
7. when the findings policy is enabled, reads the declared `findings` and the
   referenced follow-up GitHub issues/PRs (labels, state, author association and
   linked follow-up marker), verifying source/PR binding and finding coverage;
8. evaluates the pure decision function and publishes a completed
   `agent-ops / quality-gate` check run on the PR HEAD (`success` for ELIGIBLE,
   `action_required` for HOLD, `failure` for BLOCK).

The configuration is in [`policy.v1.json`](policy.v1.json), schemas in
[`schemas/`](schemas/), and public profiles in [`profiles/`](profiles/).

## Why not simply trust the check name?

A required check name alone is not evidence. The evaluator deliberately does
not treat the presence of an arbitrary green check, `always()`, a workflow
conclusion or a PR-authored file as proof. It verifies the expected workflow
ID/path, required job names, exact revision and the trusted workflow file
digest. It validates expected jobs against GitHub's observed job records and
rejects partial matrix completion.

## Non-blocking findings evidence

The exact-HEAD review attestation may include a bounded `findings` array
(schema in [`schemas/review-attestation.v1.schema.json`](schemas/review-attestation.v1.schema.json)).
It is optional for repositories that have not enabled the findings policy and
mandatory (possibly empty) once `required_review.findings_policy.enabled` is
true. Each finding is `{id, severity, summary, disposition, rationale?,
duplicate_of?, follow_ups?}` with `severity` in P0-P3 and `disposition` in
`follow_up`, `fixed`, `rejected`, `invalid`, `duplicate`. `follow_up` requires
`follow_ups`; every other disposition requires `rationale`; `duplicate` also
requires `duplicate_of`. An attestation cannot downgrade severity: blocking is
derived from the policy's `blocking_severities` (P0-P2 by default).

A follow-up issue or PR body carries exactly one marker pair:

```markdown
<!-- agent-ops-followup:v1:begin -->
{"schema_version":1,"source_repository":"altsun/agent-ops","source_pr":321,"findings":["F1"],"severity":"P3","description":"...","source_review":"...","acceptance_criteria":"..."}
<!-- agent-ops-followup:v1:end -->
```

The payload is validated by
[`schemas/findings-followup.v1.schema.json`](schemas/findings-followup.v1.schema.json).
It must bind the follow-up to the source repository/PR and list every covered
finding id; one follow-up may list several related findings. An issue
follow-up also needs the policy's required label (`non-blocking-finding`),
non-empty description, source review value, acceptance criteria and a severity
not lower than each covered finding. A PR follow-up needs the marker and must
be open or merged. Follow-ups must be authored by an allowed association and
live in the current repository or `altsun/agent-ops`. A closed issue counts
only when completed; a closed unmerged PR does not count. The follow-up must be
created and linked before the original PR merges. A ledger entry, review
comment, TODO or report alone is not tracking.

## Security assumptions and limits

- The bridge on the protected default branch and the pinned Agent Ops commit
  are trusted. A pull request cannot alter the base branch bridge before merge.
- GitHub Actions, GitHub's REST API and the job metadata they report are in the
  trusted computing base. The model check does not prove the GitHub service or
  a runner executed a command correctly.
- Review-marker comments from commenters outside the profile's allowed
  associations are ignored; malformed or stale attestations from trusted
  associations fail closed.
- Findings tracking relies on the current-HEAD reviewer attestation and on
  GitHub issue/PR metadata for the referenced follow-ups. Follow-up issues/PRs
  from untrusted author associations are rejected; a trusted author could still
  create a follow-up that is later abandoned. The gate proves only that
  coverage was recorded and linked before merge, not that the follow-up will be
  completed. A merge does not authorize branch, worktree or ref cleanup (#288,
  #309 remain HOLD).
- The reusable workflow and its checkout action are pinned by full SHA. Fork
  pull requests receive no secrets and no privileged context in the gate.
- `review-gate` is a governance attestation. The gate binds the recorded
  reviewer and verdict to the exact PR HEAD, but the current single-account
  setup cannot cryptographically prove that a comment came from an independent
  person. The distinct reviewer run and its model are recorded on the PR.
- The expected integration is the GitHub Actions application (integration ID
  `15368`). A workflow with `checks: write` can emit a same-app check name.
  Native activation must therefore be assessed with this producer-identity
  limitation in mind; native protection is not claimed as stronger than it is.
- Evaluation is bound to the event's resolved PR head. If the PR advances, the
  older event only posts to the older head; a required workflow run or
  policy-enabled lifecycle event for the new head owns the new head's decision.
- `merge_group` execution is not enabled for this rollout. The reusable
  workflow targets `pull_request` evidence; a repository that enables a merge
  queue needs a separately tested bridge/evidence contract before activation.
- Public repositories do not use `pull_request_target` in this rollout because
  GitHub's default Actions policy rejects it at startup. Immediate draft/
  ready lifecycle re-evaluation is therefore not claimed for public
  repositories until a required workflow runs or the owner approves the
  Actions event policy.
- Private repositories whose GitHub plan returns HTTP 403 for rulesets cannot
  use native enforcement. Their fallback is **AGENT_ENFORCED**, not equivalent
  to server-side enforcement: the agent must run the canonical preflight and
  refuse a merge unless the exact HEAD decision is ELIGIBLE.

## Consumer ownership

The local profile is additive only. It may add required jobs to a canonical
workflow and records repository-specific commands and coverage, but removing a
canonical job or introducing an unknown workflow is rejected. The canonical
workflow file digest is the trust anchor for the commands that actually ran.
For public consumers, Agent Ops owns the canonical profile. For private
consumers, the canonical profile is kept private and read from the trusted base
revision.

See [`CONSUMER-CONTRACT.md`](CONSUMER-CONTRACT.md) for the integration contract,
[`ADR-0001-hybrid-merge-gate.md`](ADR-0001-hybrid-merge-gate.md) for the design
decision and [`ROLLBACK.md`](ROLLBACK.md) for recovery.

## Verification and operational commands

```sh
# Pure decision tests and schema checks
python -m pytest tests/test_merge_gate.py tests/test_nonblocking_findings.py -q

# Bounded exhaustive model check, independent oracle and mutation suite
python -B verification/merge-gate/formal/check.py --mutations

# Non-blocking findings model check, independent oracle and mutation suite
python -B verification/nonblocking-findings/check.py --mutations

# Agent-side preflight (refuses anything except ELIGIBLE)
GH_TOKEN="$(gh auth token)" python verification/merge-gate/preflight.py \
  --repo altsun/agent-ops --pr 123 --output /tmp/merge-gate-report.json

# Read-only drift audit; writes only the requested local report
GH_TOKEN="$(gh auth token)" python verification/merge-gate/drift_audit.py \
  --output /tmp/merge-gate-drift.json
```

The gate is fail-closed on malformed, missing, stale, ambiguous or unavailable
evidence. The evaluator job publishes the decision check and exits successfully
when evaluation itself completed; consumers must read the published decision,
not the bridge job's process exit code. Preflight returns non-zero for HOLD and
BLOCK.