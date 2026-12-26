# Local benchmark command deadline (L3/L4 bounded)

## Defect and scope

The previous collector used a blocking read and a timer that killed only the immediate child. A descendant inheriting stdout could keep the caller blocked after the timeout. This is a defensive fix for the offline historical reviewer benchmark only; it does not launch DeepSeek, Codex, a bot, or a real provider. Git environment, object and diff checks, planner, scoring and dispatch policy remain unchanged. Python 3.12+ is already required.

Direct-child nonblocking stdout, one reader, byte cap, monotonic deadline, one-byte oversize sentinel, finite direct-child cleanup and stdout close. A timeout, oversized response, read error, or nonzero child status yields no admitted output. The deadline constrains the collector after process creation returns; OS process creation/kill failures, scheduler latency, process-tree termination, executable provenance and caller authority are **not** proven. No memory bound for subprocesses is asserted. The descendant in the synthetic fixture exits itself.

## Formal evidence

Baseline main `db1bcba1cf0794a03d5490b7b473c0b172ee2550`, source Git blob `b7f0f64ec16dab70429523659a1b40c8d7844a93`. Replay hashes exact frozen source and executes only the old function with harmless Python child/descendant. Native Windows baseline timed out only after 1.579 s (configured 0.2 s); isolated Linux baseline 1.549 s. Candidate actual inherited-writer timeout about 0.203 s Windows and 0.200 s Linux. Timings are observations, not a universal real-time guarantee.

Independent prefix/clock oracle exhaustively evaluates 9,600 bounded event streams (three events of empty/temporary-blocking/1/2-byte data, byte limits 0–4, deadlines 1–5 abstract ticks, child exit 0/3 and delay 0–2); 531 successes, 3,969 invalid, 5,100 deadline refusals. Real collector is invoked with a scripted clock/pipe; its outputs, exceptions, single-owner close and bounded direct-child cleanup must agree. No real external process is launched by the model. Six targeted mutations (deadline guard, byte bound, exit status, close, kill, nonblocking mode) must be detected. Three exact source-admission controls verify the imported path and pinned SHA-256 (accept correct, reject same bytes at a different path and wrong digest). Twelve explicit controls cover partial output on read failure, nonblocking setup failure, interruption cleanup and nine invalid byte/time budgets. Separate actual subprocess witnesses exercise inherited writer with delayed EOF and zero/exact/oversize/nonzero output. Explicit validation uses exceptions, not optimization-disabled assertions. Existing benchmark unit and formal checks are retained.

Commands (from repo root):

```sh
python -I verification/reviewer-benchmark-deadline/baseline-replay.py
python -I verification/reviewer-benchmark-deadline/check.py
python -I -O verification/reviewer-benchmark-deadline/check.py
python -m unittest discover -s tests -p test_deepseek_review_benchmark.py
python verification/reviewer-benchmark/check.py
```

Native Windows Python 3.12.0: all 15 unit tests, existing formal 10,368 eligibility, 1,536 observation, 10 controls, 516 LF, 126 byte/exit, one timeout, 688 known anchors, 16 inter-hunk, 16 renderer metadata cases passed; normal/-O 9,600 worlds, six mutants, three source-admission and twelve additional controls passed. Isolated network-none Linux Python 3.12.16/Git 2.52.1 passed the same unit/formal suite and controls. The baseline replay requires the pinned base object. Security gate remains distinct from scoped regression acceptance.
