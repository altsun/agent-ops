"""Private Windows evidence collector; reads only isolated sources, never syncs."""
import argparse
import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from verify import (HEAD, PHASES, RECOVERY, SURFACES, Invalid, boolean, digest,
                    integer, need, rows, shape, stable, strict_load, version, verify_case,
                    match_attempt, observation as validate_observation)

HOOK_EVENTS = ('SessionStart','PostModelRequest','Stop','SessionEnd','Interrupt')
OP_KEYS = ('isolated_account offline_provider actual_client independent_trace '
           'effective_hooks_reviewed no_manual_sync api_stopped_until_offline_after '
           'ack_drop_proxy_used no_new_attempts_after_backlog test_database cleanup_reviewed')
SQL = """
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout = '10s';
SELECT json_build_object('loopback',inet_server_addr()='127.0.0.1'::inet,
 'database',current_database(),'readonly',current_setting('transaction_read_only')='on',
 'rows',COALESCE((SELECT json_agg(q) FROM (
 SELECT e.event_id::text AS id,e.device_id::text AS device,e.event_kind AS kind,
 e.envelope->>'source' AS source,e.envelope->'usage' AS usage,
 count(*) OVER(PARTITION BY e.event_id) AS copies,
 (SELECT count(*) FROM cost_evaluations ce WHERE ce.event_id=e.event_id) AS revisions,
 c.status AS cost_status,c.amount::text AS amount,
 (e.input_tokens IS NOT DISTINCT FROM (e.envelope#>>'{usage,input_tokens}')::bigint
  AND e.cached_input_tokens IS NOT DISTINCT FROM (e.envelope#>>'{usage,cached_input_tokens}')::bigint
  AND e.output_tokens IS NOT DISTINCT FROM (e.envelope#>>'{usage,output_tokens}')::bigint
  AND e.reasoning_output_tokens IS NOT DISTINCT FROM (e.envelope#>>'{usage,reasoning_output_tokens}')::bigint) AS columns_match,
 (c.status<>'priced' OR (p.verification_status='example' AND c.currency='USD')) AS test_price
 FROM telemetry_events e LEFT JOIN current_cost_evaluations c ON c.event_id=e.event_id
 LEFT JOIN price_versions p ON p.price_id=c.price_id ORDER BY e.event_id LIMIT 501
 ) q),'[]'::json));
ROLLBACK;
"""


def tag(key, domain, value):
    return hmac.new(key, (domain+'\0'+value).encode('utf-8'), hashlib.sha256).hexdigest()


def canonical_uuid(value):
    need(type(value) is str and str(uuid.UUID(value))==value,'invalid_uuid')
    return value


def no_reparse(path, exists=True):
    # Do not follow symlinks/junctions even in parent directories.
    p=Path(os.path.abspath(path))
    for part in reversed((p,*p.parents)):
        try:
            info=part.lstat()
        except FileNotFoundError:
            need(not exists and part==p,'missing_isolated_path')
            continue
        need(not stat.S_ISLNK(info.st_mode) and not getattr(info,'st_file_attributes',0)&0x400,'reparse_path')
    return p


def read_small(path, limit=2_000_000):
    p=no_reparse(path)
    need(p.is_file() and p.stat().st_size<=limit,'invalid_input_file')
    return p.read_bytes()



