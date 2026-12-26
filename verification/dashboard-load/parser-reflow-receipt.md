# Dashboard-load verifier parser compatibility

Risk L1 (lexical reflow in an offline verification assertion, no production/runtime changes); strengthen assurance with an exact inverse projection and the existing L3 synthetic verifier.

Base: db1bcba1cf0794a03d5490b7b473c0b172ee2550.
The conditional expected successful reports/second value remains 0.5 for ok and zero otherwise. The leading zero and spaces resolve Semgrep's partial parse of the compact decimal literal. No scan exclusions, rule changes, or gate changes.

## Reproduction and evidence

On WSL Ubuntu 22.04, Node 24.22.3 and Python 3.10.12:

- Baseline and candidate passed node --check and node verification/dashboard-load/check.mjs. Byte-identical JSON output: SHA256 c099e96cf24c9a5938d60cd9b6982eaadd405f7dd402665893fbd73f4dbf128c. 5,461 rank vectors, 63 accounting cases, 430 ownership states/1,452 transitions, 5 metric negatives, 4 model mutations, 9 fixture negatives, 5 positive fixture cases.
- python3 verification/dashboard-load/check-parser-reflow.py and python3 -O verification/dashboard-load/check-parser-reflow.py both passed. Inverse projection reaches the exact original bytes; four deliberate invalid edits rejected for the intended reason. The independent byte comparison and existing arithmetic oracle establish equivalence for this one change, not whole-app proof.
- Source SHA256 before 9929aa0c9ffa6ac774d83a20d410a7dd5802b0fb09fb69611d1bfae0f0e3d73e, after 1ffd0eef599993af1fcc28b4116a4098267fbbd326481d0df4c95d56f8e1ac96.
- Semgrep CE 1.188.0 isolated network-none container image sha256:5c5e5e81cd00e454dc5776ec7aab7d2c43a641eec0dcbf7a434ef894226af5c8, read-only pinned rule projection (555 rule files, upstream commit bcee624f7732fd29d7fea9a3256a4aa9d3a9bbe3). Same command/inputs except the one source edit: semgrep scan --config /rules --metrics off --disable-version-check --no-git-ignore --json --jobs 2 verification/dashboard-load/check.mjs. Exact one path scanned both, 195 applicable rules baseline, one existing finding preserved by rule/path/line identity. PartialParsing diagnostic 1 -> 0. Both scanner commands exited 0. Before JSON SHA256 2d538b9a44c02b12278f0e6cde97d7d3baf74ac1d4795bca8e39d19fbdbf620d; after 46e686f2ca11985a59a642a6790546f9e58790c2a5ea17626dc96c7168da37b5.
- No whole-repository rescan, no database, no Neon, no real telemetry, no credentials, no hosted CI or security-gate verdict in this receipt. Existing scanner findings remain subject to independent review.
