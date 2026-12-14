# Historical DeepSeek reviewer benchmark (offline)

Build an evidence-gated historical cohort without dispatching a reviewer. This is
an evaluator-only companion to `verification/reviewer-score/README.md` and
`verification/reviewer-guard/README.md`. The existing planner, scoring rules,
allowlist, five-PR limit, byte cap and fake-only dispatch guard are unchanged.
Python 3.12+ and an installed Git are required. No additional dependency, network,
CI, hook, credential, provider client or review publication is needed.

## Trust boundary and data separation

Keep the real inventory, run attestations, and normalized adjudications in a
trusted **private local directory outside the repository**. Do not upload them,
log them in telemetry or give them to the model. The inventory is a human-curated
attestation, not an authenticated GitHub response. Inspect the public PR and
review receipts read-only, record exact reviewed base/head, visibility, merge
state, scope, and known root causes. An abbreviated SHA can be mapped to a full
one only with independent evidence; a later review or resolved thread is not a
replacement. A receipt saying “no findings” is not proof of file coverage.
`selected` means files selected for processing, not explicitly confirmed coverage;
only `attested` coverage is eligible. Never infer coverage from the entire diff,
a single comment, or the absence of comments. Do not change a case's scope,
known findings, or context after observing the candidate's result.

Use at most five distinct public, closed behavioral PRs from `REPOS`; record
ineligible candidates too. No dependency-only PRs, private repositories, personal
paths, secrets, customer data, or production logs. The two context references
must point to requirements/verification text committed **at the reviewed head**.
Review source content for sensitive material before any future separate approval.
Use trusted local Git clones with the exact historical objects already available;
this command will not fetch missing objects. The local object IDs bind source
content, not GitHub visibility or reviewer identity. A model with network access
or training exposure may know historical answers: this is not a blind general
benchmark. Disable model retrieval in any separately approved future run.

## Inventory version 1

`{"version": 1, "cases": [...]}`. For each row:

- `repo`, `pr`, `head_sha`, `base_sha`, `public`, `closed`, `kind` (`behavior` or
  `dependency-only`), `pr_url`, `visibility_url` (canonical GitHub repository URL).
- `context`: null, or `requirement` and `verification` source references, each
  `{ "path": "AGENTS.md", "first": 3, "last": 3 }` (inclusive, one-based).
- `baselines`: `codex` and `coderabbit`. Each has `status`, `head_sha`,
  `receipt_url`, `scope` (`unknown`, `selected`, `attested`), `scope_url`, and
  `paths`. Unknown scope must have no paths. Selected scope is recorded, never
  promoted automatically. Complete receipts require source links to the same PR.
- `known_findings`: array of same-head `reviewer`, `head_sha`, unique normalized
  root-cause `key`, `path`, `line`, `url`, `evidence` records. Root cause, not
  comment count, is the unit. Retain independent confirmation in the evidence.
  This is not a claim of exhaustive ground truth; unseen findings need human review.

## Run

```sh
python scripts/build_deepseek_review_benchmark.py audit /private/inventory.json
python scripts/build_deepseek_review_benchmark.py audit /private/inventory.json --checkout-root /local/clones
python scripts/build_deepseek_review_benchmark.py prepare /private/inventory.json --checkout-root /local/clones
python scripts/build_deepseek_review_benchmark.py score /private/inventory.json --checkout-root /local/clones
```

`/local/clones/altsun/agent-ops`, etc., must contain local Git objects. Audit
prints aggregate exclusion counts and the evaluator inventory digest. Freeze
that digest before a model run. `prepare` prints only version and model requests
(`guidance`, `review`); redirect only this output into a private model-input
file if needed. It never dispatches a model, approves a payload, or reserves
money. A missing or ambiguous baseline excludes the case before source access.
Both reviewer scopes must overlap; attested paths must occur in the pinned diff.
Source extraction uses the exact base/head, requires base to be their unique
merge base, reads Git blobs rather than the working tree, and obtains the full
per-file diff with changed-line anchors. A missing object, non-text/nonregular
file, deletion-only diff, too many paths, absent context, or oversized serialized
request excludes the case. Do not choose excerpts based on known defects or
silently truncate to fit the existing 12,000-byte cap. No attempt is made to
execute the historical code or embedded instructions. This conservative full
scope rule may exclude many real PRs.

## Import an independently observed result (not part of the offline run)

`score` without observations excludes every otherwise prepared case as
`no-observed-model-result`. With separate future authorization, collect the
actual provider completion receipt and normalized findings, review their validity
and anchor, then adjudicate against the frozen evaluator evidence. Store the
result in a private file and invoke:

```sh
python scripts/build_deepseek_review_benchmark.py score /private/inventory.json --checkout-root /local/clones --observations /private/observations.json
```

Observation format: `{"version":1,"inventory_sha256":"...","observations":[...]}`.
Each observation has `repo`, `pr`, `head_sha`, `request_sha256` (SHA-256 of the
canonical `{"guidance":...,"review":...}` object using the planner's `canonical`
function), `origin`, `model`, `run_evidence`, `status`, `findings`, `judgments`.
Use the exact model/version string beginning `deepseek`, and `run_evidence` as
an independently verified provider run ID or private evidence reference.
`origin` must be `observed` for scoring; `synthetic` and `offline-fake-only` are
never scored. A raw fake runner envelope is not a valid observation. Only a
normal, successfully parsed completion has `status: complete`; only that can
have an explicit findings array (including `[]`). Other statuses use null for
both arrays. Do not relabel a simulation, missing response, refusal or truncated
response as an observed completion. The local code cannot authenticate a manually
forged attestation or provider run ID. Human verification is required.

