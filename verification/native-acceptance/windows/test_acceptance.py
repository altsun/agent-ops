"""Portable fixture regression; uses real SQLite but no Windows or PostgreSQL."""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from collect import atomic, finish_cleanup, local_rows, observation, save_json, sql_rows, tag
from fixture import make_case, suite, write_case
from formal import check_model, gate_check
from verify import Invalid, verify_case, verify_suite, strict_load


class AcceptanceTests(unittest.TestCase):
    def test_cleanup_checkpoint_and_partial_export_recovery(self):
        for failed_write in (0, 1, 2, 3):
            with self.subTest(failed_write=failed_write), tempfile.TemporaryDirectory() as tmp:
                case=Path(tmp); statepath=case/'state.json'
                evidence=make_case('cli','logon')
                state={'evidence':evidence}
                statepath.write_text('old checkpoint',encoding='ascii')
                evidence['operator']['cleanup_reviewed']=False
                with self.assertRaises(Invalid):
                    finish_cleanup(case,statepath,state,checkpoint=True)
                self.assertEqual(statepath.read_text(),'old checkpoint')
                self.assertFalse((case/'evidence.json').exists())
                evidence['operator']['cleanup_reviewed']=True
                writes=[]
                def fail_once(path,data):
                    writes.append(path.name)
                    if len(writes)==failed_write:
                        raise OSError('synthetic interrupted write')
                    atomic(path,data)
                with patch('collect.atomic',side_effect=fail_once):
                    if failed_write:
                        with self.assertRaises(OSError):
                            finish_cleanup(case,statepath,state,checkpoint=True)
                    else:
                        finish_cleanup(case,statepath,state,checkpoint=True)
                checkpointed=statepath.read_text()!='old checkpoint'
                self.assertEqual(checkpointed,failed_write!=1)
                finish_cleanup(case,statepath,state,checkpoint=not checkpointed)
                self.assertEqual(strict_load(case/'evidence.json'),evidence)
                raw=(case/'evidence.json').read_bytes()
                self.assertEqual((case/'evidence.sha256').read_text(),hashlib.sha256(raw).hexdigest()+'\n')
                with patch('collect.atomic') as write:
                    finish_cleanup(case,statepath,state,checkpoint=False)
                    write.assert_not_called()
                (case/'evidence.json').write_bytes(b'conflicting file')
                with self.assertRaisesRegex(Invalid,'export_content_conflict'):
                    finish_cleanup(case,statepath,state,checkpoint=False)
                self.assertEqual((case/'evidence.json').read_bytes(),b'conflicting file')

    def test_attempt_correction_and_no_early_ack(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'attempt.json'
            save_json(path, strict_load(Path(__file__).with_name('attempt.template.json')))
            with self.assertRaisesRegex(Invalid,'attempt_not_independent'):
                observation(path)
            case=make_case('cli','reboot')
            row=case['observations'][0]
            save_json(path,row)
            self.assertEqual(observation(path),row)
        for phase in (2,3):
            case=make_case('cli','reboot')
            case['snapshots'][phase]['local'][1]['state']='acked'
            with self.assertRaisesRegex(Invalid,'ack_before_recovery'):
                verify_case(case)

    def test_fixture_suite(self):
        result=verify_suite(suite()); self.assertEqual(result['status'],'FIXTURE_PASS_NOT_NATIVE')
        self.assertFalse(result['native_attested']); self.assertEqual(len(result['cases']),4)

    def test_model(self):
        self.assertIsNotNone(check_model())
        for defect in ('early_ack','restart_loses_id','double_sql'):
            self.assertIsNone(check_model(defect))

    def test_negative_controls(self):
        mutations=(
            ('fixture relabel',lambda c:c.update(origin='windows_observation')),
            ('wrong head',lambda c:c.update(head='0'*40)),
            ('missing vs host',lambda c:c.update(vscode_host_version=None)),
            ('missing phase',lambda c:c['snapshots'].pop(2)),
            ('phase reorder',lambda c:c['snapshots'][1].update(phase='cleanup')),
            ('duplicated receiver',lambda c:c['observations'][0].update(project_receivers=1)),
            ('duplicate callback',lambda c:c['observations'][0].update(receiver_invocations=2)),
            ('missing scope review',lambda c:c['observations'][0].update(effective_review_complete=False)),
            ('not independent',lambda c:c['observations'][0].update(independent_attempt_trace=False)),
            ('missing usage',lambda c:c['observations'][0].update(expected_usage=None)),
            ('wrong subset',lambda c:c['observations'][0]['expected_usage'].update(cached_input_tokens=12001)),
            ('wrong semantics',lambda c:c['observations'][0]['expected_usage'].update(semantics='cumulative')),
            ('raw path',lambda c:c['snapshots'][2]['local'][0].update(cwd=r'C:\Users\PRIVATE\thử')),
            ('nested raw prompt',lambda c:c['observations'][0]['expected_usage'].update(prompt='PRIVATE')),
            ('extra receiver event',lambda c:c['snapshots'][2]['local'].append({**c['snapshots'][2]['local'][1],'id':'a'*64})),
            ('same ID collision',lambda c:c['snapshots'][4]['local'].append(c['snapshots'][4]['local'][1])),
            ('ID change',lambda c:c['snapshots'][5]['local'][0].update(id='b'*64)),
            ('old logon',lambda c:c['snapshots'][5].update(logon=c['snapshots'][4]['logon'])),
            ('old boot',lambda c:c['snapshots'][5].update(boot=c['snapshots'][4]['boot'])),
            ('premature SQL',lambda c:c['snapshots'][5].update(sql=c['snapshots'][6]['sql'])),
            ('premature ACK',lambda c:c['snapshots'][6]['local'][0].update(state='acked')),
            ('missing commit',lambda c:c['snapshots'][6]['sql'].pop()),
            ('no retry',lambda c:c['snapshots'][7]['local'][0].update(attempts=2)),
            ('SQL duplicate',lambda c:c['snapshots'][7]['sql'][0].update(copies=2)),
            ('SQL cost revision',lambda c:c['snapshots'][7]['sql'][0].update(revisions=2)),
            ('SQL usage drift',lambda c:c['snapshots'][7]['sql'][1]['usage'].update(input_tokens=12001)),
            ('SQL amount drift',lambda c:c['snapshots'][7]['sql'][1].update(amount='0.0592')),
            ('invented zero',lambda c:c['snapshots'][7]['sql'][2].update(amount='0')),
            ('no scheduler history',lambda c:c['snapshots'][7].update(history_ok=False)),
            ('stale task',lambda c:c['snapshots'][8].update(task_run=c['snapshots'][7]['task_run'])),
            ('manual sync',lambda c:c['operator'].update(no_manual_sync=False)),
            ('cleanup not confirmed',lambda c:c.update(cleanup_ok=False)),
            ('capture error',lambda c:c['snapshots'][4].update(diagnostics=1)),
            ('spool not drained',lambda c:c['snapshots'][4].update(spool=1)),
        )
        for label,fn in mutations:
            with self.subTest(label=label):
                c=make_case('vscode','reboot'); fn(c)
                with self.assertRaises(Invalid): verify_case(c)
        print(f'{len(mutations)} targeted verifier negative controls rejected')

    def test_suite_scope(self):
        for cs in (suite()[:3],[*suite()[:3],suite()[0]]):
            with self.assertRaises(Invalid): verify_suite(cs)
        cs=suite(); cs[0]['origin']='windows_observation'; cs[0]['cli_version']='1.2.3'
        with self.assertRaises(Invalid): verify_suite(cs)
        cs=suite(); cs[1]['case_id']=cs[0]['case_id']
        with self.assertRaises(Invalid): verify_suite(cs)

    def test_checksum_and_duplicate_json_key(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); paths=[]
            for i,c in enumerate(suite()):
                p=root/f'{i}.json'; write_case(p,c); paths.append(p)
            cmd=[sys.executable,str(Path(__file__).with_name('verify.py')),*map(str,paths)]
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            with paths[0].open('ab') as f: f.write(b' ')
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,1)
            p=root/'dup.json'; p.write_text('{"origin":"fixture","origin":"windows_observation"}')
            with self.assertRaises(Invalid): strict_load(p)

    def test_real_sqlite_privacy_projection(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); device=str(uuid.uuid4()); eid=str(uuid.uuid4()); key=b'k'*32
            e={'event_id':eid,'device_id':device,'event_kind':'model.request.finished',
               'source':'codex_native_hook','usage':make_case()['observations'][0]['expected_usage'],
               'native_session_id':'PRIVATE_SESSION','prompt':'PRIVATE_PROMPT',
               'cwd':r'C:\Users\thử\private','api_key':'PRIVATE_CREDENTIAL'}
            with sqlite3.connect(root/'events.db') as db:
                db.execute('CREATE TABLE outbox(event_id TEXT,payload_json TEXT,state TEXT,attempt_count INT)')
                db.execute('CREATE TABLE local_diagnostics(code TEXT)')
                db.execute('INSERT INTO outbox VALUES(?,?,?,?)',(eid,json.dumps(e),'pending',1))
            before=(root/'events.db').read_bytes()
            out,spool,diag=local_rows(root,key,device)
            self.assertEqual((spool,diag),(0,0)); self.assertEqual(out[0]['id'],tag(key,'event',eid))
            data=json.dumps(out,ensure_ascii=False)
            for marker in ('PRIVATE','thử',eid,device,'cwd','api_key','native_session_id'):
                self.assertNotIn(marker,data)
            self.assertEqual(before,(root/'events.db').read_bytes())
            with self.assertRaises(Invalid): local_rows(root,key,str(uuid.uuid4()))

    def test_sql_projection_and_boundary_mock(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); (root/'private').mkdir(); dev=str(uuid.uuid4()); eid=str(uuid.uuid4())
            r={'id':eid,'device':dev,'kind':'model.request.finished','source':'codex_native_hook',
               'usage':make_case()['observations'][0]['expected_usage'],'copies':1,'revisions':1,
               'cost_status':'priced','amount':'0.029600000000','columns_match':True,'test_price':True}
            a=SimpleNamespace(database='agentops_fixture_test',pg_user='synthetic_user',pg_port=5432,suite_root=root)
            obj={'loopback':True,'readonly':True,'database':a.database,'rows':[r]}
            with patch('collect.shutil.which',return_value='psql.exe'),patch('collect.run',return_value=json.dumps(obj).encode()) as run,patch.dict(os.environ,{},clear=True):
                out=sql_rows(a,{},b'k'*32,dev); self.assertEqual(out[0]['id'],tag(b'k'*32,'event',eid))
                argv=run.call_args.args[0]; self.assertIn('127.0.0.1',argv); self.assertIn('READ ONLY',argv[-1])
                self.assertNotIn(dev,json.dumps(out)); self.assertNotIn(eid,json.dumps(out))
                for bad in ('loopback','readonly'):
                    with patch('collect.run',return_value=json.dumps({**obj,bad:False}).encode()):
                        with self.assertRaises(Invalid): sql_rows(a,{},b'k'*32,dev)
                a.database='production'; run.reset_mock()
                with self.assertRaises(Invalid): sql_rows(a,{},b'k'*32,dev)
                run.assert_not_called()


if __name__=='__main__': unittest.main(verbosity=2)
