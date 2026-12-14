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

`preview_model_billing.py` prepares cost inputs only for a provider-attested *actual*
provider/model pair in API/Standard/standard-context mode. The trusted caller
must explicitly supply the Standard processing tier; omission stays unknown.
Requested aliases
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
checks 1,440 concrete states, including missing, Standard, and Fast tier.
Only validated positional arguments reach the disposable PostgreSQL
`pg_temp.astra_standard_cost` function. The Python package does not calculate
cost. The SQL uses exact `numeric` multiplication by `0.000001` so it
preserves all 18 possible decimal places, with no invoice rounding. The caller
passes the tuple from `prepare_api_standard` as the six bound SQL parameters,
or executes nothing when the tuple is absent. Never call the arithmetic
helper with unvalidated inputs. The node verification adapter provides a
complete example without a live database connection.

The independent integer-cent oracle checks each result; a separate exact
rational checks the reviewer boundary (maximum safe token integer and a
catalog rate with 18 integer and 12 fractional digits). The SQL scale
mutation is executed and rejected. Tests, model, and negative controls mark
fabricated route and usage evidence as `synthetic: true` in an outer wrapper;
the marker never enters the billing payload. The marker verifier checks the
three primary fixture producers and rejects nine seeded structural mutations.
This is finite-state exploration, not an unbounded proof of Codex or provider
billing. The five negative billing cases check double reasoning, requested-provider
fallback, subscription mispricing, long-context short-rate reuse and unsupported
cache-write pricing.

```sh
PYTHONPATH=src python -m pytest -q tests/test_preview_model_billing.py
PYTHONPATH=src python verification/astra-pricing/check_fixture_metadata.py
ASTRA_PGLITE_MODULE=/absolute/path/to/node_modules/@electric-sql/pglite \
  PYTHONPATH=src python verification/astra-pricing/check_formal.py
PYTHONPATH=src python verification/astra-pricing/mutation_controls.py
```

Verification result: Ruff passed; 23 targeted unit tests, all 1,440 tariff
states, 24 additional route-scope states, the exact precision boundary, five negative billing cases,
nine metadata negative controls, and the executed SQL scale mutant were
checked offline with PGlite 0.6.3 (PostgreSQL compiled to WebAssembly). Use a
preinstalled copy of that version; this adds no package dependency, CI
workflow, native DB setup, or access to provider data. Native PostgreSQL,
native Windows, and real usage/provider billing were not verified here.

Windows fixture-only harness: `verification/astra-pricing/Test-Offline.ps1`.
Do not activate the new price row in DB without source invoice evidence for
actual billing timestamp and active tier; do not equate API estimates to Codex
included usage. No provider connection is made by this candidate.

## CI import-layout repair

The Ubuntu job initially stopped at Ruff 0.17.7 rule I001. The repair removes
one blank line before the first test constant. It does not change imports,
expected results, catalog data, or estimator code. Ruff passed on the
prototype source/test, as did 18 targeted tests and the existing 480-state
oracle and five negative controls. Verify the test's unchanged Python AST
(ignoring source-location attributes) and reject a changed price assertion:

```sh
uv run ruff check src tests
python - <<'PY'
import ast
import subprocess

path = "tests/test_preview_model_billing.py"
old = subprocess.check_output([
    "git", "show", "33a7c116d5280b3e980cd2571d95dca9548ee1bd:" + path
])
new = subprocess.check_output([
    "git", "show", "ee5214d3e71b6b6fc959e24b0efec61581039490:" + path
])

def structure(source):
    return ast.dump(ast.parse(source), include_attributes=False)

assert structure(old) == structure(new)
assert structure(old) != structure(new.replace(b'2.84', b'2.85', 1))
PY
```

Run from a checkout containing the original PR commit. The AST check proves
only structural equivalence for this formatting repair, not a provider
billing contract or native Windows behavior.

## Prototype scope and coverage evidence

The quote preparation entry point accepts only the attested OpenAI GPT-6.3
Astra pair. Even a valid matching catalog row cannot enable GPT-6.2,
another model, or another provider. The 24 scope cases exercise matching
catalog entries across three model IDs, two providers, and both sides of
the 272,000-token Standard limit. The checker fails when the previous
quote preparation module is used with the new test matrix, despite the
price row being marked verified. The general date-window lookup itself is
unchanged. To reproduce the prior behavior as a negative control:

```sh
previous=$(mktemp -d)
mkdir -p "$previous/agentops"
touch "$previous/agentops/__init__.py"
git show b04b30eac3bb9fdc730d4fa53a00cf73a8fbe7be:src/agentops/preview_model_billing.py \
  > "$previous/agentops/preview_model_billing.py"
# Expected to fail the scope assertion, before invoking the SQL adapter.
PYTHONPATH="$previous:src" python verification/astra-pricing/check_formal.py
```

Coverage is not measured by these commands and no coverage plugin is
required. The five negative billing cases exercise the existing estimator;
only the explicitly executed wrong SQL scale and the verifier's seeded
fixture-metadata mutations are reported as mutation controls.
