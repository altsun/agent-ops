# Can this session rely on two timing observations?

A synthetic, offline example for [#238](https://github.com/altsun/agent-ops/issues/238#issuecomment-8278241262). A check can give the right answer twice even when its tests would miss a broken implementation. The example keeps both facts.

**PASS covers only this modeled claim. It grants no permissions.** Nothing consumes the result in the product, CI, review or release path. A successful verification run includes seven expected HOLDs.

## One claim

Assume a complete, unchanged episode with all eligibility conditions met. Notice, observation and adoption occur at second 0 UTC. A reminder actually posts at 604817. Does the [offline checker](../contributor-hold-handoff/check.py) report grace at 1209616 and eligibility at 1209617, with sufficient evidence for synthetic session S under policy P?

| Question | Answers |
| --- | --- |
| What did the original do? | SUPPORTED requires both observations. COUNTEREXAMPLE records a witnessed wrong decision. UNVERIFIABLE covers absent, incomplete or inapplicable observations. |
| What policy took effect? | OBSERVED requires both current loading and enforcement of P. CONTRADICTORY records an applicable different identity. UNVERIFIABLE covers missing, stale or unbound observations. |
| Can S rely on this claim? | PASS requires both positive answers, every applicable control and the designated independent approval. HOLD keeps all recorded reasons. |

A witnessed violation takes precedence over a dispute. A current conflict takes precedence over missing evidence. Neither suppresses the other reasons. The only two recognized clock outputs in this experiment are grace and eligibility. A missing original run reports NOT RUN.

## What is assumed

- [matrix.py](matrix.py) takes immutable, typed records in memory. The fixed target includes full synthetic head and base, checker, caller, environment, clock inputs and expected outcomes. Changing any invalidates applicability here. The example conservatively requires reassessment even on a base-only change.
- [#214](https://github.com/altsun/agent-ops/issues/214) supplies the distinction between distribution and effective policy. P and Q stand for two different canonical fingerprints. The lock-only case has P but no runtime observation. Each reported observation must match S and the observed component versions. Repeated receipt IDs are replay. An applicable Q conflicts even alongside P.
- On a separate evidence clock, “now” is 40. Each runtime observation supplies its own inclusive validity interval. Unknown bounds give HOLD. To model a fresh assessment, replace expired runtime inputs explicitly. Passing stale and new records together keeps the stale reason. Immutable build evidence has no elapsed-time expiry here. Future or missing observation times cannot qualify.
- Only the designated fictional reader in a separate context can record APPROVE for this build and claim after inspecting the full patch, callers and evidence. The author, editor and substitute model cannot qualify. An unknown model leaves designation unverifiable. Source labels, independence, timestamps and identities are assumptions of this closed example. It authenticates no real evidence.
- The [cumulative rules](../../../catalog/rules/core/verification.md) inform the illustrative inventory in `LEVELS`. Each higher level inherits the lower requirements. The example claim has an L3 floor even for an L1 or L2 edit. Lower-level probes exercise only the inventory. Independent approval applies separately. This inventory does not replace the rules.

## Keep a failed check visible

Every control has an evidence reference, build, name, time, expected and actual outcome, source and reason. A repair needs its own unique reference, a later time, a matching control and an explicit link to one failure. A new success without that link clears nothing. The result keeps the full input history.

Try the sequence in `histories` in [verify.py](verify.py). With two survivors and an expired policy there are three reasons. Restoring policy leaves two. Resolving the early mutation leaves the late one. Resolving both permits the scoped PASS. Reversing receipt order must give the same reasons. The last edit in [mutate.py](mutate.py) intentionally clears too much. The eight individual examples alone miss this defect.

## Reproduce

From the repository root in a disposable copy with Python 3.12. No package installation or user configuration is needed.

~~~sh
python -ISB verification/shared-rule/contributor-hold-handoff/check.py
python -ISB verification/shared-rule/evidence-matrix/verify.py
python -ISB verification/shared-rule/evidence-matrix/mutate.py
~~~

Repeat with `-ISBO` for optimized mode. The checks raise explicit errors in both modes. Read the code before running it. Tests write the fixed source edits only to a temporary directory and run isolated Python children. They accept no user files or live sessions.

[labels.json](labels.json) records the [eight agreed labels](https://github.com/altsun/agent-ops/issues/238#issuecomment-8278124077) separately from the validator, in case, behavior, policy, decision and reasons order. The verifier checks their digest, the original checker digest and both boundary outcomes. The mutation run expects a particular assertion **and** the matching error counts. A crash or unrelated failure cannot count as a rejection.
