"""Offline contracts and disposable PostgreSQL storage tests; no paid calls."""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
EID = '1a90db91-0fb0-4908-8b29-57238bfeb714'
DEVICE = '6fc10549-5505-4c66-b706-d19ee6c8db91'
PROJECT = '44899394-3ff5-4152-ab9c-cdbe4536fc10'


def test_portable_backup_covers_deepseek_evidence():
    migration = (ROOT / 'db/migrations/006_deepseek_pricing_storage.sql').read_text(
        encoding='utf-8'
    )
    backup = (ROOT / 'scripts/backup.ts').read_text(encoding='utf-8')
    expected = {}
    for name, definition in re.findall(
        r'CREATE TABLE (deepseek_\w+)\((.*?)\n\);', migration, re.DOTALL
    ):
        expected[name] = set(re.findall(
            r'^\s*(\w+)\s+numeric\s*\(', definition, re.MULTILINE | re.IGNORECASE
        ))
    assert len(expected) == 6
    assert len(expected['deepseek_rate_versions']) == 6
    # Migration 007 adds the append-only activation ledger (no numeric columns).
    expected['deepseek_price_activation_actions'] = set()
    expected['deepseek_billing_mode_declarations'] = set()
    actual = {
        name: set(re.findall(r"'(\w+)'", columns))
        for name, columns in re.findall(r'\b(deepseek_\w+):\s*\[([^\]]*)\]', backup)
    }
    assert actual == expected
    # The backup CLI's shared decimal override must preserve NUMERIC as text.
    assert 'r.${c}::text' in backup


def request():
    catalog = json.loads(
        (ROOT / 'config/pricing.deepseek.prototype.2026-12-05.json').read_text(encoding='utf-8')
    )
    return {
        'schema_version': 1,
        'import_id': str(UUID(int=1)),
        'schedule_id': 'synthetic-beijing-2026',
        'pricing_evidence_sha256': 'a' * 64,
        'calendar_evidence_sha256': 'b' * 64,
        'catalog': catalog,
    }


def attestation():
    return {
        'schema_version': 1,
        'event_id': EID,
        'model_provider': 'deepseek',
        'model': 'deepseek-flash',
        'source': 'operator_reviewed_provider_billing_time',
        'billing_timestamp': '2026-12-07T09:00:00+08:00',
        'evidence_sha256': 'c' * 64,
    }


def validator(name):
    schema = json.loads((ROOT / f'schemas/{name}.v1.schema.json').read_text(encoding='utf-8'))
    jsonschema.Draft7Validator.check_schema(schema)
    return jsonschema.Draft7Validator(schema, format_checker=jsonschema.FormatChecker())


def changed(value, path, replacement):
    result = copy.deepcopy(value)
    node = result
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = replacement
    return result


@pytest.mark.parametrize('name,factory', [
    ('deepseek-pricing-storage-import', request),
    ('deepseek-billing-attestation', attestation),
])
def test_valid_contract(name, factory):
    validator(name).validate(factory())


@pytest.mark.parametrize('path,value', [
    (('schema_version',), 2),
    (('import_id',), 'not-a-uuid'),
    (('pricing_evidence_sha256',), 'missing'),
    (('calendar_evidence_sha256',), None),
    (('catalog', 'prototype_only'), False),
    (('catalog', 'currency'), 'CNY'),
    (('catalog', 'source_url'), 'https://user:password@example.invalid/rates'),
    (('catalog', 'verified_at'), '2026-12-05T01:36:00'),
    (('catalog', 'versions'), []),
    (('catalog', 'versions', 0, 'models'), ['deepseek-flash', 'deepseek-flash']),
    (('catalog', 'versions', 0, 'models'), ['unknown']),
    (('catalog', 'versions', 0, 'effective_to'), None),
    (('catalog', 'versions', 0, 'peak', 'output'), 1.2),
    (('catalog', 'versions', 0, 'off_peak', 'output'), 'NaN'),
    (('catalog', 'versions', 0, 'peak', 'cache_hit'), '0.0000000000001'),
    (('catalog', 'calendar', 'timezone'), 'Asia/Ho_Chi_Minh'),
    (('catalog', 'calendar', 'holidays_inclusive'), [['2026-01-01']]),
    (('catalog', 'calendar', 'coverage_to'), '2026-02-30'),
])
def test_invalid_import_contract(path, value):
    invalid = changed(request(), path, value)
    assert not validator('deepseek-pricing-storage-import').is_valid(invalid)


