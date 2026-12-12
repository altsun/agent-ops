"""Synthetic fixtures only: fabricated IDs, SHAs and evidence, never real reviews."""
import copy
import itertools
import json
import unittest
from score import aggregate, score


def case(pr=900001, head='a' * 40):
    repo = 'altsun/agent-ops'
    prefix = f'https://github.com/{repo}/pull/{pr}'
    return {
        'repo': repo, 'pr': pr, 'head': head, 'scope_comparison': 'unknown',
        'coderabbit': {'status': 'complete', 'head': head,
                       'source': prefix + '#synthetic-rabbit', 'findings': [],
                       'plan': 'Advanced', 'reviewed_at': '2000-01-01T00:00:00Z',
                       'included_limit': 10, 'remaining': 9},
        'codex': {'status': 'complete', 'head': head,
                  'source': prefix + '#synthetic-codex', 'findings': [],
                  'reported_prefix': head[:10]},
    }


def finding(row, reviewer, key='root-0', verdict='valid', suffix='0'):
    prefix = f"https://github.com/{row['repo']}/pull/{row['pr']}"
    return {'key': key, 'title': 'Synthetic private title', 'severity': 'minor',
            'verdict': verdict, 'kind': 'inline',
            'source': prefix + f'#synthetic-{reviewer}-{suffix}',
            'code': f"https://github.com/{row['repo']}/blob/{row['head']}/fixture.py",
            'evidence': 'Synthetic private evidence, not a real review'}


def ledger(*rows):
    return {'version': 1, 'snapshot_date': '2000-01-01', 'synthetic': True,
            'method': 'Generated synthetic tests only', 'cases': list(rows),
            'unpaired_findings': []}


def base():
    row = case()
    row['coderabbit']['findings'] = [finding(row, 'coderabbit')]
    return ledger(row)


class ScoreTests(unittest.TestCase):
    def test_synthetic_shared_and_exclusive(self):
        x = base()
        row = x['cases'][0]
        row['codex']['findings'] = [finding(row, 'codex')]
        row['coderabbit']['findings'].append(finding(row, 'coderabbit', 'root-1', suffix='1'))
        s = score(x)
        self.assertTrue(s['synthetic'])
        self.assertEqual((s['paired_heads'], s['shared_valid_same_head_roots']), (1, 1))
        self.assertEqual(s['reviewers']['coderabbit']['exclusive_valid_pr_roots'], 1)

    def test_missing_receipt_is_not_clean_review(self):
        x = base()
        x['cases'][0]['codex'].update(status='missing', head=None, findings=None)
        s = score(x)
        self.assertEqual(s['paired_heads'], 0)
        self.assertEqual(s['excluded'], {'incomplete_receipt': 1})

    def test_different_head_excluded(self):
        x = base()
        x['cases'][0]['codex'].update(head='b'*40, reported_prefix='b'*10)
        self.assertEqual(score(x)['excluded'], {'head_mismatch': 1})

    def test_negative_controls(self):
        def duplicate(x): x['cases'].append(copy.deepcopy(x['cases'][0]))
        def prefix(x): x['cases'][0]['codex']['reported_prefix'] = 'f'*10
        def fake_zero(x): x['cases'][0]['codex']['status'] = 'missing'
        def plan(x): x['cases'][0]['coderabbit']['plan'] = 'Essentials'
        def quota(x): x['cases'][0]['coderabbit']['remaining'] = 10
        def wrong_sha(x):
            f = x['cases'][0]['coderabbit']['findings'][0]
            f['code'] = f['code'].replace('a'*40, 'f'*40)
        def evidence(x): x['cases'][0]['coderabbit']['findings'][0]['evidence'] = ''
        def repeated(x):
            fs = x['cases'][0]['coderabbit']['findings']
            fs.append(copy.deepcopy(fs[0]))
        def label(x): x['cases'][0]['coderabbit']['findings'][0]['verdict'] = 'duplicate'
        def extra_pr(x): x['cases'].extend(case(900010+i) for i in range(10))
        for mutate in (duplicate, prefix, fake_zero, plan, quota, wrong_sha,
                       evidence, repeated, label, extra_pr):
            with self.subTest(mutate=mutate.__name__):
                x = base()
                mutate(x)
                with self.assertRaises(ValueError): score(x)

    def test_bounded_model_625_states(self):
        states = (None, 'valid', 'false', 'risk', 'conditional')
        for vals in itertools.product(states, repeat=4):
            row = case()
            for j, r in enumerate(('coderabbit', 'codex')):
                for k in range(2):
                    v = vals[j*2+k]
                    if v is not None:
                        row[r]['findings'].append(finding(row, r, f'root-{k}', v, str(k)))
            s = score(ledger(row))
            both = sum(vals[k] == 'valid' and vals[k+2] == 'valid' for k in range(2))
            self.assertEqual(s['shared_valid_same_head_roots'], both)
            for j, r in enumerate(('coderabbit', 'codex')):
                v = vals[j*2:j*2+2]
                other = vals[(1-j)*2:(1-j)*2+2]
                self.assertEqual(s['reviewers'][r]['exclusive_valid_pr_roots'],
                                 sum(a == 'valid' and b != 'valid' for a, b in zip(v, other)))
                self.assertEqual(s['reviewers'][r]['valid'], v.count('valid'))
                self.assertEqual(s['reviewers'][r]['false'], v.count('false'))
                self.assertEqual(s['reviewers'][r]['observations'], sum(a is not None for a in v))

    def test_duplicate_root_across_heads(self):
        x = base()
        later = case(head='b'*40)
        later['coderabbit']['findings'] = [finding(later, 'coderabbit')]
        x['cases'].append(later)
        s = score(x)['reviewers']['coderabbit']
        self.assertEqual((s['valid'], s['valid_unique_pr_roots']), (2, 1))

    def test_two_symptoms_one_root(self):
        x = base()
        row = x['cases'][0]
        row['coderabbit']['findings'].append(finding(row, 'coderabbit', suffix='1'))
        s = score(x)['reviewers']['coderabbit']
        self.assertEqual((s['valid'], s['valid_unique_pr_roots'],
                          s['within_review_duplicate_valid']), (2, 1, 1))

    def test_aggregate_excludes_private_details(self):
        x = base()
        x['unpaired_findings'] = [{
            'repo': 'altsun/agent-ops', 'pr': 900001, 'reviewer': 'codex',
            'head_prefix': 'b'*10, 'source': 'https://github.com/altsun/agent-ops/pull/900001#synthetic',
            'severity': 'P2', 'title': 'Synthetic private title', 'evidence': 'Synthetic private evidence',
        }]
        s = aggregate(score(x))
        raw = json.dumps(s)
        self.assertEqual(s['unpaired_finding_count'], 1)
        self.assertEqual(s['quota_receipt_count'], 1)
        for private in ('https://', '900001', 'a'*40, 'Synthetic private', '2000-01-01', '"remaining"'):
            self.assertNotIn(private, raw)
        for key in ('pairs', 'quota_observations', 'unpaired_findings'):
            self.assertNotIn(key, s)


if __name__ == '__main__':
    unittest.main(verbosity=2)
