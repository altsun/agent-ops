# No force-push: contract and verification

The shared Git rule forbids force-push commands even on agent and PR branches.
The local Git hook independently rejects history-rewriting ref updates.
These are complementary: a standard `pre-push` hook sees ref and object-ID
tuples, not the original flags. A forced command that would produce a
fast-forward or unchanged tip is prohibited by policy but indistinguishable
from a normal push by this hook.

## Install without replacing other hooks

From a **standalone clone** root, inspect the effective configuration and path:

```sh
git config --show-origin --get-all core.hooksPath
git rev-parse --path-format=absolute --git-path hooks/pre-push
```

If the first command reports any value or configuration error, stop and
inspect it instead of switching directories. A configured path can be
shared by multiple repositories. If the repo uses linked worktrees, the
default hook directory may be shared too: resolve the path in each worktree
and decide whether the change should apply to all users of that directory.

If the first command reports no configured value (exit 1), this is a
standalone clone, and the default destination does not exist, install only
the new file. These commands leave all other hooks and Git settings intact:

```sh
hook=$(git rev-parse --path-format=absolute --git-path hooks/pre-push)
if [ ! -e "$hook" ] && [ ! -L "$hook" ]; then
    (set -C; cat .githooks/pre-push > "$hook") && chmod +x "$hook"
fi
```

If a `pre-push` already exists, retain it and compose the checks rather than
overwriting it. Each chained check must receive the original arguments and
its own copy of the entire ref stream; a refusal from any check must abort
the push. Do not change `core.hooksPath` to add this one hook, alter global
settings, or use a different write path to work around a refusal.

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
changed. A separate disposable-clone check confirmed that switching the whole hook
directory suppressed an existing pre-commit sentinel, while installing only
the new file preserved the sentinel and refused to overwrite pre-push.
No user repository, remote service, or machine-wide Git configuration was
modified by verification.

### Verifier admission (L3)

These two standalone verifiers use assertions to evaluate their evidence.
A Python runtime that disables assertions is outside their admissible input
domain. Both entrypoints must stop before model or native fixture execution
in that mode, with a nonzero exit and a specific diagnostic. This does not
change the pre-push hook, the composition contract, or any allow/deny policy.

`check-runtime.py` checks the admission property over six named runtime
settings (the two admitted settings preserve assertions; the four rejected
settings disable them). Its independent known-answer table derives expected
admission from Python assertion availability, not either verifier's output.
It checks reachable admission and rejection witnesses and rejects three
synthetic model mutants: always admit, always reject, and incomplete
runtime rejection. It then checks both actual entrypoints using subprocess
definition-loading probes with no fixture execution: each accepted probe
must return its unique success marker, and each rejection must return the
intended diagnostic and nonzero exit. Other errors or missing controls
fail the check. The new checker itself uses explicit failure conditions.

Local Linux CPython 3.12.16 / Git 2.56.1, based on main
`db1bcba1cf0794a03d5490b7b473c0b172ee2550`:

- `python -B verification/no-force-push/check-runtime.py`: PASS,
  six admission states, three rejected model mutants, 12 actual entrypoint
  controls (four admitted, eight rejected).
- New regression wrapper executed directly: PASS; its ordinary pytest
  integration runs from `tests/test_no_force_push_runtime.py`.
- Reused the original ancestry and composition models: PASS (1,024 cases,
  three mutants; 54 cases, six mutants and four reachable terminal classes).
- `sh -n .githooks/pre-push` and Python syntax: PASS.
- Checker self-test under an optimized interpreter: same 12 actual
  entrypoint controls and model result; its failure checks remain active.

These are bounded model and import-time admission checks on an isolated
checkout. The pre-existing native push/install fixtures were not executed
in this scoped run; the hook and existing fixture semantics are unchanged.
The local interpreter lacks pytest, so the direct wrapper invocation
exercised the new test but is not a pytest run. Hosted Ubuntu/Windows
results and full application acceptance require separate evidence; no
native Windows verification or server-policy claim is made here.
