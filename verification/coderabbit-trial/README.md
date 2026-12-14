# CodeRabbit Advanced trial / Danh gia reviewer ngoai tuyen

Read-only, manual-only pilot, snapshot 2026-12-12 ICT. This is an evaluator,
not an agent integration, CI workflow or review trigger. Standard-library Python
only. No API key, network, repository execution, billing or production access.

## Reproduce locally

From the repository root, using the privately retained trial package:

```sh
python verification/coderabbit-trial/score.py PATH_TO_PRIVATE_LEDGER.json
python -m unittest discover -s verification/coderabbit-trial -p test_score.py
```

The scorer validates at most ten distinct allowlisted PRs, including unpaired
observations. Paired receipts must be complete, Advanced (CodeRabbit), and
match the pinned head; Codex's reported prefix must match. Missing or stale
receipts cannot count as zero findings. Record `valid`, `risk`, `conditional`,
`false`, or `unjudged`; deduplicate manually identified valid roots across heads
of the same PR. Evidence is manually adjudicated; matching SHA does not prove
identical file coverage. Review count is not recall. Vendor severity labels are
not calibrated equivalents. This is not a blind Advanced-versus-Free test.

## Snapshot (actual, not synthetic)

`results-2026-12-12.json` is the aggregate derived from the original private
ledger. Five distinct PRs, eight paired HEADs, no verified identical coverage.
CodeRabbit: 16 observations, 13 valid, one risk, two conditional observations
of one root, zero proven false positives. Of the valid roots, one was shared
with Codex and twelve were exclusive, across three PRs. Codex: one paired valid
root and three additional unpaired observations. CodeRabbit severity labels:
five Major, nine Minor, two Trivial. Eleven observations came from one PR.
The observed included limit was 10/hour (eight historical receipts), not a
live quota or a verified post-trial billing policy. The 14-day trial was
confirmed on December 12; expiry around December 26 is estimated only.

Labels reflect static inspection and maintainer-reported fixes/tests; the
repository regressions and concurrent runtime behavior were not independently
rerun. Keep the original evidence local. Do not interpret zero proven false
positives or the adjudicated precision metric as perfect accuracy.

## Privacy boundary

Follow the existing `verification/reviewer-score` policy: keep the real
ledger, raw review receipts, detailed results, Gmail evidence, account IDs,
quota history and private local paths out of Git. The original downloadable
package is the private source for reproducing the aggregate. The default CLI
prints only aggregate data; the test suite uses independently generated
synthetic IDs, SHAs, descriptions and evidence. Do not feed the adjudicated
ledger to a reviewer. No change to the existing DeepSeek pilot.

## Verification and decision

The eight synthetic unittest methods exercise a 625-state bounded model
(two roots, two reviewers, five observation states), ten malformed-input
negative controls, duplicate handling, incomplete/mismatched receipts, and
aggregate privacy. `verification.txt` records the local test run. The actual
private ledger was separately scored and the aggregate matched the original
result. This proves only the enumerated scorer invariants, not the truth of
receipts, human labels, or reviewed repository behavior.

Keep manual-only. Extend the sample to at most ten PRs using existing receipts
for different risk types (retry/shutdown, migrations, auth, storage, CI).
Do not trigger reviewers, install hooks, change CI, or incur charges through
this evaluator. Review the trial expiry and account-specific billing manually
before any paid decision. Require at least eight comparable distinct PRs,
meaningful exclusive findings on at least three PRs, no material false-positive
pattern, evidence of Advanced-specific value, and verified pricing. These are
proposed decision gates, not vendor guarantees or an automatic purchase rule.
