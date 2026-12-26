# Callback probe stdout admission — L3 evidence

## Property and scope

The opt-in callback probe previously buffered all child stdout via
`subprocess.run(stdout=PIPE)`, then parsed its complete output. At base
`db1bcba1cf0794a03d5490b7b473c0b172ee2550`, a mocked child with valid session/turn
metadata and 8,388,609 bytes returned success. This is a synthetic resource
admission observation; it is not a claim about a real provider or executable.

The candidate admits at most 8,388,608 bytes of stdout payload (not a whole
process-memory ceiling). The caller owns one nonblocking pipe, reads at most the
remaining payload allowance plus one byte to distinguish exact-cap EOF from
overflow, enforces the deadline while reading/waiting, refuses nonzero exit or
read/setup failure, clears its buffer, closes the pipe, and attempts bounded
direct-child cleanup. No incomplete transcript is parsed. No thread is left
owning the pipe. Existing opt-in, authentication, command flags, and SQLite
scope remain unchanged. Process creation itself, operating-system scheduling,
child kill failures, descendants' lifetimes, whole-process memory and actual
Codex provider behavior are outside the proved property.

## Executable verification

Source SHA-256: `d7a6719e4041dcbd74910af7ac03666cfec23ade075952826ea040821da01d44`.

From repository root with dependencies and local source on Python path:

```sh
PYTHONPATH=src python verification/callback-output-bound/baseline-replay.py
PYTHONPATH=src python verification/callback-output-bound/check.py
PYTHONPATH=src python -O verification/callback-output-bound/check.py
PYTHONPATH=src python -m pytest -q tests/test_callback_probe.py
python -m ruff check src/agentops/callback_probe.py tests/test_callback_probe.py verification/callback-output-bound/
python -m mypy src/agentops/callback_probe.py
```

The baseline replay needs the pinned base Git object locally; its subprocess
boundary is mocked (zero actual provider calls). The independent prefix oracle
is derived from the sum of lengths and concatenation of accepted chunks,
not the implementation's subtraction guard. The bounded capture oracle
derives outcomes from the event sequence, capacity and declared exit outcome;
it drives the actual candidate function with a synthetic clock, direct child
and pipe. Its small finite domains do not prove OS timing or arbitrary process
scheduling. Positive/negative non-vacuity: full-cap accepts, overflow refusals,
read failure, nonzero exit and timeout are all reachable. Actual synthetic
process and anonymous pipe tests on both OSes provide independent interface
evidence; held-open writer after direct child exit is tested repeatedly.

## Result

- Native Windows Python 3.12.0: focused pytest 17 passed + 13 subtests, exit 0.
  Baseline synthetic mock replay accepted 8,388,609 bytes as expected.
- Isolated Linux Python 3.12.16, network disabled, same candidate source:
  focused pytest 17 passed + 13 subtests, Ruff and mypy PASS. No provider call,
  no real local telemetry data, no production access.
- Both OSes normal and optimized independently produced the same receipt.
  Prefix model: 3,069 sequences, 6,795 accepted transitions, 1,857 refusals,
  1,212 exact-bound and 924 one-over witnesses, zero mismatches.
  Four actual helper mutations rejected.
- Capture model: 1,872 scenarios, 115 accepts, 115 nonzero, 825 overflow,
  702 read errors, 115 wait timeouts; zero mismatches. Five actual capture
  mutations rejected (close, exit status, kill, nonblocking setup, exact-bound
  truncation). The verifier additionally rejects three source-identity negatives
  (alternate path with identical bytes, wrong digest, missing path) before model
  execution. Results are fail-closed without relying on Python assertions.
- Code scanner process-launch authority remains a separate trust scope; this
  is not an assertion of overall Snyk replacement or security-gate PASS.
