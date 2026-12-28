# Claude 5.6 first-party token and batch accounting observation

**L3 (financial estimate integrity), synthetic offline preview only.** This is not a
production catalog/import, telemetry adapter deployment, billing reconciliation,
invoice, or authority to submit a provider request. Base reviewed:
`3881e4dda8e16dbbb170b177ffebbab5d755b4e4`. Only this verification directory and
its ordinary pytest entrypoint are new; existing catalog, SQL migrations, event
schema, dependencies, CLI, workers, dashboards, and workflow are unchanged.

## Source observation and authority

[Versioned observation](price-observation.v1.json) records the exact public
model IDs and first-party rates observed 2026-12-28T02:18:47Z. Anthropic's
[launch post](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6) and
[Opus](https://platform.claude.com/docs/en/models/opus-5-6/overview) /
[Sonnet](https://platform.claude.com/docs/en/models/sonnet-5-6/overview)
model pages identify the December 21, 2026 release. No precise historical
effective timestamp established; no backfill. The single-second synthetic
observation window in the checker is a test boundary, **not** a real price
expiration, provider billing timestamp, or assurance of future prices.

| First-party global standard USD per million tokens | Uncached input | Cache read | 5m creation | 1h creation | Output |
| --- | ---: | ---: | ---: | ---: | ---: |
| claude-opus-5-6 | 4 | 0.20 | 5 | 8 | 20 |
| claude-sonnet-5-6 | 2 | 0.10 | 2.50 | 4 | 10 |

[Pricing](https://platform.claude.com/docs/en/about-claude/pricing) and
[prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
establish 5m/1h creation multipliers 1.25/2, model-specific cache-read 0.05,
and stacking with 0.5 Batch and 1.1 US-only inference modifiers on this
first-party route. Fast mode is outside Batch. Standard rates cover the
supported context range; this arithmetic model does not validate all provider
request limits. [Thinking pricing](https://platform.claude.com/docs/en/build-with-claude/thinking/pricing)
makes thinking part of inclusive output, not a second charge.

[Batch processing](https://platform.claude.com/docs/en/build-with-claude/batch-processing)
distinguishes succeeded requests from terminal canceled/errored/expired
requests. A canceled batch may include already-successful results; ordering may
differ from submission. The synthetic manifest and identity distinguish
repeated imports of one result, separate attempts in different batches,
nonbillable results, and incomplete/conflicting observations. They do not
establish API submission idempotency, live provider retries, or actual charges.

[Vercel AI Gateway Batch beta](https://vercel.com/changelog/batch-processing-now-available-on-ai-gateway)
(Dec 22) routes to provider-native batches at provider discounts with no markup;
this does not establish actual route, pricing context, or eligibility of any
specific event. [GLM 5.4 Token Pass](https://vercel.com/changelog/glm-5-4-from-z-ai-is-now-available-on-vercel-token-pass)
(Dec 24) describes `zai/glm-5.4` allowance: $5/team/month, $75-equivalent
monthly if used only on that model, with a 20% monthly allowance rate limit per
5-hour window; Plus $20/team/month, $150-equivalent if used only on that model,
without the 5-hour limit. This is a subscription allowance, not billable
per-request rate, current account status or actual invoice. Both route/allowance
contexts remain unknown in this narrow first-party API model.

## Scope / formalizable properties

For an admitted fabricated message-total receipt, let u,r,w5,w1,o be
nonnegative integer uncached input, cache read, 5m and 1h creation, and inclusive
output. Raw Anthropic input excludes cached categories. The adapter-like
normalization always emits input = u+r+w5+w1 and write = w5+w1; the two cache
categories are disjoint from uncached. A supplied thinking subset is no greater
than inclusive output and is never added to it. Missing raw fields or creation
split, ambiguous price scope/time, unsupported route/tier/geo/model, unknown
billing mode, malformed counts or contradictory creation aggregate stay
unknown; no silent zero. A known terminal nonbillable synthetic result is a
separate status, not a priced zero.

The Decimal candidate calculates the sum of the five disjoint token charges
with observed class rates and independent tier/geo factors, divided by a
million, quantized to 12 decimal places. The independent oracle fixes literal
millidollars per million tokens for all eight model/tier/geo contexts and uses
integer picodollar sums directly from raw categories, rather than candidate
normalized totals or multipliers. Example known answer: Opus Batch global
100k uncached + 200k read + 30k 5m + 40k 1h + 10k output = $0.555 token estimate.
No tool fees, provider taxes, invoice, contract discounts or credits implied.

Finite verification exhausts 2 model x 2 tier x 2 region x 4^5 token vectors
with counts {0,1,17,10000}; valid witnesses include zero and nonzero simultaneous
cache classes, actual thinking subsets, each context, plus the direct known
answer. It checks normalized partitions and Decimal results against the
literal integer oracle, not an unbounded proof. Independent negative controls
cover unknown route/allowance, model/type/time, missing cache and split, invalid
reasoning, pending result and missing IDs. Eight modeled mutants alter arithmetic
or admission/identity choices; detection means a changed expected result
rather than crash or skipped test. This is model-level mutation verification,
not actual source modification or a proof of provider billing. Synthetic replay
requires a complete manifest and workspace/batch/custom identity. Every
receipt copy is validated before duplicate collapse; typed canonical receipt
identity distinguishes integer, boolean and finite floating metadata values,
preserves list order, ignores dictionary insertion order, and normalizes
aware timestamp semantics to UTC. Unsupported/nonfinite receipt metadata,
malformed reported usage (also on a terminal nonbillable result), divergent
receipts and missing/incomplete manifests fail closed. A terminal nonbillable
receipt may omit usage. Known nonbillable cases remain separate from priced
zero; an all-nonbillable batch is not a priced zero, and a genuinely priced
zero is reachable in the model. Both replay orders of an invalid count alias
and a separately valid metadata type conflict are checked; exact replay in
both orders remains accepted. The former first-copy-only equality and
untyped equality after validation are separate modeled mutants.

## Reproduction and results

Run from the repository root:
```sh
python -I -B verification/claude-batch-pricing/check.py
python -I -B -O verification/claude-batch-pricing/check.py
python -m pytest -q tests/test_claude_batch_pricing_verification.py
```
Native Windows Python 3.12.0 normal and optimized each exit 0, identical
results; the pytest entrypoint function was also executed directly using
stdlib runpy (exit 0, both subprocess modes), no new local dependency installs.
Ruff 0.17.8 check and format check on the verifier/test passed. The
[original receipt](receipt.windows.json) is retained as historical evidence
for the first revision. The [corrected replay receipt](receipt.windows.replay-v2.json)
binds the new exact native source and unchanged observation bytes and records
**8192 bounded worlds, 29 negative controls, 27 batch controls, 10/10 modeled
mutants detected, 0 false accepts and 0 false rejects/value mismatches** within
the stated bounds. The batch controls use small synthetic manifests (at most
five distinct terminal results, two successful in the multi-batch witness);
Decimal aggregation is checked only at those sizes and values, not arbitrary
batch volumes, ledger rounding, invoices, or distributed concurrency. Ordinary hosted pytest uses the new test
entrypoint; no workflow changes. Native Linux/full pytest/DB/build/provider/CI
NOT RUN locally, unrelated runtime behavior preserved by exact diff.

## Existing contract boundary / next step

Current `schemas/telemetry-event.v1.schema.json` permits only existing
Codex/DeepSeek agent/provider values; `src/agentops/capture.py` expects inclusive
input and cache subsets. `schemas/pricing-import.v1.schema.json` has three flat
rates, not creation duration/route/tier, and current cache-usage migrations
refuse nonzero/unknown cache writes. GPT-specific standard tier attestation and
DeepSeek scheduled rates are not reusable as Claude authority. A direct price
row insertion would not safely implement this contract. A separate reviewed
versioned provider event/attestation and route/time/usage mapping, then separate
SQL NUMERIC integration with synthetic database tests, must be authorized before
any operational pricing. Keep current existing prices/unknown semantics,
no backfill or production reconciliation. No provider requests, production,
private billing, secrets, DB writes, extra scanner, deploy or automation.
