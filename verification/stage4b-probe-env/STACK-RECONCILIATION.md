# Stage 4B parent/child reconciliation (#125 + #144)

Risk L3, scope restricted to offline verification evidence. This integrates
the existing #125 short-private-temp change and #144 JUnit aggregate change;
neither original parent nor any historical verification receipt is rewritten.
The inputs are the pre-integration #144 head
`011f6aeb97b2f43a119c3c8a94aa0276926821a3` and the #125 head
`3bdf5b517a4f1ac622995ffcd95f0207aa0e767c`. The only overlapping source
conflict was in the environment checker, resolved by running both the
canonical and contradictory counter fixtures with an independent short
private temp path oracle and checking cleanup for either result.

## Exact current source and separate-parent proof composition

- Integrated harness SHA-256:
  `236e2b3a079bc94e6ac661cfec5be89afb4d9ad4dfbf50ece7a9ef028b9c5fcf`.
- #125 baseline SHA-256:
  `ce1e4a63641587f022596713d6491d84bafbd2e4b8cb26052ebad57f8c5aadf8`.
- #144 baseline SHA-256:
  `467ae4ab5884aa43f5e1e817951e68173ff1f7c9d379153a4c659ac92976a8f4`.

The aggregate verifier now compares the integrated harness with the latest
#125 short-temp parent; the definition inventory and unchanged-function
checks establish that the aggregate delta is still limited to the parser
and its helper. The short-temp verifier now compares against the #144
aggregate parent; its exact definition-source comparison permits only
`build_probe_env` and `main` to differ. Its main-wrapper positive fixture
includes canonical aggregate counters. The original identity/status verifier
remains historical and unchanged; see JUNIT-VERIFICATION.md.

## Reproduce (POSIX; Python 3.12.16)

```sh
git show 3bdf5b517a4f1ac622995ffcd95f0207aa0e767c:scripts/stage4b_load_probe.py > /tmp/stage4b-aggregate-parent.py
git show 011f6aeb97b2f43a119c3c8a94aa0276926821a3:scripts/stage4b_load_probe.py > /tmp/stage4b-temp-parent.py
python3 -B verification/stage4b-probe-env/check_aggregate.py --baseline /tmp/stage4b-aggregate-parent.py
python3 -O -B verification/stage4b-probe-env/check_aggregate.py --baseline /tmp/stage4b-aggregate-parent.py
python3 -B verification/stage4b-probe-env/check_short_temp.py --baseline /tmp/stage4b-temp-parent.py
python3 -O -B verification/stage4b-probe-env/check_short_temp.py --baseline /tmp/stage4b-temp-parent.py
python3 -B verification/stage4b-probe-env/check.py
python3 -O -B verification/stage4b-probe-env/check.py
```

Local POSIX Python 3.12.16, all six commands returned 0 on the integrated
candidate:

- Aggregate: 9,072 actual parser worlds, 92 admitted, 8,980 refused,
  368 final predicate worlds, 11 negative controls, 4/4 semantic mutants.
  Both the prior inconsistent counter witnesses were reproduced. The
  independent histogram oracle is unchanged. Normal/-O structured results
  are identical.
- Short temp: 256 bounded output lengths, 1,024 negative controls, baseline
  path 203 bytes vs candidate path 58 bytes, independent path-projection
  oracle, mode 0700, normal and failed-spawn cleanup. Normal/-O structured
  results identical.
- Environment: 32,768 bounded mapping cases, five reason-specific negative
  controls, actual benign Python child, both synthetic wrapper receipt
  outcomes with long output paths and private short temporary directory
  cleanup. Normal/-O both passed.

## Isolated actual interface replay

Tested exact staged fixture tree `d7ccd9933ff9ae7ec0cddd1d50e4d716f1073d31`
(excluding this later receipt update). Git archive tar SHA-256
`b452272be92c0e7d42118a52c392c112c45a6a9aef502b7d0b27b3c982a7fc2e`.
Existing local Python 3.12.16/PostgreSQL 17.12 fixture image
`sha256:7abab9a9ae79e6a7f2408a1a812f009d37335570a9f4fb9c015ebefbffd18024`
was run with pull=never, network=none, read-only root, cap-drop ALL,
no-new-privileges, non-root uid 997 and disposable executable tmpfs for
/job and /tmp. Read-only mounts contained only the exact tree archive and
previously cached dependency wheels. No real DB or provider was used.

The six relevant locked wheels (pytest, iniconfig, packaging, pluggy,
pygments, Ruff) were chosen from the existing cache using the exact lock
and Python platform tags, each size and SHA-256 checked before installation.
Requirements manifest SHA-256
`1b4e9dce927b2df87e586a979ced8c6d11deb4019a58c6ae87a43b62b3e062e8`.
The offline venv used `pip install --no-index --no-deps --require-hashes
--only-binary :all: -r requirements.txt`; `pip check` passed for this
selected subset. This is not a whole dependency inventory or signature
attestation.

Reconstruct the exact Git tree in the disposable container, using the same
tree archive, verify its tree ID after staging, and create a temporary
synthetic local commit solely for the harness clean-checkout preflight.
Do not publish this synthetic commit. With the offline venv activated:

```sh
repo=/job/repo
head=$(git -C "$repo" rev-parse HEAD)
out=/job/output-$(printf '%0120d' 0)
test -z "$(find /tmp -maxdepth 1 -name 'ao4b-*' -print -quit)"
python -B scripts/stage4b_load_probe.py --repo "$repo" --expected-head "$head" --output "$out" --events 10001 --samples 2 --probe-only
test -z "$(find /tmp -maxdepth 1 -name 'ao4b-*' -print -quit)"
python -m pytest -q tests/test_stage4b_load_probe.py
python -m ruff check src tests
```

Observed: actual one selected synthetic database test passed in 23.76s
(JUnit case 23.649s). Wrapper exit 0, verified=true, JUnit error=null,
complete=true, 10,001 events, two samples, private short-temp cleanup
verified by an empty before/after /tmp name inventory. The synthetic
fixture commit was `77294a9fb04b7c752322441fc5926c13fe30e982`, with the
exact staged tree above. Wrapper receipt SHA-256
`a13eb46b0808c3dad4b52fcd756ac734da393789dfcbd7312bea007fbf62fa40`.
Targeted unit tests 12/12 passed. The actual CI lint scope `ruff check src
tests` passed with exit 0 in a second isolated lint-only run.

The expanded direct script lint `ruff check scripts/stage4b_load_probe.py
tests/test_stage4b_load_probe.py` returned exit 1 after the fixture and
unit tests passed. All nine E501 diagnostics are present in both exact
parents and the combined script, identical by code, message and offending
source-line text. No diagnostic was suppressed or reformatted to make it
pass. The complete first-run log SHA-256 is
`90b341a76950795a8311ec8576f43f4c7ba651ebadee1fbb31bab17910477c77`.
The second lint-only run compared both exact parents and candidate and
confirmed all three warning multisets were identical. Sanitized structured
results are recorded in stack-reconciliation-receipt.json.

## Limits

The preceding results are bounded and synthetic, not a production or
whole-security-gate verdict. Actual two-case/100,000-event benchmark and
arbitrary filesystem or report-authority guarantees remain unverified.
Windows is not a supported runtime for this POSIX probe. No external
provider calls, scanner/gate changes, deployment, or permission to merge
are implied. The recorded native test tree precedes only the later
documentation receipt update; exact final commit identity, independent
review and ordinary hosted CI remain separate gates.
