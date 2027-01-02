# Native Ruleset Activation Package

Package status at preparation: **PREPARED_NOT_APPLIED**. The historical
planning inputs below describe that preparation, not current live settings.
See the [2027-01-02 public ruleset observation](OBSERVED-20270102.md) for
subsequently observed active installations. This document does not change live
GitHub settings or certify complete native acceptance. Any further activation
or configuration change requires separate explicit owner approval after its
workflow evidence is verified.

## Package contents

- [`current-public-snapshot.json`](current-public-snapshot.json): read-only
  current rulesets, branch-protection responses and branch rules for the nine
  public repositories. HTTP 404 is recorded as a response, never inferred as a
  missing protection. The snapshot contains no private repository metadata.
- [`activation-plan.json`](activation-plan.json): proposed additive ruleset for
  each public repository, the exact check context, expected integration,
  branch target, preserved rulesets, rollback and idempotency policy.
- [`ruleset-template.v1.json`](ruleset-template.v1.json): version-controlled
  payload template.
- [`../../verification/merge-gate/drift_audit.py`](../../verification/merge-gate/drift_audit.py):
  read-only live comparison and classification.

## Proposed target architecture

- **baseline-protection**: preserve each existing pull-request, deletion and
  non-fast-forward ruleset.
- **quality-gate**: add `agent-ops-quality-gate-<repository>` with required
  check context `agent-ops / quality-gate`, integration ID `15368`,
  `strict_required_status_checks_policy: true`, no bypass actors and the
  default branch as the only target.
- **review-gate**: the gate itself requires a current-HEAD independent review
  attestation before it reports ELIGIBLE. Do not add a native
  `required_approving_review_count` that the single owner account cannot
  satisfy; preserve any existing review rules and exceptions.
- **release-integrity**: preserve all existing release-branch, tag, signing,
  provenance and narrow-writer rulesets. No release rule is removed or widened.

## Lockout prevention checklist

1. Verify the bridge workflow exists and is active on the default branch.
2. Verify the bridge pin and `policy-revision` are the same full merged SHA.
3. Verify one real PR has an actual `agent-ops / quality-gate` check run with
   the expected name and a successful ELIGIBLE decision.
4. Verify a negative control (missing/skipped/failed evidence) is blocked or
   held and does not produce ELIGIBLE.
5. Verify bypass actors remain empty; do not add an admin bypass.
6. Keep existing baseline/release rulesets untouched.
7. Prefer activating one public repository first, confirm rollout does not
   lock out the owner or Dependabot, then activate the remaining approved set.
8. If any native ruleset API call returns 403, stop and report the plan/quota
   limit; do not reinterpret it as "no protection".

## Idempotency and read-only validation

Create a ruleset only when a ruleset with that exact name is absent. If one
exists, compare its target, conditions, enforcement, rules and bypass actors;
if different, stop for owner review instead of overwriting. Existing rulesets
are never patched by this package. Run the drift auditor before and after any
approved activation and compare its JSON reports. Repeated dry-run plan
generation must produce the same payload.

## Post-activation acceptance

For each activated repository verify: the ruleset exists and is active; the
required context is present; the integration ID is `15368`; bypass actors are
empty; default-branch target is exact; a normal PR with ELIGIBLE evidence can
merge; a PR with a missing/skipped/held check remains unmergeable; existing
release/tag rulesets are unchanged; post-merge CI is green. If any check is
unverified, report `PARTIAL` or `UNVERIFIED`, not `NATIVE_ENFORCED`.

## Integration-identity limitation

The current producer is the GitHub Actions application. A pull-request
workflow granted `checks: write` can emit a same-app check name. The trusted
base-branch bridge and content-bound evaluator are the intended producer, but
server-side rules cannot distinguish same-app producers. This is a material
residual risk. Do not claim stronger provenance until a dedicated GitHub App
or an approved organization-level trusted-workflow mechanism is available.

## Actions event policy prerequisite

GitHub's default public-repository Actions policy rejects
`pull_request_target` at startup. The public rollout bridges therefore use
`workflow_run` plus trusted `issue_comment` only. If immediate draft-to-ready
lifecycle re-evaluation is required, the owner must separately approve and
enable the repository Actions event policy for `pull_request_target`; this
mission does not change that setting. Until then, a ready transition is
evaluated when a required workflow runs for that transition or a trusted review
comment triggers the bridge. Native ruleset activation must not be represented
as complete while this prerequisite is unverified.

Private repositories that receive HTTP 403 for rulesets are not eligible for
this package. They remain `AGENT_ENFORCED` through the canonical preflight,
which must refuse merge unless the exact-HEAD decision is ELIGIBLE. This is
not a native-enforcement equivalent.
