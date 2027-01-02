# Merge checklist for non-blocking findings

Use this operational checklist together with the canonical policy in
[`catalog/rules/core/verification.md`](../catalog/rules/core/verification.md).
The policy is normative; this file is the merge-time cross-check. It adds no
merge, write or cleanup authority.

1. **Enumerate findings.** Read all current-HEAD review evidence and list every
   finding with its severity and disposition. Do not treat a green CI check or a
   review bot's completion message as approval.
2. **Keep blocking findings blocking.** P0-P2 findings (or findings declared
   blocking by an applicable mandatory gate or governing policy) must be
   resolved under those gates. A follow-up issue or PR is not a resolution and
   severity must never be lowered to legitimize a merge.
3. **Close the rest explicitly.** For every non-blocking finding choose exactly
   one: `fixed` (with rationale), `follow_up` (at least one valid linked
   follow-up issue or PR), or `rejected`/`invalid`/`duplicate` with a rationale
   (`duplicate` also names its target). "Known" or "noted in the ledger" is not
   a disposition.
4. **Link before merge.** Follow-ups must exist and be linked before the
   original PR merges. An existing issue/PR may be reused only when its actual
   scope covers the finding. One follow-up may cover several related findings
   when it lists each covered finding.
5. **Check follow-up issue content.** The follow-up issue carries the
   `non-blocking-finding` label and records the finding description, source
   review, severity (not lower than the finding) and acceptance criteria, with
   the `agent-ops-followup` marker bound to the source repository and PR.
6. **Check follow-up PR scope.** A follow-up PR carries the marker/list of
   covered findings and is open or merged. A follow-up PR's own new
   non-blocking findings are evaluated and tracked by the same rule; do not
   demand fixing every P3 before merge, but do not merge while a new finding is
   untracked.
7. **Declare findings in the attestation.** When the findings policy is
   enabled, the exact-HEAD review attestation includes the `findings` array.
   Missing, malformed, untrusted, unrelated or partial evidence is HOLD/BLOCK.
8. **Re-check exact HEAD.** Re-read the current HEAD, required CI, the
   `agent-ops / quality-gate` decision and branch protection immediately before
   merge. Only an ELIGIBLE gate on that exact HEAD, with all mandatory gates
   passing, permits a normal merge. Post-merge CI is checked separately.
9. **No cleanup inference.** A follow-up or merged PR never authorizes branch,
   worktree, ref or remote cleanup; cleanup remains on HOLD under #288/#309.
