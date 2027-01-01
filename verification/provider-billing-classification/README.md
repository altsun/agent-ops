# Provider billing classification v1 (synthetic-only prototype)

Issue [#269](https://github.com/altsun/agent-ops/issues/269). Risk **L3**:
classification is a financial invariant. This is an offline design contract
and executable reference model, not a runtime router, billing adapter,
provider probe, registry enrollment, cost enforcement or permission grant.

## Contract

The versioned prototype [input schema](../../schemas/prototypes/provider-billing-classification.v1.schema.json)
and [receipt schema](../../schemas/prototypes/provider-billing-classification-receipt.v1.schema.json)
are deliberately outside the top-level runtime schema inventory. Only the
`SYNTHETIC_OFFLINE` mode, version 1, policy revision `provider-billing-v1`
and fabricated bounded `syn-*` references are admitted by this prototype.
An eventual production design must have its own authenticated authority,
privacy, revocation, freshness and provider-specific evidence review; this
prototype supplies none of them. Never supply actual credentials, hashes of
credentials, account IDs, endpoint URLs, private paths, prompts, session data
or raw provider responses, even under a synthetic-looking name.

Classification is about **one exact context**: declared canonical provider
and model identity (no normalization or alias resolution), execution kind,
credential, account, project and endpoint opaque references, and a positive
generation. Local execution has no remote credential/account/project and still
binds a distinct opaque execution endpoint. Remote contexts require all three
references. A generation/reference must change on credential rotation,
account/project/endpoint changes, or any other applicability change. These are
synthetic identities, not actual provider mapping, verified ownership, or a
proof that a real binding has been observed.

The evidence list is a bounded complete *supplied* set, at most eight rows,
with unique opaque evidence references. Each row supplies its exact context,
claim, reviewed source category, review status, policy revision, review time
and finite validity interval. The test harness supplies an independent
synthetic reviewed-digest set (compact sorted ASCII JSON SHA-256 of each exact
row). It must equal the supplied evidence set: missing, extra, changed or
omitted conflicting evidence is refused. Such digest equality establishes
fixture binding only, not signature, trusted review, or external completeness.
A real collector must not mint its own trust or infer it from HTTP success.

The semantic time rule uses explicit integer UTC seconds, not the host clock.
At time `t`, each row must satisfy
`reviewed_at <= valid_from <= t < expires_at <= reviewed_at + 86400`.
This 24-hour maximum is intentionally a conservative **prototype** review
freshness bound, not a claim about provider terms or a production policy.
Exact start is included, expiry is excluded, future/inverted/unbounded rows
refuse. A caller-supplied time and synthetic digest cannot establish live
freshness. A different policy revision requires a new reviewed receipt.

## Evidence matrix

| Billing class | Exact reviewed source category (fixture stands for an independent review of the indicated evidence) | Meaning / limitation |
| --- | --- | --- |
| LOCAL | LOCAL_EXECUTION_REVIEW | Confirmed local execution boundary for this scope; not evidence of zero hardware/power cost. |
| FREE_TIER | PROVIDER_FREE_TIER_APPLICABILITY_REVIEW | Authoritative provider terms **and** independently reviewed exact credential/account/project/endpoint/model applicability and finite validity, not merely a free-looking vendor/model name. Not proof of remaining quota or zero charge for another request. |
| PROMOTIONAL_CREDIT | PROVIDER_PROMOTIONAL_CREDIT_APPLICABILITY_REVIEW | Reviewed promotional credit coverage applicable to this exact context and validity; distinct from free tier, not proof of remaining balance or no overage. |
| PAID | PROVIDER_METERED_BILLING_APPLICABILITY_REVIEW | Reviewed metered billing applies to this exact context; not invoice amount, actual charged cost, or permission to spend. |
| UNKNOWN | INCONCLUSIVE or any insufficient/conflicting observation | No affirmative classification; no fallback to free, paid or local. |

All rows must be verified, trusted, exact-context, current-policy, fresh,
source-compatible and consistent with execution kind; all claimed classes
must agree. A malformed payload, partial evidence, unverified review, stale
or future receipt, mismatched/rotated context, wrong source or policy, explicit
inconclusive evidence, or conflicting claims returns UNKNOWN with a closed
reason code. The receipt binds the exact synthetic context/input by SHA-256,
never echoes a raw identifier or untrusted text, and always states
`classification_not_authorization: true`. Malformed input has null digests.
The CLI accepts at most 64 KiB UTF-8 JSON from stdin, rejects duplicate JSON
keys, malformed/oversize inputs and nonstandard constants. It has no provider,
file discovery, credential, permissions or runtime integration.

Availability/status is a separate axis: a fresh exact-context synthetic
observation returns OBSERVED_SUCCESS_RESPONSE (2xx),
OBSERVED_NON_SUCCESS_RESPONSE (other HTTP response), OBSERVED_TIMEOUT, or
UNKNOWN (absent/stale/future/mismatched). It is only a response observation,
not a declaration that a model is generally available, unavailable, retired,
free or paid. No HTTP status alone can change the billing class: HTTP 200,
402/403/404/429/503 and timeouts are explicit independent controls. A stale or
mismatched status observation does not override otherwise current billing
evidence. Structurally malformed input fails closed on both axes.

## Compatibility and boundaries

The existing `deepseek-billing-mode-declaration.v1` applies to already-captured
usage and a reviewed project/time interval. `deepseek-billing-attestation.v1`
attests billing timestamp for specific events; its evidence hash and
half-open effective price windows inform this design. Neither proves current
credential eligibility or permission to call a provider. The existing
`pricing-attestation.v1`, pricing storage/activation and PostgreSQL NUMERIC
estimates retain their purpose. `telemetry-event.v1` still reports
`api_metered`, `chatgpt_subscription` or `unknown` with its independent
`user_config`/unknown source. There is no automatic translation into new
classes, no invoice/pricing ledger duplication, no change to telemetry,
runtime schemas, capture, routing, model defaults, harness rules, deployment
or provider access. Future integration must explicitly enroll a versioned
wire contract and trust source; the existing policy resolver, capability
registry, receipt, AEP distribution and evidence-matrix issues remain
separate.

## Formal verification and reproduction

The independent literal oracle `check.py` specifies four known-answer class
rows and an eight-dimensional admissibility conjunction independent from
the classifier, then executes the actual `classify()` on all 4 * 2^8 =
1,024 bounded states. Each intended fault dimension changes synthetic inputs
rather than deriving expected results from the classifier. Exact four
positive worlds prove non-vacuity (one per class), with 1,020 refused;
FP=0, FN=0, wrong-class=0. The oracle's shared assumptions are the stated
evidence and synthetic trust contract, the finite field vocabulary, time
representation and canonical JSON digest specification; it does not prove
real provider terms, trust provenance or unbounded behavior.

105 reason-specific/admission and observation controls exercise valid
boundaries, every exact context identity including account/endpoint and
generation, stale/invalid time, missing trust/evidence, inconclusive/source
mismatch, conflict/omission/duplicates, malformed/oversize/unknown fields,
and independent 2xx/error/timeout observations. Reason and exact
receipt digest expectations are checked, not arbitrary failure. Fifteen
actual source mutations are killed using named counterexamples: expiry
comparison, validity cap, context, trusted-set equality, reviewed status,
policy pin, source, local/remote kind, conflict, duplicate reference,
default-free, HTTP-success inference, synthetic-reference fence, input cap
and duplicate-key rejection. The targeted wrong-class
admission must occur under the mutant, not an exception. Twelve actual
subprocess CLI controls (four valid classes, exact byte-cap positive and seven
malformed/over-cap inputs)
verify the real bounded stdin/receipt path. This is model-level exhaustive
verification in the stated domain and targeted executable mutation evidence,
not a proof of production or remote authorization.

Run from the repository root, no network or installation:

```sh
python -I -B verification/provider-billing-classification/check.py
python -I -B -O verification/provider-billing-classification/check.py
python -B -m pytest -p no:cacheprovider -q tests/test_provider_billing_classification.py
```

The pytest wrapper additionally exercises both modes and checks the two
prototype Draft-07 schemas using the existing project jsonschema dependency.
JSON Schema accepts integral-valued numeric syntax (e.g. 1.0) as integer;
the semantic classifier deliberately requires a true decoded integer. The
schema checks this stricter distinction as documented. Other semantic checks
(evidence/trust matching, context, time, source, class and completeness) are
not expressible in standard JSON Schema alone.

## Actual offline execution receipt

Base source revision `9ef7de23fcdb1521ea60767c36d1a785e2cbe111` (signed
verified, tree `e779516e44477fe1e7f812c772b59eb706fca1dd`). Windows Python
3.12.0 and WSL Python 3.10.12: final four standalone normal/-O executions
PASS, exit 0; each independently repeated the same finite worlds and controls
(do not sum repetitions as unique cases). Initially one mutation anchor
failed because of escaped fixture text; that was an actual proof failure,
corrected and rerun rather than credited as a killed mutant.

Existing isolated read-only Windows dependency environment, unchanged exact
`uv.lock` blob `b545d8967db961eca9e95c78552312317eb5b529`; the 60 installed
distribution inventory versions matched the lock after canonical name
normalization. In particular jsonschema 4.26.0, pytest 9.2.0, and Ruff 0.17.8
are exact current locked versions. The actual scoped Draft-07 input and
receipt schema test passed the 105 controlled payloads and receipt checks,
including documented stricter semantic float exclusions. With the isolated
candidate `src` on process-local `PYTHONPATH` and pytest plugin autoload
disabled, the following focused Windows regression passed **26/26**, exit 0,
no skips (new bounded proof, new Draft-07 test, adjacent pricing preview and
unchanged top-level schema-format inventory):

```sh
python -B -m pytest -p no:cacheprovider -q tests/test_provider_billing_classification.py tests/test_preview_model_billing.py tests/test_schema_format_verification.py
python -B -m ruff check --no-cache src tests verification/provider-billing-classification
```

Ruff initially identified three proof line-length findings; final result
PASS after formatting-only corrections, no rule bypass. WSL does not have
pytest or jsonschema installed; only the stdlib proof ran there. A broader
non-E2E regression invocation was cancelled before an actual test receipt
(exit 1/no output); full unrelated suite **NOT RUN** for acceptance and not
retried because unrelated native/socket paths are outside this scope. No
package install, actual provider request, live status probe, runtime policy
activation or remote CI was performed. Read-only public Git source and
issue inspection were used to ground the existing contracts.

## V2 independent review finding: receipt cross-field consistency

The initial staged candidate `c4c3742ddcc5230e25613ed1ed5336c32aa2ef0a`
passed the actual emitted-receipt controls but the independent reviewer found
that its Draft-07 receipt schema admitted fabricated contradictory receipts:
MALFORMED_INPUT with asserted availability or a non-null digest, and a
well-shaped semantic UNKNOWN refusal with missing digests. The V2 schema
adds one cross-field conditional: MALFORMED_INPUT requires UNKNOWN
availability and both null digests; every other reason requires valid
non-null context and input digests. The previous known/unknown class and
reason constraint remains exactly intact. Removing only the new conditional
reconstructs the exact V1 schema bytes. Neither classifier nor input schema
changed. A schema-valid receipt still does not establish digest correctness,
trust provenance, eligibility, authorization, or a real observation.

The new independent `receipt-schema-check.py` enumerates the documented
literal legal families, not schema-derived enums: one malformed receipt,
16 evidenced-class/status receipts, and 44 semantic-refusal/status receipts.
Actual Draft-07 validation checks all 5 classes x 13 reasons x 4 observation
statuses x 2 context hash forms x 2 input hash forms = 1,040 states; exactly
61 accepted and FP/FN = 0/0. The reconstructed V1 schema admits 147 false
positives in the same bounded domain. All 105 independently checked actual
classifier receipts are accepted, and all five classes/all 13 reasons are
reached. Ten additional malformed structure/digest controls refuse; seven
real schema-omission mutants each must admit its specific contradictory
receipt (both class/reason directions, malformed availability, each of two
malformed digest fields, and each of two non-malformed digest fields).

Actual Windows locked jsonschema 4.26.0 normal and optimized execution:

```sh
python -I -B verification/provider-billing-classification/receipt-schema-check.py
python -I -B -O verification/provider-billing-classification/receipt-schema-check.py
```

Both PASS, exit 0. The V2 focused native pytest invocation above passed
**27/27**, exit 0, no skips; final locked Ruff passed (one initial
formatting-only line-length finding fixed and rerun). The unchanged 1,024
state classifier proof passed again on Windows and WSL normal/-O, all four
exit 0. WSL Draft-07 execution NOT RUN (jsonschema unavailable; no install).
The original full unrelated-suite NOT RUN limitation remains. This correction
adds no runtime authority, provider calls, or enrollment.

No application UI or visual change; screenshots not applicable. No actual
provider calls, real evidence, credentials, live data, deployment, CI trigger,
cost calculation, or authority granted by any fixture. Live provider status
and actual policy enforcement are **NOT RUN**. No new dependency required.
