"""Exercise actual exporters with synthetic network/DB inputs, never a real provider."""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
STAMP = '2026-12-12T00:00:00Z'
RACE = b'SYNTHETIC_EXISTING_FILE'

# Mock only the unavailable repo imports in a partial Linux source checkout.
# This mode is NEVER accepted as native or real event-schema verification.
def fixture_imports():
    for name, fields in {
        'contract': {'validate_event': lambda event: None, 'validator': None},
        'report_response': {'ReportUnavailable': RuntimeError, 'report_json': None},
        'settings': {'data_root': None, 'load_settings': None, 'token': None},
    }.items():
        module = types.ModuleType('agentops.' + name)
        module.__dict__.update(fields)
        sys.modules[module.__name__] = module


def inspect_acl(path, ps):
    if ps:
        run = subprocess.run([ps, '-NoProfile', '-NonInteractive', '-File',
                              str(Path(__file__).with_name('assert-acl.ps1')),
                              str(path)], capture_output=True, text=True, timeout=30)
        assert run.returncode == 0 and run.stdout.strip() == 'ACL_OK', 'ACL oracle failed'
    else:
        assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0


def python_case(root, scenario, event, ps):
    from agentops.management import export_events
    output = root / 'events.jsonl'
    calls = 0
    observed = 0
    reached = False
    def report(endpoint, params):
        nonlocal calls, observed, reached
        calls += 1
        assert endpoint == '/v1/events/export'
        staged, = root.glob('*.tmp')
        inspect_acl(staged, ps)
        observed += 1
        assert not output.exists()
        if calls == 1:
            return {'events': [event], 'as_of': STAMP, 'next_cursor': 'second'}
        assert params['cursor'] == 'second' and params['as_of'] == STAMP
        if scenario == 'failure':
            reached = True
            raise RuntimeError('synthetic failure')
        if scenario == 'race':
            output.write_bytes(RACE)
        return {'events': [], 'as_of': STAMP, 'next_cursor': None}
    with patch('agentops.management.read_report', report):
        try:
            result = export_events(output, STAMP, STAMP)
        except (OSError, RuntimeError, ValueError):
            assert scenario != 'success', 'unexpected Python export failure'
        else:
            assert scenario == 'success', 'failed Python export succeeded'
            inspect_acl(output, ps)
            raw = output.read_bytes()
            assert json.loads(raw) == event
            assert result == {'events': 1, 'sha256': hashlib.sha256(raw).hexdigest(),
                              'as_of': STAMP}
    assert calls == observed == 2 and not list(root.glob('*.tmp'))
    if scenario == 'race':
        assert output.read_bytes() == RACE
    if scenario == 'failure':
        assert reached and not output.exists()


PG = r"""
import {appendFile,readdir,stat,writeFile} from 'node:fs/promises';
import {dirname,join} from 'node:path';
import {execFileSync} from 'node:child_process';
const output=process.argv[2], scenario=process.env.FIXTURE_SCENARIO;
const receipt = mark => appendFile(process.env.FIXTURE_RECEIPTS, mark+'\n');
async function inspect(){
 await receipt('acl-start');
 const root=dirname(output), names=(await readdir(root)).filter(n=>n.endsWith('.tmp'));
 if(names.length!==1)throw Error('stage missing');
 const staged=join(root,names[0]);
 if(process.platform==='win32'){
   const result=execFileSync(process.env.FIXTURE_PS,['-NoProfile','-NonInteractive','-File',process.env.FIXTURE_ACL,staged],{encoding:'utf8'});
   if(result.trim()!=='ACL_OK') throw Error('ACL check failed');
 }else if((await stat(staged)).mode&0o077)throw Error('public stage');
 await receipt('acl-ok');
}
export default {Pool:class{
 async connect(){
  await inspect();
  if(scenario==='connect-failure'){await receipt('connect-failure');throw Error('synthetic connect failure');}
  let fetched=false;
  return {async query(sql){
   await inspect();
   if(sql.startsWith('FETCH')&&!fetched){fetched=true;return {rowCount:1,rows:[{row:'{"value":"SYNTHETIC_METADATA"}'}]};}
   if(sql==='CLOSE backup_rows'&&scenario==='failure'){await receipt('failure');throw Error('synthetic failure');}
   if(sql==='COMMIT'&&scenario==='race'){await writeFile(output,'SYNTHETIC_EXISTING_FILE',{flag:'wx'});await receipt('race');}
   return {rowCount:0,rows:[]};
  },release(){}};
 }
 async end(){}
}};
"""


