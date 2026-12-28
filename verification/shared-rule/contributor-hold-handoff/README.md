# Contributor HOLD follow-up and maintainer handoff: scoped policy evidence

L1 documentation-only canonical shared-rule change, based on exact Agent Ops
`541a2d9d4a090a0fa4af7036d06978830b5f764d`, previous verification rule blob
`342cb5bcf6cf8a1dd880ba7d22f8315dfdc7f65a`. The owner requested an initial
seven elapsed days of genuine contributor HOLD, a courteous reminder, then a
second seven elapsed day grace period before a maintainer handoff. The new
section appends to the canonical verification rule; existing merge/independent
review/evidence/authority rules are preserved. It does not replace the separate
unclaimed-issue policy and is not a change to Git rules or any live workflow.

## Contract and model

A candidate action is admitted only for a current, actionable contributor
HOLD on an active, owned, open external-contributor PR, complete evidence, no
intentional draft or unrelated blocker, current exact HEAD, no ongoing work,
extension or competing work, and a fresh recheck. The first clock threshold is
exactly 604800 UTC seconds after the latest verified HOLD notice, observed
HEAD change and policy adoption. The second threshold is exactly 604800
seconds after the actual posted reminder on the same full HEAD, not the first
threshold or scheduled attempt. Missing, conflicting, future or incomplete
data do not permit action; unknown authority does not authorize communication
or handoff. The reminder may be considered only after the first threshold,
and handoff only after the second; both decisions are advisory eligibility,
not actual API calls or permission to auto-close, delete refs, push, merge,
dispatch CI or bypass required checks. A changed HEAD resets review; credible
intent/extension/competing work pauses intervention.

The independently specified scope oracle is a literal single admissible
tuple across seven finite fields; the temporal oracle is a known-answer table
of boundaries (before, at, after) over explicit clock anchor permutations and
actual reminder delays at zero, five seconds and two weeks. Each checks the
pure decision model, not GitHub, a real clock or an automation. Individual
reason-specific examples test exclusion, unknown state, wrong current/reminder
SHA, time, ambiguous comment, duplicate-risk, authorization and activity.
Sixteen deliberately weakened modeled rules are each witnessed by a
known-answer case; 18 mutation witnesses include distinct active intent,
extension and competing-work stops. The positive witnesses reach reminder and
authorized handoff decisions and both wait states, not just universal HOLD.
Consumer-copy portability check rejects the relative local link and requires
the canonical Agent Ops evidence path plus the consumer AGENTS.md pinned revision.
The section SHA check binds the model's named policy text, not a proof that
natural language equals executable behavior. Unknown fields are represented
by explicit null/invalid types in the bounded model; not all possible
external timeline or human interaction sequences are included.

## Reproducible offline evidence

```sh
python -I -B verification/shared-rule/contributor-hold-handoff/check.py
python -I -B -O verification/shared-rule/contributor-hold-handoff/check.py
ruff check verification/shared-rule/contributor-hold-handoff/check.py
```

Windows CPython3.12.0 and WSL Ubuntu-22.04 CPython3.10.12 normal/-O all exit0,
Ruff exit0. The final exact section hash is
`a915642dd62692448f5999181c13228fdaf390f17f74b50d0f8a4300b6a12652`.
Result (all four runs identical):
```json
{"live_pr_actions": 0, "model_mutants": 16, "mutation_witnesses": 18, "policy_section_sha256": "a915642dd62692448f5999181c13228fdaf390f17f74b50d0f8a4300b6a12652", "reason_specific_controls": 43, "scope": "bounded policy model only", "scope_admitted": 1, "scope_fn": 0, "scope_fp": 0, "scope_worlds": 5832, "temporal_cases": 144, "temporal_fn": 0, "temporal_fp": 0, "temporal_reachable_decisions": 7}
```

The existing canonical policy is a byte-identical prefix. This candidate
does not edit an actual contributor PR, contact anyone, post reminders or
handoffs, add scheduling/automation, change a consumer pin, mutate GitHub,
run a scanner, use a paid service or deploy. No UI change; screenshots not
applicable. No full CI run locally; no application behavior changed. Consumer
adoption inventory is read-only and separate; a later reviewed pin/snapshot
rollout must consider each exact repository and existing authority. The
model is not evidence of real contributor inactivity, trusted platform
timestamps, complete pagination, actual message delivery, current permission
or safe external writes. A future implementing automation would require its
own risk assessment, durable idempotent receipts, concurrency and integration
controls, and explicit owner scope; no such implementation is included.
