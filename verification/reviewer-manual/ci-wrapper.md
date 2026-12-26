# Bounded CI wrapper and non-vacuity

Parent: `1637ffe6f14e960b6fe0a56a72d4db1a0ee885de`.
Hosted Windows job 160249551308 (run 51834132761) failed only at
`ManualTests::test_formal_checker` with a 15-second subprocess timeout
(734 passed, 14 skipped, 1 failed, 3 deselected). The original checker
source and its 648 source combinations, 40 claim transitions and five
mutation controls are unchanged. The API, Ubuntu client, Windows Node and
OSV jobs passed on that run.

Property: the test succeeds only for a completed checker with exit 0
and its exact non-vacuous receipt; timeout, nonzero exit or missing,
partial or extraneous stdout fails. The subprocess budget is finite
(60 seconds, chosen as 4x the old cap and well below the client job budget);
it affects only this formal-checker invocation, not the pilot's own
15-second CLI cap, review limits or security checks.

Commands from the repository root:

- `python -I verification/reviewer-manual/check-ci-wrapper.py`
- `python -I -O verification/reviewer-manual/check-ci-wrapper.py`
- `python -m pytest tests/test_run_deepseek_review_manual.py::ManualTests::test_formal_checker -q`

The independent truth table exercises the actual test method through a
synthetic subprocess boundary: 30 worlds, one positive and 29 negatives.
Four targeted mutations (old budget, unbounded budget, ignored exit,
ignored receipt) must all be rejected. The oracle independently checks
the complete argument list and timeout. The model makes no claim about
provider calls or production state.

Native Windows Python 3.12.0: three original checker invocations reached
exit 0 and the complete receipt in 3.095, 2.691 and 1.339 seconds.
Candidate actual pytest test: 1 passed in 0.95 seconds (3.349 seconds
wall-clock including process startup); both formal wrapper modes passed.
WSL Linux Python 3.10.12: both wrapper modes passed; actual unchanged
checker returned its full receipt in 0.585 seconds. These timings are
local observations, not guarantees of hosted runner scheduling. Hosted
Windows acceptance of the changed wrapper must be checked at its own
new HEAD; no timeout is an automatic success.