@pytest.mark.parametrize('key,value', [
    ('schema_version', 0), ('event_id', 'wrong'), ('model_provider', 'openai'),
    ('model', 'unknown'), ('source', 'capture_clock'), ('evidence_sha256', 'f' * 63),
    ('billing_timestamp', '2026-12-07T09:00:00'),
    ('billing_timestamp', '2026-12-07T09:00:00-00:00'),
    ('billing_timestamp', '2026-12-07T09:00:00+15:00'),
    ('billing_timestamp', '2026-02-30T09:00:00Z'),
    ('billing_timestamp', '2026-12-07T24:00:00Z'),
    ('occurred_at', '2026-12-07T09:00:00Z'),
])
def test_invalid_attestation_contract(key, value):
    assert not validator('deepseek-billing-attestation').is_valid({**attestation(), key: value})


def _pg_binary(name):
    # Same local-binary discovery strategy as test_deepseek_pricing_prototype.
    return shutil.which(name) or next((str(p) for p in sorted(
        Path('/usr/lib/postgresql').glob(f'*/bin/{name}'), reverse=True
    )), None)


@pytest.fixture(scope='module')
def pg():
    initdb, pg_ctl, psql = (_pg_binary(n) for n in ('initdb', 'pg_ctl', 'psql'))
    if os.name != 'posix' or not all((initdb, pg_ctl, psql)) or os.geteuid() == 0:
        pytest.skip('disposable PostgreSQL requires POSIX, local binaries and non-root user')
    env = {k: v for k, v in os.environ.items() if not k.startswith('PG') and k != 'DATABASE_URL'}
    with tempfile.TemporaryDirectory(prefix='ds-storage-') as tmp:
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
                result = subprocess.run(command, input=sql, text=True, env=env,
                                        capture_output=True, timeout=60)
                assert result.returncode == 0, result.stderr
                return result.stdout.strip().splitlines()

            migrations = sorted((ROOT / 'db/migrations').glob('*.sql'))
            assert [p.name[:3] for p in migrations][:6] == [f'{i:03}' for i in range(1, 7)]
            run('BEGIN;\n' + '\n'.join(p.read_text(encoding='utf-8') for p in migrations)
                + '\nCOMMIT;')
            yield run
        finally:
            subprocess.run([pg_ctl, '-D', data, '-m', 'immediate', '-w', 'stop'],
                           env=env, check=True, capture_output=True, timeout=60)


def lit(value):
    return "'" + json.dumps(value, separators=(',', ':')).replace("'", "''") + "'::jsonb"


def assertion(expression):
    return f"DO $$ BEGIN IF ({expression}) IS DISTINCT FROM true THEN " \
           "RAISE EXCEPTION 'storage assertion failed'; END IF; END $$;\n"


def rejection(statement, code, message=None):
    if statement.startswith('SELECT '):
        statement = 'PERFORM ' + statement.removeprefix('SELECT ')
    expected = f"SQLSTATE <> '{code}' OR SQLERRM='unexpected_success'"
    if message:
        expected += f" OR SQLERRM <> '{message}'"
    return (
        f"DO $$ BEGIN BEGIN {statement}; RAISE EXCEPTION 'unexpected_success'; "
        f"EXCEPTION WHEN OTHERS THEN IF {expected} THEN RAISE; END IF; END; END $$;\n"
    )


