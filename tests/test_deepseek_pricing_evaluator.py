"""Stage 3 disposable PostgreSQL test; no service or billing calls."""

from __future__ import annotations

import json
import os
import re
import runpy
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import pytest

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'scripts/build_deepseek_evaluator.py'
DEVICE = str(UUID(int=1))
PROJECT = str(UUID(int=2))
FLASH = 'deepseek-flash-2026-12-05-preview'
PRO = 'deepseek-v4-pro-2026-12-05-preview'
PEAK = '2026-12-07T09:00:00+08:00'
OFF = '2026-12-07T12:00:00+08:00'


def uid(n):
    return str(UUID(int=n))


def lit(value):
    return "'" + json.dumps(value, separators=(',', ':')).replace("'", "''") + "'::jsonb"


def builder():
    return runpy.run_path(str(BUILDER))['build_sql']


def test_installer_reuses_preview_without_rewriting_arithmetic(tmp_path):
    # A tiny stand-in checks the builder itself, not SQL execution or parity.
    folder = tmp_path / 'db/prototypes'
    folder.mkdir(parents=True)
    original = ('CREATE TEMP TABLE IF NOT EXISTS deepseek_preview_session (unused boolean);\n'
                'CREATE FUNCTION pg_temp.sample() RETURNS numeric AS $$ SELECT 0.123 $$;')
    (folder / 'deepseek_pricing.sql').write_text(original, encoding='utf-8')
    template = 'CREATE SCHEMA deepseek_offline;\n-- INSERT_SHARED_PREVIEW_HERE\nSELECT 1;'
    (folder / 'deepseek_evaluator.sql').write_text(template, encoding='utf-8')
    generated = builder()(tmp_path)
    assert 'CREATE FUNCTION deepseek_offline.sample()' in generated
    assert 'SELECT 0.123' in generated and 'CREATE TEMP TABLE' not in generated
    assert generated.startswith('BEGIN;\n') and generated.endswith('COMMIT;\n')
    (folder / 'deepseek_pricing.sql').write_text('unexpected source', encoding='utf-8')
    with pytest.raises(ValueError, match='preview contract changed'):
        builder()(tmp_path)


def test_offline_install_guard_and_paths():
    template = (ROOT / 'db/prototypes/deepseek_evaluator.sql').read_text(encoding='utf-8')
    assert "current_setting('listen_addresses') <> ''" in template
    assert 'inet_server_addr() IS NOT NULL' in template
    assert "current_user <> 'preview'" in template
    assert 'synthetic_offline_only' in template
    assert 'SECURITY DEFINER' not in template
    assert not (ROOT / 'db/migrations/007_deepseek_evaluator.sql').exists()


def binary(name):
    return shutil.which(name) or next((str(p) for p in sorted(
        Path('/usr/lib/postgresql').glob(f'*/bin/{name}'), reverse=True
    )), None)