def node_case(root, scenario, node, ps, output=None):
    scripts = root / 'scripts'
    helper = root / 'src/agentops'
    stub = root / 'node_modules/pg'
    for p in (scripts, helper, stub):
        p.mkdir(parents=True)
    shutil.copyfile(ROOT / 'scripts/backup.ts', scripts / 'backup.mts')
    shutil.copyfile(ROOT / 'src/agentops/windows_private_export.py',
                    helper / 'windows_private_export.py')
    (stub / 'package.json').write_text('{"type":"module","main":"index.js"}')
    (stub / 'index.js').write_text(PG)
    output = output or root / 'db.jsonl'
    env = {k: os.environ[k] for k in ('PATH', 'SystemRoot', 'WINDIR', 'TEMP', 'TMP')
           if k in os.environ}
    receipts = root / 'fixture-receipts.txt'
    env.update(FIXTURE_RECEIPTS=str(receipts), DATABASE_URL='synthetic:never-connect', FIXTURE_SCENARIO=scenario,
               AGENTOPS_WINDOWS_PYTHON=sys.executable,
               FIXTURE_PS=ps or '', FIXTURE_ACL=str(Path(__file__).with_name('assert-acl.ps1')))
    run = subprocess.run([node, '--experimental-strip-types', str(scripts / 'backup.mts'),
                          str(output)], env=env, capture_output=True, text=True, timeout=180)
    assert not list(output.parent.glob('*.tmp')), 'stage left after ordinary failure'
    assert 'SYNTHETIC_METADATA' not in run.stdout + run.stderr
    marks = receipts.read_text(encoding='ascii').splitlines() if receipts.exists() else []
    assert_receipts(scenario, marks)
    if scenario == 'success':
        assert run.returncode == 0, 'Node success failed'
        inspect_acl(output, ps)
        raw = output.read_bytes()
        assert json.loads(raw)['row'] == {'value': 'SYNTHETIC_METADATA'}
        assert json.loads(run.stdout)['sha256'] == hashlib.sha256(raw).hexdigest()
    else:
        assert run.returncode != 0, 'Node failure succeeded'
        if scenario == 'race':
            assert output.read_bytes() == RACE
        elif scenario == 'existing':
            assert output.read_bytes() == RACE
        else:
            assert not output.exists()


def assert_receipts(scenario, marks):
    if scenario in ('unsafe', 'existing'):
        assert marks == [], 'report source reached before destination rejection'
        return
    observed = 0
    reached = False
    i = 0
    while i < len(marks):
        if marks[i:i + 2] == ['acl-start', 'acl-ok']:
            observed += 1
            i += 2
        elif scenario != 'success' and marks[i] == scenario and observed and not reached:
            reached = True
            i += 1
        else:
            raise AssertionError('missing, failed or unordered ACL observation')
    assert observed and reached == (scenario != 'success'), 'scenario milestone not witnessed'


