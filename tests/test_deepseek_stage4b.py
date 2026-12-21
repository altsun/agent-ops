"""Disposable PostgreSQL stage 4B, including the real report and budget SQL."""

from __future__ import annotations

import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'scripts/build_deepseek_evaluator.py'


def build(*, stage4b):
    return runpy.run_path(str(BUILDER))['build_sql'](ROOT, stage4b=stage4b)


def test_optional_installer_reuses_actual_stage3():
    stage3 = build(stage4b=False)
    stage4 = build(stage4b=True)
    extension = (ROOT / 'db/prototypes/deepseek_stage4b.sql').read_text(encoding='utf-8')
    assert stage4 == stage3.removesuffix('\nCOMMIT;\n') + '\n' + extension + '\nCOMMIT;\n'
    assert 'reprice_jobs' not in stage3
    signature = 'CREATE OR REPLACE FUNCTION deepseek_offline.deepseek_pricing_preview('
    assert stage4.count(signature) == 1
    assert 'RETURN deepseek_offline.commit_decision(request,aid,prior_id,vid,eid,act);' in stage3
    assert stage4.startswith('BEGIN;\n') and stage4.endswith('COMMIT;\n')
    assert 'CREATE OR REPLACE VIEW public.current_cost_evaluations' in stage4
    assert "current_setting('listen_addresses') <> ''" in extension
    assert not any('stage4' in p.name for p in (ROOT / 'db/migrations').glob('*.sql'))


def test_cli_default_stays_stage3_and_opt_in_assembles_stage4():
    for args, expected in [([], False), (['--stage4b'], True)]:
        result = subprocess.run(
            [sys.executable, str(BUILDER), *args], check=True, capture_output=True, text=True,
        )
        assert result.stdout == build(stage4b=expected)


def binary(name):
    return shutil.which(name) or next((str(p) for p in sorted(
        Path('/usr/lib/postgresql').glob(f'*/bin/{name}'), reverse=True
    )), None)


PG_PORT = 55439


def configure_cluster(data, sock, port=PG_PORT):
    conf = Path(data) / 'postgresql.conf'
    escaped = str(sock).replace('\\', '\\\\').replace("'", "\\'")
    with conf.open('a', encoding='utf-8') as handle:
        handle.write(
            '\n# Stage 4B disposable socket-only test cluster\n'
            "listen_addresses = ''\n"
            f"unix_socket_directories = '{escaped}'\n"
            f'port = {port}\n'
        )


def start_cluster(pg_ctl, data, log, env):
    subprocess.run([pg_ctl, '-D', str(data), '-l', str(log), '-w', 'start'],
                   env=env, check=True, capture_output=True, timeout=60)


def stop_cluster(pg_ctl, data, env, mode='immediate'):
    # A failed start can leave a postmaster behind; ignore an already-stopped server.
    return subprocess.run([pg_ctl, '-D', str(data), '-m', mode, '-w', 'stop'],
                          env=env, check=False, capture_output=True, timeout=60)


@contextmanager
def running_cluster(pg_ctl, data, log, env):
    failed = False
    try:
        start_cluster(pg_ctl, data, log, env)
        yield
    except BaseException:
        failed = True
        raise
    finally:
        try:
            stop_cluster(pg_ctl, data, env)
        except (OSError, subprocess.SubprocessError):
            if not failed:
                raise


def test_cluster_config_preserves_socket_path(tmp_path):
    data = tmp_path / 'data'
    data.mkdir()
    conf = data / 'postgresql.conf'
    conf.write_text('# synthetic\n', encoding='utf-8')
    configure_cluster(data, "/tmp/stage4b work/it's/sock")
    text = conf.read_text(encoding='utf-8')
    assert "listen_addresses = ''" in text
    assert r"unix_socket_directories = '/tmp/stage4b work/it\'s/sock'" in text
    assert 'port = 55439' in text


