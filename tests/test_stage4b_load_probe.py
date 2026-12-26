"""Fast offline tests for the opt-in Stage 4B benchmark runner."""

import os
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

PROBE = Path(__file__).resolve().parents[1] / 'scripts/stage4b_load_probe.py'


@pytest.fixture
def probe():
    return runpy.run_path(str(PROBE))


def test_nearest_rank_percentile(probe):
    result = probe['summary'](list(range(20, 0, -1)))
    assert result == {'samples': 20, 'min': 1, 'p50': 10.5, 'p95_nearest_rank': 19, 'max': 20}


def test_gate_timing_includes_wait_and_commit(probe):
    def fake_pg(sql):
        assert 'deepseek_offline.lock_gate()' in sql
        assert sql.index('lock_gate()') < sql.index('SELECT example()')
        assert sql.index('COMMIT;') < sql.index("SELECT 'committed|'")
        return [
            'before|2026-12-06 00:00:00+00', '',
            'acquired|2026-12-06 00:00:00.100+00', '{"scanned": 1000}',
            'finished|2026-12-06 00:00:00.250+00',
            'committed|2026-12-06 00:00:00.300+00',
        ]

    result, timing = probe['gate_call'](fake_pg, 'SELECT example();')
    assert result == {'scanned': 1000}
    assert timing['gate_wait_ms'] == 100
    assert timing['statement_ms'] == 150
    assert timing['gate_hold_bound_incl_wait_ms'] == 300
    assert timing['gate_hold_estimate_ms'] == 200
    assert 'gate_hold_upper_ms' not in timing


def test_explain_prepared_statement_rolled_back(probe):
    def fake_pg(sql):
        assert sql.startswith('BEGIN;\nPREPARE')
        assert 'EXPLAIN (ANALYZE, BUFFERS, SETTINGS, FORMAT JSON) EXECUTE' in sql
        assert sql.endswith('ROLLBACK;')
        return ['[{"Plan": {"Node Type": "Result"}}]']

    result = probe['explain'](fake_pg, 'PREPARE x AS SELECT 1;\nEXECUTE x;')
    assert result[0]['Plan']['Node Type'] == 'Result'


@pytest.mark.parametrize('code,results,expected,complete,ok', [
    (0, ['passed', 'passed'], 2, True, True),
    (0, ['passed', 'skipped'], 2, True, False),
    (0, ['passed'], 2, True, False),
    (0, ['passed'], 1, False, False),
    (0, ['passed'], 1, None, False),
    (1, ['passed', 'passed'], 2, True, False),
])
def test_verification_requires_all_requested_cases(probe, code, results, expected, complete, ok):
    cases = [{'result': result} for result in results]
    assert probe['verification_passed'](code, cases, expected, complete) is ok


@pytest.mark.skipif(os.name != 'posix', reason='Stage 4B file admission is POSIX-only')
@pytest.mark.parametrize('counters,expected', [
    ({'tests': '1', 'failures': '0', 'errors': '0', 'skipped': '0'}, True),
    ({'tests': '1', 'failures': '1', 'errors': '0', 'skipped': '0'}, False),
    ({'tests': '1', 'failures': '0', 'errors': '0'}, False),
])
def test_junit_aggregate_consistency(probe, tmp_path, counters, expected):
    case = 'test_stage4b_probe'
    root = ET.Element('testsuite', counters)
    ET.SubElement(root, 'testcase', name=case, time='0.1')
    path = tmp_path / 'synthetic.xml'
    path.write_bytes(ET.tostring(root, encoding='utf-8'))
    if expected:
        cases = probe['read_junit_cases'](path, [case])
        assert probe['verification_passed'](0, cases, 1, True) is True
    else:
        with pytest.raises(ValueError, match='^junit_aggregate$'):
            probe['read_junit_cases'](path, [case])
