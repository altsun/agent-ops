"""Deterministic synthetic suite. Never label these records native."""
import argparse
import hashlib
import json
from copy import deepcopy
from pathlib import Path

from verify import HEAD, PHASES, SURFACES, RECOVERY

OP_KEYS = ('isolated_account offline_provider actual_client independent_trace '
           'effective_hooks_reviewed no_manual_sync api_stopped_until_offline_after '
           'ack_drop_proxy_used no_new_attempts_after_backlog test_database cleanup_reviewed').split()


def ident(x):
    return hashlib.sha256(('fixture:'+x).encode()).hexdigest()


def make_case(surface='cli', recovery='reboot'):
    prefix=surface+'-'+recovery
    u={'semantics':'attempt_delta','quality':'reported','input_tokens':12000,
       'cached_input_tokens':8000,'output_tokens':2500,'reasoning_output_tokens':None,
       'cache_write_input_tokens':0}
    unknown={**u,'cache_write_input_tokens':None}
    obs=[{'attempts':1,'independent_attempt_trace':True,'effective_review_complete':True,
          'global_receivers':0,'user_receivers':1,'project_receivers':0,'inline_receivers':0,
          'receiver_invocations':1,'expected_usage':v,'cost_status':status,'amount':amount}
         for v,status,amount in ((u,'priced','0.029600000000'),(unknown,'insufficient_usage',None))]
    events=[{'id':ident(prefix+str(i)), 'kind':k,'source':'codex_native_hook','usage':v}
            for i,(k,v) in enumerate((('session.started',None),('model.request.finished',u),
                                      ('model.request.finished',unknown),('session.ended',None)))]
    sql=[{**e,'copies':1,'revisions':1,'cost_status':('not_applicable' if e['usage'] is None else
          'priced' if e['usage']==u else 'insufficient_usage'),
          'amount':'0.029600000000' if e['usage']==u else None} for e in events]
    ss=[]
    for i,phase in enumerate(PHASES):
        n=(0,0,2,3,4,4,4,4,4,4)[i]
        local=[{**e,'state':'acked' if i>=7 else 'pending',
                'attempts':0 if i<4 else 1 if i<6 else 2 if i==6 else 3} for e in events[:n]]
        timed=i in (6,7,8)
        ss.append({'phase':phase,'tick':i*600,'boot':ident(prefix+('boot2' if i>=5 and recovery=='reboot' else 'boot1')),
                   'logon':ident(prefix+('logon2' if i>=5 else 'logon1')),
                   'task_state':'not_installed' if i in (0,9) else 'Ready','task_matches':i not in (0,9),
                   'task_run':i*600-60 if timed else None,'task_ok':timed,'history_ok':timed,
                   'spool':0,'diagnostics':0,'local':local,'sql':deepcopy(sql) if i>=6 else []})
    return deepcopy({'schema':1,'head':HEAD,'origin':'fixture','case_id':ident(prefix),
                     'surface':surface,'recovery':recovery,'cli_version':'0.0.0-fixture',
                     'vscode_version':'0.0.0-fixture' if surface=='vscode' else None,
                     'vscode_host_version':'0.0.0-fixture' if surface=='vscode' else None,
                     'plan_ok':True,'cleanup_ok':True,'operator':dict.fromkeys(OP_KEYS,True),
                     'observations':obs,'snapshots':ss})


def suite():
    return [make_case(s,r) for s in SURFACES for r in RECOVERY]


def write_case(path,c):
    raw=(json.dumps(c,sort_keys=True,indent=2)+'\n').encode('ascii')
    with path.open('xb') as f: f.write(raw)
    with path.with_suffix('.sha256').open('x',encoding='ascii') as f: f.write(hashlib.sha256(raw).hexdigest()+'\n')


def main():
    p=argparse.ArgumentParser(); p.add_argument('output',type=Path); a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    for c in suite(): write_case(a.output/(c['surface']+'-'+c['recovery']+'.json'),c)
    print('4 FIXTURE cases only; no Windows, native client, task, or SQL server used')

if __name__=='__main__': main()