def native_extra(root, ps):
    from agentops.windows_private_export import WindowsPrivateExport
    from agentops.management import export_events
    for name in ('unsafe', 'unsafe-ancestor/child', 'junction'):
        output = root / name / 'reject.jsonl'
        with patch('agentops.management.read_report', side_effect=AssertionError('read before ACL')):
            try:
                export_events(output, STAMP, STAMP)
            except (OSError, ValueError):
                pass
            else:
                raise AssertionError('unsafe/reparse accepted')
        assert not output.exists()
    sentinel = root / 'sentinel.txt'
    sentinel.write_bytes(RACE)
    link = root / 'existing.jsonl'
    os.link(sentinel, link)
    try:
        with WindowsPrivateExport(link):
            raise AssertionError('existing hard link was accepted for staging')
    except FileExistsError:
        pass
    assert link.read_bytes() == sentinel.read_bytes() == RACE
    # Independent negative control: a normal inherited file must not pass.
    public = root / 'unsafe' / 'inherited.jsonl'
    public.write_bytes(b'{}\n')
    bad = subprocess.run([ps, '-NoProfile', '-NonInteractive', '-File',
                          str(Path(__file__).with_name('assert-acl.ps1')), str(public)],
                         capture_output=True, timeout=30)
    assert bad.returncode != 0 and b'ACL_OK' not in bad.stdout
    # Attempt to introduce a second link while the stage is still empty.
    extra = root / 'alias.jsonl'
    alias_output = root / 'alias-destination.jsonl'
    with WindowsPrivateExport(alias_output) as stage:
        temporary, = root.glob('*.tmp')
        try:
            os.link(temporary, extra)
        except OSError:
            print('NATIVE_FILESYSTEM: OS refused live staging hard link')
        else:
            try:
                stage.publish()
            except OSError:
                pass
            else:
                raise AssertionError('multiple staging links accepted')
            print('NATIVE_FILESYSTEM: multiple staging links rejected by publisher')
    assert not alias_output.exists()
    if extra.exists():
        assert extra.read_bytes() == b''
        extra.unlink()
    # No commit and malformed/trailing control frames cannot publish.
    helper = ROOT / 'src/agentops/windows_private_export.py'
    for i, data in enumerate((b'D{"synthetic":true}\n', b'C\nD{}\n', b'BAD\n')):
        out = root / f'abort-{i}.jsonl'
        result = subprocess.run([sys.executable, '-I', '-S', str(helper), str(out)],
                                input=data, capture_output=True, timeout=30)
        assert result.returncode != 0 and not out.exists()
    # Verify the exact DACL at READY, before any data are sent through the pipe.
    out = root / 'pipe.jsonl'
    proc = subprocess.Popen([sys.executable, '-I', '-S', str(helper), str(out)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        assert proc.stdout.readline().strip() == b'READY'
        stage, = root.glob('*.tmp')
        inspect_acl(stage, ps)
        stdout, _ = proc.communicate(b'D{"synthetic":true}\nC\n', timeout=30)
        assert proc.returncode == 0 and stdout.strip() == b'OK'
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    inspect_acl(out, ps)
    assert out.read_bytes() == b'{"synthetic":true}\n'
    assert not list(root.glob('*.tmp'))
    print('NATIVE_FILESYSTEM: unsafe directory, junction, existing hard link, three protocol aborts, READY ACL checked')


def run(root, node, ps, fixture_only):
    if fixture_only:
        fixture_imports()
        event = {'event_id': 'synthetic-fixture-only', 'synthetic': True}
    else:
        fixture = json.loads((ROOT / 'tests/fixtures/event.json').read_text(encoding='utf-8'))
        assert fixture['synthetic'] is True
        event = fixture['event']
    for scenario in ('success', 'failure', 'race'):
        path = root / ('python-' + scenario)
        path.mkdir()
        python_case(path, scenario, event, ps)
    for scenario in ('success', 'connect-failure', 'failure', 'race'):
        path = root / ('node-' + scenario)
        path.mkdir()
        node_case(path, scenario, node, ps)
    if ps:
        native_extra(root, ps)
        for name in ('unsafe', 'unsafe-ancestor/child', 'junction'):
            path = root / ('node-' + name.replace('/', '-'))
            path.mkdir()
            node_case(path, 'unsafe', node, ps, root / name / 'node-reject.jsonl')
        path = root / 'node-existing'
        path.mkdir()
        node_case(path, 'existing', node, ps, root / 'existing.jsonl')
    print(('NATIVE_FILESYSTEM_SYNTHETIC_PASS' if ps else 'POSIX_FIXTURE_ONLY_PASS') +
          ': 3 Python and 4 Node core scenarios')


if __name__ == '__main__':
    if len(sys.argv) == 5 and sys.argv[1] == '--native' and os.name == 'nt':
        run(Path(sys.argv[2]), sys.argv[3], sys.argv[4], False)
    elif sys.argv[1:] == ['--posix-fixture'] and os.name == 'posix':
        with tempfile.TemporaryDirectory() as tmp:
            run(Path(tmp), 'node', None, True)
    else:
        raise SystemExit('Choose Windows --native via run.ps1 or --posix-fixture on POSIX')