def synthetic_event(eid=EID, **overrides):
    return {
        'synthetic': True,
        'event': {
            'schema_version': 1, 'event_id': eid, 'device_id': DEVICE, 'project_id': PROJECT,
            'project_slug': 'synthetic', 'event_kind': 'model.request.finished',
            'occurred_at': '2026-12-07T04:00:02Z', 'billing_mode': 'api_metered',
            'model_provider': 'deepseek', 'model': 'deepseek-flash', 'agent_provider': 'codex',
            'source': 'normalized_import', 'status': 'completed',
            'usage': {'semantics': 'attempt_delta', 'quality': 'reported', 'input_tokens': 12000,
                      'cached_input_tokens': 8000, 'output_tokens': 2500,
                      'reasoning_output_tokens': 1000, 'cache_write_input_tokens': 0},
            **overrides,
        },
    }


def unwrap_synthetic_event(fixture):
    assert fixture['synthetic'] is True
    assert 'synthetic' not in fixture['event']
    return fixture['event']


@pytest.mark.parametrize('provider,model', [
    ('deepseek', 'deepseek-flash'),
    ('openai', 'gpt-6.2-sol'),
])
def test_generated_event_has_external_synthetic_metadata(provider, model):
    fixture = synthetic_event(model_provider=provider, model=model)
    assert fixture['synthetic'] is True
    event = unwrap_synthetic_event(fixture)
    assert event['model_provider'] == provider
    assert event['model'] == model
    assert 'synthetic' not in event
    with pytest.raises(AssertionError):
        unwrap_synthetic_event({**fixture, 'synthetic': False})
    with pytest.raises(AssertionError):
        unwrap_synthetic_event({**fixture, 'event': {**event, 'synthetic': True}})


