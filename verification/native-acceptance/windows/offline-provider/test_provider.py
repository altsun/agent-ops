"""Portable tests: actual loopback HTTP, synthetic callback input, no native claims."""
from copy import deepcopy
from email.errors import MessageDefect
from email.message import Message
import http.client
from http.server import BaseHTTPRequestHandler
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from common import MODEL, USAGE, binding, init, load, sha, write, Blocked
from provider import admitted_content_length, make_server, config
from receiver import capture, isolated_boundary
from gate import REVIEW_KEYS, SCOPES, read_attempt, reviewed_observation, verify_join


def request(port, method='POST', path='/v1/responses', who='codex_cli_rs',
            model=MODEL, auth=None):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    headers = {'originator': who, 'Content-Type': 'application/json'}
    if auth is not None:
        headers['Authorization'] = auth
    body = json.dumps({'model': model, 'stream': True, 'input': 'PRIVATE_PROMPT'})
    if method == 'GET':
        body = None
    try:
        conn.request(method, path, body=body, headers=headers)
        r = conn.getresponse()
        return r.status, r.read()
    finally:
        conn.close()


def raw_callback(usage=USAGE, status='completed'):
    return json.dumps(dict(hook_event_name='PostModelRequest', model=MODEL,
                           status=status, token_usage=usage, cwd='PRIVATE_PATH',
                           session_id='PRIVATE_SESSION', prompt='PRIVATE_PROMPT')).encode()


def run_server(d, calls):
    with make_server(d) as s:
        t = threading.Thread(target=s.serve_forever, kwargs={'poll_interval': .01})
        t.start()
        try:
            answers = [request(s.server_port, **k) for k in calls]
        finally:
            s.shutdown()
            t.join()
    write(d / 'provider-stopped.json', dict(binding=load(d/'binding.json'), request_count=s.request_count))
    return answers


def dispatch_accounting_fixture(server, outcomes, *, omit_undispatched=False):
    """Drive the handler boundary with synthetic parser outcomes, not wire data."""
    handler = object.__new__(server.RequestHandlerClass)
    handler.server = server
    replies = []
    for outcome in outcomes:
        def synthetic_parse(instance):
            if outcome == 'idle':
                return
            instance.raw_requestline = b'PRIVATE_SYNTHETIC_LINE'
            if outcome == 'undispatched':
                # Negative control: emulate losing an unclassified request.
                if omit_undispatched:
                    instance._classified = True
                return
            instance.headers = Message()
            if outcome in ('discovery', 'defective_discovery'):
                instance.path = '/v1/models'
                if outcome == 'defective_discovery':
                    instance.headers.defects.append(MessageDefect())
                instance.do_GET()
            elif outcome == 'refused':
                instance.rejected()
            elif outcome == 'failed_discovery':
                instance.path = '/v1/models'
                instance.do_GET()
            elif outcome in ('responses', 'defective_responses', 'ambiguous_responses'):
                instance.path = '/v1/responses'
                instance.command = 'POST'
                instance.headers['originator'] = 'codex_cli_rs'
                raw = json.dumps(dict(model=MODEL, stream=True)).encode()
                instance.headers['Content-Length'] = str(len(raw))
                instance.rfile = io.BytesIO(raw)
                if outcome == 'defective_responses':
                    instance.headers.defects.append(MessageDefect())
                if outcome == 'ambiguous_responses':
                    instance.headers['Authorization'] = ''
                    instance.headers['authorization'] = ''
                instance.do_POST()
            else:
                raise AssertionError(outcome)

        def reply(code, *_args):
            if outcome == 'failed_discovery':
                raise BrokenPipeError
            replies.append(code)
        handler.reply = reply
        with patch.object(BaseHTTPRequestHandler, 'handle_one_request', synthetic_parse):
            try:
                handler.handle_one_request()
            except BrokenPipeError:
                assert outcome == 'failed_discovery'
    return replies


def make_attempt(root, surface='cli', recovery='reboot', phase='attempt1', *,
                 mode='fixture', calls=None, callbacks=None, forward_code=0):
    d = root / (surface+'-'+recovery+'-'+phase)
    b = init(d, case_id=sha(surface+'-'+recovery), surface=surface, recovery=recovery,
             phase=phase, mode=mode)
    who = 'codex_cli_rs' if surface == 'cli' else 'codex_vscode'
    answers = run_server(d, [{'who': who}] if calls is None else calls)
    forwarded = []
    def forward(data):
        forwarded.append(data)
        return forward_code
    for raw in [raw_callback()] if callbacks is None else callbacks:
        capture(d, raw, forward)
    write(d/'review.json', dict(binding=b, **dict.fromkeys(REVIEW_KEYS, True),
                              **dict(zip(SCOPES, (0, 1, 0, 0))), cost_status='unpriced'))
    return d, answers, forwarded


