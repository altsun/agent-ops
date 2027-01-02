---
name: code-review
description: Review a change for actionable correctness, security and regression risks.
---

Read the diff and affected callers. Prioritize concrete defects with a trigger,
impact and location. Check unknown-data handling, idempotency, privacy and contract
compatibility when relevant. Validate suspected defects where practical. Present
findings by severity; distinguish unverified concerns from confirmed failures.

Apply the canonical non-blocking findings policy in `core/verification`: classify
every finding as blocking or non-blocking and record its disposition. A non-blocking
finding is not resolved by mentioning it in the review; before an APPROVE that
permits merge, it must be fixed, tracked by a linked follow-up issue or PR that
covers it, or closed as rejected, invalid or duplicate with a rationale. Check that
an existing follow-up's scope really covers the finding; one follow-up may cover
several related findings. Blocking findings remain blocking and cannot be
downgraded to a follow-up. Reviewers must pass the same requirements through
follow-up PRs instead of creating an unbounded review-fix loop.