def test_running_cluster_cleans_up_after_start_failure(monkeypatch):
    calls = []
    start_error = subprocess.CalledProcessError(1, 'pg_ctl', stderr='not ready')

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        if command[-1] == 'start':
            raise start_error
        raise subprocess.TimeoutExpired(command, 60)

    monkeypatch.setattr(subprocess, 'run', fake_run)
    with pytest.raises(subprocess.CalledProcessError) as caught:
        with running_cluster('pg_ctl', '/tmp/data', '/tmp/pg.log', {}):
            pytest.fail('cluster unexpectedly became available')
    assert caught.value is start_error
    assert [call[0][-1] for call in calls] == ['start', 'stop']
    assert calls[1][1]['check'] is False


@pytest.fixture
def pg():
    initdb, pg_ctl, psql = (binary(n) for n in ('initdb', 'pg_ctl', 'psql'))
    if os.name != 'posix' or not all((initdb, pg_ctl, psql)) or os.geteuid() == 0:
        pytest.skip('disposable PostgreSQL requires POSIX, local binaries and non-root user')
    env = {k: v for k, v in os.environ.items() if not k.startswith('PG') and k != 'DATABASE_URL'}
    with tempfile.TemporaryDirectory(prefix='ds-stage4b-') as tmp:
        data, sock = str(Path(tmp) / 'data'), str(Path(tmp) / 'sock')
        log = str(Path(tmp) / 'pg.log')
        Path(sock).mkdir(mode=0o700)
        subprocess.run([initdb, '-D', data, '-A', 'trust', '-U', 'preview', '--no-locale'],
                       env=env, check=True, capture_output=True, timeout=60)
        configure_cluster(data, sock)
        with running_cluster(pg_ctl, data, log, env):
            command = [psql, '-X', '-qAt', '-v', 'ON_ERROR_STOP=1', '-h', sock,
                       '-p', str(PG_PORT), '-U', 'preview', '-d', 'postgres']

            def run(sql):
                res = subprocess.run(command, input=sql, text=True, env=env,
                                     capture_output=True, timeout=180)
                assert res.returncode == 0, res.stderr
                return res.stdout.strip().splitlines()

            def restart():
                stop_cluster(pg_ctl, data, env, mode='fast')
                start_cluster(pg_ctl, data, log, env)

            run.restart = restart
            # Stage 4B is an experiment on the 001-006 base, not production 007.
            migrations = sorted((ROOT / 'db/migrations').glob('*.sql'))[:6]
            assert [p.name[:3] for p in migrations] == [f'{i:03}' for i in range(1, 7)]
            run('BEGIN;\n' + '\n'.join(p.read_text(encoding='utf-8') for p in migrations)
                + '\nCOMMIT;')
            run(build(stage4b=True))
            yield run


@pytest.fixture
def s3():
    # Reuse the exact existing Stage 3 fixtures, SQL report, budget and operations.
    import test_deepseek_pricing_evaluator as helpers

    return helpers


def prepare(pg, s3):
    catalog = json.loads((ROOT / 'config/pricing.deepseek.prototype.2026-12-05.json')
                         .read_text(encoding='utf-8'))
    request = {'schema_version': 1, 'import_id': s3.uid(10), 'schedule_id': 'synthetic-stage4b',
               'pricing_evidence_sha256': 'a'*64, 'calendar_evidence_sha256': 'b'*64,
               'catalog': catalog}
    pg(f'SELECT import_deepseek_pricing_catalog({s3.lit(request)});')
    for n, version in [(20, s3.FLASH), (21, s3.PRO)]:
        s3.decide(pg, s3.decision(n, 'activate', version=version, evidence=s3.rate_review()))
    budget = {'id': 'synthetic-stage4b', 'version': 1, 'metric': 'api_estimate',
              'currency': 'USD', 'amount': '0.02', 'timezone': 'Asia/Ho_Chi_Minh',
              'scope': {'type': 'global'}, 'notify_at_percent': [50, 100]}
    pg(f"SELECT import_admin('budgets',{s3.lit([budget])},false);")


def authorize(pg, s3, e, n):
    pg(f'SELECT attest_deepseek_billing_time({s3.lit(s3.attestation(e))});')
    s3.decide(pg, s3.decision(n, 'activate', eid=e['event_id'], evidence=s3.event_review()))


def tick_sql(s3, action, request, size):
    return f"SELECT deepseek_offline.advance_job('{s3.uid(action)}','{s3.uid(request)}',{size});"


