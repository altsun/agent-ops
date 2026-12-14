"""Finite-state verification of routed, effective-dated Standard API pricing."""

import json
from decimal import Decimal
from itertools import product
from pathlib import Path

from agentops.preview_model_billing import estimate_api_standard

ROOT = Path(__file__).resolve().parents[2]
PRICES = json.loads((ROOT / 'config/pricing.openai.2026-12-14.json').read_text())['prices']


def main() -> None:
    checked = 0
    # Only output in 0..2 tokens, input in 0..3, cached subset, and reasoning
    # subset are explored. Provider and billing gates are varied independently.
    for inp in range(4):
        for cached in range(inp + 1):
            for output in range(3):
                for reasoning in range(output + 1):
                    for provider, billing, stamp in product(
                        ('openai', 'vertex'), ('api', 'chatgpt_subscription'),
                        ('2026-12-14T02:48:59Z', '2026-12-14T02:49:00Z')):
                        route = {'actual_provider': provider, 'actual_model': 'gpt-6.3-astra',
                                 'requested_provider': 'openai', 'requested_model': 'alias',
                                 'provider_attested': True}
                        usage = {'input_tokens': inp, 'output_tokens': output,
                                 'cached_input_tokens': cached,
                                 'cache_write_input_tokens': 0,
                                 'reasoning_output_tokens': reasoning}
                        value = estimate_api_standard(route, usage, PRICES, stamp,
                                                      billing_mode=billing)
                        eligible = (provider == 'openai' and billing == 'api'
                                    and stamp == '2026-12-14T02:49:00Z')
                        if eligible:
                            # Independent integer oracle: 800+40+4000 cents per million.
                            cents_micro = ((inp - cached) * 800 + cached * 40
                                           + output * 4000)
                            assert value == Decimal(cents_micro) / Decimal(100_000_000)
                        else:
                            assert value is None
                        checked += 1
    assert checked == 480
    print(f'BOUNDED_MODEL_PASS {checked} states; native_attested=false')


if __name__ == '__main__':
    main()
