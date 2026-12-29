# Review comment format — canonical policy preview

Risk L1: policy documentation and human-facing comment formatting only; no
software behavior, UI, scanner, automation, review authority or merge gate
changes. The source is Agent Ops main
`06dbf42369d21fee2977f19682443a79553a5c4e`, canonical verification-rule Git blob
`046dd48a645793299cc22b12fe3aa70aaf0835be`. The replacement is restricted to
the existing review-comment template block in
`catalog/rules/core/verification.md`. Reconstituting the exact prior block
must recover the historical canonical Git blob; all other policy bytes,
including screenshot rules and contributor HOLD handoff, are unchanged.

## Specification and bounded verification

For a finding with an observed severity, the leading colored circle and
textual priority must agree: red P0 critical, orange P1 high, yellow P2 medium,
white P3 low. Each numbered finding records location, trigger/evidence, impact
and action, distinguishing confirmed defects from unverified concerns. No
findings is scoped to what was actually reviewed; unexecuted or inapplicable
checks and remaining CI/owner/infrastructure gates are separate. Severity
alone is not a merge authority: material unresolved findings still HOLD and
a low-severity item is not automatically blocking. Actual identity,
independence, full PR HEAD and base, risk, scope, evidence, limitations and
verdict are required in accordance with the existing policy.

The offline checker compares the actual candidate Markdown template and its
literal severity legend with independently transcribed expected fields and
policy statements. It verifies unchanged historical policy bytes by the prior
Git blob digest. The independent bounded oracle is a literal 7×5 acceptance
matrix (four matching icon/priority pairs, green, blue, and an absent icon) combined with the truth
table for four required finding fields. Of 560 worlds (35 pair combinations ×
16 detail-presence combinations), four valid fully specified pairs are
reachable; FP/FN are zero against the literal oracle. No title or field
semantic correctness is modeled; fields are Boolean presence only. Seventeen
actual-source mutations exercise specific missing/mismatched icon (including obsolete green and disallowed blue P3), each-item
scope, numbering, example, missing detail fields, no-findings vs skipped
checks, reviewer independence, severity and remaining authority, and historical
policy drift; every mutation must be rejected for its intended reason. This
is a bounded policy-format check, not an implementation proof or automation
for validating arbitrary GitHub comments.

## Native offline replay

Windows Python 3.12.0, Ruff 0.17.8 already installed; no new dependencies.

- `python -I -B verification/shared-rule/review-comment-template/check.py`
  exit 0, 560 worlds, 4 admitted controls, FP/FN 0, 17/17 intended
  source-mutant refusals.
- `python -I -B -O verification/shared-rule/review-comment-template/check.py`
  exit 0; identical output to normal mode. Explicit checks are retained when
  assertions are optimized out. Compare the JSON output with
  `receipt.windows.json`.
- `python verification/shared-rule/check.py` exit 0, existing 64 membership
  worlds, three mutation checks (21/15/35 counterexamples), 12 profile cases
  and missing-registration control. Existing checker unmodified; scoped
  catalog membership model only.
- `ruff check verification/shared-rule/review-comment-template/check.py`
  and `ruff format --check verification/shared-rule/review-comment-template/check.py`
  exit 0 after formatting the new checker.
- `git diff --cached --check` clean.

## Limits and adoption

No actual reviewer compliance, live GitHub comment rendering, user-interface
change, production data, CI, scanner, deployment, or consumer rollout is tested
or authorized. Screenshot evidence is NOT APPLICABLE because there is no
product UI change. The source-text check cannot establish the semantic quality
of a real finding, independence of an actual reviewer, authenticity of real
evidence, or permission to post, merge, or deploy. A reviewer must still
assess whether the policy prose, literal oracle and candidate agree. No old
comments are changed. Adopt the exact canonical merged revision and blob in
active consumers only after separate authorization and ordinary review, keeping
all consumer-specific rules and historic receipts intact.
