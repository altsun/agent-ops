# Bounded JUnit report admission for the Stage 4B probe

Risk L3, isolated probe only. This follow-up builds on #125's reviewed environment change, exact parent `ed5849a91b61445ed9a32f4f416f676292f58641`; no changes to the child environment or DB query behavior. Existing report acceptance must not be inferred from the number of passing test cases alone. Require the exact one or two selected test names, reject duplicate/missing/nested or ambiguous statuses, enforce finite nonnegative durations, reject malformed UTF-8/XML and harmless DTD declarations, bound the post-open read to 2 MiB, require a regular POSIX file and refuse symlinks/FIFOs. Invalid reports are recorded as failed evidence with a controlled error in run.json.

Reproduce in a clean disposable checkout, with the parent commit present locally:

```sh
git show ed5849a91b61445ed9a32f4f416f676292f58641:scripts/stage4b_load_probe.py > baseline.py
python3 verification/stage4b-probe-env/check_junit.py --baseline baseline.py --candidate scripts/stage4b_load_probe.py
python3 -O verification/stage4b-probe-env/check_junit.py --baseline baseline.py --candidate scripts/stage4b_load_probe.py
```

Use byte-preserving redirection (e.g. Git Bash); do not convert source line endings. `junit-receipt.json` is the exact portable verifier output. Source SHA-256 baseline `5e9849b9572f7afb3aae20783ef335e7cfeb54b871d70fe9dc5446cd1cf44f1e`; candidate `ee6c4e80ec3b26bf01bc71299a1328a5f6483b2459978976daef541125c44df0`. WSL Python 3.10.12 normal/-O receipts byte-identical. 41 actual parser cases, including 36 non-passing result statuses, 16 reason-specific controls, and 3,770 finite actual identity/status worlds (36 identity admissions, 3,734 refusals). On admissible identity worlds, 144 gate worlds, 3 PASS. Independent DOM oracle and multiset identity oracle. Synthetic inputs and isolated temporary paths only.

Actual integration: reconstructed the 486 tracked content blobs of #125 with only the candidate source changed; disposable Git fixture tree `ed7adf2f5d334f446f55830fea9054daa9269050`. Existing local Python 3.12/PostgreSQL 17 test image `sha256:7abab9a9ae79e6a7f2408a1a812f009d37335570a9f4fb9c015ebefbffd18024`, non-root, network-none, read-only root, cap-drop all, no-new-privileges, disposable tmpfs and locally isolated PostgreSQL fixture. Run `python scripts/stage4b_load_probe.py --repo <disposable-checkout> --expected-head <fixture-full-sha> --output <new-isolated-output-dir> --events 10001 --samples 2 --probe-only`. One actually selected case passed in 22.40 seconds, wrapper verified true, exit 0, metrics complete true, 10,001 events. No real DB, production, provider calls, network service, or extra scanner.

Limits: two-case and 100k actual workloads not rerun; identity model bounded to named synthetic cases, resource/read cap not proof of arbitrary filesystem race immunity, and no general security or provenance clearance. No merging or gate waiver.
