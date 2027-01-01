# Verification record for #238

**L3 for the timing and evidence invariants.** An edit to this example cannot change a live gate. A mistaken PASS could still mislead someone assessing evidence. The claim and assumptions are in [README.md](README.md).

Tested implementation `e541d2ef5cf1cbfc64e578499cd42e51e6bb3750`. This record is an additional documentation change. Check the PR for the final head and fresh results on that exact revision.

I checked main `90ddda97f2edaa4af1473a4227571a4d66cf97fd` before implementation. The fork branch starts at `b9983562c3220dcab4df976ab9170d946d113ae5`. The fork could not import the intervening release workflow. All 19 changed files concern the separate release pilot. The shared verification files and catalog are identical. I compared the five new files and nine relevant source, configuration and instruction files against the implementation commit before testing.

## What ran

Linux x86-64, Python 3.12.3, isolated user and temporary storage, no network. From the repository root on 1 January 2027, both Python modes exited 0 for each script. No skipped cases. Ruff 0.17.8 with the project configuration also exited 0 for both checks.

~~~sh
ruff check verification/shared-rule/evidence-matrix
ruff format --check verification/shared-rule/evidence-matrix
python -ISB verification/shared-rule/contributor-hold-handoff/check.py
python -ISBO verification/shared-rule/contributor-hold-handoff/check.py
python -ISB verification/shared-rule/evidence-matrix/verify.py
python -ISBO verification/shared-rule/evidence-matrix/verify.py
python -ISB verification/shared-rule/evidence-matrix/mutate.py
python -ISBO verification/shared-rule/evidence-matrix/mutate.py
~~~

## Labeled outcomes

[Independent expectations](labels.json) were agreed on the issue before implementation. Actual results follow. All three fields and the exact reason sets matched.

| Case | Behavior | Policy | Decision | Reasons |
| --- | --- | --- | --- | --- |
| complete | SUPPORTED | OBSERVED | PASS | none |
| expired | SUPPORTED | UNVERIFIABLE | HOLD | policy:stale |
| current-q | SUPPORTED | CONTRADICTORY | HOLD | policy:conflict |
| lock-only | SUPPORTED | UNVERIFIABLE | HOLD | policy:no-runtime |
| survivor | SUPPORTED | OBSERVED | HOLD | failed:f-early |
| early | COUNTEREXAMPLE | OBSERVED | HOLD | timing:1209616 |
| not-run | UNVERIFIABLE | OBSERVED | HOLD | behavior:NOT RUN |
| old-review | SUPPORTED | OBSERVED | HOLD | review:revision |

False admissions **0/7**. False rejections **0/1**. Eight cases have little power to estimate an error rate elsewhere. Repetitions and controls below are outside these denominators.

## Other checks and limits

- **Time.** The real offline checker’s public decision function returned WAIT_GRACE and HANDOFF_ELIGIBLE. Subtracting 604817 from each input gives 604799 and 604800 elapsed seconds. Seven 24-hour days equal 604800 seconds. These are reachable witnesses on both sides under the same unchanged assumptions. Editing the original comparison by one second in each direction produced respectively an early handoff at 1209616 and late grace at 1209617. Both source mutants rejected, zero survivors. The independent duration calculation shares the UTC inputs and the seven-day assumption.
- **Finite model.** Under the fixed target and trusted synthetic sources, the allowed set in the [product](verify.py) has one member. It requires the first value on each of four axes. Exhaustive evaluation of 3 run sets × 4 policy sets × 4 reviews × 4 control sets admitted exactly that member and held the other 191. This verifies that finite property only. The original standalone checker also passed its own 5,832 scope and 144 temporal cases.
- **Risk and independence.** Four complete inventories pass. All 53 distinct single omissions retain the named gap through L4 where applicable. Relabeling the edit cannot remove the L3 floor. Wrong head, base, checker, caller, inputs, environment, expectation, session, component, source, reviewer or scope, conflicting observations, replay and unknown freshness all had targeted controls.
- **History.** Stale policy plus two surviving mutations held for three reasons. A fresh policy left both failures. Repairing either left exactly the other. Repairing both cleared the reasons while retaining history. Both input orders passed. An unrelated later success, cross-target repair or same-time repair failed to erase the failure.
- **Matrix source edits.** [mutate.py](mutate.py) rejected all nine edits for their intended reasons. The all-HOLD edit rejected the one good case. Seven relaxations each admitted one bad case. Clearing every failure on a single repair still scored 0/7 and 0/1 on the eight labels. The separate history check caught the missing late failure. Zero survivors or unrelated failures credited.
- **Scope.** Only local fixtures and fixed source copies entered the isolated run. The checker, validator and mutation checks together took about nine seconds including setup. No runtime caller or performance path changes. NOT APPLICABLE here are UI screenshots, L4-only operational work, live reminders, takeover or policy activation. The L4 inventory itself is tested.
- **NOT RUN** on Windows because no Windows environment was available. Full product tests, hosted CI and independent reviewer checks were not run by the author here. Real identity, effective enforcement and actual authority remain unverified. Merge remains on HOLD for the repository’s own review and gates.