def edit(path, update):
    obj = load(path)
    update(obj)
    path.unlink()
    write(path, obj)


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def make(self, **kw):
        return make_attempt(self.root, **kw)

    def test_receiver_refuses_production_boundary(self):
        case=self.root/'case'
        for name in ('data','codex-home','private/attempt'):
            (case/name).mkdir(parents=True)
        config_path=case/'data/config.json'
        write(config_path, {'environment':'test','api_url':'http://127.0.0.1:8765'})
        env={'AGENTOPS_DATA_DIR':str(case/'data'),'CODEX_HOME':str(case/'codex-home')}
        d=case/'private/attempt'
        self.assertTrue(isolated_boundary(d,env))
        self.assertFalse(isolated_boundary(d,{}))
        self.assertFalse(isolated_boundary(d,{**env,'CODEX_HOME':str(case)}))
        edit(config_path,lambda r:r.update(environment='production'))
        self.assertFalse(isolated_boundary(d,env))
        edit(config_path,lambda r:r.update(environment='test',api_url='https://example.invalid'))
        self.assertFalse(isolated_boundary(d,env))
        edit(config_path,lambda r:r.update(api_url='http://127.0.0.1:8765@evil.invalid:8765'))
        self.assertFalse(isolated_boundary(d,env))

    def test_wire_and_privacy(self):
        d, answers, forwarded = self.make()
        self.assertEqual(answers[0][0], 200)
        events = [json.loads(s[6:]) for s in answers[0][1].decode().splitlines() if s.startswith('data: ')]
        self.assertEqual(events[-1]['type'], 'response.completed')
        u = events[-1]['response']['usage']
        self.assertEqual(u['total_tokens'], 14500)
        self.assertEqual(u['input_tokens_details'], {'cached_tokens':8000, 'cache_write_tokens':0})
        self.assertEqual(u['output_tokens_details'], {'reasoning_tokens':1000})
        self.assertEqual(forwarded, [raw_callback()])
        self.assertEqual(reviewed_observation(d, fixture=True)[3]['expected_usage']['input_tokens'], 12000)
        for p in d.glob('*.json'):
            self.assertNotIn('PRIVATE_', p.read_text())
        self.assertIn('http://127.0.0.1:1234/v1', config(1234))
        self.assertNotIn('api.openai.com', config(1234))

    def test_vscode_origin_is_separate(self):
        d, _, _ = self.make(surface='vscode')
        self.assertEqual(read_attempt(d, fixture=True)[1]['originator'], 'vscode')

    def test_fixture_cannot_use_native_gate(self):
        d, _, _ = self.make()
        with self.assertRaises(Blocked):
            read_attempt(d)

    def test_duplicate_requests(self):
        d, answers, _ = self.make(calls=[{},{}])
        self.assertEqual([a[0] for a in answers], [200,400])
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_bodiless_discovery_is_not_a_model_attempt(self):
        d, answers, _ = self.make(calls=[
            {'method':'GET','path':'/v1/models'}, {},
            {'method':'GET','path':'/v1/models'},
        ])
        self.assertEqual([a[0] for a in answers], [200,200,200])
        self.assertEqual(load(d/'provider-stopped.json')['request_count'], 1)
        read_attempt(d, fixture=True)

    def test_discovery_with_authorization_is_counted(self):
        d, answers, _ = self.make(calls=[
            {'method':'GET','path':'/v1/models','auth':'Bearer PRIVATE_SYNTHETIC_TOKEN'}, {},
        ])
        self.assertEqual([a[0] for a in answers], [400,400])
        self.assertEqual(load(d/'provider-stopped.json')['request_count'], 2)
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)
        for p in d.glob('*.json'):
            self.assertNotIn('PRIVATE_SYNTHETIC_TOKEN', p.read_text())

    def test_unclassified_parser_result_blocks_later_model_request(self):
        d = self.root / 'unclassified'
        b = init(d, case_id=sha('unclassified'), surface='cli', recovery='reboot',
                 phase='attempt1', mode='fixture')
        with make_server(d) as server:
            self.assertEqual(dispatch_accounting_fixture(
                server, ['idle','undispatched','responses']), [400])
            write(d/'provider-stopped.json', dict(binding=b, request_count=server.request_count))
        records = [load(p) for p in d.glob('provider-*.json') if p.name not in
                   ('provider-started.json','provider-stopped.json')]
        self.assertEqual(sorted(r['ordinal'] for r in records), [1,2])
        first = next(r for r in records if r['ordinal'] == 1)
        self.assertEqual((first['completed'], first['originator'], first['usage']), (False,None,None))
        for p in d.glob('*.json'):
            self.assertNotIn('PRIVATE_SYNTHETIC_LINE', p.read_text())
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_pure_header_policy(self):
        for discovery in (True, False):
            with self.subTest(discovery=discovery):
                headers = Message()
                if not discovery:
                    headers['Content-Length'] = '32'
                self.assertEqual(admitted_content_length(headers, discovery=discovery),
                                 0 if discovery else 32)

                for name in ('Authorization', 'Proxy-Authorization', 'Transfer-Encoding'):
                    with self.subTest(name=name):
                        invalid = deepcopy(headers)
                        invalid[name] = ''
                        invalid[name.lower()] = ''
                        self.assertIsNone(admitted_content_length(invalid, discovery=discovery))

                for field, value in (('X-Bad', 'value\twith\x01control'),
                                     ('X-Folded', 'a\r\n b')):
                    invalid = deepcopy(headers)
                    invalid[field] = value
                    self.assertIsNone(admitted_content_length(invalid, discovery=discovery))

                invalid = deepcopy(headers)
                invalid.defects.append(MessageDefect())
                self.assertIsNone(admitted_content_length(invalid, discovery=discovery))

    def test_wrong_origin(self):
        d, a, _ = self.make(calls=[{'who':'codex_vscode'}])
        self.assertEqual(a[0][0],400)
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_wrong_model(self):
        d, a, _ = self.make(calls=[{'model':'other'}])
        self.assertEqual(a[0][0],400)
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_unknown_endpoint(self):
        d, a, _ = self.make(calls=[{'path':'/v1/chat/completions'}])
        self.assertEqual(a[0][0],400)
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_real_auth_rejected(self):
        d, a, _ = self.make(calls=[{'auth':'Bearer PRIVATE_TOKEN'}])
        self.assertEqual(a[0][0],400)
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)
        self.assertNotIn('PRIVATE_TOKEN', ''.join(p.read_text() for p in d.glob('*.json')))

    def test_duplicate_callbacks(self):
        d, _, sent = self.make(callbacks=[raw_callback(),raw_callback()])
        self.assertEqual(len(sent),2)
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_no_callback(self):
        d, _, _ = self.make(callbacks=[])
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_null_usage(self):
        d, _, sent = self.make(callbacks=[raw_callback(None)])
        self.assertEqual(sent,[raw_callback(None)])
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_missing_counter(self):
        u = {k:v for k,v in USAGE.items() if k != 'cache_write_input_tokens'}
        d, _, _ = self.make(callbacks=[raw_callback(u)])
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_mismatched_usage(self):
        d, _, _ = self.make(callbacks=[raw_callback({**USAGE,'input_tokens':12001,'total_tokens':14501})])
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_failed_receiver(self):
        d, _, sent = self.make(forward_code=2)
        self.assertEqual(sent,[raw_callback()])
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_unclosed_window(self):
        d, _, _ = self.make()
        (d/'provider-stopped.json').unlink()
        with self.assertRaises((Blocked,OSError)): read_attempt(d, fixture=True)

    def test_missing_review(self):
        d, _, _ = self.make()
        edit(d/'review.json', lambda r:r.update(actual_surface_observed=False))
        with self.assertRaises(Blocked): reviewed_observation(d, fixture=True)

    def test_duplicate_scope(self):
        d, _, _ = self.make()
        edit(d/'review.json', lambda r:r.update(project_receivers=1))
        with self.assertRaises(Blocked): reviewed_observation(d, fixture=True)

    def test_priced_synthetic(self):
        d, _, _ = self.make()
        edit(d/'review.json', lambda r:r.update(cost_status='priced'))
        with self.assertRaises(Blocked): reviewed_observation(d, fixture=True)

    def test_receiver_mismatch_binding(self):
        d, _, _ = self.make()
        p = next(d.glob('callback-finished-*.json'))
        edit(p, lambda r:r['binding'].update(phase='attempt2'))
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_crash_between_callback_start_and_finish(self):
        d, _, _ = self.make()
        next(d.glob('callback-finished-*.json')).unlink()
        with self.assertRaises(Blocked): read_attempt(d, fixture=True)

    def test_refuse_second_server(self):
        d, _, _ = self.make()
        with self.assertRaises(FileExistsError): make_server(d)

    def test_suite_join(self):
        cases, directories = [], []
        for s in ('cli','vscode'):
            for r in ('reboot','logon'):
                obs = []
                for phase in ('attempt1','attempt2'):
                    d, _, _ = make_attempt(self.root, s,r,phase)
                    directories.append(d)
                    b,_,_,o = reviewed_observation(d, fixture=True)
                    obs.append(o)
                cases.append(dict(case_id=b['case_id'],surface=s,recovery=r,
                                  origin='fixture',observations=obs))
        result = verify_join(cases, directories, fixture=True)
        self.assertEqual(result, dict(status='FIXTURE_PASS_NOT_NATIVE',cases=4,attempts=8,native_attested=False))
        for ds in (directories[:-1], directories[:-1]+[directories[0]]):
            with self.assertRaises(Blocked): verify_join(cases,ds,fixture=True)
        wrong = deepcopy(cases)
        wrong[0]['observations'][0]['expected_usage']['input_tokens']+=1
        with self.assertRaises(Blocked): verify_join(wrong,directories,fixture=True)
        with self.assertRaises(Blocked): verify_join(cases,directories)
        # Reuse an independent request identity across otherwise valid windows.
        p0 = next(p for p in directories[0].glob('provider-*.json') if 'started' not in p.name and 'stopped' not in p.name)
        p1 = next(p for p in directories[1].glob('provider-*.json') if 'started' not in p.name and 'stopped' not in p.name)
        edit(p1, lambda row:row.update(request_id=load(p0)['request_id']))
        with self.assertRaises(Blocked): verify_join(cases,directories,fixture=True)


if __name__ == '__main__': unittest.main(verbosity=2)
