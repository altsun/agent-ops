# Fictional OpenCode Go included-subscription evidence preview

Risk L4, because an eventual admission decision could affect spend. **This is
not such a decision.** Additive, disconnected verification-only prototype;
no live entry point, routing, enrollment, retry/fallback, API client,
credential reader, account/budget/config mutation, workflow or actuator.
For every result, actual_route=HOLD, enrollment_authority=NONE and
settlement=UNKNOWN, including INCLUDED_PREVIEW. The latter is only a
mathematical fixture verdict, not a request permission.

Exact public base 1f3b99a777206a6b619f3de2207cd0fd673d75cb (tree
1f0d421289bf3e2e8311bf1335a069697c2f6b32), shared Git/verification rule
blobs d7c3cc5ebf3db68f9d466c8846d085e8c331758b /
06fae4a94d1b0ddbc283c118c0c4c504e635e9a5. Five new files solely under
verification/opencode-go-included. #269, #270, #271, #272, #273, #274,
#275 and #276 remain separate contracts/issues. No change to the existing
five-class v1 classifier, free-only fallback, price catalog, v1 telemetry,
active gate, registry, adapter, storage or producer. In particular
schemas/prototypes/provider-billing-classification.v1.schema.json
blob6efd754c5da7675cfd23e2162fd89242e53e3747 and
schemas/prototypes/provider-cost-policy-test-vector.v1.schema.json
blob0463d7add20629e4267d55714173aa12758cc429 are not expanded.
The strict existing telemetry v1 blob967a4df493c32a5d6a51594e93c33a4ff108faba
does not represent a Go harness; never relabel it as Codex/DeepSeek or add
unversioned fields. Historical data stays unknown where evidence is absent.

## Documented motivation, not actual account evidence

