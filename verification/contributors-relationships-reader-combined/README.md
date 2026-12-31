# Relationships fixed manual reader integration (offline candidate)

Base Agent Ops commit `8c78e40b62035a327ece133d6b7ad938a3f5bc0b` (tree `f8bed5c876888a3ad44d8e1a7fb9da57caccea3c`). This candidate does not install a caller, dispatch a workflow, schedule a run, add credentials or grant writer authority. The independent compare V2 source SHA-256 is `a82c614ce70c989f844bb59e6d8b3f9bb48c683b6ddeac2767728c10421296c6`; the production module is exactly that source except one call substitution from request(route) to compare_verified(expected, route). The earlier isolated entry and V2 proof are retained separately.

## Properties

Only the exact Relationships repo/ID, main ref, owner/manual workflow/event and attempt 1 context may read token stdin. The existing DU code and caller remain unchanged; shared planner defaults to the original open-scope and shared reader/wire validators default to the original route policy. The new optional planner hook is restricted to Relationships. The fixed adapter validates the existing scope, uses the existing bounded GET/framing/timeout/TLS implementation, and permits a compare only from the fixed checked open-scope routine after complete list/detail/path agreement, independently matching the immediately preceding observed detail. The immutable current and observed head determine the exact single canonical query; ordered reader and wire checks consume one capability, no retry or arbitrary URL. A duplicate head-route is conservatively HOLD even if two PRs share it. Any compare Link, truncation, mismatched commit/path/rename, conflicting Git namespace (including casefolded descendants), new/closed/moved open membership, branch conflict or current-main drift is HOLD. A legitimate unrelated dot-sibling path remains eligible. Current-base open PRs use no compare. No-change does not examine changed-scope controls, as before.

The trusted local source interfaces are not a plugin sandbox. Context strings and synthetic receipts are not proof of identity/authority. No change to DU runtime source, existing caller, active workflows or transport budgets. Actual provider consistency/compare availability, open-list completeness and races remain unverified; no atomic writer admission or permission verification is claimed.

## Reproduction

Use a checkout of Relationships at exact public commit `bc4240dfe76ca7b3c1c6204f54e36738346ae8a4` (README blob `2922703bcaf2067d84175cd29f4498f3755064d0`, enrollment fixture blob `76b3b8491e2ea81595051da9e20d9c21f77039fc`). Never supply a real token. Run from repository root:

    python -B verification/contributors-relationships-reader-combined/check.py PATH_TO_EXACT_RELATIONSHIPS_CHECKOUT
    python -B -O verification/contributors-relationships-reader-combined/check.py PATH_TO_EXACT_RELATIONSHIPS_CHECKOUT

The actual parent supervises real synthetic child processes, and actual worker executes existing bounded reader and wire GET checks against an inert HTTPSConnection fixture. Independent route/receipt/byte oracle uses exact literal expected results, failure reasons and read prefixes. Both synthetic legacy and 520-character opaque inputs exercised. Candidate-only intent witness independently reruns mock before/fresh actual observations with distinct run receipt digests and checks exact original/new bytes, source aggregate, same base/repo/owner, freshness, no-change, missing/foreign/digest/attempt cases. The comparison core is reused unchanged in proof only with the new candidate observation construction; no real intent authority. The old intent bridge exact pin correctly HOLDS on changed shared planner bytes; its original proof remains valid only in its original pinned tree. No repin or overwrite of that historical proof.

Existing offline regressions normal/optimized: contributor-reader-pilot/check-token-envelope.py, check-diagnostic.py, check.py; contributor-reader-p2/check.py, contributor-transport/check.py, contributor-planner/check.py under the existing plural `verification/contributors-*` directories. Previous dormant-profile verifier appropriately refuses an installed entry; it has not been changed. Historical V2 comparison proof separately exercised 256+26 worlds and remains immutable. Whole repo full CI/locked lint not run. Existing locked lint config applies src/tests, not scripts/verification. The finite worlds, mock interleavings and selected omission mutants do not imply exhaustive correctness or live provider proof.

## Proposed caller follow-on, not included

Use the exact dormant manual caller template (blob `d253b191f7e0565c3d82e3428ccd2d27bb9066e5`), replace only its four central commit pin placeholders with eventual exact signed merged central commit after review/CI. Keep fixed repository/owner/actor/event/main/run attempt 1, confirmation, bounded read-only permissions, one workflow dispatch only after separate owner approval. Require genuine newly merged eligible external author, current source/census and no new conflicting PR. The hypothetical future contribution in the synthetic fixture is not evidence of an actual merge; #150 remains ineligible until independently observed merged. No install or live dispatch while these gates are unmet.

## V2 ordinary-CI compatibility migration

The original intent proof and evidence remain byte-for-byte unchanged. Its exact old planner input is now retained as `historical-planner-445ba5f.py.fixture` (SHA-256 `8194895770ef868412e240146bca7469f8f561d94ed215f62f4d17dbb85c6ca1`). This is the exact previously pinned public Agent Ops source under the same repository license, stored as a verification fixture, not executable runtime or a new dependency.

The ordinary intent pytest materializes a disposable local proof tree with **literal** exact SHA-256 checks of all old dependencies and original bridge/check/evidence. No Git history or network fetch. Historical proof executes unchanged. A second compatibility run executes the same full independent oracle/mutations/CLI using the reviewed current planner pin `c88308b54abb3e7c5215f3b8d43e2e8f9f907c949e801799fd837907b2dea9e2`; exactly one pin substitution must reproduce fixed bridge digest `1b734be56a33ccb48b3359d3982a9d29a3731784ed5fecf667441c03752da671`. No automatic re-pin or waiver. Both prove synthetic legacy intent behavior, not live identity. Actual materialization byte-drift controls reject before writing any fixtures.

The new ordinary combined pytest runs the current actual fixed reader and new candidate intent proof using a wholly fictional local README/transcript (`ci-fixture.py`). No external checkout, real author, token or request. It retains all 256 admission worlds, actual parent/worker route/namespace/read-prefix tests, 19 route negatives, three omission mutants, and the separate 10 candidate intent negatives. The original exact public README witness remains separately rerunnable. Ordinary commands:

    python -B -m pytest tests/test_contributors_intent_bridge.py tests/test_contributors_relationships_combined.py tests/test_contributors_readme.py
    python -B verification/contributors-relationships-reader-combined/check.py --ci
    python -B -O verification/contributors-relationships-reader-combined/check.py --ci
    ruff check src tests

The historic `evidence.json` records V1; `v2-evidence.json` records the portable result and exact compatibility pins. No production source change from V1.

The shared stdlib proof runner also runs directly, including all eight actual corruption controls:

    python -B verification/contributors-relationships-reader-combined/intent-compat.py
    python -B -O verification/contributors-relationships-reader-combined/intent-compat.py

Final native ordinary pytest: 13 passed; full src/tests Ruff passed. Native focused tool versions match the candidate lock; the existing overall environment has a different lock, so full environment equivalence is not claimed. Native and WSL stdlib normal/optimized exact historical/current oracle + eight corruption controls passed, as did both combined fixture modes. WSL ordinary pytest and Ruff were unavailable and are NOT RUN. No install or hosted CI.
