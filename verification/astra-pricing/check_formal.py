"""Finite-state verification of routed, effective-dated Standard API pricing."""

import json
import subprocess
from fractions import Fraction
from itertools import product
from pathlib import Path

from agentops.preview_model_billing import prepare_api_standard

ROOT = Path(__file__).resolve().parents[2]
PRICES = json.loads((ROOT / 'config/pricing.openai.2026-12-14.json').read_text())['prices']


def main() -> None:
    arguments = []
    expected = []
    # Only output in 0..2 tokens, input in 0..3, cached subset, and reasoning
    # subset are explored. Provider and billing gates are varied independently.
    for inp in range(4):
        for cached in range(inp + 1):
            for output in range(3):
                for reasoning in range(output + 1):
                    for provider, billing, stamp, tier in product(
                        ('openai', 'vertex'), ('api', 'chatgpt_subscription'),
                        ('2026-12-14T02:48:59Z', '2026-12-14T02:49:00Z'),
                        (None, 'standard', 'fast')):
                        fixture = {
                            'synthetic': True,
                            'route': {'actual_provider': provider, 'actual_model': 'gpt-6.3-astra',
                                     'requested_provider': 'openai', 'requested_model': 'alias',
                                     'provider_attested': True},
                            'usage': {'input_tokens': inp, 'output_tokens': output,
                                     'cached_input_tokens': cached,
                                     'cache_write_input_tokens': 0,
                                     'reasoning_output_tokens': reasoning},
                        }
                        route, usage = fixture['route'], fixture['usage']
                        args = prepare_api_standard(
                            route, usage, PRICES, stamp, billing_mode=billing, tier=tier,
                        )
                        eligible = (provider == 'openai' and billing == 'api'
                                    and stamp == '2026-12-14T02:49:00Z'
                                    and tier == 'standard')
                        assert (args is not None) == eligible
                        arguments.append(args)
                        # Independent integer-cent oracle, never using application prices.
                        cents_micro = ((inp - cached) * 800 + cached * 40
                                       + output * 4000)
                        expected.append(Fraction(cents_micro, 100_000_000) if eligible else None)
    assert len(arguments) == 1440

    # Supply a verified row for every route, so a catalog miss cannot mask a
    # scope-gate failure. The oracle is independent of the selector constants.
    scope_cases = 0
    for given_provider, model, count in product(
        ('openai', 'vertex'),
        ('gpt-6.3-astra', 'gpt-6.2-astra', 'some-other-model'),
        (1, 272_000, 272_001, 300_000),
    ):
        evidence = {
            'synthetic': True,
            'route': {**route, 'actual_provider': given_provider, 'actual_model': model},
            'usage': {**usage, 'input_tokens': count, 'cached_input_tokens': 0},
        }
        args = prepare_api_standard(
            evidence['route'], evidence['usage'],
            [{**PRICES[0], 'model_provider': given_provider, 'model_id': model}],
            '2026-12-14T02:49:00Z', billing_mode='api', tier='standard',
        )
        allowed = given_provider == 'openai' and model == 'gpt-6.3-astra' and count <= 272_000
        assert (args is not None) == allowed, (given_provider, model, count)
        arguments.append(args)
        expected.append(Fraction(800 * count + 4000 * usage['output_tokens'], 100_000_000)
                        if allowed else None)
        scope_cases += 1
    assert scope_cases == 24


    # Cross the former Decimal context limit using schema-max precision and count.
    rate = '999999999999999999.123456789012'
    boundary = {'synthetic': True, 'usage': {
        'input_tokens': 0, 'output_tokens': 9007199254740991,
        'cached_input_tokens': 0, 'cache_write_input_tokens': 0, 'reasoning_output_tokens': 0,
    }, 'route': {**route, 'actual_provider': 'openai'}}
    args = prepare_api_standard(
        boundary['route'], boundary['usage'], [{**PRICES[0], 'output_rate': rate}],
        '2026-12-14T02:49:00Z', billing_mode='api', tier='standard',
    )
    assert args is not None
    arguments.append(args)
    exact_large = Fraction(9007199254740991 * 999999999999999999123456789012, 10**18)
    expected.append(exact_large)
    report = subprocess.run(
        ['node', str(Path(__file__).with_name('run-postgres.mjs'))],
        input=json.dumps(arguments), text=True, capture_output=True, check=True,
    )
    rows = json.loads(report.stdout)
    unpack = [None if amount is None else Fraction(amount) for amount in rows['exact']]
    wrong = [None if amount is None else Fraction(amount) for amount in rows['wrongScale']]
    assert unpack == expected
    assert wrong != expected and wrong[-1] == 10 * exact_large
    print('BOUNDED_MODEL_PASS 1440 tariff states + 24 scope states + 1 precision boundary; '
          'SQL scale mutant rejected')


if __name__ == '__main__':
    main()
