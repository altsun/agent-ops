# Capture benchmark synthetic receipt and child-environment guard

## Defect and scope

Risk L3: the benchmark's original assertions for synthetic provenance, successful silent children and final 30-event count disappear under Python optimization. It also inherited the caller's entire environment except three token names, while labelling the result synthetic. The actual baseline script, invoked with mocked synthetic-only dependencies and optimized bytecode, emitted false receipts for non-synthetic markers, failed/non-silent children and incomplete capture, passing a synthetic secret sentinel to all invoked fake children. No real secret or user fixture was read.

The fix explicitly admits only the existing reviewed synthetic fixture's canonical JSON SHA-256, bounded at 8 KiB, with unique keys and an actual true marker. It uses absolute current interpreter, isolated import mode (-I), temporary cwd/home/data/config/temp roots, and a positive child-environment allowlist; only Windows SYSTEMROOT/WINDIR are copied from parent. Child result must be exactly silent and exit zero, and the outbox must contain exactly 30 pending rows. Errors produce no benchmark receipt under either interpreter mode. Historical timing tables in docs are unchanged; this is not an application capture path change.

## Reproducible evidence

Base `db1bcba1cf0794a03d5490b7b473c0b172ee2550`, baseline Git blob `fc8cac78c74443d5e10949c50464219f01e9a0bb`. Candidate script SHA-256 `f6db89843219c340a937bdbfc847353c2cae85aea2ea692887c81c908c06b486`. Independent oracle over actual candidate functions with mocked OS child and synthetic fixture: 32 admission worlds (one valid, 31 refused), 2,048 environment-subset worlds, five fixture controls including accepted CRLF and rejected false/non-boolean/duplicate/oversize input, three exact source binding controls, nine targeted mutations detected. The marker has redundant hash protection; removing just the marker check is not represented as an independently killed mutant. Native Windows 3.12.0 and isolated Linux 3.12.16 normal/-O returned identical verification receipts.

```sh
python -I verification/capture-benchmark-guard/baseline-replay.py
python -I verification/capture-benchmark-guard/check.py
python -I -O verification/capture-benchmark-guard/check.py
# Exact project must already be installed in a disposable environment:
uv run --offline --frozen python -I scripts/benchmark_capture.py
uv run --offline --frozen python -I -O scripts/benchmark_capture.py
```

Actual independent runtime witness with pinned baseline uv.lock and cached wheel archives: Windows 57/57, Linux 60/60, every installed input archive matched size and SHA256. Exact source package Python files and force-included schemas projected into isolated venv site-packages, not a package-build attestation. Actual normal/-O 30/30 captures each, local temporary outbox, no real provider; Linux network-none container. Windows observed p50/p95 161.1/169.8 and 159.9/165.2 ms; Linux 72.4/78.4 and 77.0/90.2 ms. Observations only, not a comparison to historical performance because environment/import invocation changed. First Linux sandbox attempt failed because a non-executable tmpfs prevented shared-object loading; repeated with execution-enabled scratch tmpfs while retaining network-none/read-only root and no privileges. No production or real user data.

Limits: no general proof of parent executable/runtime identity, arbitrary module provenance, subprocess memory bound, or network isolation on the native Windows host. The benchmark mode uses only synthetic canonical capture and explicit local data roots; Linux witness supplies OS network isolation. The model is bounded and not a proof about all external environment names or OS scheduler behavior. No overall security-gate PASS.
