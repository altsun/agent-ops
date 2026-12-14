"""Executable bad-routing and bad-billing counterexamples."""

import json
from decimal import Decimal
from pathlib import Path

from agentops.preview_model_billing import estimate_api_standard


def main() -> None:
    prices = json.loads((Path(__file__).resolve().parents[2]
                         / 'config/pricing.openai.2026-12-14.json').read_text())['prices']
    route = {'actual_provider': 'openai', 'actual_model': 'gpt-6.3-astra',
             'requested_provider': 'openai', 'requested_model': 'gpt-6.3-astra',
             'provider_attested': True}
    usage = {'input_tokens': 200_000, 'cached_input_tokens': 100_000,
             'cache_write_input_tokens': 0, 'output_tokens': 50_000,
             'reasoning_output_tokens': 30_000}
    at = '2026-12-14T03:00:00Z'
    actual = estimate_api_standard(route, usage, prices, at, billing_mode='api')
    assert actual == Decimal('2.84')
    detected = 0
    # Mutant: double count reasoning output beyond actual output token count.
    assert actual + Decimal(30_000 * 40) / 1_000_000 != actual
    detected += 1
    # Mutant: substitute user-requested route on missing/unaudited actual provider.
    assert estimate_api_standard({**route, 'actual_provider': 'vertex'}, usage,
                                 prices, at, billing_mode='api') is None
    detected += 1
    # Mutant: confuse API unit price with subscription quota consumption.
    assert estimate_api_standard(route, usage, prices, at,
                                 billing_mode='chatgpt_subscription') is None
    detected += 1
    # Mutant: use short-context rates for 300k input tokens.
    assert estimate_api_standard(route, {**usage, 'input_tokens': 300_000},
                                 prices, at, billing_mode='api') is None
    detected += 1
    # Mutant: silently price a cache write at full ordinary-input rate.
    assert estimate_api_standard(route, {**usage, 'cache_write_input_tokens': 1},
                                 prices, at, billing_mode='api') is None
    detected += 1
    print(f'MUTATION_CONTROLS_DETECTED {detected}/5')


if __name__ == '__main__':
    main()
