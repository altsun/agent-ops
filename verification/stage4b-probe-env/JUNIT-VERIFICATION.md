# Bounded JUnit report admission for the Stage 4B probe

Risk L3, isolated probe only. This follow-up builds on #125's reviewed environment change, exact parent `ed5849a91b61445ed9a32f4f416f676292f58641`; no changes to the child environment or DB query behavior. Existing report acceptance must not be inferred from the number of passing test cases alone. Require the exact one or two selected test names, reject duplicate/missing/nested or ambiguous statuses, enforce finite nonnegative durations, reject malformed UTF-8/XML and harmless DTD declarations, bound the post-open read to 2 MiB, require a regular POSIX file and refuse symlinks/FIFOs. Invalid reports are recorded as failed evidence with a controlled error in run.json.

Reproduce in a clean disposable checkout, with the parent commit present locally:

```sh
git show ed5849a91b61445ed9a32f4f416f676292f58641:scripts/stage4b_load_probe.py > baseline.py
git show d2b901da4845e4b811d89c10d23e5cd462c05875:scripts/stage4b_load_probe.py > historical-candidate.py
python3 verification/stage4b-probe-env/check_junit.py --baseline baseline.py --candidate historical-candidate.py
python3 -O verification/stage4b-probe-env/check_junit.py --baseline baseline.py --candidate historical-candidate.py
```

This historical verifier intentionally binds the former parser; the later aggregate admission verifier has its own evidence. Use byte-preserving redirection (e.g. Git Bash); do not convert source line endings. `junit-receipt.json` is the exact portable verifier output. Source SHA-256 baseline `5e9849b9572f7afb3aae20783ef335e7cfeb54b871d70fe9dc5446cd1cf44f1e`; candidate `853227b2c8e8947a3f3d25126d97b111e1bb7a3ec52908140862807c5f7cb0fd`. WSL Python 3.10.12 normal/-O receipts byte-identical. 41 actual parser cases, including 36 non-passing result statuses, 17 reason-specific controls, and 3,770 finite actual identity/status worlds (36 identity admissions, 3,734 refusals). On admissible identity worlds, 144 gate worlds, 3 PASS. Independent DOM oracle and multiset identity oracle. Synthetic inputs and isolated temporary paths only.

Actual integration: reconstructed the 486 tracked content blobs of #125 with candidate source and updated synthetic environment checker changed; disposable Git fixture tree `e74b2fb2482cae6003b4ed7136901f27b6559cc6`. Existing local Python 3.12/PostgreSQL 17 test image `sha256:7abab9a9ae79e6a7f2408a1a812f009d37335570a9f4fb9c015ebefbffd18024`, non-root, network-none, read-only root, cap-drop all, no-new-privileges, disposable tmpfs and locally isolated PostgreSQL fixture. Run `python scripts/stage4b_load_probe.py --repo <disposable-checkout> --expected-head <fixture-full-sha> --output <new-isolated-output-dir> --events 10001 --samples 2 --probe-only`. One actually selected case passed in 22.31 seconds, wrapper verified true, exit 0, metrics complete true, 10,001 events. No real DB, production, provider calls, network service, or extra scanner.

Limits: two-case and 100k actual workloads not rerun; identity model bounded to named synthetic cases, resource/read cap not proof of arbitrary filesystem race immunity, and no general security or provenance clearance. No merging or gate waiver.

Independent review follow-up: the previous checker stub used a fictional case name and lacked file-open primitives; updated it to the exact expected synthetic case and real temporary-file functions while keeping the tracked synthetic environment. The parser now refuses nested status tags, with an explicit ordinary nested-status negative control. The existing `check.py` also re-executed in the same isolated image normal and `-O`: 32,768 bounded cases, five negative controls, synthetic child and main wrapper PASS. Both stdout streams match after normalization of exactly one ephemeral fixture directory line; normalized SHA-256 `acf32c01b7d2e21143c69d3561ae6d45b2a9d4a72c91e698ef8d63d8c7dd369c`. The raw temporary path differs by design. Actual final Docker probe passed again as above.
