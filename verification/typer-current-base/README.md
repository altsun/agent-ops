# Typer current-base replacement proof (L2)

Exact current base 2415ba5ff57e52eb5e72416fa6374fae5c8cb8e7; original signed Dependabot #188 aea0453546a6fd2765a72f335a7ae16869e3e9c1 (old base 7e09dc4bd365c5458d2f67d030ce18ddcf50ebda). Verified original PR diff only three replaced lines (Typer version, source archive and wheel metadata). The old target stanza is byte-identical on the actual current base; exact copy of the original replacement leaves all other bytes unchanged. Current base lock Git blob b2761f051a73b1e5baf9f82b85585499d31163ca, SHA-256 a047f7332cbbe31d4e44df12a6df39f68ca672b73aac5d739f771b7b87966231; candidate lock SHA-256 111086ac2b2ddb8361d0900a71b5922fbf8ee808a9257e645e2c63ed4d05299d. Both parsed locks contain 65 package rows; the independent canonical JSON non-target projection retains all root metadata, other packages, marker and build constraints. Typer runtime constraint remains >=0.15,<1; Windows colorama marker and all dependency names unchanged.

## Rerun

    python -I -B verification/typer-current-base/check.py
    python -I -B -O verification/typer-current-base/check.py

Literal bounded model of target uniqueness, exact version, source/dependency identity, exact artifact metadata and unchanged non-target lock projection. Separate raw byte identity (uniform LF/CRLF projection only), 32 worlds / 1 admission, FP/FN 0/0, seven reason negatives plus one CRLF positive; five actual source-guard mutations, not a fake runtime resolver.

Once the repository's exact pinned uv 0.14.0 is independently verified, use the existing normal offline locked install and current test gates; no engine fallback:

    python -B verification/build-toolchain/check.py --uv-binary
    uv lock --check --offline
    uv sync --locked --offline --require-build-hashes
    uv run --locked --no-sync python -B verification/build-toolchain/check.py
    uv run --locked --no-sync python -I -B verification/typer-current-base/check.py --runtime
    uv run --locked --no-sync python -I -B -O verification/typer-current-base/check.py --runtime
    uv run --locked --no-sync pytest tests/test_cli.py
    uv run --locked --no-sync ruff check src tests
    uv run --locked --no-sync mypy
    uv run --locked --no-sync pytest -m "not e2e"

The actual CLI control uses exact installed Typer 0.30.1 and the local editable source, mocked synthetic report data, two independent JSON/argument-binding positive cases, help, unknown command, invalid period and missing argument controls. No network or actual report provider. Existing CLI suite and OSV/PyPI offline checks remain the normal trusted gate; no new advisory scan requested.

## Initial source-only checkpoint (historical)

Source-only candidate. Pinned uv 0.14.0 executable not found in inspected native/WSL tools; native existing version 0.13.7 cannot satisfy the required exact version. No verified Typer 0.30.1 wheel found in inspected caches. Normal resolver/sync, exact-new-runtime CLI, full current regression NOT RUN; do not treat this static projection as acceptance. Old Dependabot CI and main CI are historical, not exact current-base merged evidence. No dependencies acquired or executed, no paid API, no provider/production, no remote write. Separate authorized ordinary acquisition and actual locked validation are required before publication.

Actual source-only receipt: Windows Python 3.12 and existing WSL Python 3.15 normal/optimized all four exit 0 with identical 32 worlds, 1 admit, FP/FN 0/0, seven negatives, one CRLF positive, five mutants and runtime NOT RUN. Existing toolchain static check.py native normal/optimized exit 0 (1 valid/4,095 refused; 2 setup valid/1,294 refused). Actual uv binary and runtime gates unverified; no local full success claim.

## Authorized exact current-base runtime validation (Windows)

Two separately authorized official public artifacts verified before use. GitHub uv 0.14.0 release asset 898258082 Windows ZIP 15,809,813 bytes SHA-256 4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f; extracted uv.exe 33,031,472 bytes SHA-256 6f6a56ca3972fb9cee588969bb47ae8578c8a19e484eb3cb6bea3aeaca8f4646. Official PyPI exact Typer0.30.1 wheel 124,277 bytes SHA-256 598887a1a4367d0d2ff3d94006e35a60acd410a6911c63d1df4250e70391b0bd; metadata/URL exact, not yanked. Trusted Publishing metadata is not file attestation or cryptographic provenance. No global installation.

