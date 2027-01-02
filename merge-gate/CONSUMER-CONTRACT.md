# Consumer Compatibility Contract (v1)

A consumer integration consists of:

1. `.github/workflows/merge-gate-trigger.yml` on the protected default branch;
2. a local additive `.github/merge-gate/profile.v1.json`;
3. for public repositories, a canonical profile in
   `merge-gate/profiles/<repository>.json` in Agent Ops;
4. for private repositories, a private canonical
   `.github/merge-gate/canonical-profile.v1.json` in the consumer;
5. at least one existing required verification workflow/job inventory.

The bridge must pin the Agent Ops reusable workflow by a full 40-character
merged commit SHA and pass that same SHA as `policy-revision`:

```yaml
uses: altsun/agent-ops/.github/workflows/merge-gate.yml@<40-hex-merged-sha>
with:
  policy-revision: <same-40-hex-merged-sha>
  head-sha: ${{ needs.resolve.outputs.head_sha }}
```

Never use a branch, tag, short SHA or mutable reference. The bridge must not
check out pull-request code, use secrets, or grant write permissions beyond
`contents: read`, `actions: read`, `checks: write`, `issues: read` and
`pull-requests: read`.

`workflow_run.workflows` must list the exact name of **every** canonical
required workflow. A multi-workflow consumer that lists only one name can miss
the final completion event; `consumer_check.py` rejects that bridge before
rollout. The bridge must also pass the trusted resolver's resolved `head-sha`
to the reusable workflow. `consumer_check.py` accepts inline and block-style
workflow lists but requires the complete set and the resolved `head-sha` input.

`consumer_check.py` requires PyYAML (`pyyaml>=6,<7`, matching `pyproject.toml`
in Agent Ops). A consumer that copies the offline checker from the canonical
source must provide PyYAML in the environment that runs it; otherwise the
checker fails at import before any profile or bridge checks execute.

Public repositories must not add a `pull_request_target` trigger unless the
owner has separately approved the repository Actions event policy. GitHub's
default public policy rejects that event at workflow startup. The public
bridge uses `workflow_run` and trusted `issue_comment`; private or
policy-enabled repositories may add `pull_request_target` for draft/readiness
lifecycle events.

The canonical profile records the expected workflow ID, path, SHA-256 of the
workflow file and every mandatory job display name. For a matrix job, list every
matrix leg explicitly. A conditionally skipped or path-filtered job cannot be
made mandatory for pull requests where it does not run; remove the
`pull_request` path filter only where the repository intends to run that
verification for every PR, and keep push/deployment filters unchanged.

The local profile must include every canonical required job and may add jobs
from an already required canonical workflow. It records the exact commands
used by the repository, with synthetic/offline fixtures only. It must never
include credentials, real user data, production identifiers or private
attachments.

Review evidence is a PR issue comment containing the exact marker block from
[`schemas/review-attestation.v1.schema.json`](schemas/review-attestation.v1.schema.json).
The commenter must have an allowed association (`OWNER`, `MEMBER` or
`COLLABORATOR`). The attestation must name the full PR HEAD SHA and carry an
explicit `APPROVE` or `BLOCK` verdict. A changed HEAD invalidates the old
attestation. This is an attestation, not proof of reviewer intent.

A profile that sets `required_review.findings_policy.enabled = true` activates
the non-blocking findings policy. The pinned Agent Ops revision must then
contain the canonical `findings_policy` configuration; otherwise the gate fails
closed. The attestation must declare `findings` (possibly empty), and
referenced follow-up issues/PRs must be readable by the bridge token and carry
the linked follow-up marker described in [`README.md`](README.md). Follow-up
issues must have the required label and required description fields. The bridge
already needs `issues: read` and `pull-requests: read`; a follow-up in
`altsun/agent-ops` must be public or readable by the consumer token. Enable the
policy only after those prerequisites are verified on the consumer's pinned
revision; a missing, malformed or stale attestation keeps merge on HOLD/BLOCK.

If a required workflow or job changes, the canonical profile's digest and job
list must be updated through the normal trusted review path before the new
workflow can be accepted. A digest mismatch is `INVALID_EVIDENCE`, not a pass.

During a bootstrap where a consumer must change a required workflow's trigger
or fork guard, the canonical profile may be prepared for the pushed consumer
rollout branch before that branch merges. The consumer bridge must remain
absent/unactivated until the new workflow file is on its default branch; never
activate a bridge whose profile digest does not yet match the consumer's
default branch.

Removing the bridge after native activation while the check is still required
is a lockout risk. Follow [`ROLLBACK.md`](ROLLBACK.md) and do not bypass
required checks.