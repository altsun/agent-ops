# No force-push: contract and verification

The shared Git rule forbids force-push commands even on agent and PR branches.
The local Git hook independently rejects history-rewriting ref updates.
These are complementary: a standard `pre-push` hook sees ref and object-ID
tuples, not the original flags. A forced command that would produce a
fast-forward or unchanged tip is prohibited by policy but indistinguishable
from a normal push by this hook.

## Install per checkout

From the repository root:

```sh
git config --show-origin --get-all core.hooksPath
```

If no hook path is configured **and** the checkout has no existing
`pre-push` hook (check the path reported by
`git rev-parse --git-path hooks/pre-push`), enable the supplied hook directory:

```sh
git config --local core.hooksPath .githooks
```

Check the effective path with `git config --show-origin --get core.hooksPath`.
If you already have hooks, keep them: chain this executable into the existing
`pre-push` and pass it the original arguments and full ref stream. Every
chained check must see its own copy of the stream and a refusal from any check
must abort the push. Do not overwrite other hooks, alter global settings,
or use a different write path to work around a refusal.

The hook checks the tip Git was offered by the remote, not a tracking branch
that might be stale. If it cannot prove ancestry, fetch the branch and
integrate normally. Separate, authorized branch or tag deletion is not a
non-fast-forward update; the hook does not grant authorization to delete
anything or replace history by deleting and recreating a ref.

A local hook cannot enforce a repository-wide rule: it runs only in
configured Git clients. GitHub/API writes and other clones need their own
policy and server-side branch/tag protection. The hook does not configure
GitHub, check user permissions, or enforce GitHub's transaction semantics.
See [Git's hook contract](https://git-scm.com/docs/githooks#_pre_push) and
[GitHub's available rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets#block-force-pushes).

## Evidence

**Risk L3:** prevents the loss of previously published history. Inputs are
Git's native ref tuples. For an existing branch whose old and candidate
objects are commits, an update may pass only if the advertised remote tip
is an ancestor of, or is identical to, the candidate. New refs and no-ops
can pass. Existing non-branch ref replacements are denied. Malformed tuples,
unavailable branch objects, or ambiguous ancestry cannot satisfy this
contract. A single refused tuple vetoes the push before transmission.

`check.py` exhausts every graph respecting a fixed topological order of
four nodes and all old/new pairs (1,024 cases). Dynamic ancestor-set
propagation is compared to independent explicit parent-path traversal. The
model has reachable advance, no-op and refusal witnesses; its oracle rejects
always-allow, reverse-ancestry and direct-parent-only mutants. It models
ancestry, not all of Git or online races. The real-hook checks independently
map a generated merge DAG to Git commits, and compare native outcomes with
the oracle. Additional vectors test create/delete/no-op handling, existing
tag and notes replacements, malformed tuples, missing objects, a non-commit
object, replace-ref isolation, and 40- and 64-hex Git object formats. Real
pushes target only a disposable local bare repository: an ordinary branch creation and fast-forward
are accepted, while Force, Force-with-Lease and a mixed refspec containing a
rewrite are refused. The last test verifies that not even the valid new ref
was sent when one update was refused.

From the repository root, with Git available:

```sh
sh -n .githooks/pre-push
python -B verification/no-force-push/check.py
uv run pytest -q tests/test_no_force_push.py
```

Local Linux Git 2.56.1: PASS, 1,024 model cases, 3 model mutants rejected,
47 real hook vectors, 2 permitted and 3 blocked pushes. The native hosted
Windows runner, uninstalled/bypassing clients, and GitHub enforcement are
not covered by that local result. The test is included in the normal
Ubuntu/Windows Python matrix; no workflow permissions or deploy triggers are
changed. No repository, remote service, or machine-wide Git configuration
was modified by the verifier.
