Preserve unrelated user changes. Stage only reviewed files. Commit and push when
requested; production deployment and global installation require explicit scope.

## No force-push

Never force-push any ref, including an agent-owned or PR branch. This is a
hard stop, not an approval-dependent default. Do not use forced push flags,
forced refspecs, mirror pushes, GitHub API force updates, or other mechanisms
to replace published history. Do not skip or disable a hook to get an update
through, or delete and recreate a ref as a substitute for a forced update.

If the remote branch moved, fetch and integrate its current tip before a
normal fast-forward push. If integration is inappropriate, preserve the
existing branch and propose a separate branch or report the blocker. Keep
ordinary authorized deletions separate from replacing published history.

The repository-local [pre-push hook](../../../.githooks/pre-push) blocks
non-fast-forward branch updates and replacement of existing non-branch refs
after installation. See [setup and limits](../../../verification/no-force-push/README.md).
This policy also applies when a push tool does not run local Git hooks.

## Post-merge cleanup

After a pull request is merged, verify the post-merge CI result where applicable,
the integrated revision, and that its branch is no longer needed by another PR,
worktree, or user. Clean up the merged remote branch and any unneeded local
branch and agent-owned local worktree. Before deletion, confirm there are no
unintegrated commits, uncommitted or untracked changes, active user work, or
protected/default/release/shared refs. Use ordinary non-forced deletion and do
not bypass hooks. If uncertain, retain the branch or worktree and report why.
Verify cleanup results; do not remove user signing keys, credentials, or Git
configuration.

Decision examples (assuming cleanup is authorized):

| Observed facts | Decision |
| --- | --- |
| Merged revision verified, applicable main CI passed (or CI is not applicable), and all ownership, integration, cleanliness and ref-use checks pass | Eligible for ordinary cleanup; verify the result. |
| Main CI failed, pending or unknown when applicable, or integrated revision unverified | Retain; report the unresolved check. |
| An open PR uses the branch as its base, or a worktree or user still needs it | Retain the needed branch or worktree. |
| Unintegrated commits, uncommitted or untracked changes, active user work, or a protected/default/release/shared ref | Retain; do not force deletion. |
| Checks are uncertain, an ordinary deletion fails, or a hook blocks it | Retain; report why, without bypassing the hook. |

## Source code provenance

- Preserve author, co-author, license and copyright records. Never backdate,
  impersonate, re-sign someone else's work as your own or rewrite published
  history to add signatures. Report gaps in historical evidence.
- Use an approved signing identity for new human commits and signed annotated
  release tags. Verify the release commit and tag against independently trusted
  keys, exact repository, tag name and reviewed full commit ID. Document bot
  and platform signatures separately. Missing keys or unsupported verification
  block attestation. Never import secrets or silently fall back to unsigned work.
- Bind the exact release source archive and formal verification evidence to
  that commit with SHA-256. Retain the manifest and an independently verified
  timestamp receipt over its digest outside the source repository. Retain PR,
  CI and release references as corroboration. Commit dates and Verified badges
  alone establish neither first authorship nor publication time.
- Before release and monthly, audit each in-scope repository for signed commits,
  protected default branches and release tags, force pushes, deletion and bypass
  rights. Record scope, observation time, exceptions and evidence. Unknown or
  stale controls block a positive finding. Keep an independent access-controlled
  backup of refs and evidence and periodically test restoration offline.
- Report gaps before release. Never change settings, schedule jobs, publish
  evidence, contact timestamp services or transfer source without authorization.