@pytest.fixture
def pg():
    initdb, pg_ctl, psql = (binary(n) for n in ('initdb', 'pg_ctl', 'psql'))
    if os.name != 'posix' or not all((initdb, pg_ctl, psql)) or os.geteuid() == 0:
        pytest.skip('disposable PostgreSQL requires POSIX, local binaries and non-root user')
    # No inherited database URL, service, socket, role or PG options.
    env = {k: v for k, v in os.environ.items() if not k.startswith('PG') and k != 'DATABASE_URL'}
    with tempfile.TemporaryDirectory(prefix='ds-eval-') as tmp:
        data, sock = str(Path(tmp) / 'data'), str(Path(tmp) / 'sock')
        Path(sock).mkdir(mode=0o700)
        subprocess.run([initdb, '-D', data, '-A', 'trust', '-U', 'preview', '--no-locale'],
                       env=env, check=True, capture_output=True, timeout=60)
        subprocess.run([pg_ctl, '-D', data, '-l', str(Path(tmp) / 'pg.log'),
                        '-o', f"-k {sock} -h '' -p 55439", '-w', 'start'],
                       env=env, check=True, capture_output=True, timeout=60)
        try:
            command = [psql, '-X', '-qAt', '-v', 'ON_ERROR_STOP=1', '-h', sock,
                       '-p', '55439', '-U', 'preview', '-d', 'postgres']

            def run(sql):
                res = subprocess.run(command, input=sql, text=True, env=env,
                                     capture_output=True, timeout=60)
                assert res.returncode == 0, res.stderr
                return res.stdout.strip().splitlines()

            # The offline prototype was reviewed against migrations 001-006;
            # keep its isolated experiment on that base after production 007.
            migrations = sorted((ROOT / 'db/migrations').glob('*.sql'))[:6]
            assert [p.name[:3] for p in migrations] == [f'{i:03}' for i in range(1, 7)]
            run('BEGIN;\n' + '\n'.join(p.read_text(encoding='utf-8') for p in migrations)
                + '\nCOMMIT;')
            run(builder()())
            yield run
        finally:
            subprocess.run([pg_ctl, '-D', data, '-m', 'immediate', '-w', 'stop'],
                           env=env, check=True, capture_output=True, timeout=60)


def scalar(pg, sql):
    return json.loads(pg(sql)[-1], parse_float=Decimal)


def reject(pg, statement, message, state='P0001'):
    if statement.startswith('SELECT '):
        statement = 'PERFORM ' + statement.removeprefix('SELECT ')
    pg(f"DO $$ BEGIN BEGIN {statement}; RAISE EXCEPTION 'unexpected_success'; "
       f"EXCEPTION WHEN OTHERS THEN IF SQLSTATE <> '{state}' OR "
       f"SQLERRM NOT LIKE '%{message}%' THEN RAISE; END IF; END; END $$;")


def event(n, model='deepseek-flash', **overrides):
    return {
        'schema_version': 1, 'event_id': uid(n), 'device_id': DEVICE, 'project_id': PROJECT,
        'project_slug': 'synthetic', 'event_kind': 'model.request.finished',
        'occurred_at': '2026-12-07T04:00:02Z', 'billing_mode': 'api_metered',
        'model_provider': 'deepseek', 'model': model, 'agent_provider': 'codex',
        'source': 'normalized_import', 'status': 'completed',
        'usage': {'semantics': 'attempt_delta', 'quality': 'reported', 'input_tokens': 12000,
                  'cached_input_tokens': 8000, 'output_tokens': 2500,
                  'reasoning_output_tokens': 1000, 'cache_write_input_tokens': 0},
        **overrides,
    }


def attestation(e, stamp=PEAK):
    return {'schema_version': 1, 'event_id': e['event_id'], 'model_provider': 'deepseek',
            'model': e['model'], 'source': 'operator_reviewed_provider_billing_time',
            'billing_timestamp': stamp, 'evidence_sha256': 'c'*64}


def rate_review():
    return {'billing_rule_sha256': 'd'*64, 'calendar_rule_sha256': 'e'*64,
            'token_rule_sha256': 'f'*64}


def event_review(stamp=PEAK, digest='c'):
    return {'billing_timestamp': stamp, 'billing_evidence_sha256': digest*64,
            'token_evidence_sha256': '1'*64}


def decision(n, action, *, version=None, eid=None, previous=None, evidence=None):
    return {'schema_version': 1, 'scope': 'synthetic_offline_only', 'action_id': uid(n),
            'previous_action_id': uid(previous) if previous is not None else None,
            'version_id': version, 'event_id': eid, 'action': action,
            'review_sha256': '2'*64, 'evidence': evidence}


def decide(pg, request):
    return scalar(pg, f'SELECT deepseek_offline.apply_decision({lit(request)});')


def ingest(pg, events):
    return scalar(pg, f"SELECT ingest_events({lit(events)},'{DEVICE}',true,false);")