def tick(pg, s3, action, request, size):
    return s3.scalar(pg, tick_sql(s3, action, request, size))


def job(pg, s3, n):
    return s3.scalar(pg, 'SELECT to_jsonb(j) FROM deepseek_offline.reprice_jobs j '
                     f"WHERE action_id='{s3.uid(n)}';")


def count(pg, s3, table, where='true'):
    return s3.scalar(pg, f'SELECT to_jsonb(count(*)) FROM {table} WHERE {where};')


def drain(pg, s3, action, request_start, size, limit):
    for offset in range(limit):
        result = tick(pg, s3, action, request_start+offset, size)
        if result['done']:
            return result
    pytest.fail('queue did not finish within the expected number of ticks')


def test_postgresql_immediate_mask_correction_and_rollback(pg, s3):
    prepare(pg, s3)
    a, b, pro = s3.event(101), s3.event(102), s3.event(103, model='deepseek-v4-pro')
    missing = s3.event(104)
    assert all(r['status'] == 'accepted' for r in s3.ingest(pg, [a, b, pro, missing]))
    assert s3.amount(pg, a) == ('unpriced', None, 1)
    for n, e in enumerate([a, b, pro], 201):
        authorize(pg, s3, e, n)
    s3.reprice(pg, 300)
    assert s3.amount(pg, a) == ('priced', Decimal('0.004248'), 2)
    assert s3.budget(pg)['status'] == 'exceeded'
    correction = s3.decision(301, 'correct', version=s3.FLASH, previous=20, evidence={
        **s3.rate_review(), 'peak': {'cache_hit': '0.006', 'cache_miss': '0.30', 'output': '2.40'},
        'off_peak': {'cache_hit': '0.003', 'cache_miss': '0.15', 'output': '0.60'},
    })
    sql = f'SELECT deepseek_offline.apply_decision({s3.lit(correction)});'
    pg('BEGIN;\n' + sql + '\nROLLBACK;')
    assert s3.amount(pg, a) == ('priced', Decimal('0.004248'), 2)
    assert count(pg, s3, 'deepseek_offline.reprice_jobs') == 0
    assert s3.decide(pg, correction) == {'affected': 0, 'duplicate': False}
    assert s3.decide(pg, correction) == {'affected': 0, 'duplicate': True}
    assert count(pg, s3, 'deepseek_offline.reprice_jobs') == 1
    stale = s3.decision(310, 'revoke', version=s3.FLASH, previous=20)
    s3.reject(pg, f'SELECT deepseek_offline.apply_decision({s3.lit(stale)})',
              'offline_stale_or_invalid_transition')
    s3.reject(pg, tick_sql(s3, 301, 401, 1001).rstrip(';'), 'invalid_offline_batch')
    assert job(pg, s3, 301)['through_event_id'] == missing['event_id']
    # Before ANY batch, both the column and nested live amount are hidden.
    assert s3.amount(pg, a) == ('unpriced', None, 2)
    assert s3.amount(pg, b) == ('unpriced', None, 2)
    assert s3.amount(pg, pro) == ('priced', Decimal('0.015532'), 2)
    row = s3.current(pg, a)
    assert row['currency'] is None and row['assumptions']['stage4_pending_reprice'] is True
    assert row['assumptions']['deepseek']['amount'] is None
    assert count(pg, s3, 'cost_evaluations', "status='priced'") == 3
    assert sum(int(r['priced_events']) for r in s3.report(pg)) == 1
    budget = s3.budget(pg)
    assert Decimal(budget['known_amount']) == Decimal('0.015532')
    assert budget['missing_events'] == '3' and budget['status'] == 'incomplete'
    # Failure after the worker performs writes rolls back cursor, revisions and replay record.
    pg('BEGIN;\n' + tick_sql(s3, 301, 400, 1) + '\nROLLBACK;')
    assert job(pg, s3, 301)['scanned'] == 0
    assert count(pg, s3, 'deepseek_offline.reprice_batches') == 0
    assert s3.amount(pg, a) == ('unpriced', None, 2)
    # Inject a late batch-ledger failure after revision and checkpoint writes.
    pg("CREATE FUNCTION deepseek_offline.test_reject_batch() RETURNS trigger "
       "LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'synthetic_batch_failure'; END $$;"
       "CREATE TRIGGER test_reject_batch BEFORE INSERT ON deepseek_offline.reprice_batches "
       "FOR EACH ROW EXECUTE FUNCTION deepseek_offline.test_reject_batch();")
    s3.reject(pg, tick_sql(s3, 301, 400, 1).rstrip(';'), 'synthetic_batch_failure')
    assert job(pg, s3, 301)['scanned'] == 0
    assert count(pg, s3, 'deepseek_offline.reprice_batches') == 0
    assert s3.amount(pg, a) == ('unpriced', None, 2)
    pg('DROP TRIGGER test_reject_batch ON deepseek_offline.reprice_batches; '
       'DROP FUNCTION deepseek_offline.test_reject_batch();')
    first = tick(pg, s3, 301, 400, 1)
    assert first['scanned'] == first['revised'] == 1 and not first['done']
    # Restart PostgreSQL itself, not merely the client process.
    pg.restart()
    assert tick(pg, s3, 301, 400, 1) == {**first, 'duplicate': True}
    s3.reject(pg, tick_sql(s3, 301, 400, 2).rstrip(';'), 'offline_batch_id_conflict')
    assert s3.amount(pg, a) == ('priced', Decimal('0.007248'), 3)
    assert s3.current(pg, a)['assumptions']['stage4_batch_id'] == s3.uid(400)
    assert s3.amount(pg, b) == ('unpriced', None, 2)
    assert drain(pg, s3, 301, 410, 1, 5)['total_revised'] == 2
    assert s3.amount(pg, b) == ('priced', Decimal('0.007248'), 3)
    # An event correction changes band, not the original telemetry or attestation.
    event_fix = s3.decision(302, 'correct', eid=a['event_id'], previous=201,
                           evidence=s3.event_review(s3.OFF, '7'))
    s3.decide(pg, event_fix)
    assert s3.amount(pg, a) == ('unpriced', None, 3)
    assert drain(pg, s3, 302, 420, 1, 2)['total_revised'] == 1
    assert s3.amount(pg, a) == ('priced', Decimal('0.002124'), 4)
    # A second rate correction is pending when a newer decision revokes the rate.
    second_fix = s3.decision(306, 'correct', version=s3.FLASH, previous=301,
                             evidence=correction['evidence'])
    s3.decide(pg, second_fix)
    assert s3.amount(pg, b)[:2] == ('unpriced', None)
    # Overlapping jobs and an explicit reprice must all use the latest decision.
    revoke_event = s3.decision(303, 'revoke', eid=a['event_id'], previous=302)
    revoke_rate = s3.decision(304, 'revoke', version=s3.FLASH, previous=306)
    s3.decide(pg, revoke_event)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(tick, pg, s3, 303, 430, 1),
                   pool.submit(tick, pg, s3, 306, 431, 2),
                   pool.submit(s3.decide, pg, revoke_rate), pool.submit(s3.reprice, pg, 305)]
        for future in futures:
            future.result()
    assert s3.amount(pg, a)[:2] == s3.amount(pg, b)[:2] == ('unpriced', None)
    drain(pg, s3, 303, 440, 1, 2)
    drain(pg, s3, 304, 450, 2, 4)
    drain(pg, s3, 306, 460, 2, 4)
    assert s3.amount(pg, a)[:2] == s3.amount(pg, b)[:2] == ('unpriced', None)
    assert s3.amount(pg, pro)[:2] == ('priced', Decimal('0.015532'))
    assert s3.amount(pg, missing)[:2] == ('unpriced', None)
    assert sum(int(r['priced_events']) for r in s3.report(pg)) == 1
    assert s3.budget(pg)['missing_events'] == '3'
    assert s3.scalar(pg, f"SELECT to_jsonb(amount) FROM cost_evaluations WHERE event_id="
                     f"'{a['event_id']}' AND revision=2;") == Decimal('0.004248')
    assert not s3.scalar(pg, f"SELECT to_jsonb(deepseek_offline.price_is_current("
                         f"'{a['event_id']}','{{}}'::jsonb));")
    s3.reject(pg, 'DELETE FROM deepseek_offline.reprice_jobs', 'usage_is_append_only')
    s3.reject(pg, "UPDATE deepseek_offline.reprice_batches SET result='{}'",
              'usage_is_append_only')
    s3.reject(pg, 'TRUNCATE deepseek_offline.reprice_jobs CASCADE', 'usage_is_append_only')
    # A late arrival with a lower UUID cannot resurrect a stale revision.
    late = s3.event(99)
    s3.ingest(pg, [late])
    authorize(pg, s3, late, 470)
    s3.reprice(pg, 471)
    assert s3.amount(pg, late)[:2] == ('unpriced', None)
    # Check a separate provider through the same view.
    gpt = s3.event(190, model='gpt-6.2-sol', model_provider='openai')
    rate = {'price_id': s3.uid(191), 'model_provider': 'openai', 'model_id': 'gpt-6.2-sol',
            'currency': 'USD', 'input_rate': '1', 'cached_input_rate': '0.1',
            'output_rate': '2', 'effective_from': '2026-12-01T00:00:00Z', 'effective_to': None,
            'source_url': 'https://example.invalid', 'verified_at': '2026-12-01T00:00:00Z',
            'verification_status': 'verified', 'equivalent_verified': False}
    pg(f"SELECT import_admin('pricing',{s3.lit([rate])},false);")
    s3.ingest(pg, [gpt])
    assert s3.amount(pg, gpt) == ('unpriced', None, 1)
    att = {'schema_version': 1, 'event_id': gpt['event_id'], 'processing_tier': 'standard',
           'verified_input_tokens': 12000,
           'verification_source': 'operator_reviewed_provider_request',
           'evidence_sha256': 'e'*64}
    pg(f'SELECT attest_pricing_context({s3.lit(att)});')
    s3.reprice(pg, 472)
    assert s3.amount(pg, gpt) == ('priced', Decimal('0.0098'), 2)
    assert s3.current(pg, gpt)['price_id'] == s3.uid(191)
    pg('CREATE ROLE stage4b_reader NOLOGIN; SET ROLE stage4b_reader; '
       'DO $$ BEGIN BEGIN PERFORM deepseek_offline.advance_job(NULL,NULL); '
       "RAISE EXCEPTION 'unexpected_success'; EXCEPTION WHEN insufficient_privilege THEN NULL; "
       'END; END $$; RESET ROLE;')


