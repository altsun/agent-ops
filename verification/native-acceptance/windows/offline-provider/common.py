"""Sanitized, bounded evidence primitives. No network or production configuration."""
import hashlib
import json
import os
import re
import uuid
from pathlib import Path

MODEL = 'agentops-offline-model'
USAGE = dict(input_tokens=12000, cached_input_tokens=8000,
             output_tokens=2500, reasoning_output_tokens=1000,
             cache_write_input_tokens=0, total_tokens=14500)
FIELDS = tuple(USAGE)
HEX = re.compile(r'[0-9a-f]{64}\Z')
MODES = ('fixture', 'operator_observation')
SURFACES = ('cli', 'vscode')
RECOVERY = ('reboot', 'logon')
PHASES = ('attempt1', 'attempt2')
MAX_BODY = 4_000_000

class Blocked(ValueError):
    pass


def need(ok, code):
    if not ok:
        raise Blocked(code)


def shape(value, keys):
    need(type(value) is dict and set(value) == set(keys), 'schema')


def digest(x):
    return type(x) is str and HEX.fullmatch(x) is not None


def sha(x):
    return hashlib.sha256(x.encode('ascii')).hexdigest()


def unique():
    return sha(uuid.uuid4().hex)


def load(path):
    path = Path(path)
    need(path.is_file() and path.stat().st_size <= MAX_BODY, 'missing_or_large_evidence')
    def pairs(items):
        obj = {}
        for k, v in items:
            need(k not in obj, 'duplicate_key')
            obj[k] = v
        return obj
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(Blocked('nonfinite')))


def write(path, value):
    # Exclusive write: duplicate callbacks cannot overwrite earlier evidence.
    with Path(path).open('x', encoding='ascii') as f:
        json.dump(value, f, sort_keys=True, ensure_ascii=True, allow_nan=False)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())


def binding(b):
    shape(b, ('schema', 'mode', 'case_id', 'surface', 'recovery', 'phase', 'attempt_id'))
    need(type(b['schema']) is int and b['schema'] == 1 and b['mode'] in MODES, 'mode')
    need(digest(b['case_id']) and digest(b['attempt_id']), 'binding_id')
    need(b['surface'] in SURFACES and b['recovery'] in RECOVERY and b['phase'] in PHASES, 'binding_case')
    return b


def init(directory, *, case_id, surface, recovery, phase, mode):
    b = binding(dict(schema=1, mode=mode, case_id=case_id, surface=surface,
                     recovery=recovery, phase=phase, attempt_id=unique()))
    directory.mkdir(parents=False, exist_ok=False, mode=0o700)
    write(directory / 'binding.json', b)
    return b


def validate_usage(u):
    shape(u, FIELDS)
    need(all(type(x) is int and 0 <= x <= 2**53-1 for x in u.values()), 'usage_type')
    need(u['cached_input_tokens'] + u['cache_write_input_tokens'] <= u['input_tokens'], 'cache_subset')
    need(u['reasoning_output_tokens'] <= u['output_tokens'], 'reasoning_subset')
    need(u['total_tokens'] == u['input_tokens'] + u['output_tokens'], 'usage_total')
    return u


def canonical_usage(u):
    return dict(semantics='attempt_delta', quality='reported',
                **{k: v for k, v in validate_usage(u).items() if k != 'total_tokens'})


def record(directory, prefix, row):
    write(directory / (prefix + '-' + unique() + '.json'), row)


def originator(value):
    # Exact known originator values only; do not infer IDE from an executable path.
    return {'codex_cli_rs': 'cli', 'codex_vscode': 'vscode'}.get(value, 'unknown')
