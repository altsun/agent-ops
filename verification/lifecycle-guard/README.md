# Offline Lifecycle Guard P0

**Scope:** read-only synthetic verification prototype, independent of pricing,
telemetry, CI, merge and production. Review manually; do not wire into a gate.
This experiment uses fabricated examples only and makes no finding about the
availability or lifecycle of any real provider or package.

From the repository root (Python 3.12+, standard library only):

    python3 -I -B verification/lifecycle-guard/lifecycle_guard.py \
        < verification/lifecycle-guard/fixtures/active.json
    python3 -I -B verification/lifecycle-guard/lifecycle_guard.py \
        < verification/lifecycle-guard/fixtures/earliest-shutdown.json
    python3 -I -B verification/lifecycle-guard/verify.py

The first exits 0 and reports an explicitly corroborated synthetic active
classification. The lower-bound example exits 2 and remains **unknown**.
Exit 2 requests review, including known adverse states; it does not mean
the process crashed. Exit 0 means only one corroborated synthetic active fact
with nothing else in that dossier, **not** clean/safe/supported in general.

## Evidence and interpretation

- A dossier supplies one explicit UTC calendar day, a 4-part exact scope
  (provider, literal entity/model/release ID, interface/product, region), and
  up to 32 synthetic receipts. Aliases are not resolved by this prototype.
- Scope, publication, observation and effective days are distinct fields.
  Unknown date is null with ambiguous precision; earliest is a lower bound;
  an exact future date is scheduled, never presented as already effective.
  The 7-day freshness bound is a synthetic test policy, not a production SLO.
- The embedded bytes serve as the local pinned snapshot. Canonical base64
  is decoded and checked against the declared SHA-256 (exact bytes, not
  parsed/normalized). URLs are provenance labels, never fetched; only
  reserved .example HTTPS names and bounded synthetic path grammar are
  allowed, with no userinfo, port, query or fragment. Raw snapshot bytes
  are never echoed. Local tests should contain no secrets.
- Primary and independently derived corroborating receipts must agree on exact
  scope, status, date precision and date. They must have distinct origin
  lineage, URL and snapshot digest; copying the same bytes into a different
  lineage is an inconsistent source and cannot establish independence.
  The injected role/lineage values are assertions, not authenticity: different
  URLs/digests alone cannot establish independence or verify that a snapshot
  actually states the normalized claim. A future manual curator/adapter must
  evaluate original provenance, actual independence (not a translated/mirrored
  copy), and the binding of claim to source. No such adapter is implemented.
- Report effective states separately: active (affirmative current lifecycle
  claim, not a health probe), deprecated (discouraged, not off), EOL (end of
  lifecycle), EOS (end of support, not necessarily EOL), shutdown (interface
  discontinued), archived (artifact/repository frozen, not proof that an API is
  off), unknown (no defensible current classification). Multiple distinct
  milestones can coexist. Current active at/after a terminal marker on the same
  exact lifecycle scope is treated as conflicting and unknown, not inferred
  reactivation. Provider reversals, ambiguous/multiple time zones, or unmatched
  dates require manual reconciliation, not status precedence guessing.
- No input, lookup, storage or action accepts a pricing table, DB credential,
  telemetry record, model alias, or provider API credential. Pricing effective
  intervals remain unrelated and must not be truncated from these classifications.
  Existing versioned rates under config/, SQL effective-date joins, and explicit
  /v1/pricing/import, /v1/pricing/attest, /v1/costs/reprice are all untouched.

## Self-contained verification receipt

Risk **L3** for a fail-closed decision labeled as verified and the risk of
wrong downstream lifecycle interpretation. Scope is strictly a synthetic process.
The verification state space is the Cartesian product of six normalized statuses,
three date relations, three precisions and twelve evidence formations, with both
receipt orders; chronological conflicts and distinct dimensions additionally
exercise all four-receipt permutations for six known-answer dossiers.
The independent oracle is a documentary truth table with a separately defined
evidence disposition table and literal expected combined outputs. Shared
assumptions: exact scope keys, same UTC cutoff convention, synthetic 7-day
freshness, meaning of normalized lifecycle labels. It does not ingest the
classifier output or call its production normalization helpers.

Invariants: only corroborated current active with no known further milestone
can produce observe; future and earliest dates cannot become current
classification; no unsupported evidence can produce observe; gated output and
citation order are reproducible under the modeled receipt permutations. Valid
active and all five adverse state witnesses, earliest-before/on/after cases,
missing and contradicted evidence witnesses make the properties non-vacuous.
CLI tests cover the actual stdio entry point including raw UTF-8/JSON/size
rejection, URL field restrictions, exact canonical provenance output and
immutability of a synthetic historical price file with a Python runtime audit
hook denying writes, network, SQLite and subprocess use. Its two deliberate
faults must fail by the intended event. Audit-hook controls are not an OS
sandbox proof and the synthetic historical price is not a production database.

Prepared for Agent Ops baseline 0044c0f1457eaf9113c54bbddd299eb3337e0c14
(additions-only patch). Re-run verify.py and record resulting counts with each
changed diff. This candidate passed 1,296 single-event comparisons, 144 mixed-state
checks, 34 CLI/history checks, 9/9 targeted semantic fault controls, and
2/2 attempted I/O fault controls on Python 3.12.16. The finite
proof is the exhaustive equality against the documentary oracle **within the
listed domains**, not an unbounded implementation proof. Unknown facts are
never promoted by the test evidence. No external runtime/API, real currency or
pricing transaction, provider authenticity, real published receipt, OS cross-
platform or performance acceptance ran. No dependency, CI, registry or network
access is needed for the verifier. Do not activate this prototype as a gate.
