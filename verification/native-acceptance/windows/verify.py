"""Offline, strict verifier. No network, environment credentials or raw identifiers."""
import argparse
import hashlib
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

HEAD = '5d6892c436e2e0d2843c4417c08da512acaa9a74'
PHASES = ('plan', 'baseline', 'attempt1', 'attempt2', 'backlog', 'offline_after',
          'committed_unacked', 'recovered', 'settled', 'cleanup')
SURFACES = ('cli', 'vscode')
RECOVERY = ('reboot', 'logon')
FIELDS = ('input_tokens', 'cached_input_tokens', 'output_tokens',
          'reasoning_output_tokens', 'cache_write_input_tokens')
KINDS = ('model.request.finished', 'session.started', 'turn.stopped',
         'session.ended', 'session.interrupted')
HEX = re.compile(r'[0-9a-f]{64}\Z')
VERSION = re.compile(r'[0-9]+(?:\.[0-9]+){1,3}(?:[-+][A-Za-z0-9.]+)?\Z')
AMOUNT = re.compile(r'(?:0|[1-9][0-9]{0,25})(?:\.[0-9]{1,12})?\Z')

class Invalid(ValueError):
    pass


def need(condition, code):
    if not condition:
        raise Invalid(code)


def shape(obj, keys):
    need(type(obj) is dict and set(obj) == set(keys.split()), 'unexpected_fields')


def integer(x, lo=0, hi=2**53-1):
    return type(x) is int and lo <= x <= hi


def boolean(x):
    return type(x) is bool


def digest(x):
    return type(x) is str and HEX.fullmatch(x) is not None


def version(x):
    return type(x) is str and len(x) <= 64 and VERSION.fullmatch(x) is not None


def usage(u):
    if u is None:
        return
    shape(u, 'semantics quality ' + ' '.join(FIELDS))
    need(u['semantics'] == 'attempt_delta' and u['quality'] == 'reported', 'usage_semantics')
    for f in FIELDS:
        need(u[f] is None or integer(u[f]), 'usage_value')
    need(any(u[f] is not None for f in FIELDS), 'empty_usage')
    for sub, total in [('cached_input_tokens','input_tokens'),('reasoning_output_tokens','output_tokens')]:
        need(u[sub] is None or u[total] is None or u[sub] <= u[total], 'usage_subset')
    need(u['input_tokens'] is None or (u['cached_input_tokens'] or 0) +
         (u['cache_write_input_tokens'] or 0) <= u['input_tokens'], 'cache_subset')


def cost(status, amount):
    need(status in ('priced','unpriced','insufficient_usage','unsupported','not_applicable'), 'cost_status')
    need((status == 'priced' and type(amount) is str and AMOUNT.fullmatch(amount) is not None)
         or (status != 'priced' and amount is None), 'cost_nullability')


def rows(items, sql=False):
    need(type(items) is list and len(items) <= 500, 'row_count')
    result = {}
    for r in items:
        shape(r, 'id kind usage source ' + ('copies revisions cost_status amount' if sql else 'state attempts'))
        need(digest(r['id']) and r['id'] not in result, 'duplicate_or_invalid_id')
        need(r['kind'] in KINDS and r['source'] == 'codex_native_hook', 'event_source')
        usage(r['usage'])
        need(r['kind'] == KINDS[0] or r['usage'] is None, 'lifecycle_usage')
        if sql:
            need(type(r['copies']) is int and r['copies'] == 1, 'sql_duplicate')
            need(type(r['revisions']) is int and r['revisions'] == 1, 'sql_revision_count')
            cost(r['cost_status'], r['amount'])
            if r['kind'] != KINDS[0]:
                need(r['cost_status'] == 'not_applicable', 'lifecycle_cost')
        else:
            need(r['state'] in ('pending','inflight','acked','quarantined') and integer(r['attempts']), 'local_state')
        result[r['id']] = r
    return result


def stable(a, b):
    return all(a[k] == b[k] for k in ('id','kind','source','usage'))


def snapshot(s):
    shape(s, 'phase tick boot logon task_state task_matches task_run task_ok history_ok spool diagnostics local sql')
    need(s['phase'] in PHASES and integer(s['tick']) and digest(s['boot']) and digest(s['logon']), 'snapshot_identity')
    need(s['task_state'] in ('not_installed','Ready','Running','Disabled','Queued','Unknown'), 'task_state')
    need(all(boolean(s[k]) for k in ('task_matches','task_ok','history_ok')), 'task_flags')
    need(s['task_run'] is None or integer(s['task_run']), 'task_time')
    need(s['spool'] == 0 and type(s['spool']) is int and s['diagnostics'] == 0 and type(s['diagnostics']) is int, 'capture_warning')
    return rows(s['local']), rows(s['sql'], True)


