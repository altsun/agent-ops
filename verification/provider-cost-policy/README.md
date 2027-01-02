# Synthetic Cost Policy Preview v1 (#271)

**L4 critical invariant, isolated synthetic-only model.** This is the
versioned design and executable reference proof for
[#271](https://github.com/altsun/agent-ops/issues/271), following the accepted
billing-classification (#269) and privacy preview (#270) contracts. The
existing runtime, provider routing, pricing, PostgreSQL ledger, telemetry,
model defaults, release and workflows do not change. There is no live
authorization, billing action, quota bypass, provider/credential lookup,
network, resource creation, clock, reservation, durable accounting, or
dispatch. No application UI changed.

## Contract and trust boundary

The only executable entry point for acceptance is this directory's offline
checker. `evaluate(snapshot, tick=<fixture UTC second>)` is a pure Python
function. The tick is separately injected by the evaluator's synthetic test
harness, never adopted from a caller's earlier classification as_of. The
[versioned test-vector schema](../../schemas/prototypes/provider-cost-policy-test-vector.v1.schema.json)
exposes that separation with a synthetic-only outer envelope. The
[versioned receipt schema](../../schemas/prototypes/provider-cost-policy-receipt.v1.schema.json)
has closed fields/reasons; every result explicitly says
`classification_not_authorization: true`. The result vocabulary is
`ELIGIBLE_PREVIEW`, `DENY`, `HOLD` — the first means the hypothetical
bounded test conditions permit a recommendation, *not* permission to spend,
run a model, reserve capacity or bypass another policy. The prototype is not
registered in the top-level runtime wire inventory. It supplies no data
source, signed approval, operational credential or authority; all references
and amounts in fixtures are invented.

Scope is the exact synthetic task, pinned cost-policy revision, and the #269
context: canonical provider/model, execution kind, credential, account,
project and endpoint opaque references plus generation. Local requires null
remote credential/account/project; endpoint still identifies a synthetic
execution boundary. Same-context comparisons require all fields and
identity generation; an alias, rotated credential, another account/project/
endpoint, changed model, changed generation or new revision cannot reuse an
old classification or an old simulated allowance.

The evaluator reuses the accepted #269 classifier, not a guessed class or
receipt-only shortcut. It pins the canonical LF source SHA-256
`0110e20647e5c80b56862c94e335307698faeedfdddac3e87546345916ed3742`
and only accepts that exact source or a complete uniform CRLF checkout
conversion; mixed or different bytes are refused before loading. The
synthetic original receipt must equal the pinned classifier's complete
canonical result for its original snapshot, and the original as_of cannot
exceed the injected tick. Recompute classification with the injected tick
and separately supplied exact-context latest synthetic observation. Current
UNKNOWN yields BILLING_UNKNOWN; a newly known result from an originally
UNKNOWN receipt still yields ORIGINAL_BILLING_UNKNOWN. Missing, stale,
conflicting, unverified, changed or omitted evidence cannot permit preview.
A digest of synthetic input/receipt is consistency evidence only, not an
actual independent authenticated review or proof of completeness.

**Literal expiry witness:** FREE_TIER evidence valid at UTC second 1,099,
exclusive expiry 1,100. At tick 1,099 the authentic original synthetic
receipt yields ELIGIBLE_PREVIEW under the other literal valid conditions.
At tick 1,100 the *same original receipt and context*, even with a fresh
fictional HTTP 200 response at 1,100, produce billing UNKNOWN,
OBSERVED_SUCCESS_RESPONSE, HOLD/BILLING_UNKNOWN. An earlier HTTP 200 at
1,099 is also still a fresh status observation at 1,100 but cannot admit.
An actual in-memory mutation that reuses original as_of instead of the
injected tick admits the latter stale replay; an independent in-memory
mutation in the pinned classifier changing exclusive to inclusive expiry
admits at 1,100 with fresh HTTP 200. The accepted #269 source is never edited.

HTTP observed status and cost classification remain independent. A remote
preview also requires a current known-context success response observation;
429/402/403/404/503/timeouts/absent/stale/mismatched responses HOLD (when
earlier gates pass) without guessing PAID, FREE_TIER or retirement. LOCAL
does not require HTTP observation. This is not a health/circuit-breaker
implementation (#272); success is not a provider guarantee or evidence of
zero charges.

## Decision and arithmetic specification

- Policy and fictional ledger snapshot must bind the same exact task,
  context and cost revision; policy and any simulated allowance have
  half-open intervals, at most 86,400 synthetic seconds. The ledger day
  must equal floor(tick/86400) and observed revision must equal the expected
  request revision. A stale day/revision, unavailable or ambiguous accounting,
  missing limit or malformed payload never resets a budget to zero.
- FREE_ONLY admits only current LOCAL or FREE_TIER with a known zero
  fictional metered estimate; any nonzero free-class request estimate
  DENY, unexpected prior positive accounting HOLD. Both still require
  bounded count/amount limits. A default/alias/provider name or successful
  response cannot replace evidence.
- PAID and PROMOTIONAL_CREDIT are distinct non-free classes. The separate
  METERED_PREVIEW policy must explicitly contain a *fictional simulated*
  allowance matching exact task/context/cost revision, class, day, validity,
  and cumulative count/amount ceilings. This is a model input representing a
  hypothetical reviewed scope, not a real approval or access token. Free-only
  denies both even when estimated cost is zero. Missing/stale/wrong class/
  task/context/day allowance HOLD; exceeding either reviewed allowance
  limit DENY. Actual owner permission or provider billing never follows
  from this simulated fact.
- Counts are exact integers (not Boolean, string, fractional or integral
  float syntax) 0..1,000,000; request and existing-row counts positive.
  Monetary values are fictional integer micro-units 0..9,007,199,254,740,991
  (JSON safe integer ceiling); unknown is null, never coerced to zero. This
  fixed-point model does not establish real currency, actual invoice,
  available credits or cost estimation. Durable real cost calculation
  remains PostgreSQL NUMERIC, not binary float.
- A supplied bounded complete ledger observation (at most eight distinct
  prior fictional request references) represents already-observed amounts
  or pending estimates. Each OBSERVED row contributes its observed amount
  once, not its old estimate plus actual; PENDING_ESTIMATE contributes a
  known estimate once and requires no observed amount. Uncertain rows,
  duplicate prior/current references and missing required values HOLD
  without partial totals. Projection is a pure sum, not a reserve/write:

  ```text
  prior_count = sum(prior row counts)
  projected_count = prior_count + request_count
  projected_micro = sum(observed amounts) + sum(pending estimates) + request estimate
  ```

  Exact equal limits pass; plus one denies; over aggregate representable
  bounds HOLD with no partial projection. No real amount or request ID
  is stored or returned.

Only exact primitive fixture objects are admitted: bounded depth 8, 1,024
value nodes, containers at most 32 members, strings/keys at most 128
characters and integer bit length at most 54 before tighter field bounds.
Unsupported object hooks, cycles, floats and extra fields refuse before
classification. The bounded primitive fence and schemas are not a general
JSON parser or raw-input API. Receipts contain fixed enums/constants,
bounded synthetic integers, and canonical synthetic digests; no raw input
text, reference, credential fingerprint, provider response, exception,
path or approval credential. #270's real-harness capability status and
privacy boundaries are unchanged; no claim about live capture, storage or
redaction of arbitrary secrets. Digest strings are not proof of identity,
authorization or real completeness and must never be populated from real
credentials or private inputs.

### Ordered refusal/recommendation reasons

Malformed/unavailable classifier/evaluator exception produces unbound HOLD
with unknown class/status, no hashes/projection, no exception detail.
Then validate policy revision/scope, classification context, current policy
interval, ledger day/revision/status, original time and exact original
receipt, and recompute current eligibility. Then class/mode/allowance,
response-observation, estimate and accounting integrity. After exact
projection, reject unexpected free-class amounts, count cap, amount cap,
and simulated allowance cap in that order. The permitted projection is
hypothetical only. Every known denial and uncertain HOLD has a fixed reason;
no automatic retries, fallback or silent approval.

### Concurrency, ambiguity and future scope

This reference evaluates one immutable supplied observation; it **cannot
reserve capacity or make a concurrent approval safe**. A checker-only
hypothetical transition constructs a *new* fictional observation containing
one pending row, rejects an old expected revision, checks the next count/
amount projection, and replaces an estimate with one observed amount
without doubling counts. It is not a ledger mutation or recovery mechanism.
Two individually eligible previews against the same previous observation
may jointly exceed a cap; the proof deliberately demonstrates this. No
preview receipt grants permission or claims exclusivity, atomicity or
idempotent external accounting. A real operational design would require
separate authenticated current scope/time/evidence, durable transactional
compare-and-update against exact budget and identity, unique events, bounded
expiry/rollback, ambiguous-ACK reconciliation without blind retry, and
independent authorization and privacy review. This patch does not implement
or authorize these steps (#235/#214 remain separate). #273 fallback, #275
credit and #276 telemetry cannot infer live eligibility from this model;
existing pricing/billing attestations apply to separate already-observed
billing/estimation facts.

## Verification and actual receipt

Base current main `1c92dbcb025986416bc31d7ef8d607403f10ea66`, signed verified,
tree `8cc34306c130a6eaa4d83bd8292dd9a3edfb0847`. #277 and #278 merged; no
overlap with later benchmark or governance work. Prior Jan1 isolated
checkout was untouched (no written partial candidate).

- `check.py` uses an independently declared class table and literal first
  invalid fact decision table, not derived from evaluator outputs.
  Exhaustive 1,280 bounded decision worlds, 14 admitted, FP/FN/wrong
  decision/wrong reason all 0. The independent arithmetic formula checks
  810 worlds, 324 admitted, FP/FN/wrong reason/accounting violations all 0;
  exact projection and no mutation of input. Checker-only 72 sequential
  fictional snapshots (27 admitted, 0 transition violations), with 37
  simultaneous-over-limit witnesses, illustrate why eligibility is not a
  joint admission. These are finite domains, not a live transaction proof.
- 77 literal reason controls, 10 source/fault/primitive controls, 25
  actual source mutations (24 reference evaluator omissions/alterations,
  one in-memory #269 expiry comparison). Each targeted mutation changes
  the expected decision, including stale prior receipt time, current
  expiry, policy/context/ledger replay, receipt, free-only/promo, allowance
  scope/expiry/caps, response/estimate, duplicate/accounting sum, limit
  plus one and row bound. Source fault injection returns bounded HOLD,
  no partial receipt/exception; exact LF/CRLF pin and input bounds covered.
  Bounded positive exact safe-integer amount/count and both eight-row
  maxima, and negative aggregate overflow make the bounds non-vacuous.
- `schema-check.py` uses actual locked Draft-07, locally registered
  accepted #269 input schema SHA-256
  `89c71da3c340036d02790b2a0ee2ebb31c22f9fc669acb8c2d72b317a4499e9e`
  and receipt schema
  `c61792aa3415fbe40195e6f8e8aedd8b5c4f1f12e160c4e39ea6a7024b98a5c9`.
  Registry retrieval callback rejects every external reference; no network.
  Independent literal legal families exercise 12,960 cross-field receipt
  worlds, 118 admitted, FP/FN0/0. 79 actual receipt controls (all reasons
  reached), 13 malformed structures and 12 actual schema omission mutants
  verified. Schema digest shape and relationship consistency are not
  evidence of actual authenticity or arithmetic; the semantic evaluator
  independently checks the latter. Draft-07's integer-valued float syntax
  is deliberately rejected by the strict Python primitive/field validator.

Shared assumptions: exact accepted synthetic classifier semantics,
fabricated trusted context/evidence and caller-free fixture tick, fixed
finite enumerations/units, supplied fictional complete observation only.
No live provider evidence, token, real accounting, authenticated policy,
coverage of arbitrary malformed external data or real atomicity is proven.

Commands from repository root using installed pinned environment, no
acquisition (insert `-O` before proof path for optimized mode):

```sh
python -I -B verification/provider-cost-policy/check.py
python -I -B -O verification/provider-cost-policy/check.py
python -I -B verification/provider-cost-policy/schema-check.py
python -I -B -O verification/provider-cost-policy/schema-check.py
python -B -m pytest -p no:cacheprovider -q tests/test_provider_cost_policy.py tests/test_provider_billing_classification.py tests/test_harness_redaction_preview.py tests/test_preview_model_billing.py tests/test_schema_format_verification.py
python -B -m ruff check --no-cache src tests verification/provider-cost-policy
```

Actual final Windows Python 3.12.0 and WSL Python 3.10.12 standalone normal
and optimized proof: **4/4 PASS**, exit 0. Existing Windows read-only
isolated environment, exact unchanged lock blob
`b545d8967db961eca9e95c78552312317eb5b529`, 60 installed distributions
matched expected lock names/versions. Actual jsonschema 4.26.0 and pytest
9.2.0; focused native pytest command (process-local candidate src on
PYTHONPATH, plugin autoload disabled) **30/30 PASS**, exit 0 including
native normal/-O actual schema proof. Initial mistyped existing redaction
filename produced exit 4/no tests; corrected exact path and reran scoped
only. Ruff 0.17.8 **PASS** after correcting five initial formatting-only
line-length findings, no bypass. WSL jsonschema/pytest unavailable, so
standalone stdlib only; WSL schema and full unrelated regression/hosted CI
NOT RUN. No actual provider, account, cost, cloud operation, credential,
dispatch, reservation, persistence, or runtime activation. No dependency
installation. This is a bounded source-only L4 model, not live acceptance.
