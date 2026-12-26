# Version-only child environment evidence

Risk L3: the operator explicitly chooses the local Codex executable for a version-only query. The previous path passed the parent environment to the process, even though the query needs no credentials or unrelated application variables. This proof demonstrates that exposure with a synthetic child, not real credential access or an actual Codex invocation.

Baseline `db1bcba1cf0794a03d5490b7b473c0b172ee2550`. Candidate validates a strictly resolved regular file before invoking the fixed `--version` argument. The minimal environment preserves operator PATH and, on Windows, SYSTEMROOT/WINDIR/PATHEXT to retain ordinary wrapper compatibility. All other names are excluded. The result still labels trust and hooks unknown/unverified.

## Reproduce

```sh
python -I -B verification/install-plan-probe-env/check.py
python -I -B -O verification/install-plan-probe-env/check.py
pytest -q tests/test_install_plan.py
```

The checker binds exact source bytes (normalized LF checkout), reconstructs prior bytes and independently enumerates 2 platforms × 1,024 key-presence cases. The separate allowed/forbidden-key oracle detects forward-all (2,030 divergent cases) and drop-PATH (1,024 divergent cases) mutants. At the actual invocation boundary, replace only the process execution with a benign local Python child that reports environment key names: baseline forwards the fixture marker and PYTHONPATH/NODE_OPTIONS; candidate excludes all three. Two missing/directory paths fail before spawn, and two invalid version outputs fail for the intended reason. Fixed argv, timeout and unknown trust output remain.

| Environment | Formal cases | Targeted pytest |
|---|---|---|
| WSL Python 3.10.12 | 2,048, both mutants detected, 4 negative controls | Linux Python 3.12.16: 6 baseline / 8 candidate passed |
| Native Windows Python 3.12.0 | same | 6 baseline / 8 candidate passed |

Normal and optimized formal receipts byte-identical within each platform. Linux checker log SHA-256 `be231703480c66599ad944be47ffd35fcc3220d99087228b305d1f952baa6993`; native Windows redirected log SHA-256 `4fbe0ca9aa76eaed0c20bedc98a97a2901c2fae22da5c104a7fa05a56ad6df44`. Linux isolated test image `sha256:16e2bc1b990d74f9df087a052bbcfdd95e2392722534fce9465d47cb11936b7d`, exact prior source/test projection from git archive SHA `864917a2ecf720ae3745a5c45c4f30cc1defdd5ca5155f8fec8bce1290061523`. Linux pytest logs baseline `4b4745ab015b850ce8a676a147e4f8195e772f647bded79bba21d982a287ba42` / candidate `28dc6d5399d1981687db3d419b9bcba5286cae926208993213af8e03278ceb43`; native logs baseline `f376a1c0129432ed164c829b88c6f5a7e7d9be853cd33713b3768a0f254f9377` / candidate `dbc441b6bbdce55f5d84d2ab782c4f91d7b107848d0d0d80c81805c279b357ba`. Native pytest emitted the same pre-existing asyncio deprecation warning before and after.

Limits: operator-selected executable and PATH are trusted inputs; Windows batch wrappers may invoke a shell implicitly, and wrappers depending on excluded environment variables may fail. Actual Codex/wrapper compatibility, arbitrary executable authenticity, filesystem isolation or whole security admission are not established. No actual Codex/API use, private data, production or network service. Full hosted CI and exact-head independent review remain required.
