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

## Extension snapshot (2026-12-16 ICT)

`results-2026-12-16.json` extends the original private ledger without
changing the scorer or replacing the historical snapshot. Four additional
distinct PRs yield eight additional paired HEADs. Four other historical
code-review HEADs have no complete matching CodeRabbit receipt and are
excluded; one has a separately recorded Codex finding. Both reviewers'
final code-review HEADs match for the four new PRs. Security receipts are
not treated as code-review receipts.

| Metric | Dec 12 | Dec 16 |
| --- | ---: | ---: |
| Distinct PRs | 5 | 9 |
| Paired HEADs | 8 | 16 |
| Verified identical scope | 0 | 0 |
| CodeRabbit observations | 16 | 22 |
| CodeRabbit valid unique roots | 13 | 18 |
| CodeRabbit exclusive valid roots | 12 | 16 |
| Codex paired valid unique roots | 1 | 3 |
| Codex paired exclusive valid roots | 0 | 1 |
| Shared valid roots | 1 | 2 |
| Unpaired findings (separate) | 3 | 4 |

The extension contains five valid CodeRabbit observations (four architecture
findings and one shared inline finding), plus a residual workload risk that
is not a new proven defect. The two reviewers independently reported one
aggregation defect at the same reviewed revision; count it as one shared
root, not as exclusive value for either. The historical architecture and
inline findings were adjudicated against pinned source, not merely later
maintainer replies. A residual risk remains a risk after mitigations; live
contention was not measured.

At least one final review explicitly excluded a changed lockfile through a
path filter; a minimal merge-risk label is restricted to assessed changes.
Another final review processed only the incremental runbook change and
retained an architecture risk. Two documentation/policy reviews reported no
actionable issues, but their risk assessments still offer context.
Same-HEAD pairing does not show identical coverage, and an incremental clean
review is not proof of a clean entire PR. Three additional PRs have no new
adjudicated findings from either reviewer. Do not score walkthroughs, risk
labels, duplicate summaries, skipped checks, or receipts at different HEADs
as new valid defects.

The sample is retrospective and concentrated: the new exclusive findings
all come from one PR. The trial shows useful architecture-oriented signals
and complementary policy-compliance review, not the incremental accuracy of
Advanced versus Essentials or Free on identical full reviews. No paid
recommendation; keep manual-only. Do not infer a present allowance from
historical trial receipts.

Current public pricing documentation (checked 2026-12-16) lists usage-based
Essentials at 1 Carrot per block of 25 files and Advanced at 3 Carrots per
block of 50 files, at 1 USD per Carrot, before extras/commitment discounts.
Re-reviews are billed separately. The core code review is shared across
paid tiers; Advanced adds Secure capabilities, including security architecture
and blast-radius assessment. Eligible trials last 14 days; no card is needed
to start. Follow the official subscription-management policy for the relevant
billing model. For current pay-per-review trials, an explicitly selected and
authorized paid plan starts after trial; otherwise new reviews/tasks pause
and no charge is incurred. Older seat-based subscriptions have separate
terms. Account-specific dates, payment status, scheduled plans, and remaining
quota are not established by this snapshot. The benchmark repository is
public. Official open-source access may cover core review features subject
to project eligibility and limits; this is a no-cost alternative to assess
without requesting new reviews or changing repository visibility. Do not
infer that the organization's private repositories or Advanced Secure
features are covered by the same exception.

Public sources:
- https://www.coderabbit.ai/pricing
- https://docs.coderabbit.ai/management/plans
- https://docs.coderabbit.ai/management/subscription-management

Re-run the existing and added synthetic controls:
```sh
python -B -m unittest discover -s verification/coderabbit-trial -p 'test_*.py'
python -B verification/coderabbit-trial/check_extension_mutations.py
```
See `verification-2026-12-16.md` for the verification specification,
reproduction and limits. Keep the original and extended private ledgers
outside Git, never attach them to a PR or send to a reviewer.