def reprice(pg, n):
    request = {'schema_version': 1, 'operation_id': uid(n), 'from': '2026-12-01T00:00:00Z',
               'to': '2027-01-01T00:00:00Z', 'project_id': PROJECT}
    return scalar(pg, f'SELECT reprice_events({lit(request)},false);')


def current(pg, e):
    return scalar(pg, "SELECT to_jsonb(c) FROM current_cost_evaluations c WHERE "
                      f"event_id='{e['event_id']}';")


def amount(pg, e):
    row = current(pg, e)
    return row['status'], row['amount'], row['revision']


def report(pg):
    # Execute the *actual* SELECT from the TypeScript report, not a simplified
    # aggregation that might miss its GROUP BY currency and completeness logic.
    source = (ROOT / 'services/api/src/database.ts').read_text(encoding='utf-8')
    match = re.search(r'return db\.query\(`(SELECT .*?)`,\[p\.from', source, re.DOTALL)
    assert match is not None
    query = match[1].replace('${columns[p.group]}', "e.envelope->>'model'")
    assert '${' not in query
    sql = ('PREPARE offline_report(text,text,text,text,text,text) AS '
           'SELECT coalesce(jsonb_agg(to_jsonb(r)),\'[]\'::jsonb) FROM (' + query + ') r;\n'
           "EXECUTE offline_report('2026-12-01T00:00:00Z','2027-01-01T00:00:00Z',"
           "'api_estimate','Asia/Ho_Chi_Minh',NULL,NULL);")
    return scalar(pg, sql)


def budget(pg):
    return scalar(pg, "SELECT budget_status('2026-12-10T00:00:00Z');")[0]


