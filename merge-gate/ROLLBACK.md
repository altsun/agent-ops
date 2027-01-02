# Rollback Runbook

Never rewrite published history, force-push, bypass hooks or silently disable a
mandatory check.

## Source or evaluator defect

1. Stop the affected consumer rollout wave and record the exact failing SHA.
2. Keep the canonical merge commit and create a corrective Agent Ops PR; run
   the decision tests, formal checker, mutation suite and real-interface
   integration checks.
3. Obtain independent review on the final corrective HEAD and merge only after
   applicable gates pass.
4. Repin consumers to the corrective merged full SHA in separate normal PRs.
   Do not point consumers at a feature branch or mutable tag.

## Consumer integration rollback before native activation

Revert the consumer rollout commit with a new conventional PR (or close the
unmerged PR and delete its branch under the cleanup policy). Verify the local
profile, bridge and required workflow files are clean. The existing CI and
release workflows must remain untouched. Preserve all unrelated policy pins.

## Consumer integration rollback after native activation

1. Ask the owner to remove only the `agent-ops-quality-gate-<repository>`
   required-check ruleset, through the separately approved administrative
   change. Do not remove baseline PR/deletion/non-fast-forward or release/tag
   rulesets.
2. Verify the resulting branch rules and document the exact rollback ruleset
   deletion.
3. Revert the bridge/profile via a normal PR and verify post-merge CI.

Deleting a bridge while its check is still required causes a lockout; this
order must not be reversed.

## Native ruleset rollback

The activation package is additive. Rollback deletes only the newly created
`agent-ops-quality-gate-<repository>` ruleset. Existing baseline protection,
review, release-branch, tag, signing, provenance and narrow-writer rulesets
must be preserved. Re-run the read-only drift audit and verify that all
unrelated rulesets are byte-for-byte semantically unchanged.

## Evidence and cleanup

Retain the failed SHA, decision report, check-run IDs, independent review
comment, formal receipt and post-merge state in the incident record. Remove
merged branches only after verifying the integrated commit, post-merge CI,
open-PR/worktree use and cleanliness. Never delete a branch needed by another
PR or user.