def test_postgresql_storage(pg):
    # Existing TypeScript seed uses this exact reset shape; empty attestation
    # tables must not cause the pre-existing PostgreSQL test suite to fail.
    pg('TRUNCATE telemetry_events, cost_evaluations, sessions, devices, '
       'projects,price_versions CASCADE;')
    original = request()
    # Split the Flash version into adjacent ranges in one atomic import. Original
    # preview dates/rates are not changed in the checked-in catalog.
    second = copy.deepcopy(original['catalog']['versions'][0])
    boundary = '2026-12-07T01:00:00Z'
    original['catalog']['versions'][0]['effective_to'] = boundary
    second.update(version_id='synthetic-next', effective_from=boundary)
    second['peak']['output'] = '2.40'
    original['catalog']['versions'].append(second)
    imp = f'import_deepseek_pricing_catalog({lit(original)})'
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(pg, [f'SELECT {imp};'] * 2))
    results = sorted((json.loads(r[0]) for r in responses), key=lambda r: r['duplicate'])
    assert results == [{'imported': 3, 'duplicate': False}, {'imported': 0, 'duplicate': True}]
    sql = assertion('(SELECT count(*) FROM deepseek_rate_versions)=3')
    sql += assertion('(SELECT count(*) FROM deepseek_rate_models)=7')
    sql += assertion('(SELECT count(*) FROM deepseek_calendar_versions)=1')
    sql += assertion('(SELECT count(*) FROM deepseek_schedule_versions)=1')
    sql += assertion("(SELECT version_id FROM deepseek_rate_models WHERE model_id='deepseek-flash' "
                     f"AND validity @> '{boundary}'::timestamptz)='synthetic-next'")
    sql += assertion("(SELECT peak_output FROM deepseek_rate_versions "
                     "WHERE version_id='synthetic-next')=2.40")
    sql += assertion("(SELECT count(*) FROM price_versions WHERE model_provider='deepseek')=0")
    pg(sql)

    # Same import id, different evidence; also reject invalid unselected rates.
    conflict = {**original, 'pricing_evidence_sha256': 'd' * 64}
    malformed = changed(original, ('catalog', 'versions', 1, 'off_peak', 'output'), None)
    malformed['import_id'] = str(UUID(int=2))
    malformed['catalog']['versions'] = [malformed['catalog']['versions'][1]]
    malformed['catalog']['versions'][0]['version_id'] = 'synthetic-malformed'
    # Overlap with a different id and schedule, not just the parent PK.
    overlap = {**copy.deepcopy(original), 'import_id': str(UUID(int=3)),
               'schedule_id': 'synthetic-overlap'}
    overlap['catalog']['versions'] = [copy.deepcopy(second)]
    overlap['catalog']['versions'][0]['version_id'] = 'synthetic-overlap-version'
    sql = rejection(f'SELECT import_deepseek_pricing_catalog({lit(conflict)})',
                    'P0001', 'import_id_conflict')
    sql += rejection(f'SELECT import_deepseek_pricing_catalog({lit(malformed)})',
                     'P0001', 'invalid_deepseek_rate')
    sql += rejection(f'SELECT import_deepseek_pricing_catalog({lit(overlap)})', '23P01')
    # Failed import must not leave its parent, schedule or ledger record behind.
    sql += assertion('(SELECT count(*) FROM deepseek_rate_versions)=3')
    sql += assertion('(SELECT count(*) FROM deepseek_schedule_versions)=1')
    sql += assertion('(SELECT count(*) FROM deepseek_catalog_imports)=1')
    pg(sql)

    # Import failures that require relational/range validation, not just JSON Schema.
    for idx, (path, value) in enumerate([
        (('catalog', 'calendar', 'holidays_inclusive'), [['2026-01-03', '2026-01-01']]),
        (('catalog', 'calendar', 'holidays_inclusive'),
         [['2026-01-01', '2026-01-03'], ['2026-01-03', '2026-01-04']]),
        (('catalog', 'versions', 0, 'effective_from'), '2026-12-04T00:00:00Z'),
        (('catalog', 'versions', 0, 'effective_to'), '2027-01-01T00:00:00Z'),
        (('catalog', 'versions', 0, 'effective_to'), '2026-12-05T01:36:00Z'),
    ], start=10):
        invalid = changed(request(), path, value)
        invalid.update(import_id=str(UUID(int=idx)), schedule_id=f'synthetic-bad-{idx}')
        invalid['catalog']['calendar']['calendar_id'] = f'synthetic-bad-{idx}'
        invalid['catalog']['versions'] = [invalid['catalog']['versions'][0]]
        invalid['catalog']['versions'][0]['version_id'] = f'synthetic-bad-{idx}'
        pg(rejection(f'SELECT import_deepseek_pricing_catalog({lit(invalid)})', 'P0001'))
    pg(assertion('(SELECT count(*) FROM deepseek_calendar_versions)=1')
       + assertion('(SELECT count(*) FROM deepseek_rate_versions)=3'))

    # Use real ingest and reprice routines, not just direct event fixture inserts.
    e = unwrap_synthetic_event(synthetic_event())
    # An envelope timestamp, even if plausible, must not generate an attestation.
    e['billing_timestamp'] = '2026-12-07T01:00:00Z'
    accepted = pg(f"SELECT ingest_events({lit([e])},'{DEVICE}',true);")
    assert json.loads(accepted[0])[0]['status'] == 'accepted'
    assert json.loads(pg(f"SELECT ingest_events({lit([e])},'{DEVICE}',true);")[0])[0][
        'status'] == 'duplicate'
    att = attestation()
    att_sql = f'attest_deepseek_billing_time({lit(att)})'
    pg(assertion('(SELECT count(*) FROM deepseek_billing_attestations)=0'))
    for bad in [
        {**att, 'event_id': str(UUID(int=100))},
        {**att, 'model': 'deepseek-v4-pro'},
        {**att, 'source': 'capture_clock'},
        {**att, 'evidence_sha256': None},
        {**att, 'billing_timestamp': '2026-12-07T09:00:00-00:00'},
    ]:
        pg(rejection(f'SELECT attest_deepseek_billing_time({lit(bad)})', 'P0001'))
    # An actual unprivileged login cannot use the SQL entry points or tables.
    pg('CREATE ROLE ds_storage_reader NOLOGIN; SET ROLE ds_storage_reader;\n'
       + rejection(f'SELECT {imp}', '42501')
       + rejection(f'SELECT {att_sql}', '42501')
       + rejection('SELECT * FROM deepseek_billing_attestations', '42501')
       + 'RESET ROLE;')
    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = list(executor.map(pg, [f'SELECT {att_sql};'] * 2))
    assert sorted(json.loads(r[0])['duplicate'] for r in responses) == [False, True]
    pg(rejection(f"SELECT attest_deepseek_billing_time({lit({**att, 'evidence_sha256': 'd'*64})})",
                 'P0001'))
    pg(assertion("(SELECT billing_timestamp FROM deepseek_billing_attestations)="
                 "'2026-12-07T01:00:00Z'::timestamptz")
       + assertion('(SELECT count(*) FROM deepseek_billing_attestations)=1'))
    # Owner cannot accidentally mutate provenance (nor remove it with TRUNCATE).
    for table in [
        'deepseek_catalog_imports', 'deepseek_calendar_versions', 'deepseek_schedule_versions',
        'deepseek_rate_versions', 'deepseek_rate_models', 'deepseek_billing_attestations',
    ]:
        pg(rejection(f'DELETE FROM {table}', 'P0001')
           + rejection(f'TRUNCATE {table} CASCADE', 'P0001'))
    pg(rejection('UPDATE deepseek_rate_versions SET peak_output=0', 'P0001')
       + rejection('UPDATE deepseek_billing_attestations SET billing_timestamp=now()', 'P0001')
       + rejection(f"UPDATE telemetry_events SET envelope='{{}}' WHERE event_id='{EID}'", 'P0001'))
    # Generic flat-rate fallback remains impossible, even after trusted storage.
    flat = {'price_id': str(UUID(int=200)), 'model_provider': 'deepseek',
            'model_id': 'deepseek-flash', 'currency': 'USD', 'input_rate': '1',
            'cached_input_rate': '0.1', 'output_rate': '2',
            'effective_from': '2026-12-05T01:36:00Z', 'effective_to': None,
            'source_url': 'https://example.invalid', 'verified_at': '2026-12-05T01:36:00Z',
            'verification_status': 'verified', 'equivalent_verified': False}
    pg(rejection(f"SELECT import_admin('pricing',{lit([flat])},false)", '23514'))
    reprice = {'schema_version': 1, 'operation_id': str(UUID(int=201)),
               'from': '2026-12-07T00:00:00Z', 'to': '2026-12-08T00:00:00Z'}
    pg(f'SELECT reprice_events({lit(reprice)},false);')
    pg(assertion(f"(SELECT count(*) FROM cost_evaluations WHERE event_id='{EID}')=2")
       + assertion(f"(SELECT bool_and(status='unpriced' AND amount IS NULL AND price_id IS NULL) "
                   f"FROM cost_evaluations WHERE event_id='{EID}')"))

    # The existing GPT-6.2 gate still requires its own independent attestation.
    gpt_id = str(UUID(int=202))
    gpt = unwrap_synthetic_event(
        synthetic_event(gpt_id, model_provider='openai', model='gpt-6.2-sol')
    )
    openai_rate = {**flat, 'price_id': str(UUID(int=203)), 'model_provider': 'openai',
                   'model_id': 'gpt-6.2-sol'}
    pg(f"SELECT import_admin('pricing',{lit([openai_rate])},false);")
    pg(f"SELECT ingest_events({lit([gpt])},'{DEVICE}',true);")
    pg(assertion(f"(SELECT status FROM current_cost_evaluations WHERE event_id='{gpt_id}')"
                 "='unpriced'"))
    gpt_att = {'schema_version': 1, 'event_id': gpt_id, 'processing_tier': 'standard',
               'verified_input_tokens': 12000,
               'verification_source': 'operator_reviewed_provider_request',
               'evidence_sha256': 'e' * 64}
    pg(f'SELECT attest_pricing_context({lit(gpt_att)});')
    pg(f"SELECT reprice_events({lit({**reprice, 'operation_id': str(UUID(int=204))})},false);")
    pg(assertion(f"(SELECT status FROM current_cost_evaluations WHERE event_id='{gpt_id}')"
                 "='priced'")
       + assertion(f"(SELECT status FROM current_cost_evaluations WHERE event_id='{EID}')"
                   "='unpriced'"))
