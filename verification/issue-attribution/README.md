# Agent-created issue attribution: bounded offline evidence

Risk **L3**: public attribution can misidentify a creator or expose nonpublic
identity; an incomplete label write must not be reported as completed. The
new canonical [issue attribution section](../../catalog/rules/core/git.md#agent-created-issue-attribution)
extends the existing PR convention to newly agent-created issues. The original
PR section, registry, decision reference, issue handoff/unclaimed-issue and
merge governance stay unchanged. The GitHub PR workflow skill explicitly
surfaces issue creation and its label obligations.

The issue-specific pure adapter accepts only an exact verified `("issue",
repository, positive integer issue number)` identity pair and explicitly known
scope. It maps only new-agent-issue to the existing PR decision reference;
known human/Dependabot/external/historical scopes are exempt, unknown scope
and PR target are HOLD. This is a bounded policy model, not a live GitHub
adapter. Exact target and complete labels must be independently observed in
the actual authorized repository. Existing definitions, unrelated task labels,
unknown model/harness, optional observed creator, conflict refusal, missing-only
attachment and actual readback requirements carry over. No new permission,
label taxonomy or historical relabel operation is implied.

## Verification

    python -B verification/issue-attribution/check.py
    python -B -O verification/issue-attribution/check.py
    python -m pytest -q tests/test_issue_attribution_verification.py tests/test_pr_attribution_verification.py tests/test_catalog.py
    ruff check src tests

Independent literal known-answer creator cases define E directly (known public
creator, no creator, ambiguous creator); enumerate every subset of exact
required labels/definitions and all complete/may-apply/target-match combinations.
The expected decision is computed from literal E and set difference, not from
the PR reference; PR parity is a separate regression. 3,072 bounded worlds,
103 APPLY, 64 PASS, 2,905 HOLD, FP/FN 0/0; 30 targeted controls including exact
wrong/rebound PR or noninteger issue ID, exempt/unknown scopes, reserved case,
bare or malformed family conflicts, duplicate label, and actual-model
before/partial/after readback decisions. Eight actual source omission mutants
are detected; all permitted decision classes reachable, no unrelated-label
mutation. Static prose/skill anchor binding does not constitute a formal
natural-language equivalence proof. Existing PR verifier unchanged, 6,207
bounded decisions, 26 LF/CRLF mutation executions detected.

Final Windows Python normal/optimized and WSL Python normal/optimized all
exit 0 and byte-identical issue results. Native focused ordinary pytest
40 passed, 2 skipped (existing Windows symlink cases), full src/tests Ruff
passed. Initial native catalog run imported the unrelated editable user
checkout and failed eight tests; verified import path mismatch, then reran
with explicit candidate-local src via process-local PYTHONPATH without global
environment changes. Existing installed focused versions match prior lock
receipts; the whole environment is not claimed identical. WSL ordinary full
pytest/Ruff unavailable. Hosted CI and independent exact-head review pending.
No actual issue creation, label definition, write, schedule, provider action,
or security/identity/authority claim.

## Consumer distribution

After central merge and applicable CI success, distribute only to verified
existing adopters, preserving local policy and explicit pinned source links.
Two current snapshot styles exist; append the new issue section and upstream
evidence link instead of replacing unrelated rules. ForkLens uses an AGENTS
canonical link directly; add a narrowly pinned issue reference. Exact current
adoption observed in Relationships, Retry Policy Core, CV Studio, Chung-khoan,
Manga Reader, Trolailamnguoi Mirror, Manga Translator (fork-main), Phi Calculator
and ForkLens. No consumer edit yet. Work Scout AGENTS path unavailable (404);
ChatGPT Backup, Documents and Dependency Updater current AGENTS exact queried
attribution anchors absent and separate path unavailable. Adoption for these
four and beyond the bounded prior adoption inventory remains UNKNOWN; do not
silently enroll. Current exact per-repository base, competing PR, permission
and CI gates must be verified before any consumer PR. No retroactive issue
labeling or definition creation.

## V2 post-write completion correction

Independent review found a P2 gap in the initial model: final exact attribution
labels alone could be reported as PASS even when all unrelated labels from the
before snapshot disappeared. Presence in a single snapshot is not confirmation
that an authorized issue-label action completed. The new pure
`verify_readback` requires valid unique string label sets, complete exact
before/after observations of the same issue, nonconflicting prior reserved
labels, exact final required labels, and preservation of **every prior
unrelated label**. Concurrent unrelated additions are allowed. Missing prior
labels, malformed snapshots, identity drift, ambiguity, partial writes or
unknown scope are HOLD; do not silently restore or remove labels. The prior
PR policy and pure PR model are unchanged.

Independent literal before/after subset oracle: 2,048 worlds, 27 admitted,
FP/FN 0/0, nine explicit completion controls (including the reported lost
bug/help wanted/priority label case and safe additions), four actual omission
mutants detected. The malformed-snapshot omission is witnessed by a duplicate
unrelated label incorrectly passing, not an unrelated exception. Original
3,072 decision worlds and eight mutants remain. Final Windows/WSL normal and
optimized outputs byte-identical, all exit0; native candidate-local ordinary
focused pytest 40 passed, two existing symlink skips, full src/tests Ruff
passed. Prior evidence.json retained; exact correction receipt v2-evidence.json.
No actual issue or label write, no hosted CI claim for this correction.