def test_postgresql_masked_view_discards_non_object_assumptions(pg, s3):
    prepare(pg, s3)
    event = s3.event(105)
    assert s3.ingest(pg, [event])[0]['status'] == 'accepted'
    authorize(pg, s3, event, 201)
    s3.reprice(pg, 300)
    assert s3.amount(pg, event) == ('priced', Decimal('0.004248'), 2)
    pg(f"""INSERT INTO cost_evaluations(event_id,revision,calculation_run_id,metric,status,
     amount,currency,price_id,assumptions)
     VALUES('{event['event_id']}',3,gen_random_uuid(),'api_estimate','unpriced',
      NULL,NULL,NULL,'[]'::jsonb);""")
    raw = s3.scalar(pg, "SELECT to_jsonb(c) FROM cost_evaluations c WHERE "
                     f"event_id='{event['event_id']}' AND revision=3;")
    assert raw['status'] == 'priced' and raw['amount'] == Decimal('0.004248')
    assert isinstance(raw['assumptions'], list)
    assert Decimal(raw['assumptions'][0]['deepseek']['amount']) == Decimal('0.004248')
    masked = s3.current(pg, event)
    assert masked['status'] == 'unpriced' and masked['amount'] is None
    assert masked['currency'] is None and masked['price_id'] is None
    assert masked['assumptions'] == {
        'stage4_pending_reprice': True,
        'deepseek': {'status': 'unpriced', 'amount': None, 'currency': None,
                     'reason': 'decision_changed_pending_reprice'},
    }