class _SchedulerTreeBuilder(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise Invalid('scheduler_xml_doctype')


def read_scheduler_xml(path):
    # The isolated scheduler generator writes UTF-8 with no DTD. Bound bytes
    # after opening, rather than trusting just a pre-read stat.
    p=no_reparse(path)
    need(p.is_file(),'invalid_input_file')
    with p.open('rb') as stream:
        raw=stream.read(65537)
    need(len(raw)<=65536,'scheduler_xml_size')
    try:
        text=raw.decode('utf-8','strict')
        root=ET.fromstring(text, parser=ET.XMLParser(target=_SchedulerTreeBuilder()))
    except (UnicodeError, ET.ParseError) as exc:
        raise Invalid('scheduler_xml_invalid') from exc
    need(root.tag=='{http://schemas.microsoft.com/windows/2004/02/mit/task}Task',
         'scheduler_xml_root')
    return root


def safe_env():
    # Minimal inherited environment; no provider credentials, proxy or PYTHONPATH.
    keep={'SYSTEMROOT','WINDIR','SYSTEMDRIVE','PATH','PATHEXT','TEMP','TMP','COMSPEC',
          'USERPROFILE','LOCALAPPDATA','APPDATA','PROGRAMDATA','PROGRAMFILES',
          'PROGRAMFILES(X86)','HOMEDRIVE','HOMEPATH','OS','PROCESSOR_ARCHITECTURE'}
    return {k:v for k,v in os.environ.items() if k.upper() in keep}


def run(args, env, data=None, cwd=None, timeout=45):
    result=subprocess.run([str(a) for a in args],input=data,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE,env=env,cwd=cwd,timeout=timeout,check=False)
    need(result.returncode==0 and len(result.stdout)<=2_000_000,'local_command_failed')
    return result.stdout


def load_output(raw):
    return json.loads(raw.decode('utf-8-sig'))


def atomic(path, data):
    no_reparse(path,exists=False if not path.exists() else True)
    fd,tmp=tempfile.mkstemp(prefix='.native-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def save_json(path,obj):
    raw=(json.dumps(obj,sort_keys=True,ensure_ascii=True,indent=2)+'\n').encode('ascii')
    atomic(path,raw)
    return raw


def file_tag(key,path):
    if not path.exists():
        no_reparse(path,exists=False)
        return None
    return hmac.new(key,read_small(path,65536),hashlib.sha256).hexdigest()


def observer(args, env, paths, task, command='', arguments='', since=None):
    script=Path(__file__).with_name('Observe-Windows.ps1')
    shell=Path(env['SystemRoot'] if 'SystemRoot' in env else os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    data={'private_paths':[str(p) for p in paths], 'task':task,'command':command,
          'arguments':arguments,'history_since':since,'code_exe':str(args.code_exe) if args.code_exe else None}
    return load_output(run([shell,'-NoProfile','-NonInteractive','-File',script],env,
                           json.dumps(data).encode('ascii'),timeout=90))


def local_rows(data,key,device):
    dbfile=no_reparse(data/'events.db')
    with sqlite3.connect(dbfile.as_uri()+'?mode=ro',uri=True,timeout=5) as db:
        db.execute('PRAGMA query_only=ON'); db.execute('BEGIN')
        result=db.execute("""SELECT event_id,json_extract(payload_json,'$.event_kind'),
          json_extract(payload_json,'$.source'),json_extract(payload_json,'$.usage'),
          json_extract(payload_json,'$.event_id'),json_extract(payload_json,'$.device_id'),
          state,attempt_count FROM outbox ORDER BY event_id LIMIT 501""").fetchall()
        diagnostics=db.execute('SELECT count(*) FROM local_diagnostics').fetchone()[0]
        db.rollback()
    out=[]
    for eid,kind,source,raw,payload_id,dev,state,attempts in result:
        need(eid==payload_id and dev==device,'local_identity_mismatch')
        out.append({'id':tag(key,'event',canonical_uuid(eid)),'kind':kind,'source':source,
                    'usage':json.loads(raw) if raw is not None else None,'state':state,'attempts':attempts})
    rows(out)
    spool=data/'emergency-spool'
    no_reparse(spool,exists=spool.exists())
    spool_count=len(list(spool.iterdir())) if spool.is_dir() else 0
    return sorted(out,key=lambda r:r['id']),spool_count,diagnostics+int((data/'capture-warning.json').exists())


def sql_rows(args, env, key,device):
    need(re.fullmatch(r'agentops_[a-z0-9_]{1,40}_test',args.database) is not None,'test_database_name')
    need(re.fullmatch(r'[a-zA-Z0-9_]{1,63}',args.pg_user) is not None,'test_database_user')
    psql=shutil.which('psql.exe',path=env.get('PATH'))
    need(psql is not None,'local_psql_required')
    pg_env={**env,'PGSSLMODE':'disable','PGGSSENCMODE':'disable','PGCONNECT_TIMEOUT':'5',
            'PGPASSFILE':str(args.suite_root/'private'/'no-pgpass-file')}
    need(not Path(pg_env['PGPASSFILE']).exists(),'unexpected_pgpass')
    # Only dedicated synthetic password, if needed; never use DATABASE_URL or a real credential.
    if os.environ.get('AGENTOPS_NATIVE_TEST_PGPASSWORD'):
        pg_env['PGPASSWORD']=os.environ['AGENTOPS_NATIVE_TEST_PGPASSWORD']
    raw=run([psql,'-X','-w','-q','-A','-t','-v','ON_ERROR_STOP=1','-h','127.0.0.1',
             '-p',str(args.pg_port),'-U',args.pg_user,'-d',args.database,'-c',SQL],pg_env)
    obj=load_output(raw)
    need(obj['loopback'] is True and obj['readonly'] is True and obj['database']==args.database,'sql_boundary')
    out=[]
    for row in obj['rows']:
        need(row.pop('device')==device and row.pop('columns_match') is True and row.pop('test_price') is True,'sql_scope_or_projection')
        row['id']=tag(key,'event',canonical_uuid(row['id'])); out.append(row)
    rows(out,True)
    return sorted(out,key=lambda r:r['id'])


def observation(path):
    obj = strict_load(path)
    validate_observation(obj)
    return obj


def operator(path):
    obj=strict_load(path); shape(obj,OP_KEYS)
    need(all(boolean(v) for v in obj.values()),'operator_flag')
    return obj


def plan(args, env, private, exe, receiver, home):
    with tempfile.TemporaryDirectory(dir=private,prefix='plan-') as temp:
        hp=Path(temp)/'candidate.json'; sp=Path(temp)/'task.xml'
        run([exe,'hooks','plan',home/'hooks.json',receiver,hp],env,cwd=args.repo)
        run([exe,'scheduler','plan',exe,sp],env,cwd=args.repo)
        h=load_output(read_small(hp,65536))['hooks']; cmd=f'"{receiver}" codex'
        ok=all(sum(handler.get('command')==cmd for group in h[e] for handler in group['hooks'])==1 for e in HOOK_EVENTS)
        root=read_scheduler_xml(sp); ns={'t':'http://schemas.microsoft.com/windows/2004/02/mit/task'}
        command=root.findtext('t:Actions/t:Exec/t:Command',namespaces=ns)
        arguments=root.findtext('t:Actions/t:Exec/t:Arguments',namespaces=ns)
        need(ok and command and arguments,'candidate_plan_invalid')
        return command,arguments


def finish_cleanup(case, statepath, state, *, checkpoint):
    evidence = state['evidence']
    verify_case(evidence)
    raw = (json.dumps(evidence, sort_keys=True, ensure_ascii=True, indent=2)+'\n').encode('ascii')
    outputs = ((case/'evidence.json', raw),
               (case/'evidence.sha256', (hashlib.sha256(raw).hexdigest()+'\n').encode('ascii')))
    missing = []
    for path, data in outputs:
        no_reparse(path, exists=path.exists())
        if path.exists():
            need(read_small(path) == data, 'export_content_conflict')
        else:
            missing.append((path, data))
    if checkpoint:
        save_json(statepath, state)
    for path, data in missing:
        atomic(path, data)


def collect(args):
    need(os.name=='nt' and args.confirm_isolated,'windows_isolation_required')
    args.repo=no_reparse(args.repo); args.suite_root=no_reparse(args.suite_root)
    need(not args.suite_root.is_relative_to(args.repo) and not args.repo.is_relative_to(args.suite_root),'outside_checkout_required')
    case=no_reparse(args.suite_root/f'{args.surface}-{args.recovery}')
    private=no_reparse(case/'private'); shared=no_reparse(args.suite_root/'private')
    data=no_reparse(case/'data'); home=no_reparse(case/'codex-home'); project=no_reparse(case/'project')
    for d in (case,private,shared,data,home,project): need(d.is_dir(),'isolated_directory_required')
    keypath=shared/'suite.key'; statepath=private/'state.json'; lock=private/'collector.lock'
    config=data/'config.json'; db=data/'events.db'
    safe_paths=[args.suite_root,case,private,shared,data,home,project,config,db]
    for p in (keypath,statepath,case/'evidence.json',case/'evidence.sha256',home/'hooks.json',home/'config.toml',home/'.agentops-hooks.json'):
        no_reparse(p,exists=p.exists())
        if p.exists(): safe_paths.append(p)
    for p in (args.observation,args.operator_review):
        if p:
            p=no_reparse(p); need(p.is_relative_to(case),'input_outside_case'); safe_paths.append(p)
    env=safe_env(); env.update(AGENTOPS_DATA_DIR=str(data),CODEX_HOME=str(home),PYTHONUTF8='1')
    git=shutil.which('git.exe',path=env.get('PATH')); need(git is not None,'git_required')
    need(run([git,'rev-parse','HEAD'],env,cwd=args.repo).decode().strip()==HEAD,'wrong_head')
    run([git,'diff','--quiet','--no-ext-diff','--no-textconv','HEAD','--'],env,cwd=args.repo)
    exe=no_reparse(args.repo/'.venv/Scripts/agentops.exe'); receiver=no_reparse(args.repo/'.venv/Scripts/agentops-capture.exe')
    python=no_reparse(args.repo/'.venv/Scripts/python.exe')
    package=run([python,'-c','import importlib.util; print(next(iter(importlib.util.find_spec("agentops").submodule_search_locations)))'],env,cwd=args.repo).decode('utf-8').strip()
    need(Path(package).resolve()==(args.repo/'src/agentops').resolve(),'editable_pinned_package_required')
    args.codex_exe=no_reparse(args.codex_exe)
    need(args.codex_exe.is_file() and args.codex_exe.suffix.lower()=='.exe','codex_binary_required')
    if args.surface=='vscode':
        need(args.code_exe is not None and args.extension_manifest is not None,'vscode_binary_and_manifest_required')
        args.code_exe=no_reparse(args.code_exe); args.extension_manifest=no_reparse(args.extension_manifest)
        need(args.code_exe.is_file() and args.code_exe.suffix.lower()=='.exe','vscode_binary_required')
        ext=load_output(read_small(args.extension_manifest,1_000_000)); need(ext.get('publisher')=='openai' and ext.get('name')=='chatgpt' and version(ext.get('version')),'vscode_extension_identity')
        vs=ext['version']
    else:
        need(args.code_exe is None and args.extension_manifest is None,'unexpected_vscode_input'); vs=None
    # First inspect ACLs before storing anything or invoking the local API/SQL tools.
    # Task name is derived from the isolated settings only; never exported.
    settings=load_output(read_small(config,65536)); shape(settings,'device_id api_url environment')
    device=canonical_uuid(settings['device_id']); u=urlsplit(settings['api_url'])
    need(settings['environment']=='test' and u.scheme=='http' and u.netloc==f'127.0.0.1:{u.port}' and u.port and u.path in ('','/') and not u.query and not u.fragment,'test_loopback_only')
    task='agent-ops-sync-'+device
    # Observer refuses broad ACLs, ambiguous task names and foreign ownership.
    initial=observer(args,env,safe_paths,task)
    if not keypath.exists():
        try:
            with keypath.open('xb') as f: f.write(os.urandom(32)); f.flush(); os.fsync(f.fileno())
        except FileExistsError: pass
    key=read_small(keypath,32); need(len(key)==32,'suite_key')
    try:
        with lock.open('x',encoding='ascii') as f: f.write('collector active\n')
    except FileExistsError: raise Invalid('collector_lock_exists') from None
    try:
        probe=load_output(run([exe,'hooks','probe',args.codex_exe],env,cwd=args.repo))
        cli=probe['version'].removeprefix('codex-cli '); need(version(cli),'codex_version')
        host=initial['vscode_host_version']; need(version(host) if vs else host is None,'vscode_host_version')
        case_id=tag(key,'device',device)
        boundary=tag(key,'boundary',str(args.repo)+'\0'+str(case)+'\0'+args.database+'\0'+str(args.pg_port)+'\0'+args.pg_user+'\0'+str(args.codex_exe)+'\0'+str(args.code_exe)+'\0'+str(args.extension_manifest)+'\0'+initial['owner'])
        config_hash=file_tag(key,config)
        fingerprints={p:file_tag(key,home/p) for p in ('hooks.json','config.toml','.agentops-hooks.json')}
        if args.phase=='plan':
            need(not statepath.exists(),'case_already_started')
            command,arguments=plan(args,env,private,exe,receiver,home)
            # Do not persist raw command/path: regenerate expected plan in subsequent phases
            # from a separate empty candidate for comparison against the original plan.
            plan_hash=tag(key,'task-plan',command+'\0'+arguments)
            state={'started':int(time.time()),'boundary':boundary,'config_hash':config_hash,
                   'plan_hash':plan_hash,'fingerprints':fingerprints,'evidence':{
                       'schema':1,'head':HEAD,'origin':'windows_observation','case_id':case_id,
                       'surface':args.surface,'recovery':args.recovery,'cli_version':cli,
                       'vscode_version':vs,'vscode_host_version':host,'plan_ok':True,'cleanup_ok':False,
                       'operator':{},'observations':[],'snapshots':[]}}
        else:
            state=strict_load(statepath)
            need(state['boundary']==boundary and state['config_hash']==config_hash,'case_boundary_changed')
            # Reuse scheduler plan only. Hook candidate may now contain active rehearsal hooks.
            with tempfile.TemporaryDirectory(dir=private,prefix='plan-') as temp:
                sp=Path(temp)/'task.xml'; run([exe,'scheduler','plan',exe,sp],env,cwd=args.repo)
                root=read_scheduler_xml(sp); ns={'t':'http://schemas.microsoft.com/windows/2004/02/mit/task'}
                command=root.findtext('t:Actions/t:Exec/t:Command',namespaces=ns)
                arguments=root.findtext('t:Actions/t:Exec/t:Arguments',namespaces=ns)
            need(tag(key,'task-plan',command+'\0'+arguments)==state['plan_hash'],'task_plan_drift')
        evidence=state['evidence']; ss=evidence['snapshots']
        need((cli,vs,host,case_id)==(evidence['cli_version'],evidence['vscode_version'],evidence['vscode_host_version'],evidence['case_id']),'identity_or_version_drift')
        if args.phase == 'cleanup' and len(ss) == len(PHASES):
            need(args.observation is None and args.operator_review is not None,'operator_review_required')
            need(operator(args.operator_review) == evidence['operator'],'operator_review_changed')
            finish_cleanup(case, statepath, state, checkpoint=False)
            print('COLLECTED cleanup; not a native attestation')
            return
        need(len(ss)<len(PHASES) and args.phase==PHASES[len(ss)],'phase_order')
        since=state['started']+ss[-1]['tick'] if ss else None
        observed=observer(args,env,safe_paths,task,command,arguments,since)
        status=load_output(run([exe,'scheduler','status'],env,cwd=args.repo))
        need(status.get('task')==task and observed['task_present']==(status['status']!='not_installed'),'scheduler_status_disagrees')
        need(status['status'] in ('not_installed','Ready','Running','Disabled','Queued','Unknown'),'scheduler_status')
        if args.phase in ('plan','cleanup'):
            need(status['status']=='not_installed','task_should_be_absent')
        else:
            need(observed['task_matches'] is True,'task_does_not_match_plan')
        local,spool,diagnostics=local_rows(data,key,device)
        sql=sql_rows(args,env,key,device)
        tick=int(time.time())-state['started']; last=observed['task_run']
        need(tick>=0 and (not ss or tick>ss[-1]['tick']),'clock_or_phase_order')
        snap={'phase':args.phase,'tick':tick,'boot':tag(key,'boot',observed['boot']),
              'logon':tag(key,'logon',observed['logon']),'task_state':status['status'],
              'task_matches':observed['task_matches'],'task_run':last-state['started'] if last is not None and last>=state['started'] else None,
              'task_ok':observed['task_ok'],'history_ok':observed['history_ok'],
              'spool':spool,'diagnostics':diagnostics,'local':local,'sql':sql}
        if args.phase in ('plan','baseline'):
            need(not local and not sql and not spool and not diagnostics,'nonempty_baseline')
        if args.phase in ('committed_unacked','recovered','settled'):
            # Avoid a partial cross-database snapshot while the task is still active.
            # On not-ready, leave the last successful phase unchanged.
            need(status['status']=='Ready' and observed['task_ok'] is True and observed['history_ok'] is True
                 and snap['task_run'] is not None and ss[-1]['tick']<snap['task_run']<=tick,'wait_for_scheduled_completion')
            previous={r['id']:r for r in ss[-1]['local']}; current={r['id']:r for r in local}
            central={r['id']:r for r in sql}
            need(set(previous)==set(current)==set(central) and all(stable(r,central[k]) for k,r in current.items()),'wait_for_matching_sql')
            if args.phase=='committed_unacked':
                need(all(r['state'] in ('pending','inflight') and r['attempts']>previous[k]['attempts'] for k,r in current.items()),'wait_for_commit_without_ack')
            else:
                need(all(r['state']=='acked' for r in current.values()),'wait_for_queue_drain')
                if args.phase=='recovered':
                    need(all(r['attempts']>previous[k]['attempts'] for k,r in current.items()),'wait_for_same_id_retry')
        if args.phase in ('attempt1','attempt2'):
            need(args.observation is not None and args.operator_review is None,'attempt_observation_required')
            need(not sql,'sql_before_recovery')
            candidate = observation(args.observation)
            prior = {r['id']: r for r in ss[-1]['local']}
            current = {r['id']: r for r in local}
            need(len(current)==len(local),'duplicate_event')
            match_attempt(prior, current, candidate)
            evidence['observations'].append(candidate)
        else: need(args.observation is None,'unexpected_observation')
        if args.phase=='cleanup':
            need(args.operator_review is not None,'operator_review_required')
            evidence['operator']=operator(args.operator_review)
            evidence['cleanup_ok']=fingerprints==state['fingerprints']
        else: need(args.operator_review is None,'unexpected_operator_review')
        ss.append(snap)
        if args.phase=='cleanup':
            try:
                finish_cleanup(case, statepath, state, checkpoint=True)
            except Invalid as exc:
                save_json(case/'blocked.json',{'origin':'windows_observation','status':'BLOCKED','code':str(exc),'surface':args.surface,'recovery':args.recovery})
                raise
        else:
            save_json(statepath, state)
        print('COLLECTED '+args.phase+'; not a native attestation')
    finally:
        lock.unlink(missing_ok=True)


def main():
    p=argparse.ArgumentParser()
    for k in ('repo','suite-root','codex-exe'): p.add_argument('--'+k,type=Path,required=True)
    for k in ('code-exe','extension-manifest','observation','operator-review'): p.add_argument('--'+k,type=Path)
    p.add_argument('--surface',choices=SURFACES,required=True); p.add_argument('--recovery',choices=RECOVERY,required=True)
    p.add_argument('--phase',choices=PHASES,required=True); p.add_argument('--database',required=True); p.add_argument('--pg-user',required=True)
    p.add_argument('--pg-port',type=int,required=True); p.add_argument('--confirm-isolated',action='store_true')
    a=p.parse_args()
    try:
        need(1<=a.pg_port<=65535,'invalid_port'); collect(a); return 0
    except Invalid as exc:
        print('BLOCKED: '+str(exc),file=sys.stderr); return 1
    except (ValueError,OSError,KeyError,TypeError,IndexError,AttributeError,sqlite3.Error,subprocess.SubprocessError,RecursionError):
        print('BLOCKED: local evidence collection failed; no raw diagnostics exported',file=sys.stderr); return 1

if __name__=='__main__': sys.exit(main())
