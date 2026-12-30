# Review comment format — canonical policy preview

## Revision 2 — agent-neutral policy and reviewer registry (current)

Risk L2: the shared policy changes and the catalog renderer behavior changes
(when `core/verification` is selected, `resolve` renders a validated reviewer
designation block from `catalog/agents.yaml` into the managed `AGENTS.md`). The
review comment format, automation, review authority, merge gate and live review
behavior are unchanged.

Base main is `4fcc290ab8b2c1f1b3a458ff846e52cfa75b5cf7`. The policy no longer
lists agent names or model IDs. Every agent-managed PR keeps the independent
reviewer requirement; the reviewer model is looked up by the creating agent's
stable `agent:<slug>` attribution in the generated `## Reviewer designations`
section, with a designated default for unlisted agents and an explicit
fail-closed blocker when no model is designated. Independence is defined as a
separate reviewer run with its own context; a same-model-family invocation is
permitted only when the governing policy designates that model for the role, and
the observed model ID is recorded. The registry is the single source of truth:
`mana` maps to `gpt-6.2-astra`, `deepseek` maps to `deepseek-flash`, and the
default is `gpt-6.2-astra`. Adding an agent is one registry entry; no policy
prose, checker or test change is required.

The offline checker no longer reconstructs a historical policy blob by reversing
per-agent edits. It keeps the revision-1 literal severity legend, template
fields and bounded 560-world format oracle; checks the agent-neutral policy
statements, including the independence and fail-closed clauses; requires the
rule text to contain no registered slug, display name or model ID; and validates
the registry schema. Its controls add a synthetic third agent (must pass without
editing the rule) and reject missing fields, invalid slugs/models/display names
and unknown keys. Actual-source mutations exercise each policy invariant and
agent enumeration.

Executed on Windows Python 3.12.0 against the working tree:

- `python -I -B verification/shared-rule/review-comment-template/check.py`
  exit 0: 560 worlds, 4 admitted controls, FP/FN 0/0, 29/29 policy-mutant
  refusals, 8/8 registry controls; current output is in
  `receipt.windows.generic-reviewer.json`, SHA-256
  `83de2f1c0207d23b47fb8c99d9f33e5e5054fe098999abb9335cb676bd59b413`.
- `python -I -B -O verification/shared-rule/review-comment-template/check.py`
  exit 0, output byte-identical to normal mode (same SHA-256).
- `python -B verification/shared-rule/check.py` exit 0 (64 membership worlds,
  three mutation checks, 12 profile cases, missing-registration control).
- `python -B verification/shared-rule/contributor-hold-handoff/check.py` exit 0;
  the contributor HOLD section is unchanged.
- `python -m pytest -q -p no:cacheprovider tests/test_catalog.py` PASS: 38
  passed, 2 skipped.
- `python -m pytest -q -p no:cacheprovider tests/test_coderabbit_distribution.py
  tests/test_github_pr_workflow_acceptance.py` PASS: 55 passed, 2 skipped.
- `python -m ruff check src tests verification/shared-rule/review-comment-template/check.py`
  exit 0; `python -m ruff format --check verification/shared-rule/review-comment-template/check.py`
  exit 0.
- `python -m mypy` PASS.

Limits: the source/registry/format checks do not prove any actual reviewer is
independent, invoked the designated model, followed the template or posted a
comment; they grant no execution, review, merge or deployment authority. The
renderer change only adds the generated section to the managed output. No
consumer was synchronized and no live review is claimed. The revision-1 proof
and `receipt.windows.json` remain historical.

## Revision 1 — message format and severity circles (historical)

Risk L1: policy documentation and human-facing comment formatting only; no
software behavior, UI, scanner, automation, review authority or merge gate
changes. The source is Agent Ops main
`06dbf42369d21fee2977f19682443a79553a5c4e`, canonical verification-rule Git blob
`046dd48a645793299cc22b12fe3aa70aaf0835be`. The replacement is restricted to
the existing review-comment template block in
`catalog/rules/core/verification.md`. Reconstituting the exact prior block
must recover the historical canonical Git blob; all other policy bytes,
including screenshot rules and contributor HOLD handoff, are unchanged.

## Specification and bounded verification (revision 1, historical)

This section records the revision-1 proof; that checker was replaced by the
revision-2 checker above.

For a finding with an observed severity, the leading colored circle and
textual priority must agree: red P0 critical, orange P1 high, yellow P2 medium,
white P3 low. Each numbered finding records location, trigger/evidence, impact
and action, distinguishing confirmed defects from unverified concerns. No
findings is scoped to what was actually reviewed; unexecuted or inapplicable
checks and remaining CI/owner/infrastructure gates are separate. Severity
alone is not a merge authority: material unresolved findings still HOLD and
a low-severity item is not automatically blocking. Actual identity,
independence, full PR HEAD and base, risk, scope, evidence, limitations and
verdict are required in accordance with the policy as it stood at revision 1.

The revision-1 offline checker compared the candidate Markdown template and its
literal severity legend with independently transcribed expected fields and
policy statements. It verified unchanged historical policy bytes by the prior
Git blob digest. The independent bounded oracle is a literal 7×5 acceptance
matrix (four matching icon/priority pairs, green, blue, and an absent icon)
combined with the truth table for four required finding fields. Of 560 worlds
(35 pair combinations × 16 detail-presence combinations), four valid fully
specified pairs are reachable; FP/FN are zero against the literal oracle. No
title or field semantic correctness is modeled; fields are Boolean presence
only. Seventeen actual-source mutations exercised specific missing/mismatched
icon (including obsolete green and disallowed blue P3), each-item scope,
numbering, example, missing detail fields, no-findings vs skipped checks,
reviewer independence, severity and remaining authority, and historical policy
drift; every mutation had to be rejected for its intended reason. This is a
bounded policy-format check, not an implementation proof or automation for
validating arbitrary GitHub comments.

## Native offline replay (revision 1, historical)

Windows Python 3.12.0, Ruff 0.17.8 already installed; no new dependencies. The
recorded revision-1 checker was replaced by revision 2; these are its results:

- `python -I -B verification/shared-rule/review-comment-template/check.py`
  exit 0, 560 worlds, 4 admitted controls, FP/FN 0, 17/17 intended source-mutant
  refusals; output matched `receipt.windows.json`.
- `python -I -B -O verification/shared-rule/review-comment-template/check.py`
  exit 0; identical output to normal mode.
- `python verification/shared-rule/check.py` exit 0, 64 membership worlds,
  three mutation checks (21/15/35 counterexamples), 12 profile cases and
  missing-registration control.
- `ruff check verification/shared-rule/review-comment-template/check.py`
  and `ruff format --check verification/shared-rule/review-comment-template/check.py`
  exit 0.
- `git diff --cached --check` clean.

## Limits and adoption (historical)

For revision 2, see the limits above. The revision-1 record remains: no actual
reviewer compliance, live GitHub comment rendering, user-interface change,
production data, CI, scanner, deployment or consumer rollout was tested or
authorized. Screenshot evidence is NOT APPLICABLE because there is no product
UI change. The source-text check cannot establish the semantic quality of a
real finding, independence of an actual reviewer, authenticity of real evidence,
or permission to post, merge or deploy. A reviewer must still assess whether
the policy prose, literal oracle and candidate agree. No old comments are
changed. Adopt the exact canonical merged revision and blob in active consumers
only after separate authorization and ordinary review, keeping all
consumer-specific rules and historic receipts intact.
