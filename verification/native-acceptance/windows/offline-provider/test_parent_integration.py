"""Integration with #52's actual fixture builder and verifier, no Windows/SQL.
Run from the full checkout. Not a substitute for native acceptance.
"""
from pathlib import Path
import sys
import tempfile
import unittest

from test_provider import make_attempt
from gate import reviewed_observation, load_parent_cases, verify_join

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fixture as parent_fixture


class ParentIntegration(unittest.TestCase):
    def test_real_parent_verifier_then_join(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths, directories = [], []
            for c in parent_fixture.suite():
                # Generate provider traces using the parent's actual case ID.
                # make_attempt uses its own fixture ID, so rebuild a matching
                # fixture case ID before serializing to the unchanged verifier.
                s, r = c['surface'], c['recovery']
                obs = []
                for phase in ('attempt1','attempt2'):
                    d, _, _ = make_attempt(root, s, r, phase)
                    b, _, _, o = reviewed_observation(d, fixture=True)
                    directories.append(d); obs.append(o)
                c['case_id'] = b['case_id']
                c['observations'] = obs
                for snapshot in c['snapshots']:
                    for row in snapshot['local'] + snapshot['sql']:
                        if row['kind'] == 'model.request.finished':
                            row['usage'] = obs[0]['expected_usage'].copy()
                            if 'cost_status' in row:
                                row.update(cost_status='unpriced', amount=None)
                path = root/(s+'-'+r+'.json')
                parent_fixture.write_case(path,c); paths.append(path)
            cases = load_parent_cases(paths)
            self.assertEqual(verify_join(cases,directories,fixture=True)['status'], 'FIXTURE_PASS_NOT_NATIVE')


if __name__ == '__main__': unittest.main(verbosity=2)