def seed_load(pg, s3, n):
    """Actual ingest/attestation/activation + shared trigger, batched for large fixtures."""
    # IDs do not collide with small test actions or request IDs. The input and
    # every attestation are synthetic. No bypass of the shared evaluator trigger.
    for low in range(100000, 100000+n, 500):
        high = min(low+499, 100000+n-1)
        e = s3.lit(s3.event(low))
        att = s3.lit(s3.attestation(s3.event(low)))
        review = s3.lit(s3.decision(2000000, 'activate', eid=s3.uid(low),
                                   evidence=s3.event_review()))
        pg(f'''
BEGIN;
SELECT ingest_events(jsonb_agg(jsonb_set({e},'{{event_id}}',to_jsonb(
 lpad(to_hex(i),32,'0')::uuid)) ORDER BY i),'{s3.DEVICE}',true,false)
 FROM generate_series({low},{high}) i;
DO $$ DECLARE i integer; eid uuid;
BEGIN
 FOR i IN {low}..{high} LOOP
  eid:=lpad(to_hex(i),32,'0')::uuid;
  PERFORM attest_deepseek_billing_time(jsonb_set({att},'{{event_id}}',to_jsonb(eid)));
  PERFORM deepseek_offline.apply_decision(jsonb_set(
   jsonb_set({review},'{{event_id}}',to_jsonb(eid)),
   '{{action_id}}',to_jsonb(lpad(to_hex(2000000+i),32,'0')::uuid)));
 END LOOP;
END $$;
-- The legacy explicit reprice API has a 10,000-row cap. Append via its actual
-- shared INSERT trigger here; the lifecycle test exercises explicit reprice.
INSERT INTO cost_evaluations(event_id,revision,calculation_run_id,metric,status,assumptions)
 SELECT lpad(to_hex(i),32,'0')::uuid,2,gen_random_uuid(),'api_estimate','unpriced','{{}}'::jsonb
 FROM generate_series({low},{high}) i;
COMMIT;
''')


