# Measure the human effort behind PR review

Use this small, offline report to compare workflows in a comparable batch of PRs.
It does not estimate productivity from commit counts, PR age, or comments.

```sh
uv run agentops review-report docs/examples/pr-review-synthetic.jsonl
# With Python 3.12+, without installing the CLI dependencies:
PYTHONPATH=src python -m agentops.review_metrics docs/examples/pr-review-synthetic.jsonl
```

The bundled example is marked as synthetic in its
[companion metadata](examples/pr-review-synthetic.metadata.json). The marker
stays outside the input schema; pass only the JSONL file to the report.

Use one UTF-8 JSON object per line and one row per PR. Start with a representative
batch that includes unfinished and abandoned reviews; do not select only merged PRs.
Review the same kind and size of changes over the same sampling window.

| Field | Record |
| --- | --- |
| `sample_id` | Local sample code such as `R1`; do not enter repository or real PR IDs. |
| `workflow` | `manual`, `codex`, `devin`, `cursor`, `mixed` or `other`. |
| `change_kind` | `fix`, `feature`, `maintenance` or `other`. |
| `size` | `small` (≤100), `medium` (101–500), or `large` (>500), by added plus deleted non-generated lines at first substantive review. Exclude generated files and lockfiles consistently. |
| `review_state` | `pending` while the result is not settled, or `complete` when it is, even if the PR was not merged. |
| `active_review_seconds` | Total **human** time actively inspecting the diff or verifying review findings, including re-review; sum across reviewers if fully measured. Exclude queue, idle time, CI waits, and implementation work. Record a whole number from 0 to 604,800, or `null` if missing or only partially measured. |
| `rework_required` | `true` when substantive changes were required after review, `false` when a settled review did not require them, `null` when unknown. Optional suggestions, bot comments alone and formatting nits do not count. |

Pending rows must leave both measurements `null`; use one finalized replacement row
instead of appending a second row for the same sample. Unsupported fields and duplicate
sample IDs are rejected before any report is emitted. The file is read-only. The
command does not access GitHub, agent logs, telemetry, a database, or credentials.
Keep real samples local and only use data you are authorized to measure. Never add
repository names, URLs, emails, code, or prompts to input files.

The output groups by workflow, change kind and size. Median review time uses only
completed observations with measured time; rework uses only completed observations
with known outcomes. A missing denominator produces `null`, not zero. The report
emits sample sizes and exact rework counts, and a rounded basis-point rate
(`5000` = 50%). The two denominators need not match. Compare coverage alongside
each metric. For the sample fixture, Codex has a 600-second median (2 measured)
and 1/2 required rework; Devin has a 540-second median and 0/1 known outcomes.
Those fictional observations do not recommend either tool over the other.

## Verification

```sh
PYTHONPATH=src python -m unittest discover -s tests -p 'test_review_metrics.py' -v
```

The bounded differential check covers 8,421 ordered sequences (length 0–3) of
two cohorts and ten row classes covering pending, unknown, measured zero, and
both outcomes. It compares the actual aggregator with a separate rational
reference for median and rounded rate, and also checks reversal invariance.
Treating unknown as rework known breaks the reference. Other tests verify exact
cohort separation, fail-closed input parsing, no sample ID output and the local
entry point. This is not a claim about the accuracy of human timing, causal
differences between tools, all possible inputs, or hosted deployment behavior.
