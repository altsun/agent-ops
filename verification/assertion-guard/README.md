# Offline assertion availability verification (L3)

Base: agent-ops db1bcba1cf0794a03d5490b7b473c0b172ee2550; tree 18f5403cd6c8a29343290c9ff1d7d919fd85abf7.

Risk: a standalone verifier using ordinary Python assertions can lose those checks when the interpreter is optimized. The four selected scripts are documented standalone offline entrypoints, one of which is run by ordinary CI and the OSV workflow. This is an evidence-integrity change, not a claim about scanner success, production safety or any vulnerability being resolved.

Invariant: the first executable statement after module docstring/future imports must refuse optimization before imports, fixture loading or body effects. The original body (including every assertion) is otherwise byte-identical. The known-answer table uses Python's documented optimization behavior, independently of the candidate guard implementation. Normal execution with active assertions accepts a true synthetic assertion and refuses a false one; optimized execution must refuse both before they run. A late guard is detectably different because an independent harmless marker executes first. Removing the guard produces the synthetic false-PASS witness. These controls establish non-vacuity and catch two distinct guard faults. Identity-tampered inputs fail closed; checked bytes and method are pinned by manifest.json.

Run in an isolated checkout:

    python -B verification/assertion-guard/check.py
    python -O -B verification/assertion-guard/check.py

The checker intentionally uses explicit exceptions, not assertions, and its receipts are identical under both invocations.
Before accessing any candidate file, it requires the exact base HEAD and the exact four distinct reviewed target paths. Empty, omitted, duplicate, wrong-HEAD and substituted-path manifests fail for specific reasons. A separate actual-CLI harness tests the known valid scope, all five malformed scopes and a deliberate bypass of the admission callsite in both normal and optimized interpreters; bypass produces a zero-target false-PASS witness rejected by the independent expected-scope oracle (2 positive, 10 negative, 2 mutant-rejection executions). Run:

    python -B verification/assertion-guard/check_manifest.py
    python -O -B verification/assertion-guard/check_manifest.py

The manifest-control receipts are identical under both invocations. 4 files x 7 interpreter modes = 28 bounded cases, 56 synthetic prefix/tail checks, 20 actual optimized-entrypoint refusals (no candidate body execution), 8/8 removed/late guard mutants and 4 changed-byte negatives. Tested with Python 3.12.16 in an already-present image, network none, read-only root/projection, temporary /tmp, dropped capabilities and no privilege escalation. This is bounded semantic refinement and exact byte/AST projection, not a theorem about arbitrary Python implementations or callers that bypass the entrypoint.

Regression: run the four full synthetic verifiers in manifest.json in the exact baseline and candidate projections with Python 3.12.16 (fixtures and dependencies from the exact base). Eight normal executions exit 0; stdout/stderr and exit status match exactly for each pair. See regression.json. No native Windows, real service, external credential, paid API, scanner or production action was run. An initial narrow P0 fixture-copy failure was corrected by adding both exact tracked fixtures; only the final successful paired run is counted.

Inventory: inventory.json records every one of 41 assertion-bearing Python files under verification/ in exact tracked source, including 6 with guard syntax observed (guard correctness not verified by this patch), these 4, 21 other documented standalone scripts unresolved, 5 native/standalone-test scripts unresolved, 2 browser/export harnesses unresolved, 2 preview-test harnesses unresolved, and 1 no-force-push checker excluded because PR #119 owns that work. Document references are lexical evidence, not authorization to execute scripts. All unpatched entries remain unresolved for semantic optimization acceptance. No pytest rewriting or native behavior claim. A future source change requires refreshed scoped evidence, not editing hashes to force a pass.
