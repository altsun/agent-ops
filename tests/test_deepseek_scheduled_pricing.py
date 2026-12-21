"""Production DeepSeek scheduled pricing: contracts and real PostgreSQL paths."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from decimal import Decimal
from pathlib import Path
from uuid import UUID

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[1]
DEVICE = str(UUID(int=1))
PROJECT = str(UUID(int=2))
FLASH = 'deepseek-flash-2026-12-05'
PRO = 'deepseek-v4-pro-2026-12-05'
PEAK = '2026-12-07T01:00:00Z'       # Monday 09:00 Asia/Shanghai
OFF_PEAK = '2026-12-07T04:00:00Z'   # Monday 12:00 Asia/Shanghai


def uid(n: int) -> str:
    return str(UUID(int=n))


def lit(value: object) -> str:
    return "'" + json.dumps(value, separators=(',', ':')).replace("'", "''") + "'::jsonb"


def request() -> dict:
    return json.loads(
        (ROOT / 'config/deepseek-pricing-import.2026-12-21.json').read_text(encoding='utf-8')
    )


def validator():
    schema = json.loads(
        (ROOT / 'schemas/deepseek-scheduled-pricing-import.v1.schema.json').read_text(
            encoding='utf-8'
        )
    )
    jsonschema.Draft7Validator.check_schema(schema)
    return jsonschema.Draft7Validator(schema, format_checker=jsonschema.FormatChecker())


def changed(path: list[object], value: object) -> dict:
    result = copy.deepcopy(request())
    node = result
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return result


def test_production_contract_accepts_checked_in_request_and_evidence_digest():
    validator().validate(request())
    catalog = request()['catalog']
    assert 'prototype_only' not in catalog
    evidence = ROOT / 'docs/deepseek-pricing-evidence-2026-12-21.md'
    assert hashlib.sha256(evidence.read_bytes()).hexdigest() == request()['pricing_evidence_sha256']
    assert request()['calendar_evidence_sha256'] == request()['pricing_evidence_sha256']
    assert [v['version_id'] for v in catalog['versions']] == [FLASH, PRO]
    assert catalog['versions'][0]['peak'] == {
        'cache_hit': '0.006', 'cache_miss': '0.30', 'output': '1.20'
    }
    assert catalog['versions'][1]['off_peak'] == {
        'cache_hit': '0.022', 'cache_miss': '0.66', 'output': '1.98'
    }
    calendar = catalog['calendar']
    assert calendar['coverage_from'] == '2026-01-01'
    assert calendar['coverage_to'] == '2027-01-01'
    assert len(calendar['holidays_inclusive']) == 7


@pytest.mark.parametrize(
    ('path', 'value'),
    [
        (['catalog', 'prototype_only'], True),
        (['catalog', 'currency'], 'CNY'),
        (['catalog', 'verified_at'], '2026-12-05T01:36:00'),
        (['catalog', 'versions', 0, 'models'], ['unknown']),
        (['catalog', 'versions', 0, 'models'], ['deepseek-flash', 'deepseek-flash']),
        (['catalog', 'versions', 0, 'peak', 'output'], 1.2),
        (['catalog', 'versions', 0, 'peak', 'cache_hit'], '-0.1'),
        (['catalog', 'calendar', 'timezone'], 'UTC'),
        (['pricing_evidence_sha256'], 'missing'),
        (['import_id'], 'not-a-uuid'),
    ],
)
def test_production_contract_rejects_invalid_catalog(path, value):
    assert not validator().is_valid(changed(path, value))


def binary(name: str) -> str | None:
    return shutil.which(name) or next(
        (str(p) for p in sorted(Path('/usr/lib/postgresql').glob(f'*/bin/{name}'), reverse=True)),
        None,
    )


@pytest.fixture
def pg():
    initdb, pg_ctl, psql = (binary(n) for n in ('initdb', 'pg_ctl', 'psql'))
    if os.name != 'posix' or not all((initdb, pg_ctl, psql)) or os.geteuid() == 0:
        pytest.skip('disposable PostgreSQL requires POSIX, local binaries and non-root user')
    env = {k: v for k, v in os.environ.items() if not k.startswith('PG') and k != 'DATABASE_URL'}
    with tempfile.TemporaryDirectory(prefix='ds-scheduled-') as tmp:
        data, sock = str(Path(tmp) / 'data'), str(Path(tmp) / 'sock')
        Path(sock).mkdir(mode=0o700)
        subprocess.run(
            [initdb, '-D', data, '-A', 'trust', '-U', 'preview', '--no-locale'],
            env=env, check=True, capture_output=True, timeout=60,
        )
        subprocess.run(
            [pg_ctl, '-D', data, '-l', str(Path(tmp) / 'pg.log'),
             '-o', f"-k {sock} -h '' -p 55439", '-w', 'start'],
            env=env, check=True, capture_output=True, timeout=60,
        )
        try:
            command = [
                psql, '-X', '-qAt', '-v', 'ON_ERROR_STOP=1', '-h', sock,
                '-p', '55439', '-U', 'preview', '-d', 'postgres',
            ]

            def run(sql: str) -> list[str]:
                result = subprocess.run(
                    command, input=sql, text=True, env=env, capture_output=True, timeout=120,
                )
                assert result.returncode == 0, result.stderr
                return result.stdout.strip().splitlines()

            migrations = sorted((ROOT / 'db/migrations').glob('*.sql'))
            assert [p.name[:3] for p in migrations] == [f'{i:03}' for i in range(1, 9)]
            # Let migration 007 exercise its conditional runtime-role grants.
            run('CREATE ROLE agentops_api NOLOGIN;')
            run('BEGIN;\n' + '\n'.join(p.read_text(encoding='utf-8') for p in migrations)
                + '\nCOMMIT;')
            yield run
        finally:
            subprocess.run(
                [pg_ctl, '-D', data, '-m', 'immediate', '-w', 'stop'],
                env=env, check=True, capture_output=True, timeout=60,
            )


def scalar(pg, sql: str):
    return json.loads(pg(sql)[-1], parse_float=Decimal)


def reject(pg, statement: str, message: str, state: str = 'P0001'):
    if statement.startswith('SELECT '):
        statement = 'PERFORM ' + statement.removeprefix('SELECT ')
    pg(
        f"DO $$ BEGIN BEGIN {statement}; RAISE EXCEPTION 'unexpected_success'; "
        f"EXCEPTION WHEN OTHERS THEN IF SQLSTATE <> '{state}' OR "
        f"SQLERRM NOT LIKE '%{message}%' THEN RAISE; END IF; END; END $$;"
    )


def event(n: int, model: str = 'deepseek-flash', **overrides) -> dict:
    return {
        'schema_version': 1, 'event_id': uid(n), 'device_id': DEVICE, 'project_id': PROJECT,
        'project_slug': 'synthetic', 'event_kind': 'model.request.finished',
        'occurred_at': PEAK, 'billing_mode': 'api_metered',
        'model_provider': 'deepseek', 'model': model, 'agent_provider': 'deepseek_harness',
        'source': 'normalized_import', 'status': 'completed', 'time_source': 'provider',
        'usage': {
            'semantics': 'attempt_delta', 'quality': 'reported', 'input_tokens': 12000,
            'cached_input_tokens': 8000, 'output_tokens': 2500,
            'reasoning_output_tokens': 1000, 'cache_write_input_tokens': 0,
        },
        **overrides,
    }


def ingest(pg, events: list[dict]):
    return scalar(pg, f"SELECT ingest_events({lit(events)},'{DEVICE}',true,false);")


def current(pg, e: dict) -> dict:
    return scalar(
        pg,
        "SELECT to_jsonb(c) FROM current_cost_evaluations c WHERE "
        f"event_id='{e['event_id']}';",
    )


def amount(pg, e: dict):
    row = current(pg, e)
    return row['status'], row['amount'], row['revision']


def import_catalog(pg, body: dict):
    return scalar(pg, f'SELECT import_deepseek_scheduled_pricing({lit(body)});')


def status_payload(n: int, version: str, action: str, review: str = 'a' * 64):
    return {
        'schema_version': 1, 'action_id': uid(n), 'version_id': version,
        'action': action, 'review_sha256': review,
    }


def set_status(pg, n: int, version: str, action: str, review: str = 'a' * 64):
    payload = status_payload(n, version, action, review)
    return scalar(pg, f'SELECT set_deepseek_rate_version_status({lit(payload)});')


def declare_billing(pg, n: int, *, project: str = PROJECT, effective_from: str,
                    effective_to: str | None = None, review: str = 'd' * 64):
    payload = {
        'schema_version': 1, 'declaration_id': uid(n), 'project_id': project,
        'billing_mode': 'api_metered', 'effective_from': effective_from,
        'effective_to': effective_to, 'review_sha256': review,
    }
    return scalar(pg, f'SELECT declare_deepseek_billing_mode({lit(payload)});')


def reprice(pg, n: int, *, start='2026-12-01T00:00:00Z', end='2027-01-01T00:00:00Z'):
    body = {
        'schema_version': 1, 'operation_id': uid(n), 'from': start, 'to': end,
        'project_id': PROJECT,
    }
    return scalar(pg, f'SELECT reprice_events({lit(body)},false);')


def report(pg):
    """Execute the actual SELECT from the TypeScript cost report."""
    source = (ROOT / 'services/api/src/database.ts').read_text(encoding='utf-8')
    match = re.search(r'return db\.query\(`(SELECT .*?)`,\[p\.from', source, re.DOTALL)
    assert match is not None
    query = match[1].replace('${columns[p.group]}', "e.envelope->>'model'")
    assert '${' not in query
    sql = (
        'PREPARE scheduled_report(text,text,text,text,text,text) AS '
        "SELECT coalesce(jsonb_agg(to_jsonb(r)),'[]'::jsonb) FROM (" + query + ') r;\n'
        "EXECUTE scheduled_report('2026-12-01T00:00:00Z','2027-01-01T00:00:00Z',"
        "'api_estimate','Asia/Ho_Chi_Minh',NULL,NULL);"
    )
    return scalar(pg, sql)


def test_postgresql_scheduled_pricing_lifecycle(pg):
    body = request()
    assert import_catalog(pg, body) == {'imported': 2, 'duplicate': False}
    assert import_catalog(pg, body) == {'imported': 0, 'duplicate': True}
    assert scalar(
        pg, "SELECT to_jsonb(count(*)) FROM deepseek_rate_version_status;"
    ) == 0
    assert scalar(
        pg,
        "SELECT to_jsonb(rule_version) FROM deepseek_schedule_versions "
        "WHERE schedule_id='deepseek-beijing-weekday-2026';",
    ) == 'beijing-weekday-v1'

    a = event(10)
    capture = event(11, time_source='capture_clock')
    incomplete = event(12, usage={**a['usage'], 'cached_input_tokens': None})
    write = event(13, usage={**a['usage'], 'cache_write_input_tokens': 1})
    early = event(14, occurred_at='2026-12-04T23:00:00Z')
    after = event(15, occurred_at='2026-12-31T16:00:00Z')
    rows = ingest(pg, [a, capture, incomplete, write, early, after])
    assert [r['status'] for r in rows] == ['accepted'] * 6
    assert amount(pg, a) == ('unpriced', None, 1)  # never implicit before activation
    assert current(pg, a)['assumptions']['deepseek']['reason'] == 'rate_not_active'
    assert current(pg, capture)['assumptions']['deepseek']['reason'] == 'billing_time_not_verified'
    assert amount(pg, incomplete) == ('insufficient_usage', None, 1)
    assert amount(pg, write) == ('insufficient_usage', None, 1)
    assert current(pg, early)['assumptions']['deepseek']['reason'] == 'no_unique_price_version'
    assert current(pg, after)['assumptions']['deepseek']['reason'] == 'no_unique_price_version'

    assert set_status(pg, 900, FLASH, 'activate') == {
        'version_id': FLASH, 'action': 'activate', 'affected': 0, 'duplicate': False,
    }
    assert set_status(pg, 900, FLASH, 'activate') == {
        'version_id': FLASH, 'action': 'activate', 'affected': 0, 'duplicate': True,
    }
    conflict = status_payload(900, FLASH, 'activate', 'b' * 64)
    reject(pg, f'SELECT set_deepseek_rate_version_status({lit(conflict)})',
           'deepseek_activation_id_conflict')
    duplicate_activation = status_payload(901, FLASH, 'activate')
    reject(pg, f'SELECT set_deepseek_rate_version_status({lit(duplicate_activation)})',
           'deepseek_rate_already_active')

    assert amount(pg, a) == ('unpriced', None, 1)  # activation does not backfill
    b = event(20)  # peak at ingestion, after activation
    off = event(21, occurred_at=OFF_PEAK)
    alias = event(22, model='deepseek-v4-flash', occurred_at=PEAK)
    pro = event(23, model='deepseek-v4-pro')
    assert [r['status'] for r in ingest(pg, [b, off, alias, pro])] == ['accepted'] * 4
    # Independent hand-derived Decimal oracle for the published token formula.
    peak_amount = (Decimal(4000) * Decimal('0.30') + Decimal(8000) * Decimal('0.006')
                   + Decimal(2500) * Decimal('1.20')) / Decimal(1_000_000)
    off_amount = (Decimal(4000) * Decimal('0.15') + Decimal(8000) * Decimal('0.003')
                  + Decimal(2500) * Decimal('0.60')) / Decimal(1_000_000)
    assert peak_amount == Decimal('0.004248') and off_amount == Decimal('0.002124')
    assert amount(pg, b) == ('priced', peak_amount, 1)
    assert amount(pg, off) == ('priced', off_amount, 1)
    assert amount(pg, alias) == ('priced', peak_amount, 1)
    assert amount(pg, pro) == ('unpriced', None, 1)
    row = current(pg, b)
    assert row['metric'] == 'api_estimate' and row['price_id'] is None
    assert row['currency'] == 'USD' and row['calculator_version'] == 'deepseek-scheduled-v1'
    d = row['assumptions']['deepseek']
    assert d['band'] == 'peak' and d['billing_time_basis'] == 'provider_event_timestamp'
    assert d['billing_timestamp'] == '2026-12-07T01:00:00.000000Z'
    assert d['version_id'] == FLASH
    assert d['pricing_evidence_sha256'] == body['pricing_evidence_sha256']
    assert d['rates'] == {'cache_hit': '0.006000000000', 'cache_miss': '0.300000000000',
                          'output': '1.200000000000'}
    assert current(pg, off)['assumptions']['deepseek']['band'] == 'off_peak'
    assert current(pg, alias)['assumptions']['deepseek']['band'] == 'peak'

    # Explicit reprice is bounded, appended and idempotent; capture-clock stays
    # unpriced until attested. Activation changed no earlier revision.
    assert reprice(pg, 910) == {'affected': 10, 'duplicate': False}
    assert reprice(pg, 910) == {'affected': 10, 'duplicate': True}
    assert amount(pg, a) == ('priced', peak_amount, 2)
    ds_a = current(pg, a)['assumptions']['deepseek']
    assert ds_a['billing_time_basis'] == 'provider_event_timestamp'
    assert current(pg, capture)['status'] == 'unpriced'
    assert amount(pg, pro) == ('unpriced', None, 2)
    assert amount(pg, off) == ('priced', off_amount, 2)
    # Old priced revisions are retained.
    assert scalar(
        pg,
        "SELECT to_jsonb(amount) FROM cost_evaluations WHERE "
        f"event_id='{b['event_id']}' AND revision=1;",
    ) == peak_amount

    attestation = {
        'schema_version': 1, 'event_id': capture['event_id'], 'model_provider': 'deepseek',
        'model': 'deepseek-flash', 'source': 'operator_reviewed_provider_billing_time',
        'billing_timestamp': PEAK, 'evidence_sha256': 'c' * 64,
    }
    pg(f'SELECT attest_deepseek_billing_time({lit(attestation)});')
    reprice(pg, 911)
    assert amount(pg, capture) == ('priced', peak_amount, 3)
    cap = current(pg, capture)['assumptions']['deepseek']
    assert cap['billing_time_basis'] == 'operator_reviewed_billing_time'
    assert cap['billing_evidence_sha256'] == 'c' * 64

    # The second version needs its own explicit activation.
    assert set_status(pg, 920, PRO, 'activate')['affected'] == 0
    pro2 = event(24, model='deepseek-v4-pro')
    ingest(pg, [pro2])
    pro_amount = (Decimal(4000) * Decimal('1.32') + Decimal(8000) * Decimal('0.044')
                  + Decimal(2500) * Decimal('3.96')) / Decimal(1_000_000)
    assert pro_amount == Decimal('0.015532')
    assert amount(pg, pro2) == ('priced', pro_amount, 1)
    reprice(pg, 921)
    assert amount(pg, pro)[:2] == ('priced', pro_amount)

    # Report SQL sees these API-estimate rows and does not duplicate revisions.
    rows = report(pg)
    assert sum(int(r['usage_events']) for r in rows) == 11
    assert sum(int(r['priced_events']) for r in rows) == 7
    flash_row = next(
        r for r in rows if r['group_key'] == 'deepseek-flash' and r['currency'] == 'USD'
    )
    # Priced: a, b and capture at peak plus off at off-peak.
    assert flash_row['known_amount'] == '0.014868000000'
    assert flash_row['priced_events'] == '4'
    flash_unknown = next(
        r for r in rows if r['group_key'] == 'deepseek-flash' and r['currency'] is None
    )
    assert flash_unknown['unpriced_events'] == '4'  # incomplete, write, early, after
    alias_row = next(
        r for r in rows if r['group_key'] == 'deepseek-v4-flash' and r['currency'] == 'USD'
    )
    assert alias_row['known_amount'] == '0.004248000000'
    assert alias_row['priced_events'] == '1'
    pro_row = next(
        r for r in rows if r['group_key'] == 'deepseek-v4-pro' and r['currency'] == 'USD'
    )
    assert pro_row['known_amount'] == '0.031064000000'
    usd_total = sum(Decimal(r['known_amount']) for r in rows if r['currency'] == 'USD')
    assert usd_total == Decimal('0.050180')
    # The two out-of-validity events have USD known_amount null and no currency row.
    assert all(r['known_amount'] is None for r in rows if r['currency'] is None)

    # Revocation makes every currently priced Flash event unknown atomically.
    revoke = set_status(pg, 930, FLASH, 'revoke')
    assert revoke['affected'] == 5  # a, b, off, alias, capture
    assert revoke['duplicate'] is False
    for e in (a, b, off, alias, capture):
        st, amt, _ = amount(pg, e)
        assert st == 'unpriced' and amt is None
        assert current(pg, e)['assumptions']['deepseek']['reason'] == 'rate_not_active'
    assert amount(pg, pro2)[0] == 'priced'
    stale_revoke = status_payload(931, FLASH, 'revoke')
    reject(pg, f'SELECT set_deepseek_rate_version_status({lit(stale_revoke)})',
           'deepseek_rate_not_active')
    post_revoke = event(25)
    ingest(pg, [post_revoke])
    assert amount(pg, post_revoke) == ('unpriced', None, 1)
    # Re-activation is explicit; old unpriced rows need another explicit reprice.
    assert set_status(pg, 932, FLASH, 'activate')['affected'] == 0
    post_reactivate = event(26)
    ingest(pg, [post_reactivate])
    assert amount(pg, post_reactivate) == ('priced', peak_amount, 1)
    assert amount(pg, a)[:2] == ('unpriced', None)
    assert reprice(pg, 933)['affected'] == 13
    assert amount(pg, a)[:2] == ('priced', peak_amount)
    assert amount(pg, capture)[:2] == ('priced', peak_amount)
    assert amount(pg, post_revoke)[:2] == ('priced', peak_amount)
    rows = report(pg)
    assert sum(int(r['priced_events']) for r in rows) == 9

    # Immutable audit rows and unpriced unknowns remain null, never zero.
    reject(pg, 'UPDATE deepseek_price_activation_actions SET action=\'activate\'',
           'usage_is_append_only')
    reject(pg, 'DELETE FROM deepseek_price_activation_actions', 'usage_is_append_only')
    reject(pg, 'TRUNCATE deepseek_price_activation_actions CASCADE', 'usage_is_append_only')
    assert amount(pg, early)[:2] == ('unpriced', None)


def test_postgresql_synthetic_calendar_boundaries_and_aliases(pg):
    # A synthetic expanded validity for 2026 holidays. It asserts arithmetic
    # and band boundaries, not a historical price claim.
    body = copy.deepcopy(request())
    body['import_id'] = uid(50)
    body['schedule_id'] = 'synthetic-scheduled-boundaries'
    body['catalog']['verified_at'] = '2026-09-01T00:00:00Z'
    body['catalog']['calendar']['calendar_id'] = 'synthetic-2026-calendar'
    for v in body['catalog']['versions']:
        v['version_id'] += '-synthetic'
        v['effective_from'] = '2026-09-01T00:00:00Z'
    import_catalog(pg, body)
    for n, v in [(150, body['catalog']['versions'][0]['version_id']),
                 (151, body['catalog']['versions'][1]['version_id'])]:
        assert set_status(pg, n, v, 'activate')['affected'] == 0

    vectors = [
        ('2026-12-07T08:59:59+08:00', 'off_peak', '0.002124'),
        ('2026-12-07T09:00:00+08:00', 'peak', '0.004248'),
        ('2026-12-07T11:59:59+08:00', 'peak', '0.004248'),
        ('2026-12-07T12:00:00+08:00', 'off_peak', '0.002124'),
        ('2026-12-07T14:00:00+08:00', 'peak', '0.004248'),
        ('2026-12-07T18:00:00+08:00', 'off_peak', '0.002124'),
        ('2026-12-06T09:00:00+08:00', 'off_peak', '0.002124'),  # Sunday
        ('2026-10-05T09:00:00+08:00', 'off_peak', '0.002124'),  # National Day holiday
        ('2027-01-01T00:00:00+08:00', None, None),
        ('2026-08-31T23:59:59Z', None, None),
    ]
    aliases = ['deepseek-flash', 'deepseek-v4-flash', 'deepseek-v4-flash-vision-exp']
    events = [event(160 + i, model=aliases[i % 3], occurred_at=stamp)
              for i, (stamp, _, _) in enumerate(vectors)]
    assert [r['status'] for r in ingest(pg, events)] == ['accepted'] * len(events)
    for e, (_, band, expected) in zip(events, vectors, strict=True):
        row = current(pg, e)
        if band is None:
            assert row['status'] == 'unpriced' and row['amount'] is None
        else:
            assert row['status'] == 'priced' and row['amount'] == Decimal(expected)
            assert row['assumptions']['deepseek']['band'] == band
            assert row['assumptions']['deepseek']['metric'] == 'api_estimate'
    # Repricing does not change bands under another server timezone.
    pg("SET TIME ZONE 'America/Los_Angeles';")
    reprice(pg, 170, start='2026-09-01T00:00:00Z')
    for e, (_, band, expected) in zip(events, vectors, strict=True):
        row = current(pg, e)
        if band is None:
            assert row['status'] == 'unpriced' and row['amount'] is None
        else:
            assert row['amount'] == Decimal(expected)
            assert row['assumptions']['deepseek']['band'] == band

    # A generic OpenAI row still takes the legacy path and is unaffected.
    gpt = event(190, model='gpt-6.3-astra', model_provider='openai', time_source='provider')
    ingest(pg, [gpt])
    assert current(pg, gpt)['status'] == 'unpriced'
    assert 'deepseek' not in current(pg, gpt)['assumptions']


def test_runtime_role_can_import_activate_and_price_deepseek(pg):
    """Simulate the restricted production runtime role, not the migration owner."""
    body = request()
    # The core grants come from the production provisioning script; the
    # DeepSeek evidence grants under test come from migration 007 itself.
    pg(
        'GRANT USAGE ON SCHEMA public TO agentops_api;\n'
        'GRANT SELECT ON devices,projects,sessions,telemetry_events,price_versions,'
        'cost_evaluations,current_cost_evaluations,expenses,budgets,budget_notifications,'
        'admin_imports,reprice_operations TO agentops_api;\n'
        'GRANT INSERT ON devices,projects,sessions,telemetry_events,cost_evaluations,'
        'budget_notifications TO agentops_api;\n'
        'GRANT UPDATE(last_event_at) ON devices TO agentops_api;\n'
        'GRANT UPDATE(last_seen_at) ON sessions TO agentops_api;\n'
        'GRANT EXECUTE ON FUNCTION ingest_events(jsonb,uuid,boolean,boolean),'
        'budget_status(timestamptz) TO agentops_api;'
    )
    assert scalar(
        pg, 'SET ROLE agentops_api; '
        f'SELECT import_deepseek_scheduled_pricing({lit(body)});'
    ) == {'imported': 2, 'duplicate': False}
    activation = {
        'schema_version': 1, 'action_id': uid(500), 'version_id': FLASH,
        'action': 'activate', 'review_sha256': 'a' * 64,
    }
    assert scalar(
        pg, 'SET ROLE agentops_api; '
        f'SELECT set_deepseek_rate_version_status({lit(activation)});'
    )['duplicate'] is False
    e = event(510)
    rows = pg(
        'SET ROLE agentops_api; '
        f"SELECT ingest_events({lit([e])},'{DEVICE}',true,false);"
    )
    assert json.loads(rows[-1])[0]['status'] == 'accepted'
    # The runtime role can read the agreed current cost view but cannot
    # directly tamper with the immutable evidence tables.
    priced = pg(
        'SET ROLE agentops_api; SELECT to_jsonb(c) FROM current_cost_evaluations c '
        f"WHERE event_id='{e['event_id']}';"
    )
    row = json.loads(priced[-1], parse_float=Decimal)
    assert row['status'] == 'priced' and row['amount'] == Decimal('0.004248')
    declaration = {
        'schema_version': 1, 'declaration_id': uid(520), 'project_id': PROJECT,
        'billing_mode': 'api_metered', 'effective_from': '2026-12-01T00:00:00Z',
        'effective_to': None, 'review_sha256': 'd' * 64,
    }
    assert scalar(
        pg, 'SET ROLE agentops_api; '
        f'SELECT declare_deepseek_billing_mode({lit(declaration)});'
    ) == {'declaration_id': uid(520), 'duplicate': False}
    unknown = event(511, billing_mode='unknown')
    pg(
        'SET ROLE agentops_api; '
        f"SELECT ingest_events({lit([unknown])},'{DEVICE}',true,false);"
    )
    unknown_row = current(pg, unknown)
    assert unknown_row['status'] == 'priced'
    assert unknown_row['amount'] == Decimal('0.004248')
    assert unknown_row['assumptions']['deepseek']['billing_mode_basis'] == 'project_declaration'
    reprice_request = {
        'schema_version': 1, 'operation_id': uid(530), 'from': '2026-12-01T00:00:00Z',
        'to': '2027-01-01T00:00:00Z', 'project_id': PROJECT,
    }
    assert scalar(
        pg, 'SET ROLE agentops_api; '
        f'SELECT reprice_events({lit(reprice_request)},false);'
    ) == {'affected': 2, 'duplicate': False}
    pg(
        "SET ROLE agentops_api;\nDO $$ BEGIN BEGIN "
        "UPDATE deepseek_rate_versions SET peak_output=0; "
        "RAISE EXCEPTION 'unexpected_success'; "
        "EXCEPTION WHEN insufficient_privilege THEN NULL; END; END $$;"
    )


def test_postgresql_declared_billing_mode_reprices_legacy_unknown_events(pg):
    body = request()
    import_catalog(pg, body)
    assert set_status(pg, 1500, FLASH, 'activate')['affected'] == 0
    legacy = event(1510, billing_mode='unknown')
    other = event(1511, billing_mode='unknown', project_id=uid(3), project_slug='other-project')
    assert [r['status'] for r in ingest(pg, [legacy, other])] == ['accepted', 'accepted']
    before = current(pg, legacy)
    assert before['status'] == 'not_applicable' and before['metric'] is None
    assert before['amount'] is None
    assert current(pg, other)['status'] == 'not_applicable'

    assert declare_billing(pg, 1520, effective_from='2026-12-01T00:00:00Z') == {
        'declaration_id': uid(1520), 'duplicate': False,
    }
    assert declare_billing(pg, 1520, effective_from='2026-12-01T00:00:00Z') == {
        'declaration_id': uid(1520), 'duplicate': True,
    }
    conflict = {
        'schema_version': 1, 'declaration_id': uid(1520), 'project_id': PROJECT,
        'billing_mode': 'api_metered', 'effective_from': '2026-12-01T00:00:00Z',
        'effective_to': None, 'review_sha256': 'e' * 64,
    }
    reject(pg, f'SELECT declare_deepseek_billing_mode({lit(conflict)})',
           'deepseek_declaration_id_conflict')
    bad_window = {
        **conflict, 'declaration_id': uid(1521), 'effective_to': '2026-12-01T00:00:00Z',
    }
    reject(pg, f'SELECT declare_deepseek_billing_mode({lit(bad_window)})',
           'invalid_deepseek_declaration')
    # Declaration never mutates a prior revision; it affects new evaluations.
    assert current(pg, legacy)['status'] == 'not_applicable'
    new_unknown = event(1512, billing_mode='unknown')
    ingest(pg, [new_unknown])
    priced_unknown = current(pg, new_unknown)
    assert priced_unknown['status'] == 'priced'
    assert priced_unknown['metric'] == 'api_estimate'
    assert priced_unknown['amount'] == Decimal('0.004248')
    assert priced_unknown['assumptions']['deepseek']['billing_mode_basis'] == 'project_declaration'
    assert priced_unknown['assumptions']['deepseek']['billing_mode_declaration_id'] == uid(1520)
    # Other projects remain untouched; the immutable original envelope stays unknown.
    assert current(pg, other)['status'] == 'not_applicable'
    assert scalar(
        pg,
        "SELECT to_jsonb(envelope->>'billing_mode') FROM telemetry_events "
        f"WHERE event_id='{legacy['event_id']}';",
    ) == 'unknown'
    assert reprice(pg, 1530) == {'affected': 2, 'duplicate': False}
    legacy_row = current(pg, legacy)
    assert legacy_row['status'] == 'priced' and legacy_row['metric'] == 'api_estimate'
    assert legacy_row['amount'] == Decimal('0.004248')
    assert current(pg, other)['status'] == 'not_applicable'