def observation(o):
    shape(o, 'attempts independent_attempt_trace effective_review_complete global_receivers user_receivers project_receivers inline_receivers receiver_invocations expected_usage cost_status amount')
    need(o['attempts'] == 1 and type(o['attempts']) is int and o['independent_attempt_trace'] is True, 'attempt_not_independent')
    need(o['effective_review_complete'] is True, 'hook_scope_unknown')
    counts = [o[k] for k in ('global_receivers','user_receivers','project_receivers','inline_receivers')]
    need(all(integer(n,0,100) for n in counts) and sum(counts) == 1, 'duplicate_receiver_registration')
    need(type(o['receiver_invocations']) is int and o['receiver_invocations'] == 1, 'duplicate_receiver_invocation')
    usage(o['expected_usage'])
    need(o['expected_usage'] is not None and all(o['expected_usage'][f] is not None for f in ('input_tokens','output_tokens')), 'usage_unverified')
    cost(o['cost_status'], o['amount'])
    need(o['cost_status'] in ('priced','unpriced','insufficient_usage','unsupported'), 'request_cost_status')


def match_attempt(prior, local, candidate):
    """Validate the attempt prefix before persisting it or attesting the case."""
    need(all(r['state'] in ('pending','inflight') for r in local.values()), 'ack_before_recovery')
    need(set(prior) <= set(local) and all(stable(r,local[k]) for k,r in prior.items()), 'changed_event')
    new = [r for k,r in local.items() if k not in prior and r['kind']==KINDS[0]]
    need(len(new)==1, 'request_count_per_attempt')
    need(new[0]['usage']==candidate['expected_usage'], 'usage_mismatch')
    return new[0]['id']


def verify_case(c):
    shape(c, 'schema head origin case_id surface recovery cli_version vscode_version vscode_host_version plan_ok cleanup_ok operator observations snapshots')
    need(type(c['schema']) is int and c['schema'] == 1 and c['head'] == HEAD, 'wrong_head')
    need(c['origin'] in ('fixture','windows_observation') and digest(c['case_id']), 'origin')
    need(c['surface'] in SURFACES and c['recovery'] in RECOVERY, 'case_type')
    need(version(c['cli_version']), 'cli_version')
    need((c['cli_version']=='0.0.0-fixture') == (c['origin']=='fixture'), 'fixture_origin_mismatch')
    need(version(c['vscode_version']) and version(c['vscode_host_version']) if c['surface']=='vscode' else c['vscode_version'] is None and c['vscode_host_version'] is None, 'vscode_version')
    need(c['plan_ok'] is True and c['cleanup_ok'] is True, 'plan_or_cleanup')
    op = c['operator']
    shape(op, 'isolated_account offline_provider actual_client independent_trace effective_hooks_reviewed no_manual_sync api_stopped_until_offline_after ack_drop_proxy_used no_new_attempts_after_backlog test_database cleanup_reviewed')
    need(all(x is True for x in op.values()), 'operator_gate_missing')
    need(type(c['observations']) is list and len(c['observations']) == 2, 'attempt_count')
    for o in c['observations']:
        observation(o)
    ss = c['snapshots']
    need(type(ss) is list and len(ss) == len(PHASES), 'phase_count')
    data = [snapshot(s) for s in ss]
    need(tuple(s['phase'] for s in ss) == PHASES, 'phase_order')
    need(all(x['tick'] < y['tick'] for x,y in zip(ss,ss[1:])), 'time_order')
    plan, base, a1, a2, back, off, unacked, rec, settle, clean = ss
    need(plan['task_state'] == clean['task_state'] == 'not_installed', 'task_cleanup')
    need(all(s['task_matches'] and s['task_state'] in ('Ready','Running') for s in ss[1:-1]), 'task_not_matching_plan')
    need(all(not l and not q for l,q in data[:2]), 'nonempty_baseline')
    need(all(not q for _,q in data[:6]), 'sql_before_recovery')
    need(all(s['boot'] == base['boot'] and s['logon'] == base['logon'] for s in ss[1:5]), 'early_restart')
    need(off['logon'] != back['logon'], 'no_new_logon')
    need((off['boot'] != back['boot']) == (c['recovery']=='reboot'), 'wrong_recovery')
    need(all(s['boot'] == off['boot'] and s['logon'] == off['logon'] for s in ss[6:]), 'extra_restart')
    mapping = {}
    prior = {}
    for ix in (2,3):
        local = data[ix][0]
        o = c['observations'][ix-2]
        mapping[match_attempt(prior, local, o)] = o
        prior = local
    backlog = data[4][0]
    need(set(prior)<=set(backlog) and all(stable(r,backlog[k]) for k,r in prior.items()), 'changed_event')
    need({k for k,r in backlog.items() if r['kind']==KINDS[0]} == set(mapping), 'extra_request')
    need(all(r['state'] in ('pending','inflight') for r in backlog.values()), 'no_persisted_backlog')
    for ix in (5,6,7,8):
        local, sql = data[ix]
        need(set(local)==set(backlog) and all(stable(r,local[k]) for k,r in backlog.items()), 'id_or_payload_changed')
        prev = data[ix-1][0]
        need(all(local[k]['attempts'] >= prev[k]['attempts'] for k in prev), 'attempt_counter_reset')
        if ix==5:
            need(all(r['state'] in ('pending','inflight') for r in local.values()), 'ack_before_recovery')
            continue
        if ix==6:
            need(all(r['state'] in ('pending','inflight') and r['attempts']>prev[k]['attempts'] for k,r in local.items()), 'commit_without_ack_unproven')
        else:
            need(all(r['state']=='acked' and r['attempts']>=1 for r in local.values()), 'queue_not_drained')
            if ix==7:
                need(all(local[k]['attempts']>prev[k]['attempts'] for k in prev), 'same_id_retry_unproven')
        need(set(sql)==set(local) and all(stable(r,sql[k]) for k,r in local.items()), 'sql_id_or_usage_mismatch')
        for k,o in mapping.items():
            r = sql[k]
            need(r['cost_status']==o['cost_status'], 'unexpected_cost_status')
            need((r['amount'] is None and o['amount'] is None) or (r['amount'] is not None and o['amount'] is not None and Decimal(r['amount'])==Decimal(o['amount'])), 'cost_mismatch')
    need(data[6][1]==data[7][1]==data[8][1], 'sql_changed_after_repeat')
    for s, lower in ((unacked,off['tick']),(rec,unacked['tick']),(settle,rec['tick'])):
        need(s['task_ok'] and s['history_ok'] and s['task_run'] is not None and lower < s['task_run'] <= s['tick'], 'automatic_task_unproven')
    # Cleanup snapshot must not erase evidence or change SQL. Local DB can remain until exported.
    need(data[9]==data[8], 'cleanup_changed_evidence')
    return {'surface':c['surface'],'recovery':c['recovery'],'origin':c['origin'],
            'events':len(backlog),'request_events':len(mapping),
            'recovery_seconds_upper_bound':rec['tick']-off['tick']}


