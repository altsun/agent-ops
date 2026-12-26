# Stage 4B offline probe child environment isolation

**Current integrated replay:** see [STACK-RECONCILIATION.md](STACK-RECONCILIATION.md)
for exact baselines and current commands. The source pins and receipts below
document their historical single-change scopes; replay those with the
corresponding historical source and verifier revision.

Risk L3: environment isolation of a verification harness, no application or deployment change. Base db1bcba1cf0794a03d5490b7b473c0b172ee2550. The old harness copied arbitrary parent variables to the local pytest child except a short denylist. The candidate reads only five explicit POSIX runtime configuration keys, assigns isolated home/temp paths in the new output directory, and reconstructs the required fixture keys. Existing preflight, exact checkout, argv, test selection, result gate and database fixture are unchanged. No actual credential value read or tested.

## Invariants, verification and limits

Run from repository root:
    python verification/stage4b-probe-env/check.py
    python -O verification/stage4b-probe-env/check.py

The checker supplies only synthetic mappings. Independent oracle derives exact output keys/values; tracked mapping rejects iteration and any read outside the allowlist. For all subsets of 13 permitted/forbidden keys and four event/sample endpoints, 32,768 bounded cases each normal/optimized passed. Five controls reject extra unrelated key, wrong home, wrong Python path, incorrect fixture value, and omitted PATH. Positive witness includes a valid synthetic child plus the actual main wrapper with synthetic preflight/process/pytest result, verifying the child mapping and isolated directories. Baseline witness shows arbitrary unrelated marker inherited by the old rule. Explicit exceptions remain active under -O. An actual benign Python subprocess checks synthetic key visibility only.

Native WSL Python 3.10.12 (additional compatibility observation; not a supported project runtime) and container Python 3.12.16 (image sha256:f4a31709c79ea38eafccf1234211e87d36625b5f9752d3df28319b43b48c0f23) passed normal and optimized checks. The container is network-none, unprivileged, read-only, with bounded temporary storage. Checker SHA256 4624aafd7e9eabd75dbc01589739de7fa5e5f42eff485cd9086d2bac9cf182fb. Source SHA256 before 3b1e09516ab806fcf4307d26a73582f5ecaf812a239b4867377b4cc1d107176b, candidate 5e9849b9572f7afb3aae20783ef335e7cfeb54b871d70fe9dc5446cd1cf44f1e.

Actual POSIX fixture: disposable local Git tree ee635c194cca73e13dd5409caf5b72785243f891 (485 regular source files; source+checker candidate, excluding this later receipt). Python 3.12.16 / PostgreSQL 17.12, existing isolated fixture image sha256:7abab9a9ae79e6a7f2408a1a812f009d37335570a9f4fb9c015ebefbffd18024, network-none, bounded CPU/memory, read-only container root and disposable tmpfs. Run from that disposable checkout:
    python scripts/stage4b_load_probe.py --repo "$repo" --expected-head "$head" --output "$out" --events 10001 --samples 2 --probe-only

First attempt pytest passed (22.84 s), but external receipt printing failed because of quoting; no complete wrapper receipt claimed from that attempt. One bounded repeat used the same fixture tree, synthetic commit dc31905ad4409b013d74ff95fe9eadf992328c1f. It exited zero, one actual probe test passed in 22.09 s, verified=true, pytest_exit_code=0, cases=1, events=10001, complete=true. Sanitized log SHA256 cc9686dd667f4a3941a59b2c1533e53349ee1e6c56055ab58d1b91f87d0b0015. No 100,000-event or original-load-test acceptance claim.

Semgrep CE 1.188.0, same pinned 555 rule files, isolated comparison of one original/modified harness file. Before and after seven raw findings with the same rule-count multiset, no parse diagnostic; the subprocess audit still fires. This is mitigation of arbitrary environment forwarding, NOT suppression or adjudication of remaining scanner findings. Before SHA256 34c43bae906b0e86c230e7f96a63ad341a00979ecb40aa2f72cbe57a843b6fad; candidate SHA256 5fa50d1d307bce3c42d2c256023a4a7e819a75f3aee016d0af9b1f14264a0912.

Scope limits: caller-provided values of five allowlisted configuration keys are not authenticated. The checker does not evaluate other subprocess paths, XML parsing, or whole-system security. No production, live credential, external database, paid API, whole-repository security conclusion, or release attestation. Hosted CI and independent exact-head review remain separate.

## Short private temporary directory follow-up

The exact prior reviewed head `d2b901da4845e4b811d89c10d23e5cd462c05875`
derived all three child temp variables from the user-selected output directory.
The existing PostgreSQL fixture adds a temporary directory and socket
filename beneath that path, so a long output directory can exceed a local
Unix socket path bound. The correction keeps the output and home directories
unchanged, creates a new private temporary directory with an explicit short
POSIX base (`/tmp`), passes it through the existing allowlisted environment,
and cleans it after the child completes or its launch fails. Ambient temp
variables remain excluded. This assumes a usable local POSIX `/tmp` and the
existing non-root preflight; it is not a general filesystem sandbox.

Run from a byte-preserving checkout with the exact prior source object:

```sh
git show d2b901da4845e4b811d89c10d23e5cd462c05875:scripts/stage4b_load_probe.py > /tmp/pr125-baseline.py
python3 -B verification/stage4b-probe-env/check_short_temp.py --baseline /tmp/pr125-baseline.py
python3 -O -B verification/stage4b-probe-env/check_short_temp.py --baseline /tmp/pr125-baseline.py
python3 -B verification/stage4b-probe-env/check.py
python3 -O -B verification/stage4b-probe-env/check.py
```

Observed on Python 3.12.16 POSIX: 256 bounded output-path cases and 1,024
negative controls, independent exact environment oracle, actual nested
temporary-directory paths of 203 bytes on the old source and 58 bytes on
the candidate, mode 0700 and cleanup after normal and simulated failed
spawn, using the real wrapper with synthetic process/JUnit/metrics fixtures.
Both modes returned the same structured result; the prior 32,768 environment
cases, five negatives and synthetic child/main controls passed in both modes.
The definition-source comparison admits exactly the two changed definitions
(`build_probe_env` and `main`); the JUnit parser and gate predicate are
byte-identical. The unchanged historical JUnit verifier was also replayed
against its exact prior baseline and reviewed head: 3,770 identity worlds,
144 gate worlds, 41 parser cases, and 17 negatives, normal/-O identical.
That historical evidence remains scoped to those original source bytes. Native PostgreSQL and real Unix socket binding were not executed
for this follow-up (unavailable local binaries and sandbox socket restriction).
The observed filesystem path lengths are not a claimed database or general
socket-compatibility PASS. No live DB, provider or private project was used.