def test_postgresql_revoke_over_legacy_cap(pg, s3):
    prepare(pg, s3)
    # Default reproduces the former 10,000-event rejection. Opt-in full stress.
    n = int(os.environ.get('AGENTOPS_STAGE4B_LOAD_EVENTS', '10001'))
    assert 10001 <= n <= 100000
    seed_load(pg, s3, n)
    assert count(pg, s3, 'current_cost_evaluations', "status='priced'") == n
    assert sum(int(r['priced_events']) for r in s3.report(pg)) == n
    assert s3.budget(pg)['status'] == 'exceeded'
    revoke = s3.decision(501, 'revoke', version=s3.FLASH, previous=20)
    assert s3.decide(pg, revoke) == {'affected': 0, 'duplicate': False}
    assert count(pg, s3, 'cost_evaluations', "status='priced'") == n
    assert count(pg, s3, 'current_cost_evaluations', "status='priced'") == 0
    assert count(pg, s3, 'current_cost_evaluations', "status='unpriced' AND amount IS NULL") == n
    assert all(r['known_amount'] is None for r in s3.report(pg))
    assert s3.budget(pg)['known_amount'] is None and s3.budget(pg)['missing_events'] == str(n)
    assert job(pg, s3, 501)['scanned'] == 0
    # Two workers race using one identical request. It must advance exactly once.
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(tick, pg, s3, 501, 600, 1000) for _ in range(2)]
        answers = [f.result() for f in futures]
    assert sorted(a['duplicate'] for a in answers) == [False, True]
    assert job(pg, s3, 501)['scanned'] == 1000
    # Resume after a lost ACK. Separate requests use durable keyset progress.
    done = drain(pg, s3, 501, 601, 1000, n//1000+2)
    assert done['total_scanned'] == done['total_revised'] == n
    assert count(pg, s3, 'cost_evaluations') == n*3
    assert count(pg, s3, 'current_cost_evaluations', "status='unpriced' AND revision=3") == n
    assert count(pg, s3, 'current_cost_evaluations', "status='priced'") == 0
    assert s3.decide(pg, revoke)['duplicate'] is True
    after = tick(pg, s3, 501, 9999, 1000)
    assert after['done'] and after['scanned'] == after['revised'] == 0
    assert after['total_revised'] == n
