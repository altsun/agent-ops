# Verification evidence — trial snapshot extension

## Classification and scope

L2 moderate: offline evaluation/report and synthetic test additions. No
production behavior, scorer logic, billing, configurations, workflow or
review integration is changed. Because incorrect pairing can mislead a paid
decision, also provide a bounded formal accounting model, independent oracle,
and mutants as requested. Baseline main:
`8cbba66e5a46d67b2ab277178cfa9a0acbd67cd5` (2026-12-16). Five existing
baseline files were retrieved from that exact commit and their Git blob SHA-1s
match the repository. This is evidence on isolated staged content, not a
remote final HEAD or a full-repository CI acceptance.

## Specification and oracle

Let an observed PR/HEAD pair be eligible iff both code-review receipts are
complete and their attested SHAs equal the candidate SHA. Missing receipts
must not contribute findings or zero-review evidence; stale receipts are
excluded. For reviewer r and a fixed root, let V(r,h) be 1 iff a valid
observation exists at eligible HEAD h. For two HEADs, the root contribution
to the per-PR unique count is OR(V(r,1),V(r,2)); overlap is the product of
the two reviewers' OR values; exclusive contribution is own unique minus
overlap. Same-HEAD overlap requires an eligible HEAD where both V values
are 1, irrespective of overlap across different HEADs. A residual risk never
increments the valid count. Scope is verified only on explicit matching
coverage, not on SHA coincidence. Distinct PR count includes unpaired
observations, must not exceed ten, and is independent of HEAD count.

Independent oracle: Boolean truth values and closed-form arithmetic above,
derived from set membership, not the implementation's aggregation code.
On two HEADs of one synthetic PR, each reviewer has one manually identified
root and five possible receipt states: clean, valid, risk, missing, stale.
Exhaust all 5^4=625 assignments. Also reuse the existing 625-state synthetic
two-root observation model, which includes false and conditional labels.
These are bounded exhaustive model checks against the *actual scorer*, not
a proof of the Python runtime, unbounded inputs, or reviewer truth. Both
models share assumptions about human root classification and complete receipt
identification; neither independently establishes those inputs.

Non-vacuity: controls reach known-valid and known-invalid cases, different
HEAD overlap without same-HEAD overlap, repeated valid root, residual risk,
and missing and stale receipt exclusions. Ten distinct PRs are accepted;
adding an eleventh via an unpaired observation is rejected for the cap.

## Result and method mapping

| Check | Result |
| --- | --- |
| Original private ledger replay against current baseline scorer | PASS; byte-identical historical aggregate |
| Extended private ledger scored with unchanged evaluator | PASS; 9 PRs, 16 paired HEADs, 4 incomplete cases excluded |
| Independently hand-tallied additions compared with aggregate | PASS; 5 new valid CodeRabbit roots, 2 new valid Codex paired roots, 1 shared; 1 extra unpaired Codex finding |
| Original tests + cross-HEAD and cap/privacy tests | PASS; 11 unittest methods, 1,250 total enumerated model states |
| Existing 10 malformed inputs | PASS; all rejected |
| Five targeted mutants | PASS; all rejected by intended assertion |
| Aggregate structure and privacy | PASS; only original aggregate keys, no case/receipt details, private identifiers, or remaining allowance |
| Full repository integration tests / current remote CI | NOT RUN; no runtime change, isolated snapshot only |
| Live billing, subscription settings, security scans, production runtime | NOT RUN; unavailable or prohibited |
| Web/production load acceptance | NOT APPLICABLE to this evaluator |

The five mutants double-count a root, allow a stale receipt, count risk as
valid, ignore the unpaired PR limit, and infer same scope from incremental
coverage. An initial residual-risk test failed to kill the risk-as-valid
mutant because the same valid root was already present; a risk-only witness
was added. Final run rejects all five; none survive. No unrelated exceptions
are accepted as mutation success.

Commands (from repository root; all final runs exit 0):

```sh
python -B -m unittest discover -v -s verification/coderabbit-trial -p 'test_*.py'
python -B verification/coderabbit-trial/check_extension_mutations.py
python -B verification/coderabbit-trial/score.py PATH_TO_PRIVATE_BASELINE_LEDGER.json
python -B verification/coderabbit-trial/score.py PATH_TO_PRIVATE_EXTENDED_LEDGER.json
```

Compare the two outputs respectively to the versioned snapshots. The
independent actual-data known-answer calculation adds four distinct PRs
and eight matched HEADs to the original five PRs/eight HEADs, plus four
incomplete cases. It adds six CodeRabbit observations (five valid, one
risk); the five valid roots consist of four exclusive and one shared.
Add two Codex paired observations (one exclusive and one shared) and one
separately unpaired observation. The sets of PR identifiers are disjoint
between the historical and extension cohorts. The manual tally is independent
of score.py but shares receipt adjudication assumptions. No raw ledger,
receipt bodies, account/billing identifiers or private paths are in the
patch. All new machine tests are synthetic.

## Limits and release gate

Static inspection at historical review commits and reported fixes do not
establish live exploitability or runtime performance, equal reviewer scope,
or paid-tier causality. The initial historical labels were reproduced, not
re-adjudicated. The sample is non-blind and highly clustered, and the
remaining 1 of 10 PR slots is unused. No review requested or re-run, no
billing action or paid API use. Keep all mutations local. Obtain approval
before updating GitHub, check that the baseline has not drifted, and rerun
the targeted checks on the actual proposed HEAD. Do not merge or deploy.