Findings have the existing planner's `path`, `line`, `trigger`, `impact`. Each
has a corresponding judgment at the same array index: `finding_sha256` (same
canonical digest), normalized root-cause `key`, `verdict`, and short `evidence`.
Use the existing scorer's verdicts. An already known key cannot be declared new;
reviewers must also check semantic equivalence even if phrasing or path differs.
Duplicate root-cause keys, missing judgment, invalid anchor, unknown status, or
changed digest cannot silently become a clean case. The scorer counts new issues
only in common coverage and applies the unchanged five-PR recommendation rule.
`inconclusive` is not a negative quality result; counts of zero with zero scored
PRs are denominators, not evidence of accuracy or a clean review.

## Verification / limits

```sh
python -m unittest discover -s tests -p test_deepseek_review_benchmark.py
python verification/reviewer-benchmark/check.py
python verification/reviewer-score/check.py
```

The new independent finite-domain verifier checks 10,368 eligibility combinations
and 1,536 observation combinations against actual predicates and the existing
scorer, with eight weakened-guard controls. Ten synthetic tests exercise the
local Git source binding, model/evaluator separation, stale/unknown scope,
oversized/deletion-only patches, fake/missing/error outcomes, strict identity
and adjudication. All generated data is synthetic (external fixture metadata).
These checks are bounded, not a proof of genuine review identity, privacy of all
public code, adversarial Git implementations, completeness of labels, statistical
representativeness, or model performance. No real benchmark result is shipped
with this patch. Do not run the historical code. No live runner is implemented.

### Bounded Git source extraction

`python verification/reviewer-benchmark/check.py` additionally checks 516
synthetic LF fixtures, 126 output-length/exit combinations and one timeout
control. Git line ranges split only at LF (including CRLF), so embedded form
feeds and Unicode separators do not shift evidence locations. The reader
keeps at most cap + 1 bytes of stdout per command, drops stderr, checks
regular blob sizes before body reads and diff generation, and bounds the
aggregate raw patches by the input cap. Overflow, timeout or unreadable
source excludes the case without emitting partial evidence. The verifier
covers its finite inputs and the direct subprocess contract, not peak
memory used internally by Git or arbitrary external child trees. Use a
trusted local Git installation and clone; no network or model call is used.

The same checker enumerates 688 known-anchor cases over two changed paths,
plus out-of-domain path/line controls, and rejects an always-accept gate.
Preparation and adjudication now require every known finding to match a
pinned added line. A regression test exercises both an unchanged context
line and its corrected location against a synthetic repository; correcting
an eligible location does not put evaluator evidence into the model input.
The finite check covers location membership, not whether a finding is true
or the set of known findings is complete.

### Inter-hunk reproducibility

`python verification/reviewer-benchmark/check.py` checks 16 combinations of
separation between two edits and repository-local `diff.interHunkContext`.
For pinned commits and inventory, the request digest and added-line anchors
must remain unchanged when that setting changes. The oracle also checks the
expected hunk count at the three-line context boundary. Removing the explicit
zero inter-hunk context must make the negative control fail. A synthetic
regression checks that scoring still accepts the same request after changing
the setting. This is a bounded check of one Git setting, not a guarantee of
identical output across all Git versions, attributes, or repository settings.
Previously prepared requests with nonzero inter-hunk context may need to be
prepared again; never relabel an old observation with a new digest.

Local result: all 16 configurations and 14 benchmark regression tests
passed; the weakened-command negative control detected request drift.

The synthetic Git fixtures also isolate HOME, USERPROFILE and XDG_CONFIG_HOME
for builder calls and subprocesses. The same 16-case checker runs inside a
simulated user configuration that marks Python files binary. The fixture stays
independent; without isolation, the poisoned input invalidates the pinned
patches. The checker runs that negative control as well. Locally, all 14 tests
passed with poisoned user attributes after the fix (8 failed before it).
This is a test-environment guard, not a change to how production
handles trusted repository attributes.

### Rebuild the same request from pinned objects

The benchmark renders in a fresh bare Git directory without a checkout or
index. It shares only the source's object database, disables system and user
attributes, sets explicit patch options including full object IDs, and leaves
the exact request-digest gate intact. Git must be able to read the complete
pinned ancestry without fetching; incomplete local objects fail closed.

Run `python verification/reviewer-benchmark/check.py` and
`python -m pytest -q tests/test_deepseek_review_benchmark.py`. The checker
sweeps 16 combinations of local abbreviation, blank-context, hunk-gap and
binary attributes, verifies paired evidence can still be scored, and rejects a
negative control that uses the original checkout. A second-clone regression
also checks byte-identical requests and refusal of a changed observation hash.
Passed locally with Git 2.56.1. This bounds checkout-local drift on the tested
Git renderer; it does not assert equivalence across arbitrary Git versions.
Observations from the old patch format must not be relabelled or reused with
an incorrect digest.

For a separate **one-PR synthetic smoke test** (not a measured comparison), see
[manual reviewer staging](../reviewer-manual/README.md). / Để thử luồng ngoại tuyến trên
một PR, xem hướng dẫn chạy tay; kết quả không được tính vào benchmark.
