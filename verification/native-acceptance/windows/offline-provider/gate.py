"""Join independent provider and receiver observations to #52 acceptance cases.
This is a consistency gate, not an authenticated attestation of a native client.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

from common import (Blocked, USAGE, binding, canonical_usage, digest, load,
                    need, shape, validate_usage, write)

REVIEW_KEYS = ('egress_blocked', 'no_credentials', 'actual_surface_observed',
               'effective_hooks_reviewed', 'one_receiver_observed',
               'one_request_window_observed', 'trace_complete', 'cleanup_reviewed')
SCOPES = ('global_receivers', 'user_receivers', 'project_receivers', 'inline_receivers')


def read_attempt(directory, *, fixture=False):
    b = binding(load(directory / 'binding.json'))
    need(b['mode'] == ('fixture' if fixture else 'operator_observation'), 'fixture_not_native')
    need(load(directory / 'provider-started.json') == b, 'provider_start_missing')
    stop = load(directory / 'provider-stopped.json')
    shape(stop, ('binding', 'request_count'))
    need(stop['binding'] == b and type(stop['request_count']) is int and stop['request_count'] == 1,
         'request_window_not_closed_or_extra_request')
    providers = list(directory.glob('provider-*.json'))
    providers = [p for p in providers if p.name not in ('provider-started.json', 'provider-stopped.json')]
    started = list(directory.glob('callback-started-*.json'))
    finished = list(directory.glob('callback-finished-*.json'))
    need(len(providers) == len(started) == len(finished) == 1, 'missing_or_duplicate_trace')
    p, a, z = map(load, (providers[0], started[0], finished[0]))
    shape(p, ('binding', 'ordinal', 'originator', 'request_id', 'response_id', 'status', 'completed', 'usage'))
    shape(a, ('binding', 'invocation'))
    shape(z, ('binding', 'invocation', 'valid', 'usage', 'receiver_ok'))
    need(p['binding'] == a['binding'] == z['binding'] == b, 'cross_attempt_trace')
    need(type(p['ordinal']) is int and p['ordinal'] == 1 and p['originator'] == b['surface'], 'wrong_surface_or_ordinal')
    need(digest(p['request_id']) and digest(p['response_id']) and p['request_id'] != p['response_id'], 'provider_identity')
    need(type(p['status']) is int and p['status'] == 200 and p['completed'] is True, 'response_not_completed')
    need(digest(a['invocation']) and a['invocation'] == z['invocation'], 'callback_identity')
    need(started[0].name == 'callback-started-'+a['invocation']+'.json' and
         finished[0].name == 'callback-finished-'+a['invocation']+'.json', 'callback_file_identity')
    need(z['valid'] is True and z['receiver_ok'] is True, 'receiver_failed_or_unknown')
    need(validate_usage(p['usage']) == USAGE and validate_usage(z['usage']) == p['usage'], 'usage_mismatch')
    return b, p, z


def reviewed_observation(directory, *, fixture=False):
    b, p, z = read_attempt(directory, fixture=fixture)
    review = load(directory / 'review.json')
    shape(review, ('binding', *REVIEW_KEYS, *SCOPES, 'cost_status'))
    need(review['binding'] == b, 'review_binding')
    need(all(review[k] is True for k in REVIEW_KEYS), 'operator_review_missing')
    need(all(type(review[k]) is int and 0 <= review[k] <= 100 for k in SCOPES)
         and sum(review[k] for k in SCOPES) == 1, 'effective_receiver_count')
    # This model is deliberately not present in a real tariff. No example dollar
    # amount or real subscription charge is inferred from synthetic usage.
    need(review['cost_status'] in ('unpriced', 'unsupported'), 'synthetic_cost_not_null')
    observation = dict(attempts=1, independent_attempt_trace=True,
                       effective_review_complete=True, receiver_invocations=1,
                       expected_usage=canonical_usage(p['usage']), amount=None,
                       cost_status=review['cost_status'], **{k: review[k] for k in SCOPES})
    return b, p, z, observation


def verify_join(cases, directories, *, fixture=False):
    """Caller must first run the unchanged #52 verify_suite on the four cases."""
    need(len(cases) == 4 and len(directories) == 8, 'four_cases_eight_attempts')
    expected = {}
    for c in cases:
        need(c['origin'] == ('fixture' if fixture else 'windows_observation'), 'mixed_or_wrong_origin')
        for i, o in enumerate(c['observations'], 1):
            k = (c['case_id'], c['surface'], c['recovery'], 'attempt'+str(i))
            need(k not in expected, 'reused_case')
            expected[k] = o
    seen, ids = set(), set()
    for directory in directories:
        b, p, z, observation = reviewed_observation(directory, fixture=fixture)
        k = tuple(b[x] for x in ('case_id', 'surface', 'recovery', 'phase'))
        need(k in expected and k not in seen, 'missing_or_reused_attempt')
        need(expected[k] == observation, 'collector_observation_mismatch')
        for identifier in (b['attempt_id'], p['request_id'], p['response_id'], z['invocation']):
            need(identifier not in ids, 'cross_attempt_identity_reuse')
            ids.add(identifier)
        seen.add(k)
    need(set(expected) == seen and len(seen) == 8, 'missing_attempt')
    return dict(status=('FIXTURE_PASS_NOT_NATIVE' if fixture else
                        'PROVIDER_EVIDENCE_CONSISTENT_REVIEW_REQUIRED'),
                cases=4, attempts=8, native_attested=False)


def load_parent_cases(paths):
    # Reuse the exact #52 verifier, including its SQL/event/recovery invariants.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import verify as parent
    cases = []
    for path in paths:
        expected = path.with_suffix('.sha256').read_text(encoding='ascii').strip()
        need(path.stat().st_size <= 2_000_000 and digest(expected) and
             hashlib.sha256(path.read_bytes()).hexdigest() == expected, 'parent_checksum')
        cases.append(parent.strict_load(path))
    parent.verify_suite(cases)
    return cases


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('observation')
    a.add_argument('directory', type=Path)
    a.add_argument('output', type=Path)
    a.add_argument('--fixture', action='store_true')
    v = sub.add_parser('suite')
    v.add_argument('--case', type=Path, action='append', required=True)
    v.add_argument('--attempt', type=Path, action='append', required=True)
    v.add_argument('--fixture', action='store_true')
    args = p.parse_args()
    try:
        if args.command == 'observation':
            _, _, _, o = reviewed_observation(args.directory, fixture=args.fixture)
            write(args.output, o)
            print('FIXTURE_ONLY' if args.fixture else 'OBSERVATION_REVIEW_REQUIRED')
        else:
            cases = load_parent_cases(args.case)
            print(json.dumps(verify_join(cases, args.attempt, fixture=args.fixture)))
        return 0
    except (ValueError, OSError, TypeError, KeyError, IndexError, RecursionError, ImportError):
        # No raw exception text, paths or request contents in the verdict.
        print('BLOCKED: missing or inconsistent provider/receiver/recovery evidence', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