def test_postgresql_evaluator_lifecycle(pg):
    catalog = json.loads((ROOT / 'config/pricing.deepseek.prototype.2026-12-05.json')
                         .read_text(encoding='utf-8'))
    req = {'schema_version': 1, 'import_id': uid(10), 'schedule_id': 'synthetic-stage3',
           'pricing_evidence_sha256': 'a'*64, 'calendar_evidence_sha256': 'b'*64,
           'catalog': catalog}
    pg(f'SELECT import_deepseek_pricing_catalog({lit(req)});')
    a = event(11, billing_timestamp=PEAK)  # envelope clock is not evidence
    b = event(12, model='deepseek-v4-pro')
    incomplete = event(13, usage={**a['usage'], 'cached_input_tokens': None})
    unsupported = event(14, usage={**a['usage'], 'semantics': 'session_total'})
    missing = event(15)
    assert all(row['status'] == 'accepted' for row in ingest(pg, [a, b, incomplete,
                                                                  unsupported, missing]))
    assert amount(pg, a) == ('unpriced', None, 1)
    assert amount(pg, incomplete) == ('insufficient_usage', None, 1)
    assert amount(pg, unsupported) == ('insufficient_usage', None, 1)
    assert ingest(pg, [a])[0]['status'] == 'duplicate'
    for e in [a, b, incomplete, unsupported]:
        pg(f'SELECT attest_deepseek_billing_time({lit(attestation(e))});')
    rate = decision(20, 'activate', version=FLASH, evidence=rate_review())
    bad_rate = {**rate, 'evidence': {**rate_review(), 'calendar_rule_sha256': None}}
    reject(pg, f'SELECT deepseek_offline.apply_decision({lit(bad_rate)})', 'invalid_rate_review')
    assert decide(pg, rate) == {'affected': 0, 'duplicate': False}
    assert decide(pg, rate) == {'affected': 0, 'duplicate': True}
    reject(pg, f"SELECT deepseek_offline.apply_decision({lit({**rate, 'review_sha256': '3'*64})})",
           'offline_action_id_conflict')
    for i, e in enumerate([a, b, incomplete, unsupported], 21):
        action = decision(i, 'activate', eid=e['event_id'], evidence=event_review())
        if e == a:
            wrong = {**action, 'evidence': event_review(OFF)}
            reject(pg, f'SELECT deepseek_offline.apply_decision({lit(wrong)})',
                   'offline_attestation_conflict')
        assert decide(pg, action)['affected'] == 0
    assert amount(pg, a) == ('unpriced', None, 1)  # no implicit backfill
    # The inactive Pro version cannot price merely because its event was approved.
    assert reprice(pg, 30) == {'affected': 5, 'duplicate': False}
    assert reprice(pg, 30) == {'affected': 5, 'duplicate': True}
    assert amount(pg, a) == ('priced', Decimal('0.004248'), 2)
    assert amount(pg, b) == ('unpriced', None, 2)
    assert amount(pg, missing) == ('unpriced', None, 2)
    assert amount(pg, incomplete) == ('insufficient_usage', None, 2)
    p = current(pg, a)['assumptions']['deepseek']
    assert p['version_id'] == FLASH and p['band'] == 'peak'
    assert p['rate_action_id'] == uid(20) and p['event_action_id'] == uid(21)
    assert p['import_id'] == uid(10) and p['billing_evidence_sha256'] == 'c'*64
    assert current(pg, a)['price_id'] is None
    # Actual report splits priced USD vs unknown currency; no duplicated usage.
    rows = report(pg)
    assert sum(int(r['usage_events']) for r in rows) == 5
    assert sum(int(r['priced_events']) for r in rows) == 1
    assert [r['known_amount'] for r in rows if r['currency'] == 'USD'] == ['0.004248000000']
    assert all(r['known_amount'] is None for r in rows if r['currency'] is None)
    budget_req = {'id': 'synthetic-dec', 'version': 1, 'metric': 'api_estimate',
                  'currency': 'USD', 'amount': '0.004', 'timezone': 'Asia/Ho_Chi_Minh',
                  'scope': {'type': 'global'}, 'notify_at_percent': [50, 100]}
    pg(f"SELECT import_admin('budgets',{lit([budget_req])},false);")
    assert budget(pg)['status'] == 'exceeded'
    assert budget(pg)['missing_events'] == '4'
    assert budget(pg)['notifications'] == [50, 100]
    # A rate correction is explicit and atomic, retaining the old amount.
    correction = decision(31, 'correct', version=FLASH, previous=20, evidence={
        **rate_review(), 'peak': {'cache_hit': '0.006', 'cache_miss': '0.30', 'output': '2.40'},
        'off_peak': {'cache_hit': '0.003', 'cache_miss': '0.15', 'output': '0.60'},
    })
    malformed = {**correction, 'evidence': {**correction['evidence'], 'off_peak': {
        'cache_hit': '0.003', 'cache_miss': '0.15', 'output': 'NaN'}}}
    reject(pg, f'SELECT deepseek_offline.apply_decision({lit(malformed)})', 'invalid_deepseek_rate')
    assert amount(pg, a) == ('priced', Decimal('0.004248'), 2)
    # Force a conflict after the decision INSERT: operation 30 already evaluated a.
    collision = {**correction, 'action_id': uid(30)}
    reject(pg, f'SELECT deepseek_offline.apply_decision({lit(collision)})',
           'duplicate key value', state='23505')
    assert scalar(pg, f"SELECT to_jsonb(count(*)) FROM deepseek_offline.decisions WHERE "
                      f"action_id='{uid(30)}';") == 0
    assert amount(pg, a) == ('priced', Decimal('0.004248'), 2)
    assert decide(pg, correction) == {'affected': 1, 'duplicate': False}
    assert amount(pg, a) == ('priced', Decimal('0.007248'), 3)
    stale = decision(32, 'revoke', version=FLASH, previous=20)
    reject(pg, f'SELECT deepseek_offline.apply_decision({lit(stale)})', 'offline_stale_or_invalid')
    # Billing-time correction crosses the exact noon boundary; no occurred_at fallback.
    corrected_event = decision(33, 'correct', eid=a['event_id'], previous=21,
                               evidence=event_review(OFF, '7'))
    assert decide(pg, corrected_event)['affected'] == 1
    assert amount(pg, a) == ('priced', Decimal('0.002124'), 4)
    assert current(pg, a)['assumptions']['deepseek']['band'] == 'off_peak'
    assert budget(pg)['status'] == 'incomplete'
    # Reprice and revocation race: either order must end unpriced; replay safe.
    revoke = decision(34, 'revoke', version=FLASH, previous=31)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(reprice, pg, 35), pool.submit(decide, pg, revoke)]
        for f in futures:
            f.result()
    assert amount(pg, a)[:2] == ('unpriced', None)
    assert decide(pg, revoke)['duplicate'] is True
    assert all(r['known_amount'] is None for r in report(pg))
    assert budget(pg)['known_amount'] is None
    assert budget(pg)['missing_events'] == '5'
    assert budget(pg)['notifications'] == [50, 100]  # historical; not retracted
    # Terminal revoke prevents resurrection; an exact old replay is harmless.
    assert decide(pg, rate)['duplicate'] is True
    assert amount(pg, a)[:2] == ('unpriced', None)
    reactivate = decision(36, 'activate', version=FLASH, previous=34, evidence=rate_review())
    reject(pg, f'SELECT deepseek_offline.apply_decision({lit(reactivate)})',
           'offline_stale_or_invalid')
    # Event revoke and version activation are separate; one cannot bypass the other.
    pro_activation = decision(37, 'activate', version=PRO, evidence=rate_review())
    assert decide(pg, pro_activation)['affected'] == 0
    reprice(pg, 38)
    assert amount(pg, b)[:2] == ('priced', Decimal('0.015532'))
    assert decide(pg, decision(39, 'revoke', eid=b['event_id'], previous=22))['affected'] == 1
    assert amount(pg, b)[:2] == ('unpriced', None)
    # The current revision changes, never the historical values or base evidence.
    historical = ("SELECT to_jsonb(amount) FROM cost_evaluations WHERE "
                  f"event_id='{a['event_id']}' AND revision=2;")
    assert scalar(pg, historical) == Decimal('0.004248')
    reject(pg, 'UPDATE deepseek_offline.decisions SET affected=0', 'usage_is_append_only')
    reject(pg, 'DELETE FROM cost_evaluations', 'usage_is_append_only')
    reject(pg, 'TRUNCATE deepseek_offline.decisions', 'usage_is_append_only')
    assert scalar(pg, "SELECT to_jsonb(count(*)) FROM deepseek_billing_attestations;") == 4
    # Unauthorized callers cannot execute evidence decisions or the renamed base paths.
    pg('CREATE ROLE offline_reader NOLOGIN;')
    # Each psql invocation has its own connection; SET ROLE within the rejection call.
    pg('SET ROLE offline_reader; DO $$ BEGIN BEGIN PERFORM deepseek_offline.apply_decision(NULL); '
       "RAISE EXCEPTION 'unexpected_success'; EXCEPTION WHEN insufficient_privilege THEN NULL; "
       'END; END $$; RESET ROLE;')
    reject(pg, 'TRUNCATE cost_evaluations CASCADE', 'usage_is_append_only')