Actual verified uv binary gate PASS. Normal uv lock --check --offline exit 0, resolved 65 packages, exact candidate lock unchanged. First offline sync with isolated cache and local approved wheel exited 1 because exact Ruff0.17.8 Windows wheel was not cached (10,492,674 bytes SHA-256 8113402adfdac5d658656755bc8c56f457d28a9396aa6668c97d14df7f6a46d2). Log SHA-256 40b04292cb05a260932dce980c967d708786b1feb9a2c7028cc7f1ff534c89bc. Existing older shared uv cache uses wheels-v7 versus new private wheels-v8. No opaque cache mutation or fallback.

Owner then separately authorized one bounded ordinary locked public sync. Standard Windows CPython3.12 AMD64 marker/tag projection selected 59 runtime/dev wheels (31,091,141 bytes; no ties or sdists), plus four distinct extra build wheels (153,887 bytes; three overlapping runtime packages). Bound 63 distinct selected wheels / 31,245,028 distribution bytes plus registry metadata. Actual ordinary command was uv sync --locked --require-build-hashes --no-python-downloads --default-index https://pypi.org/simple, with supported --no-build-package for each of the 68 nonlocal registry/build names (union of 64 universal lock registry packages and seven build constraints, three overlaps). This rejects source builds of any nonlocal dependency; only the local editable project may build. Process-scoped UV_CACHE_DIR, UV_PROJECT_ENVIRONMENT and existing Windows interpreter; exact public registry and immutable lock/pins. No external registry override present. One normal sync, exit 0; resolved 65 universal rows, prepared 60 in 3m05s, installed 60 (editable Agent Ops plus exact 59 Windows runtime/dev distributions), build used the seven known pins. Log SHA-256 6be7f123b4cb427dc0b6eb86df3436dc7b40d25d044293db5ad7983ff89fb250. No exact transferred byte measurement or general supply-chain attestation. After sync, actual installed version set equals all 60 platform-selected names/versions; canonical sorted set digest c29ba4ea09f0f1df500ca70fb6548eddf9ecb2c0c09525d9da4f70f1da467a94. Actual uv pip check found 60 compatible packages. Lock SHA unchanged. No second sync.

### Actual offline regression receipt

- Exact installed Typer 0.30.1 and this editable source: direct checker --runtime normal and optimized both exit 0, identical 32 worlds/one admit, FP/FN 0/0, seven negatives, one CRLF positive, five guard mutations, six actual independent CLI controls and zero provider calls. Existing tests/test_cli.py: 26 passed in 10.93s.
- Actual pinned toolchain checks normal and optimized both exit 0: 1 valid / 4,095 refused, seven build pins; 2 setup valid / 1,294 refused. Locked Ruff src/tests and selected F/E9 for the new checker exit 0, receipt SHA-256 553124c1e53ff1e74cdd965d7b801b080998c927633233ada9fbbb8e1a436910; mypy 25 source files exit 0, SHA-256 1ebdedca0ca3dea393aa861a90c8e383b74d3a11340e0088ef1aaccc2e6c23f0.
- Actual full native Windows pytest -m "not e2e": 862 passed, 21 skipped, 3 deselected, 1 warning in 339.20s, exit 0; log SHA-256 a332e09ee08f299c69c73f332c6bf74a4e92a3e4060a2a32805c47a8b0308f68. Prior hosted Windows 866/17 skipped is not equivalent to these local prerequisites; four extra local skips remain disclosed, hosted exact Linux/Windows CI required.
- Existing exact native offline OSV reporting check.py exit 0, including 48 uv.lock complete/partial/foreign/empty receipt controls. Native Linux-only check-main-policy.py attempted and exited 1 because /usr/bin/bash is unavailable to native Windows (WinError 2, log SHA-256 f5f22feb644c265418a900341dc8944496f0efb6c67bb839772857bff1c62848). Existing WSL Python3.15.3 supplemental standalone policy check then exit 0: 6,030 workflow worlds, 94 actual shell, 18 negative controls; npm coverage 12/12. WSL PyPI applicability checker with existing packaging26.4: 8 tests run, one documented optional exact-wheel runner integration skipped, exit 0. Bounded PyPI membership 1,536, routes 2,760, 63 actual Bash contexts, 8 policy mutants and other literal controls. This is supplemental pure-fixture verification, not an exact pinned Linux runtime or advisory/security clearance. No actual scanner or provider.

All post-sync checks used locked --no-sync, offline environment; ordinary current-base hosted CI and independent review are still required. This update changes only the intended three Typer lock lines and its rerunnable verification documents. No actual release, deployment, issue, paid API, or bot branch change.
