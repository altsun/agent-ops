#!/usr/bin/env python3
"""Offline Stage 4B measurement companion for altsun/agent-ops PR #21.

Run with the repository's already-installed Python/pytest environment. This file
never connects to a configured database; the PR's pg fixture owns both clusters.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from statistics import median

GATE = 91827644
ORIGINAL = 'tests/test_deepseek_stage4b.py::test_postgresql_revoke_over_legacy_cap'


def binary(name):
    return shutil.which(name) or next((str(p) for p in sorted(
        Path('/usr/lib/postgresql').glob(f'*/bin/{name}'), reverse=True)), None)


def percentile95(values):
    return sorted(values)[math.ceil(.95 * len(values)) - 1]


def summary(values):
    return {'samples': len(values), 'min': min(values), 'p50': median(values),
            'p95_nearest_rank': percentile95(values), 'max': max(values)}


def gate_call(pg, sql):
    # Explicitly acquire the SAME transaction lock before the production-shaped
    # statement. Reacquisition inside the real function is transaction-reentrant.
    # The pre-lock-to-post-COMMIT interval conservatively bounds lock hold.
    # The post-acquisition sample omits scheduling delay after acquisition.
    start = time.perf_counter()
    rows = pg("BEGIN;\nSELECT 'before|'||clock_timestamp();\n"
              "SELECT deepseek_offline.lock_gate();\n"
              "SELECT 'acquired|'||clock_timestamp();\n" + sql.rstrip(';') + ";\n"
              "SELECT 'finished|'||clock_timestamp();\nCOMMIT;\n"
              "SELECT 'committed|'||clock_timestamp();")
    stamps = {}
    payloads = []
    for row in rows:
        if not row:
            continue
        label, _, value = row.partition('|')
        if label in ('before', 'acquired', 'finished', 'committed'):
            stamps[label] = datetime.fromisoformat(value)
        else:
            payloads.append(json.loads(row))
    assert len(stamps) == 4 and len(payloads) == 1, rows
    def ms(a, b):
        return (stamps[b] - stamps[a]).total_seconds() * 1000
    return payloads[0], {
        'gate_wait_ms': ms('before', 'acquired'),
        'gate_hold_bound_incl_wait_ms': ms('before', 'committed'),
        'gate_hold_estimate_ms': ms('acquired', 'committed'),
        'statement_ms': ms('acquired', 'finished'),
        'wall_ms': (time.perf_counter() - start) * 1000,
    }


def explain(pg, sql):
    # Budget may create notifications. Roll back side effects of this extra
    # execution; the normal budget samples intentionally exercise the real API.
    prefix = ''
    if sql.startswith('PREPARE '):
        prefix, sql = sql.rsplit('\n', 1)
    rows = pg('BEGIN;\n' + prefix + '\n'
              'EXPLAIN (ANALYZE, BUFFERS, SETTINGS, FORMAT JSON) '
              + sql.rstrip(';') + ';\nROLLBACK;')
    result = json.loads('\n'.join(rows))
    assert isinstance(result, list) and 'Plan' in result[0]
    return result


def capture_call(pg, func):
    captured = []
    def run(sql):
        captured.append(sql)
        return pg(sql)
    start = time.perf_counter()
    result = func(run)
    elapsed = (time.perf_counter() - start) * 1000
    assert len(captured) == 1, captured
    return result, elapsed, captured[0]


def save_json(path, obj):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(obj, indent=2, default=str) + '\n', encoding='utf-8')
    temp.replace(path)


def preflight(repo, expected_head):
    if os.name != 'posix' or os.geteuid() == 0:
        raise SystemExit('Requires a non-root POSIX user; never substitute a remote DB.')
    for name in ('initdb', 'pg_ctl', 'psql'):
        if not binary(name):
            raise SystemExit(f'Missing PostgreSQL executable: {name}')
    def git(*args):
        return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()
    head = git('rev-parse', 'HEAD')
    if not re.fullmatch(r'[0-9a-f]{40}', expected_head) or head != expected_head:
        raise SystemExit(f'Wrong checkout: {head}; expected full commit SHA {expected_head}.')
    if Path(__file__).resolve() != repo / 'scripts/stage4b_load_probe.py':
        raise SystemExit('Run the committed harness from the disposable checkout.')
    if git('status', '--porcelain', '--untracked-files=all'):
        raise SystemExit('Use a clean disposable checkout (including untracked files).')
    for path in ('tests/test_deepseek_stage4b.py', 'tests/test_deepseek_pricing_evaluator.py',
                 'db/prototypes/deepseek_stage4b.sql', 'services/api/src/database.ts'):
        if not (repo / path).is_file():
            raise SystemExit(f'Missing required source: {path}')
    return head


def verification_passed(code, cases, expected, complete):
    return (code == 0 and len(cases) == expected
            and all(c['result'] == 'passed' for c in cases) and complete is True)


def build_probe_env(source, repo, out, temp, events, samples):
    """Return a minimal POSIX child environment, without forwarding arbitrary variables."""
    env = {key: source[key] for key in ('PATH', 'LANG', 'LC_ALL', 'LC_CTYPE', 'TZ')
           if key in source}
    env.setdefault('PATH', os.defpath)
    home = out / 'probe-home'
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / 'config'),
               XDG_DATA_HOME=str(home / 'data'), XDG_CACHE_HOME=str(home / 'cache'),
               XDG_STATE_HOME=str(home / 'state'), TMPDIR=str(temp),
               TMP=str(temp), TEMP=str(temp),
               AGENTOPS_STAGE4B_LOAD_EVENTS=str(events),
               STAGE4B_PROBE_OUTPUT=str(out), STAGE4B_PROBE_SAMPLES=str(samples),
               PYTHONPATH=os.pathsep.join([str(repo / 'tests'), str(repo / 'src')]),
               PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    return env



JUNIT_MAX_BYTES = 2 * 1024 * 1024


class _JUnitTreeBuilder(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError('junit_doctype')



def _check_junit_counts(element, cases, *, required):
    counters = {
        'tests': len(cases),
        'failures': sum(case['result'] == 'failure' for case in cases),
        'errors': sum(case['result'] == 'error' for case in cases),
        'skipped': sum(case['result'] == 'skipped' for case in cases),
    }
    # Pytest's suite supplies all four canonical counters. Its outer
    # testsuites wrapper normally has none; if supplied, require all four.
    if not required and not any(key in element.attrib for key in counters):
        return
    if any(element.get(key) != str(value) for key, value in counters.items()):
        raise ValueError('junit_aggregate')


def read_junit_cases(path, expected_names):
    # Pytest writes an isolated UTF-8 report. Accept exactly the selected
    # test identities, not merely a matching count of passing cases.
    expected = tuple(expected_names)
    if not 1 <= len(expected) <= 2 or len(set(expected)) != len(expected):
        raise ValueError('junit_expected_identity')
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError('junit_invalid_file')
            raw = stream.read(JUNIT_MAX_BYTES + 1)
    except OSError as exc:
        raise ValueError('junit_invalid_file') from exc
    if len(raw) > JUNIT_MAX_BYTES:
        raise ValueError('junit_size')
    try:
        text = raw.decode('utf-8', 'strict')
        root = ET.fromstring(text, parser=ET.XMLParser(target=_JUnitTreeBuilder()))
    except (UnicodeError, ET.ParseError) as exc:
        raise ValueError('junit_invalid_xml') from exc
    if root.tag == 'testsuite':
        suites = [root]
    elif root.tag == 'testsuites':
        suites = root.findall('testsuite')
        if not suites or len(suites) != len(root):
            raise ValueError('junit_schema')
    else:
        raise ValueError('junit_schema')
    nodes = [node for suite in suites for node in suite.findall('testcase')]
    if len(nodes) != sum(1 for _ in root.iter('testcase')):
        raise ValueError('junit_schema')
    names = [node.get('name') for node in nodes]
    if len(names) != len(expected) or len(set(names)) != len(names) or set(names) != set(expected):
        raise ValueError('junit_case_identity')
    result = []
    for node in nodes:
        states = [child.tag for child in node if child.tag in ('failure', 'error', 'skipped')]
        descendants = [child.tag for child in node.iter() if child is not node and child.tag in ('failure', 'error', 'skipped')]
        if len(states) != len(descendants) or len(states) > 1:
            raise ValueError('junit_case_state')
        seconds = node.get('time')
        try:
            if seconds is None or not math.isfinite(float(seconds)) or float(seconds) < 0:
                raise ValueError('junit_case_time')
        except (TypeError, ValueError) as exc:
            raise ValueError('junit_case_time') from exc
        result.append({'name': node.get('name'), 'result': states[0] if states else 'passed',
                       'seconds': seconds})
    # A malformed report must not hide a state outside its case or
    # contradict the declared counts even when pytest exits successfully.
    for status in ('failure', 'error', 'skipped'):
        if sum(1 for _ in root.iter(status)) != sum(case['result'] == status for case in result):
            raise ValueError('junit_case_state')
    offset = 0
    for suite in suites:
        size = len(suite.findall('testcase'))
        _check_junit_counts(suite, result[offset:offset + size], required=True)
        offset += size
    if root.tag == 'testsuites':
        _check_junit_counts(root, result, required=False)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--expected-head', required=True, help='Exact 40-character commit SHA')
    parser.add_argument('--output', type=Path, required=True, help='New output directory')
    parser.add_argument('--events', type=int, default=100000, choices=[10001, 100000])
    parser.add_argument('--samples', type=int, default=10, choices=range(2, 51), metavar='2..50')
    parser.add_argument('--probe-only', action='store_true', help='Do not run original load test')
    args = parser.parse_args()
    repo, out = args.repo.resolve(), args.output.resolve()
    head = preflight(repo, args.expected_head)
    if out == repo or repo in out.parents:
        raise SystemExit('Output must be outside the disposable checkout.')
    out.mkdir(parents=True, exist_ok=False)
    (out / 'probe-home').mkdir()
    targets = ([] if args.probe_only else [ORIGINAL]) + [
        str(Path(__file__).resolve()) + '::test_stage4b_probe']
    command = [sys.executable, '-m', 'pytest', '-q', '-s', '-rs',
               '--junitxml', str(out / 'junit.xml'), *targets]
    meta = {'head': head, 'events': args.events, 'samples': args.samples,
            'original_requested': not args.probe_only, 'python': sys.version,
            'platform': platform.platform(), 'cpu_count': os.cpu_count(), 'command': command}
    save_json(out / 'run.json', meta)
    print(f'Running isolated tests: {args.events} events. Output: {out}', flush=True)
    # PostgreSQL uses Unix socket paths beneath the child's temporary directory.
    # Do not inherit TMPDIR or derive this path from an arbitrarily long output path.
    with tempfile.TemporaryDirectory(prefix='ao4b-', dir='/tmp') as temporary:
        env = build_probe_env(os.environ, repo, out, Path(temporary), args.events, args.samples)
        with (out / 'pytest.log').open('w', encoding='utf-8') as log:
            proc = subprocess.Popen(command, cwd=repo, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, bufsize=1)
            assert proc.stdout is not None
            for line in proc.stdout:
                log.write(line)
                log.flush()
                print(line, end='', flush=True)
            code = proc.wait()
    junit_error = None
    try:
        cases = read_junit_cases(out / 'junit.xml', [target.rsplit('::', 1)[-1] for target in targets])
    except ValueError as exc:
        cases = []
        junit_error = str(exc)
    expected = 1 if args.probe_only else 2
    complete = ((out / 'metrics.json').is_file()
                and json.loads((out / 'metrics.json').read_text(encoding='utf-8')).get('complete'))
    ok = verification_passed(code, cases, expected, complete)
    meta.update(pytest_exit_code=code, cases=cases, verified=ok, junit_error=junit_error,
                original_100k_verified=bool(ok and not args.probe_only and args.events == 100000))
    save_json(out / 'run.json', meta)
    return 0 if ok else 1


# pytest loads this file explicitly by path; reuse the unmodified PR fixtures.
if __name__ not in ('__main__', '<run_path>'):
    import test_deepseek_stage4b as stage4b
    from test_deepseek_stage4b import pg, s3  # noqa: F401


def test_stage4b_probe(pg, s3):
    out = Path(os.environ['STAGE4B_PROBE_OUTPUT'])
    n = int(os.environ['AGENTOPS_STAGE4B_LOAD_EVENTS'])
    samples = int(os.environ['STAGE4B_PROBE_SAMPLES'])
    assert n in (10001, 100000)
    metrics = {'complete': False, 'events': n, 'phases': {}, 'batches': []}
    batches = metrics['batches']
    def persist():
        save_json(out / 'metrics.json', metrics)
    def cnt(table, where='true'):
        return stage4b.count(pg, s3, table, where)
    def checkpoint():
        return stage4b.job(pg, s3, 501)
    def tick(request, size=1000):
        return gate_call(pg, stage4b.tick_sql(s3, 501, request, size))
    def report_phase(name, priced):
        # Warm one sample; each measured call uses a new local psql connection.
        values = {}
        for kind, func in [('report', s3.report), ('budget', s3.budget)]:
            capture_call(pg, func)
            timings = []
            for _ in range(samples):
                result, ms, sql = capture_call(pg, func)
                timings.append(ms)
                if kind == 'report':
                    assert sum(int(r['priced_events']) for r in result) == priced
                    if not priced:
                        assert all(r['known_amount'] is None for r in result)
                elif priced:
                    assert result['status'] == 'exceeded'
                else:
                    assert result['known_amount'] is None and result['missing_events'] == str(n)
                    assert result['status'] == 'incomplete'
            values[kind] = {'wall_ms': summary(timings), 'raw_ms': timings}
            save_json(out / f'{name}-{kind}-plan.json', explain(pg, sql))
            if kind == 'budget':
                # EXPLAIN on budget_status alone hides the inner SELECT. Extract
                # its real aggregate and bind the same month/scope parameters.
                # This is a parameterized diagnostic, not a cached SPI plan.
                match = re.search(r'SELECT sum\(c\.amount\).*?INTO total,missing.*?;',
                                  budget_definition, re.DOTALL)
                assert match, 'budget aggregate source changed'
                query = match.group(0).replace('INTO total,missing', '')
                query = re.sub(r'\bb(?=->>|#>>)', '$3', query)
                query = re.sub(r'\blower_bound\b', '$1', query)
                query = re.sub(r'\bupper_bound\b', '$2', query)
                payload = {'metric': 'api_estimate', 'currency': 'USD',
                           'scope': {'type': 'global'}}
                sql = ('PREPARE offline_budget(timestamptz,timestamptz,jsonb) AS '
                       + query + '\n' + f"EXECUTE offline_budget('{result['from']}',"
                       f"'{result['to']}',{s3.lit(payload)});")
                save_json(out / f'{name}-budget-aggregate-plan.json', explain(pg, sql))
        values['budget_nested_plan'] = nested_budget_plan(name)
        metrics['phases'][name] = values
        persist()
    def query_plan(name, sql):
        save_json(out / f'{name}-plan.json', explain(pg, sql))
    def nested_budget_plan(name):
        # Optional contrib extension. Capture slow nested SPI plans from this
        # disposable server's own log, separately from latency samples.
        # Threshold avoids logging the per-event decision lookups en masse.
        log_path = "regexp_replace(current_setting('data_directory'),'/data$','/pg.log')"
        try:
            start = int(pg(f'SELECT (pg_stat_file({log_path})).size;')[-1])
            pg("LOAD 'auto_explain'; SET auto_explain.log_min_duration='50ms'; "
               "SET auto_explain.log_nested_statements=on; "
               "SET auto_explain.log_analyze=on; SET auto_explain.log_buffers=on; "
               "SET auto_explain.log_timing=off; SET auto_explain.log_format='json'; "
               "BEGIN; SELECT budget_status('2026-12-10T00:00:00Z'); ROLLBACK;")
            end = int(pg(f'SELECT (pg_stat_file({log_path})).size;')[-1])
            limit = min(max(end - start, 0), 8 * 1024 * 1024)
            lines = pg(f'SELECT pg_read_file({log_path},{start},{limit});') if limit else []
            content = '\n'.join(lines)
            (out / f'{name}-budget-nested.log').write_text(content + '\n', encoding='utf-8')
            return {'available': True, 'log_bytes': end - start,
                    'truncated': end - start > limit,
                    'plan_logged': 'Query Text' in content,
                    'minimum_duration_ms': 50}
        except (AssertionError, ValueError, IndexError) as exc:
            return {'available': False, 'reason': str(exc)[:1000]}
    def rollback_check():
        before = checkpoint()
        revisions = cnt('cost_evaluations')
        ledger = cnt('deepseek_offline.reprice_batches')
        started = time.perf_counter()
        pg('BEGIN;\n' + stage4b.tick_sql(s3, 501, 8000, 1000) + '\nROLLBACK;')
        assert checkpoint() == before
        assert cnt('cost_evaluations') == revisions
        assert cnt('deepseek_offline.reprice_batches') == ledger
        metrics['rollback_ms'] = (time.perf_counter() - started) * 1000
        pg("CREATE FUNCTION deepseek_offline.probe_reject_batch() RETURNS trigger "
           "LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'probe_late_failure'; END $$;"
           "CREATE TRIGGER probe_reject_batch BEFORE INSERT ON deepseek_offline.reprice_batches "
           "FOR EACH ROW EXECUTE FUNCTION deepseek_offline.probe_reject_batch();")
        try:
            s3.reject(pg, stage4b.tick_sql(s3, 501, 8000, 1000).rstrip(';'), 'probe_late_failure')
            assert checkpoint() == before
            assert cnt('cost_evaluations') == revisions
            assert cnt('deepseek_offline.reprice_batches') == ledger
        finally:
            pg('DROP TRIGGER probe_reject_batch ON deepseek_offline.reprice_batches; '
               'DROP FUNCTION deepseek_offline.probe_reject_batch();')
        metrics['rollback_and_late_failure_pass'] = True
        persist()
    try:
        metrics['server'] = pg("SELECT json_build_object('version',version(),"
                               "'shared_buffers',current_setting('shared_buffers'),"
                               "'work_mem',current_setting('work_mem'),"
                               "'fsync',current_setting('fsync'),"
                               "'synchronous_commit',current_setting('synchronous_commit'),"
                               "'listen_addresses',current_setting('listen_addresses'),"
                               "'database',current_database(),'user',current_user);")[-1]
        metrics['server'] = json.loads(metrics['server'])
        assert metrics['server']['listen_addresses'] == ''
        assert metrics['server']['database'] == 'postgres' and metrics['server']['user'] == 'preview'
        assert metrics['server']['fsync'] == 'on' and metrics['server']['synchronous_commit'] == 'on'
        # Preserve the real budget implementation for inspection. Its top-level
        # EXPLAIN cannot expose nested PL/pgSQL SPI query plans.
        budget_definition = '\n'.join(pg(
            "SELECT pg_get_functiondef(oid) FROM pg_proc WHERE proname='budget_status' "
            "AND pronamespace='public'::regnamespace;"))
        (out / 'budget-function.sql').write_text(budget_definition + '\n', encoding='utf-8')
        stage4b.prepare(pg, s3)
        started = time.perf_counter()
        stage4b.seed_load(pg, s3, n)
        seed_s = time.perf_counter() - started
        metrics['seed'] = {'seconds': seed_s, 'events_per_second': n / seed_s}
        assert cnt('telemetry_events') == n
        assert cnt('cost_evaluations') == n * 2
        assert cnt('current_cost_evaluations', "status='priced'") == n
        pg('ANALYZE public.telemetry_events; ANALYZE public.cost_evaluations; '
           'ANALYZE deepseek_offline.decisions;')
        report_phase('priced', n)
        query_plan('horizon', "SELECT event_id FROM public.telemetry_events WHERE "
                   "envelope->>'model_provider'='deepseek' ORDER BY event_id DESC LIMIT 1;")
        example = s3.uid(100000 + n // 2)
        query_plan('latest-cost', f"SELECT * FROM public.cost_evaluations WHERE event_id='{example}' "
                   'ORDER BY revision DESC LIMIT 1;')
        query_plan('event-decision', f"SELECT * FROM deepseek_offline.decisions WHERE event_id='{example}' "
                   'ORDER BY sequence_id DESC LIMIT 1;')
        query_plan('rate-decision', f"SELECT * FROM deepseek_offline.decisions WHERE version_id="
                   f"({s3.lit(s3.FLASH)} #>> '{{}}') ORDER BY sequence_id DESC LIMIT 1;")
        revoke = s3.decision(501, 'revoke', version=s3.FLASH, previous=20)
        answer, timing = gate_call(pg, f'SELECT deepseek_offline.apply_decision({s3.lit(revoke)});')
        assert answer == {'affected': 0, 'duplicate': False}
        metrics['revoke'] = timing
        assert checkpoint()['scanned'] == 0
        assert cnt('cost_evaluations', "status='priced'") == n
        assert cnt('current_cost_evaluations', "status='priced'") == 0
        assert cnt('current_cost_evaluations', "status='unpriced' AND amount IS NULL") == n
        report_phase('masked_before_worker', 0)
        query_plan('masked-view', "SELECT count(*),sum(amount) FROM public.current_cost_evaluations;")
        rollback_check()
        # Deterministic contention: confirm a separate session holds the real
        # gate before submitting two identical batch requests. Forced waits
        # are explicitly excluded from the ordinary drain throughput stats.
        holder_sql = (f'BEGIN; SELECT pg_advisory_xact_lock({GATE}); '
                      'SELECT pg_sleep(3); COMMIT;')
        with ThreadPoolExecutor(max_workers=3) as pool:
            holder = pool.submit(pg, holder_sql)
            deadline = time.monotonic() + 2
            observed = False
            while time.monotonic() < deadline and not holder.done():
                observed = pg(f"SELECT EXISTS(SELECT 1 FROM pg_locks WHERE locktype='advisory' "
                              f"AND classid=0 AND objid={GATE} AND objsubid=1 AND granted);")[-1] == 't'
                if observed:
                    break
                time.sleep(.025)
            assert observed, 'did not observe holder; forced contention not verified'
            futures = [pool.submit(tick, 600) for _ in range(2)]
            pair = [f.result() for f in futures]
            holder.result()
        assert sorted(a['duplicate'] for a, _ in pair) == [False, True]
        first = next(a for a, _ in pair if not a['duplicate'])
        duplicate = next(a for a, _ in pair if a['duplicate'])
        assert duplicate == {**first, 'duplicate': True}
        assert first['scanned'] == first['revised'] == 1000
        assert checkpoint()['scanned'] == 1000
        metrics['forced_contention'] = [{'result': a, **t} for a, t in pair]
        assert any(t['gate_wait_ms'] >= 100 for _, t in pair), 'forced gate wait not measured'
        before_restart = checkpoint()
        started = time.perf_counter()
        pg.restart()
        metrics['restart_seconds'] = time.perf_counter() - started
        assert checkpoint() == before_restart
        replay, timing = tick(600)
        assert replay == {**first, 'duplicate': True}
        assert checkpoint() == before_restart
        metrics['replay_after_restart'] = timing
        s3.reject(pg, stage4b.tick_sql(s3, 501, 600, 999).rstrip(';'), 'offline_batch_id_conflict')
        assert cnt('current_cost_evaluations', "status='priced'") == 0
        # Same keyset shape as advance_job for a rate job with a non-null cursor.
        cursor, upper = before_restart['after_event_id'], before_restart['through_event_id']
        query_plan('keyset-after-restart', "SELECT e.event_id FROM public.telemetry_events e "
                   "WHERE e.envelope->>'model_provider'='deepseek' "
                   f"AND e.event_id>='{cursor}' AND e.event_id<='{upper}' "
                   f"AND e.event_id>'{cursor}' ORDER BY e.event_id LIMIT 1000;")
        started = time.perf_counter()
        for offset in range(n // 1000 + 2):
            result, timing = tick(601 + offset)
            assert result['duplicate'] is False
            batches.append({'result': result, **timing})
            persist()
            if result['done']:
                break
        else:
            raise AssertionError('bounded drain did not finish')
        drain_s = time.perf_counter() - started
        assert result['total_scanned'] == result['total_revised'] == n
        assert cnt('cost_evaluations') == n * 3
        assert cnt('current_cost_evaluations', "status='unpriced' AND revision=3 AND amount IS NULL") == n
        assert cnt('current_cost_evaluations', "status='priced'") == 0
        assert cnt('deepseek_offline.reprice_batches') == len(batches) + 1
        assert s3.decide(pg, revoke)['duplicate'] is True
        after, _ = tick(9999)
        assert after['done'] and after['scanned'] == after['revised'] == 0
        assert after['total_revised'] == n
        nonempty = [b for b in batches if b['result']['revised']]
        metrics['drain'] = {'seconds': drain_s, 'revised': n - 1000,
                            'events_per_second': (n - 1000) / drain_s,
                            'nonempty_batches': len(nonempty),
                            'gate_wait_ms': summary([b['gate_wait_ms'] for b in nonempty]),
                            'gate_hold_bound_incl_wait_ms': summary(
                                [b['gate_hold_bound_incl_wait_ms'] for b in nonempty]),
                            'gate_hold_estimate_ms': summary(
                                [b['gate_hold_estimate_ms'] for b in nonempty]),
                            'wall_ms': summary([b['wall_ms'] for b in nonempty])}
        pg('ANALYZE public.telemetry_events; ANALYZE public.cost_evaluations; '
           'ANALYZE deepseek_offline.decisions;')
        report_phase('drained', 0)
        metrics['complete'] = True
    finally:
        persist()


if __name__ == '__main__':
    sys.exit(main())
