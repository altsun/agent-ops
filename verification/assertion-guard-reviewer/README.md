# Offline reviewer verification assertion availability (L3)

Base: agent-ops db1bcba1cf0794a03d5490b7b473c0b172ee2550; tree 18f5403cd6c8a29343290c9ff1d7d919fd85abf7.

Scope: three documented standalone synthetic verifiers in reviewer-guard, reviewer-pilot and security-review. The existing bodies exercise the pure approved-claim and fake dispatch predicates and synthetic fixture admission, not live provider transport. The source and fixture dependency bytes are pinned in scope.json. Exact open PR filenames were checked; none intersects this batch. PR #119, PR #127, and the Codex OTLP dependency surface affected by PR #116 are not included. The reviewer benchmark's Git/subprocess harness and native/browser/live verifiers are deliberately deferred.

Risk: optimization can remove ordinary assertion checks from standalone verifier scripts. This is evidence-integrity hardening, not a whole-security-gate pass, a scanner result, a live reviewer authorization, or a general claim about the behavior of Python.

Invariant: first executable statement after docstring/future imports explicitly rejects optimized mode; all original assertion-bearing body bytes remain intact. Independent known-answer interpreter modes distinguish ordinary, isolated, -O, -OO and environment optimization. A valid synthetic tail must succeed with assertions enabled, while a false assertion must fail. Under optimized mode both must be refused before body activity. Removing the guard produces a false-PASS witness; moving it past an independent harmless marker permits an early effect and is caught. The actual guarded scripts refuse all optimized modes without executing their original bodies.

Run the rerunnable evidence in an isolated offline checkout:

    python -B verification/assertion-guard-reviewer/check.py
    python -O -B verification/assertion-guard-reviewer/check.py
    python -B verification/assertion-guard-reviewer/check_manifest.py
    python -O -B verification/assertion-guard-reviewer/check_manifest.py

Three files x seven modes = 21 bounded cases, 42 projected synthetic executions, 15 actual optimized-entrypoint refusals, 6/6 removed/late mutants and 3 source-byte negatives. The manifest requires exact base HEAD and exactly three unique reviewed paths before candidate reads. The independent CLI harness accepts the exact scope, rejects empty/omitted/duplicate/wrong-HEAD/substituted manifests for intended reasons, and reproduces then detects a zero-target false-PASS witness if the admission callsite is bypassed. Both modes give 2 positive controls, 10 negatives and 2 mutant detections, with byte-identical receipts. The methods are bounded execution and source/AST projection, not a theorem about arbitrary Python interpreters.

Normal offline regression replay (only from the exact pinned source/fixture projection):

    python -B verification/assertion-guard-reviewer/check_regression.py

The helper verifies scope/dependency hashes and synthetic fixture markers, reconstructs the original bytes by removing only the reviewed guard, executes six normal synthetic runs in disposable projections, and requires exit-zero and exact output parity. Review this scope before running; use an isolated network-none environment. Existing full model outputs are preserved: 351 reachable states/8424 guard checks/5 mutants; 101 states/7272 guard checks/6 negatives; 1024 admission states/3 weakened gates.

Evidence runtime: Python 3.12.16, already-present image sha256:f4a31709c79ea38eafccf1234211e87d36625b5f9752d3df28319b43b48c0f23, network none, read-only mounted projection/root filesystem, temporary /tmp, dropped capabilities, no privilege escalation. No native, live provider, external credentials, scanner, CI, production or deployment actions were performed. This adds scoped local evidence for three more verifiers; remaining assertion-bearing scripts and security admission remain unresolved.