Read official sources on 2027-01-02:
- [Go plan, quota and privacy](https://opencode.ai/docs/console/go/):
  Go is a subscription, model usage shares three allowance windows, and
  enabling Use balance can consume credits after allowance exhaustion.
  The documented usage readback has whole-percent/status/reset meters;
  no supported toggle-readback field was found in the reviewed docs.
- [Harnesses](https://opencode.ai/docs/console/harnesses/) separates Go
  and Console metered routes; entitlement and session support depend on
  the actual harness/account. Public model catalog is not account eligibility.
- [Inference cost](https://opencode.ai/docs/console/api/inference#cost)
  distinguishes reported balance debit, list value and allowance usage.
  A zero balance debit alone does not identify a free model or invoice.
- [Budget policy](https://opencode.ai/docs/console/budgets/) documents
  zero counted-spend budgets and excludes included Go use, but in-flight
  requests may finish across cap boundaries. Any dedicated account or
  budget control needs separate owner approval and representative
  verification; no existing budget may be changed here.

No actual entitlement, key, identity, account plan, usage meter, overage
setting, provider response or billing report was accessed. The sources
explain the distinction, not this user's current eligibility or a guarantee
of no charges. Paid subscription inclusion is neither free-tier,
promotional credit nor metered pay-as-you-go. The existing v1 class
therefore remains UNKNOWN/HOLD for this unsupported automatic lane until
a separately approved versioned classification/authorization design.

## Contract and invariant specification

input.v1.schema.json and receipt.v1.schema.json describe this **fictional
shape only**. preview.py enforces stricter primitive types and evidence
semantics; e.g. a mathematically integral JSON numeric float may pass
Draft 7 but is refused by the Python int-only contract. No deserialization
of actual provider data or generic command/CLI invocation is supplied.

A snapshot has synthetic refs only (syn-*), exact workspace/allowance
principal, credential ref/generation, harness ref/revision, route,
endpoint ref, requested and canonical model refs, alias revision, as_of
integer and policy revision. Route is an enum GO/CONSOLE/OTHER, never an
endpoint address. The entitlement repeats exact full context and
synthetic funding claim, plan/principal kind, review state and
use_balance false/true/unknown. Canonical SHA256 (sorted compact ASCII
JSON) binds the fictional reviewed record. Trust digest equality here is
not a signature, provider attestation or actual owner approval.

Quota scope projects workspace/principal/credential/generation/route
without model/harness alias, against a separately digest-bound
three-meter snapshot. It conservatively invalidates evidence after a
credential change, but a new alias within verified same scope does not
invent separate capacity. The broad shared allowance cannot be locally
reserved/estimated precisely from integer percent, and external clients
are not excluded. Each evaluation requires unexpired quota evidence and
now strictly before every named reset, exact typed 0..100 and coherent status. The prototype imposes
arbitrary fictional lifetime bounds 600 seconds entitlement, 60 seconds
quota and 600 seconds observation; these are not provider guarantees or
an authorization TTL. No automatic clock wake, reset recovery, retry,
fallback or credential rotation.

Bytes are bounded by the closed structured keys, short invented refs and
bounded numeric strings. Amounts are nonnegative exact Decimal USD
literals (up to eight fractional digits and 1,000,000 total); None means
unknown, never zero. The fixture deliberately requires a known zero
estimated incremental balance debit and positive estimated allowance
for the included lane. This does not prove sufficient quota capacity or
charge prevention; a genuine zero-allowance estimate is conservatively
out of scope. Optional synthetic historical observation separately
retains provider-source enum and nullable debit/list value/allowance
only after exact scope and time. If supplied, included preview requires
matching go/go-plus source, explicit debit zero and known allowance.
Absent observation is not evidence of zero spend; reported allowance
zero and missing allowance remain distinct. No invoice or settlement
is inferred, no subtraction of measured debit from list value, and
no raw refs/amounts are ever sent outside the pure function.

The only admitted fixture is:
- exact typed input, canonical hashes, verified entitlement current
  under half-open time window and exact full scope;
- claim SUBSCRIPTION_INCLUDED (all other claims HOLD in this lane),
  route GO, GO/GO_PLUS plan with known member/service kind, overage
  explicitly false; GO_TEAMS is unmodeled/HOLD, no implicit eligibility;
- matching fresh quota scope/hash, each meter valid, not at reset,
  coherent and below exhaustion;
- exact estimated balance debit zero and known positive allowance;
- no synthetic observation, or matching fresh coherent included
  observation with explicit reported balance zero and known allowance.
All other worlds HOLD. Every result still has actual_route HOLD,
enrollment_authority NONE, settlement UNKNOWN. Missing, stale, malformed
or contradictory evidence must not be filled from model names, aliases,
successful HTTP, zero reported usage, existing user settings or CLI logs.

## Verification and bounds

From repository root, using existing Python (no install):
    python -I -B verification/opencode-go-included/check.py --schema
    python -I -B -O verification/opencode-go-included/check.py --schema
Without installed jsonschema, run without --schema for the stdlib oracle
and report schema validation NOT RUN.

Independent literal finite oracle constructs positive set before evaluating
actual function, Cartesian product of 5 funding claims x 2 routes x 3
overage states x 4 entitlement states x 5 quota states x 4 estimate states
x 4 observation states x 3 plans = 28,800 worlds; exactly 4 known-positive
fictional previews (GO/GO_PLUS x absent/coherent observation). FP/FN=0/0.
One positive SHA256 known-answer, explicit member/service/plan and
zero-vs-unknown observations, distinct same-canonical alias with shared
quota projection and no implicit rebind. 59 reason-specific negative
fixtures: shape/typed bounds, trust and scope/digest changes, expired and
future states, other funding/route, plan/overage, unavailable quota,
reset/contradiction/exhaustion for all meters, amount unknown vs zero,
observation mismatch/staleness/funding/debit/allowance. Actual subject
mutation 26: 22 exact guard omissions, missing->zero and 3 authority/
settlement projection changes. Each guard mutant has valid positive
and a previously rejected precise witness; authority mutants violate the
literal output postcondition, not an actual provider action. No crash is
counted as a killed mutant.

Windows CPython3.12.0/jsonschema4.26.0 actual normal and -O with --schema
exit0: each 28,800 worlds,4 admitted, FP/FN0/0,59 literal negatives,
26 mutants; 60 input shape controls,61 receipt shape controls,10 receipt
negative consistency/authority controls. WSL Ubuntu22.04 CPython3.10.12
normal/-O without --schema both exit0 same model/controls/mutations;
jsonschema unavailable there, schema execution NOT RUN, no install.
Pinned local Ruff0.17.8 check --no-cache for both Python files exit0.
Initial Ruff cache initialization failed in read-only sandbox; no-cache
normal supported check found two long lines, corrected prior to final
proof; final no-cache exit0. Exact source bytes:
- preview.py SHA256 9c04d49c46467ae111e89f76039576ffd3400339b8044561dc8d822e4f6e50ca
- check.py SHA256 f512b18636ddb6e7b6894db759971dd74bb3d1f6bd5eaefb8ccf04c3d2c20e88
- input.v1.schema.json SHA256 f6960ef10cbb9008311c40d9527160ab261b27bfd6af676784c84470c7c578b6
- receipt.v1.schema.json SHA256 203e31c7a97db0e9c07b2c3bf32efbabb9cf0885da67bc7b62f0543ff5b64b70

Bounded mathematical/shape verification does not model provider concurrency,
cross-client quota, durable reservations, true cost, native session/alias
identity, actual entitlement/toggle, or live billing. No claim of actual
usage enforcement or integration. Future separate L4 review/owner scope
must address provider-authenticated fresh evidence, true scoped zero-overage
guard and concurrency/recovery, opaque redaction and actual adapter
compatibility; then versioned #276 producer/reader/storage migration
with independently proven identity/dedup and exact cost semantics. Do not
change current workflow or automatically route on this receipt.
