# GPT-6.3 Astra pricing / model routing, offline candidate

Date checked: 2026-12-14. Model ID `gpt-6.3-astra` and Standard public API
rates (USD/1M input=$8, cache-read=$0.40, output=$40) are taken from
https://developers.openai.com/api/docs/models/gpt-6.3-astra and
https://developers.openai.com/api/docs/pricing.

`config/pricing.openai.2026-12-14.json` extends the existing schema v1 with
one separately versioned model. The catalog rate is valid from **2026-12-14 02:49 UTC**, the point at which
the public rate was checked, not retroactively from the launch date. This is
NOT evidence that provider billing changed at that exact timestamp. Earlier
usage is deliberately UNKNOWN until provider invoice/event evidence is
available. This file is not automatically imported.

`preview_model_billing.py` prices only an explicit provider-attested *actual*
provider/model pair in API/Standard/standard-context mode. Requested aliases
never choose a rate. Subscription/included usage and workspace credits remain
unpriced; app/API token prices are not Codex subscription quota weights. Output
already contains observed reasoning tokens, including persistent reasoning.
Unknown counters, unverified provider, cache-write input, long context, or
other service tiers result in unknown (None), never optimistic estimates.

Inductive invariants, for each accepted attempt with input I, cache hit C,
cache write W=0, output O, reasoning R: 0<=C<=I; 0<=R<=O; nonnegative
r_cache<=r_input. Price `(I-C)*r_input+C*r_cache+O*r_output` / 1e6,
therefore 0<=price<=(I*r_input+O*r_output)/1e6. Reasoning is included in O
exactly once. Unique half-open rate ranges prevent accidental repricing from
ambiguous catalogs. An unverified provider cannot inherit another provider's
rate. Model route and price may disagree without authorizing any fallback.

Independent cents oracle and deliberately invalid inputs test this contract.
Native Codex usage, real persistent reasoning, long-context tiers and supplier
billing have NOT been attested in this authoring environment. The candidate
adds no new network, migrations, CI schedules, billing or deployment changes.

The official GPT-6.3 Astra model page also states input >272,000 tokens triggers
**long-context rates across the entire request**. The candidate conservatively
returns UNKNOWN for this threshold even when the caller labels it Standard.
The separate rate card intentionally does not represent 30-minute/12-hour
cache-write, background, Fast, Batch or long-context tiers yet. All require
new schema and independent source evidence before activation.

## Independent finite-state verification and negative controls

For bounded tokens `0 <= C <= I <= 3`, `0 <= R <= O <= 2`, two provider
identities, two billing modes and pre/post effective timestamps, `check_formal.py`
checks 480 concrete states against independent integer-cent arithmetic.
This is finite-state exploration, not an unbounded proof of Codex or provider
billing. The five negative controls reject double reasoning, requested-provider
fallback, subscription mispricing, long-context short-rate reuse and unsupported
cache-write pricing.

```sh
PYTHONPATH=src python -m pytest -q tests/test_preview_model_billing.py
PYTHONPATH=src python verification/astra-pricing/check_formal.py
PYTHONPATH=src python verification/astra-pricing/mutation_controls.py
```

Windows fixture-only harness: `verification/astra-pricing/Test-Offline.ps1`.
Do not activate the new price row in DB without source invoice evidence for
actual billing timestamp and active tier; do not equate API estimates to Codex
included usage. No provider connection is made by this candidate.