def test_postgresql_boundaries_and_existing_openai_gate(pg):
    catalog = json.loads((ROOT / 'config/pricing.deepseek.prototype.2026-12-05.json')
                         .read_text(encoding='utf-8'))
    # Explicitly synthetic expanded coverage for October holiday vectors;
    # this is not a claim about the provider's historical rates.
    catalog['verified_at'] = '2026-09-01T00:00:00Z'
    for version in catalog['versions']:
        version['effective_from'] = catalog['verified_at']
    request = {'schema_version': 1, 'import_id': uid(100), 'schedule_id': 'synthetic-boundaries',
               'pricing_evidence_sha256': 'a'*64, 'calendar_evidence_sha256': 'b'*64,
               'catalog': catalog}
    pg(f'SELECT import_deepseek_pricing_catalog({lit(request)});')
    vectors = [
        ('2026-12-07T08:59:59+08:00', 'off_peak'),
        ('2026-12-07T09:00:00+08:00', 'peak'),
        ('2026-12-07T11:59:59+08:00', 'peak'),
        ('2026-12-07T12:00:00+08:00', 'off_peak'),
        ('2026-12-07T14:00:00+08:00', 'peak'),
        ('2026-12-07T18:00:00+08:00', 'off_peak'),
        ('2026-12-06T09:00:00+08:00', 'off_peak'),
        ('2026-10-05T09:00:00+08:00', 'off_peak'),
        ('2027-01-01T00:00:00+08:00', None),
        ('2026-08-31T23:59:59Z', None),
    ]
    aliases = ['deepseek-flash', 'deepseek-v4-flash', 'deepseek-v4-flash-vision-exp']
    events = [event(110+i, model=aliases[i % len(aliases)]) for i in range(len(vectors))]
    assert all(r['status'] == 'accepted' for r in ingest(pg, events))
    for i, (e, (stamp, _)) in enumerate(zip(events, vectors, strict=True)):
        att = attestation(e, stamp)
        pg(f'SELECT attest_deepseek_billing_time({lit(att)});')
        decide(pg, decision(150+i, 'activate', eid=e['event_id'], evidence=event_review(stamp)))
    decide(pg, decision(170, 'activate', version=FLASH, evidence=rate_review()))
    for i, tz in enumerate(['UTC', 'Asia/Ho_Chi_Minh', 'America/Los_Angeles']):
        request = {'schema_version': 1, 'operation_id': uid(180+i),
                   'from': '2026-12-01T00:00:00Z', 'to': '2027-01-01T00:00:00Z'}
        pg(f"SET TIME ZONE '{tz}'; SELECT reprice_events({lit(request)},false);")
        for e, (_, band) in zip(events, vectors, strict=True):
            row = current(pg, e)
            if band is None:
                assert row['status'] == 'unpriced' and row['amount'] is None
            else:
                assert row['status'] == 'priced'
                assert row['assumptions']['deepseek']['band'] == band
                expected = '0.004248' if band == 'peak' else '0.002124'
                assert row['amount'] == Decimal(expected)
    # Explicitly preserve the generic GPT-6.2 safety check and actual estimate.
    gpt = event(190, model='gpt-6.2-sol', model_provider='openai')
    rate = {'price_id': uid(191), 'model_provider': 'openai', 'model_id': 'gpt-6.2-sol',
            'currency': 'USD', 'input_rate': '1', 'cached_input_rate': '0.1',
            'output_rate': '2', 'effective_from': '2026-12-01T00:00:00Z', 'effective_to': None,
            'source_url': 'https://example.invalid', 'verified_at': '2026-12-01T00:00:00Z',
            'verification_status': 'verified', 'equivalent_verified': False}
    pg(f"SELECT import_admin('pricing',{lit([rate])},false);")
    ingest(pg, [gpt])
    assert amount(pg, gpt) == ('unpriced', None, 1)
    att = {'schema_version': 1, 'event_id': gpt['event_id'], 'processing_tier': 'standard',
           'verified_input_tokens': 12000,
           'verification_source': 'operator_reviewed_provider_request',
           'evidence_sha256': 'e'*64}
    pg(f'SELECT attest_pricing_context({lit(att)});')
    reprice(pg, 192)
    assert amount(pg, gpt) == ('priced', Decimal('0.0098'), 2)
    assert current(pg, gpt)['price_id'] == uid(191)
    assert 'deepseek' not in current(pg, gpt)['assumptions']
