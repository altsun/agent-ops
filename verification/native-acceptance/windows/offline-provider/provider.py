"""One-shot loopback Responses/SSE provider. Never forwards or calls a model."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
import sys

from common import (MODEL, USAGE, MAX_BODY, MODES, SURFACES, RECOVERY, PHASES,
                    binding, init, load, originator, record, sha, unique, write)


def events(response_id):
    item = dict(type='message', id='msg_' + response_id, role='assistant',
                status='completed', content=[dict(type='output_text', text='OK', annotations=[])])
    usage = dict(input_tokens=USAGE['input_tokens'], output_tokens=USAGE['output_tokens'],
                 total_tokens=USAGE['total_tokens'],
                 input_tokens_details=dict(cached_tokens=USAGE['cached_input_tokens'],
                                          cache_write_tokens=USAGE['cache_write_input_tokens']),
                 output_tokens_details=dict(reasoning_tokens=USAGE['reasoning_output_tokens']))
    response = dict(id=response_id, object='response', status='completed', model=MODEL,
                    output=[item], usage=usage, end_turn=True)
    return [dict(type='response.created', response=dict(id=response_id, object='response',
                                                         status='in_progress', model=MODEL, output=[])),
            dict(type='response.output_item.added', output_index=0,
                 item={**item, 'status': 'in_progress', 'content': []}),
            dict(type='response.output_text.delta', item_id=item['id'], output_index=0,
                 content_index=0, delta='OK'),
            dict(type='response.output_item.done', output_index=0, item=item),
            dict(type='response.completed', response=response)]


def sse(response_id):
    return ''.join('event: '+e['type']+'\ndata: '+json.dumps(e)+'\n\n'
                   for e in events(response_id)).encode('ascii')


FORBIDDEN_HEADERS = ('Authorization', 'Proxy-Authorization', 'Transfer-Encoding')
HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")


def admitted_content_length(headers, *, discovery):
    """Return a safe body length or None; never retain or expose raw headers."""
    if headers.defects or any(headers.get_all(name) is not None for name in FORBIDDEN_HEADERS):
        return None
    for name, value in headers.raw_items():
        if (not HEADER_NAME.fullmatch(name)
                or any((ord(ch) < 32 and ch != '\t') or ord(ch) == 127 for ch in value)):
            return None
    lengths = headers.get_all('Content-Length')
    if discovery:
        return 0 if lengths in (None, ['0']) else None
    if lengths is None or len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,10}', lengths[0]):
        return None
    size = int(lengths[0])
    return size if 0 < size <= MAX_BODY else None


def make_server(directory):
    b = binding(load(directory / 'binding.json'))
    # Never reopen an attempt. A crash or restart must use a fresh directory/ID.
    write(directory / 'provider-started.json', b)

    class Handler(BaseHTTPRequestHandler):
        timeout = 10
        def log_message(self, *_args):
            pass

        def handle_one_request(self):
            # The standard-library parser/dispatcher may reject a request
            # without entering do_*. Observe its outcome, not its raw bytes.
            self.raw_requestline = b''
            self._classified = False
            try:
                super().handle_one_request()
            finally:
                if self.raw_requestline and not self._classified:
                    ordinal = self.next_ordinal()
                    record(directory, 'provider', dict(
                        binding=b, ordinal=ordinal, originator=None,
                        request_id=sha('req_'+unique()), response_id=None,
                        status=400, completed=False, usage=None,
                    ))

        def next_ordinal(self):
            self._classified = True
            self.server.request_count += 1
            return self.server.request_count

        def reply(self, status, body, content_type, request_id=None):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Connection', 'close')
            if request_id:
                self.send_header('x-request-id', request_id)
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()

        def do_GET(self):
            # Only a completed, body-free, credential-free discovery reply is
            # exempt from the model-attempt counter.
            if self.path == '/v1/models' and admitted_content_length(self.headers, discovery=True) == 0:
                self.reply(200, json.dumps(dict(object='list', data=[dict(id=MODEL,
                           object='model', created=0, owned_by='synthetic')])).encode(), 'application/json')
                self._classified = True
            else:
                self.rejected()

        def rejected(self):
            self.observe(False)

        def do_POST(self):
            self.observe(self.path == '/v1/responses')

        def do_CONNECT(self):
            self.rejected()

        def do_PUT(self):
            self.rejected()

        def do_DELETE(self):
            self.rejected()

        do_PATCH = do_HEAD = do_OPTIONS = do_DELETE

        def observe(self, valid_path):
            # Account for dispatched model or rejected requests exactly once.
            ordinal = self.next_ordinal()
            request_id, response_id = 'req_'+unique(), 'resp_'+unique()
            originators = self.headers.get_all('originator', [])
            who = originator(originators[0] if len(originators) == 1 else None)
            status = 400
            flushed = False
            try:
                if valid_path and self.command == 'POST':
                    size = admitted_content_length(self.headers, discovery=False)
                    # Only one well-formed, unambiguous, credential-free body.
                    if size is not None:
                        raw = self.rfile.read(size)
                        body = json.loads(raw) if len(raw) == size else None
                        if (type(body) is dict and body.get('model') == MODEL
                                and body.get('stream') is True and ordinal == 1
                                and who == b['surface']):
                            status = 200
                payload = sse(response_id) if status == 200 else b'{"error":{"message":"offline probe rejected"}}'
                self.reply(status, payload, 'text/event-stream' if status == 200 else 'application/json', request_id)
                flushed = True
            except (OSError, ValueError, TypeError):
                pass
            finally:
                record(directory, 'provider', dict(binding=b, ordinal=ordinal, originator=who,
                       request_id=sha(request_id), response_id=sha(response_id) if status == 200 else None,
                       status=status, completed=(status == 200 and flushed),
                       usage=USAGE if status == 200 and flushed else None))

    server = HTTPServer(('127.0.0.1', 0), Handler)
    server.request_count = 0
    return server


def config(port):
    return f'''model = "{MODEL}"
model_provider = "ao_offline"
approval_policy = "never"
sandbox_mode = "read-only"
check_for_update_on_startup = false
cli_auth_credentials_store = "file"
[analytics]
enabled = false
[features]
hooks = true
[model_providers.ao_offline]
name = "Agent Ops disposable loopback"
base_url = "http://127.0.0.1:{port}/v1"
wire_api = "responses"
requires_openai_auth = false
supports_websockets = false
request_max_retries = 0
stream_max_retries = 0
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--case-id', required=True)
    p.add_argument('--surface', choices=SURFACES, required=True)
    p.add_argument('--recovery', choices=RECOVERY, required=True)
    p.add_argument('--phase', choices=PHASES, required=True)
    p.add_argument('--mode', choices=MODES, default='fixture')
    a = p.parse_args()
    init(a.directory, case_id=a.case_id, surface=a.surface, recovery=a.recovery, phase=a.phase, mode=a.mode)
    with make_server(a.directory) as server:
        # Print a config candidate only. Never write into CODEX_HOME.
        print(config(server.server_port), flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    write(a.directory / 'provider-stopped.json', dict(binding=binding(load(a.directory / 'binding.json')),
                                                        request_count=server.request_count))
    return 0


if __name__ == '__main__':
    sys.exit(main())
