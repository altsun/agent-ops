# Exact #147 shared-rule rollout preview (L3)

Scope: preview only, extending the historical #70 -> #72 helper without changing
its existing semantics. The approved catalog source for this review is
`cf45125c85b0ed0639bea990ed99b67ebdc015d8`; verification rule blob
`50035f0dd5e8453e4c2f9b0d0dd5508f4b05aa85`, immediate predecessor
`602d23439274c945c731b8397d90ca74af8e62cf` (#72).
The target renderer, schema and initialization blobs remain pinned; this target
alone uses contract blob `44955bedf818cbe17bdd78e402f1e127817f9309` (format checks).
Use the exact catalog commit below, not an inferred latest revision.

## Preview invocation (requires separate approval to inspect real projects)

Use the existing trusted Python 3.12+ dependency environment; keep the candidate
helper and PowerShell wrapper together outside the source and inspected roots.
No install, fetch, adoption, apply, remote changes, or report file writing.

    .\Preview-SharedVerification.ps1 -CatalogPath $trustedCatalog `
      -ExpectedCommit 'cf45125c85b0ed0639bea990ed99b67ebdc015d8' `
      -ProjectPath $explicitlySelectedProjectRoots -PythonExe $trustedPython

The helper refuses unknown/unavailable history, unrecognized locked rule blobs
(including a readable historical tree with no rule), missing lock or snapshot,
unreproducible or drifted owned outputs, unrelated changes, manual duplicate of
the proven predecessor, changed ownership, and recovery. For #147, lock/snapshot
and historical rule identity checks run even for opt-outs. A healthy verified
opt-out stays opted out. Only the exact predecessor render can be replaced;
the complete surrounding managed text must match the current target render.
A section already matching the target can be a revision-only/current preview.
No first adoption of #147 is proposed by this path. A first rule adoption or
another version requires separately approved scope.

A valid diff is not approval to adopt, edit manifest/pins, modify policy or
publish. Exit 0 means the preview has no blockers, exit 2 means one or more
projects blocked or have no manifest, exit 1 means global preflight refused.
Reports remain local and may include private paths/text. No real consumer was
inspected in this candidate's verification.

## Rerunnable verification and independent oracle

From this directory, with read-only local Git history and separate clean
reference checkouts at #70 (8120d42...), #72 (4f69570...) and exact #147-source
cf45125..., run:

    python -I -B test_reviewer_revision.py --reference $historyCheckout --exact-target $exact147Checkout
    python -I -B test_preview.py --reference-catalog $ref70 --upgrade-reference-catalog $ref72 --powershell (Get-Command pwsh).Source
    python -I -B check_reviewer_delivery.py

The new fixture's independently specified known-answer statuses depend on
construction: a clean native historical lock, snapshot and exact predecessor
allow one change; current and opt-out allow no change; eleven missing, wrong,
unknown, unrelated or drifted inputs block. A separate oracle splits known
historical and target native renders at the exact source rule bytes and compares
both surrounding pieces. The verifier compares complete file digests before
and after the read-only operation, including synthetic recovery storage and
catalog. Five actual source mutants alter targeted refusal paths; the snapshot
mutant removes both existing early and opt-out refusals (the single early
guard was redundant for this witness). Existing independent bounded gate and
frame checks retain their 64 and 24 worlds and positive witnesses. This is
bounded implementation-backed verification, not universal proof.

Native Windows CPython 3.12.0: exact clean source guard PASS, fourteen synthetic
native projects (3 eligible/current/opt-out, 11 blocked), unchanged inventories,
5/5 actual mutants rejected, 2 clean cross-version renderer pairing refusals; historic harness PASS including 22 original
classifications, seven upgrade classifications, both PowerShell caller
preferences and all exit codes, Windows junction refusal and unchanged ACLs.
Optimized-mode test verifier refuses; checksum verifier passes normal/-O. WSL full replay NOT RUN (available interpreters lack required dependencies; no install). No real consumer, production, hosted reviewer, or deployment acceptance.
See the separate current delivery manifest `SHA256SUMS-147.txt`.

Historical `SHA256SUMS.txt`, `VERIFICATION.md`, `verification-results.txt`,
and reviewer/child-environment receipts describe their earlier delivery, not
this revised helper. To replay historical bytes/checks, use the original clean
cf45125 checkout, not this modified candidate. Existing historical verifier
source and receipts are not rewritten.
