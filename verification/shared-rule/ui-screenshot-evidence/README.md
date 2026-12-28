# Visible UI screenshot evidence ? shared policy preview

Risk L2 policy contract: the canonical verification rule is already registered.
This adds a human/agent review requirement, not an executable gate or UI change.
The source baseline is Agent Ops main
`d245ad56b9606708a261c97a59aa58d93aac4f16`, previous verification rule Git blob
`50035f0dd5e8453e4c2f9b0d0dd5508f4b05aa85`. Removing the single added section must
recover all previous policy bytes exactly; other rule registration, profiles,
consumer manifests, historical receipts, product code and CI are unchanged.

## Invariants and method

- Every visible or mixed UI change needs matched BEFORE/AFTER captures from
  actual reviewed base/final HEAD, with scenario/browser/viewport and applicable
  theme, synthetic state and locale. Metadata includes reviewable attached or
  immutable-linked evidence; conditions include the visible-change comparison.
- Only a purely non-visible accessibility UI change may use the justified
  exception plus actual scoped accessibility/behavior tests. A genuinely
  non-UI change is not applicable with a reason; other and unclear UI cases
  remain HOLD unless a governing-policy owner exception is separately reviewed.
- Safety is a global precondition: no private data, secrets, production, paid
  calls or unauthorized disclosure. Exception review is not a PASS or authority.
  Applicable tests, formal verification and independent review remain separate.

The finite model checks six classifications against all 2^10 Boolean evidence
combinations (6,144 states). Independent oracle: literal acceptance patterns
in the stated field order, transcribed from the proposed rule contract and
reviewable independently; they do not call the decision function or use its
outputs. Thirteen literal known-answer witnesses anchor both sides including
mixed visual+a11y, absent or stale capture, unmatched context, missing metadata,
valid nonvisible accessibility, absent tests, unknown, exception review and
unsafe evidence. All five verdicts reachable. Thirteen modeled mutants omit
individual required fields or weaken classification/exception behavior; each
has an intended counterexample. Counts and exact hashes are in the receipt.
A semantic reviewer must still assess whether the rule prose, model, and
literal oracle agree; neither the text hash nor this finite model establishes
screenshot authenticity, environment identity, user-visible equivalence,
test adequacy, compliance, or enforcement. The decision values describe
only this screenshot requirement and never authorize merge/deploy.

## Replay (from repository root)

Native Windows Python 3.12.0, installed PyYAML 6.0.4 and locked Ruff 0.17.8:

- `python verification/shared-rule/check.py` exit 0, existing 64 membership
  worlds, three mutation controls, 12 profile cases and missing-registration
  control PASS. Existing verifier is unchanged; no real resolver proof claimed.
- `python -I -B verification/shared-rule/ui-screenshot-evidence/check.py`
  exit 0, 6,144 worlds, 13 known-answer witnesses, 13/13 modeled mutants,
  zero oracle mismatches; compare output (normalize platform newline only)
  with `receipt.windows.json`.
- `python -I -B -O verification/shared-rule/ui-screenshot-evidence/check.py`
  expected exit 1 with `UI screenshot verification requires assertions enabled`.
- `ruff check verification/shared-rule/ui-screenshot-evidence/check.py` and
  `ruff format --check verification/shared-rule/ui-screenshot-evidence/check.py`
  exit 0. No dependencies added.

No product UI changed; screenshots are NOT APPLICABLE for this policy-only
candidate. No screenshot capture, actual browser, production, network/provider,
consumer write, hosted CI, or live agent enforcement tested. No overall
security or product behavior claim.

## Consumer adoption

After the canonical source is independently reviewed and merged under existing
gates, use the exact merged source revision/blob. Inventory active consumers
and verify their adopted manifest, exact source pins, local rule snapshots,
overrides and relevant shared-rule delivery receipts before proposing separate
reviewable sync patches. Preserve all consumer-specific rules (including
stronger requirements), unrelated files and historical receipts. Do not rewrite
old checksum receipts or silently weaken exclusions. Verify exact delivered
bytes and applicable consumer evidence/CI at new HEAD/base, with independent
review; do not infer adoption from the canonical merge alone.