def strict_load(path):
    need(path.stat().st_size <= 2_000_000, 'file_too_large')
    def pairs(items):
        d={}
        for k,v in items:
            need(k not in d,'duplicate_json_key'); d[k]=v
        return d
    return json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(Invalid('nonfinite_json')))


def verify_suite(cases):
    need(len(cases)==4, 'four_cases_required')
    results=[verify_case(c) for c in cases]
    need({(r['surface'],r['recovery']) for r in results}==set((s,r) for s in SURFACES for r in RECOVERY),'missing_or_duplicate_case')
    need(len({c['case_id'] for c in cases})==4,'case_reused')
    all_ids=[r['id'] for c in cases for r in c['snapshots'][4]['local']]
    need(len(set(all_ids))==len(all_ids),'cross_case_id_reuse')
    origins={r['origin'] for r in results}
    need(len(origins)==1,'mixed_origin')
    return {'status':'FIXTURE_PASS_NOT_NATIVE' if origins=={'fixture'} else 'NATIVE_EVIDENCE_CONSISTENT_REVIEW_REQUIRED',
            'cases':results,'native_attested':False}


def main():
    p=argparse.ArgumentParser(); p.add_argument('cases',nargs='+',type=Path); a=p.parse_args()
    try:
        for f in a.cases:
            expected=f.with_suffix('.sha256').read_text(encoding='ascii').strip()
            need(digest(expected) and f.stat().st_size<=2_000_000 and hashlib.sha256(f.read_bytes()).hexdigest()==expected,'checksum_mismatch')
        result=verify_suite([strict_load(f) for f in a.cases])
        print(json.dumps(result,indent=2)); return 0
    except Invalid as exc:
        print('BLOCKED: '+str(exc),file=sys.stderr)
        return 1
    except (ValueError,OSError,TypeError,KeyError,IndexError,RecursionError):
        print('BLOCKED: invalid, incomplete or inconsistent evidence',file=sys.stderr)
        return 1

if __name__=='__main__':
    sys.exit(main())
