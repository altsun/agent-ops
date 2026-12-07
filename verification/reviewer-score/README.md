# Offline reviewer scoring / Chấm reviewer ngoại tuyến

A separate evaluator-only command. It is not a model adapter and does not read
GitHub or send a ledger or source outside the machine. Do not feed this ledger
or existing reviewers' findings into DeepSeek; judge the third review first,
then inspect the other reviewers' evidence.

```sh
python scripts/score_deepseek_review_pilot.py PATH_TO_LOCAL_LEDGER
python verification/reviewer-score/check.py
python -m unittest discover -s tests -p test_score_deepseek_review_pilot.py
```

## Ledger version 1

Use a JSON object `{"version": 1, "cases": [...]}` with at most five unique PR
identities from the existing review pilot allowlist. Each case includes `repo`,
`pr`, the full `head_sha`, and three receipt objects:

- `codex` and `coderabbit` contain `status` (`complete`, `missing`, or
  `failed`), `head_sha`, and `paths` (the explicitly attested files reviewed
  by that reviewer). Uncertain file coverage is not attested.
- `deepseek` contains `status` (`complete`, `invalid`, `truncated`, or
  `failed`), `head_sha`, and `findings`. Only a successfully parsed, complete
  review may supply an array. A real empty array is distinct from missing,
  blank, truncated or malformed output; those must report their matching status
  with `findings: null`. A failed or missing receipt can have a null SHA.
- Each finding contains a unique normalized per-PR root-cause `key`, changed
  file `path`, human `verdict`, and short `evidence` (or null for
  `unjudged`). Verdicts: `new`, `known`, `material-false-positive`,
  `minor-noise`, or `unjudged`. A previously reported issue is not `new`
  merely because it was absent from a later summary.

A case contributes to a decision only when all three reviews completed on the
exact head, both comparators share explicit file coverage, and all findings in
the case have been adjudicated. A confirmed new finding counts only in the
two comparators' shared coverage. Material false positives count even outside
that overlap for an otherwise comparable case. No recommendation to keep the
reviewer with fewer than five scored PRs; keep it manual only with at least two
distinct PRs with incremental findings and at most two material false positives.

## Evidence and limits

The verifier enumerates 6^5 = **7,776 cohorts** against the actual scorer:
clean responses, one new issue, two issues on one PR, an out-of-scope issue,
a material false positive, or a failed response. The independent counting
oracle catches four negative controls: failed treated as clean, ignored shared
coverage, counted findings instead of distinct PRs, and ignored false-positive
cap. Six CLI tests passed, including stale HEAD, incomplete/empty distinction,
unjudged findings, and duplicate rejections. Fixtures in both Python runners
are generated synthetic test data, identified by the adjacent metadata file;
there are no real benchmark ledgers in the repository.

This is a bounded proof for the evaluator, not proof that supplied receipts or
human adjudications are authentic. The command does not read GitHub or validate
which findings are real. It does not start DeepSeek, approve payloads, reserve
money or post reviews. Only aggregates are printed; keep the local ledger private.
