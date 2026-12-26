# Stage 4B JUnit aggregate consistency

**Current integrated replay:** see [STACK-RECONCILIATION.md](STACK-RECONCILIATION.md)
for exact baselines and current commands. The source pins and receipts below
document their historical single-change scopes; replay those with the
corresponding historical source and verifier revision.

Risk **L3**, verification-evidence integrity only. Parent #125 exact
`d2b901da4845e4b811d89c10d23e5cd462c05875`. The formerly admitted
identity-correct synthetic reports did not require consistent summary
counters. Replaying two ordinary inconsistent/incomplete fixtures against
the isolated parent parser demonstrated a false positive at the final
receipt predicate. The new parser requires the four canonical counts for
each suite, reconciles them with the admitted case states, and, if the
outer wrapper declares any of the four counters, requires all four to
match the whole report. Status elements outside a direct testcase are
refused. Existing regular-file/read bound, UTF-8, DTD refusal, exact case
identity, direct status, finite duration, child exit and completion checks
are preserved. No actual report, secret, production endpoint or database
outside the disposable fixture is used.

## Reproduce

From the repo root with the parent commit available:

    git show d2b901da4845e4b811d89c10d23e5cd462c05875:scripts/stage4b_load_probe.py > parent.py
    python3 verification/stage4b-probe-env/check_aggregate.py --baseline parent.py
    python3 -O verification/stage4b-probe-env/check_aggregate.py --baseline parent.py
    python3 verification/stage4b-probe-env/check.py
    python3 -O verification/stage4b-probe-env/check.py
    python -m pytest -q tests/test_stage4b_load_probe.py

Use byte-preserving redirection and keep the temporary parent file outside
the checkout when exercising the real clean-checkout harness. The historic
identity/status verifier remains unchanged and replayed on its exact
historical input as directed in JUNIT-VERIFICATION.md. Its normal/optimized
stdout SHA-256: `260b86df1ebba21892306d5c9fe07c858bf9b6d69d2a68d563be736dfe983f4f`.

Independent oracle: the one/two synthetic case status assignments are
enumerated before XML generation; a histogram over those labels defines
the expected counters. Cartesian enumeration of declared 0..2 count
vectors for standalone/wrapped and partitioned two-suite reports gives
9,072 actual parser worlds (92 admitted, 8,980 refused), plus 368 final
predicate worlds. Eleven malformed/missing/lexical or misplaced-state
negative controls and all four targeted mutants are refused for the
specified reasons. Two inconsistent baseline discrepancies are witnessed;
the existing verifier separately proves 32,768 environment worlds with
five controls and executes the actual wrapper on positive and negative
synthetic counter receipts. WSL Python 3.10.12 (supplementary) and
network-none Python 3.12.16 normal/optimized ran successfully; unit tests
9/9. Baseline source SHA-256
`853227b2c8e8947a3f3d25126d97b111e1bb7a3ec52908140862807c5f7cb0fd`;
candidate `467ae4ab5884aa43f5e1e817951e68173ff1f7c9d379153a4c659ac92976a8f4`.

## Actual interface witness

Exact four-file candidate fixture tree
`f3a74cf6d993c736858be3da9ca2062508c68a45`, excluding this later
documentation receipt. Git archive SHA-256
`76a7f4bce83288a958aae4d06099431fca5bc208eb8648518579625e9baf477d`;
60 already cached lock-selected Linux wheels verified by size and SHA,
no dependency download. Requirements manifest SHA-256
`fda60590f2372fb28951922c6ebf1dc4bb4b0e3424db2114d637d28cea27399d`.
Existing local Python3.12.16/PostgreSQL17.12 container
`sha256:7abab9a9ae79e6a7f2408a1a812f009d37335570a9f4fb9c015ebefbffd18024`,
network-none, nonroot, read-only root, isolated tmpfs, all caps dropped.
Reconstructed exact disposable tree, temporary local commit and locked
offline environment; run `python scripts/stage4b_load_probe.py --repo
<disposable-checkout> --expected-head <fixture-head> --output <new-output>
--events 10001 --samples 2 --probe-only`. One real selected test passed
in 20.34s, verified=true, JUnit error=null, pytest exit=0, 10,001 events.
Sanitized log SHA-256
`de0dc8af1981ea40decf42907c3bdf0fd5cf619cc333491e9f5086c4171bc947`.
The candidate parser with actual pytest-generated counters is admitted.

Limits: POSIX-only harness; native Windows is not an applicable runtime.
Actual original/two-case or 100k workload not rerun; finite model covers
their receipt identity/count semantics, not performance or production.
The XML parser does not authenticate report authorship, child process
authority or all filesystem races. No scanner finding is suppressed,
and no claim is made of complete security gate or production clearance.

Three targeted parser regressions were then included in the ordinary
pytest suite (explicit POSIX-only scope; no Windows parser admission claim).
Unchanged runtime source, staged tree `f5328e9d1517e9856b8a3466b6a1700cd4ea97ba`
before this final documentation line: the same pinned network-none
Linux environment ran Ruff and all 12 targeted unit tests successfully.
Log SHA-256 `a94d0639d6ae6bff348b3a96625bd459e05067c9aa34d64d64e0130338f78d34`.
