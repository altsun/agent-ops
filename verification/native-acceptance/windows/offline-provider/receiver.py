"""Optional acceptance-only wrapper around the single existing capture receiver.
No hook installation. Raw stdin goes to the receiver in memory, never to disk.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

from common import (MODEL, FIELDS, MAX_BODY, binding, load, unique, write, validate_usage,
                    Blocked)


def observe(raw):
    try:
        payload = json.loads(raw)
        if (type(payload) is not dict or payload.get('hook_event_name') != 'PostModelRequest'
                or payload.get('status') != 'completed' or payload.get('model') != MODEL):
            return False, None
        usage = payload.get('token_usage')
        if type(usage) is not dict:
            return False, None
        # Keep unknown counters unknown; do not invent zero for missing fields.
        return True, validate_usage({k: usage.get(k) for k in FIELDS})
    except (ValueError, TypeError, RecursionError):
        return False, None


def capture(directory, raw, forward):
    # Forward unchanged stdin once even if evidence is unavailable; acceptance
    # fails closed, but telemetry capture remains fail-open for the Codex turn.
    b = None
    try:
        b = binding(load(directory / 'binding.json'))
    except (OSError, ValueError, TypeError):
        pass
    invocation = unique()
    started = False
    if b is not None:
        try:
            write(directory / ('callback-started-'+invocation+'.json'), dict(binding=b, invocation=invocation))
            started = True
        except OSError:
            pass
    ok, usage = observe(raw)
    exit_ok = False
    try:
        exit_ok = forward(raw) == 0
    except (OSError, subprocess.SubprocessError):
        pass
    if started:
        try:
            write(directory / ('callback-finished-'+invocation+'.json'),
                  dict(binding=b, invocation=invocation, valid=ok, usage=usage, receiver_ok=exit_ok))
        except (OSError, ValueError):
            pass
    # The acceptance gate detects missing/invalid evidence. Never break Codex.
    return 0


def isolated_boundary(directory, env):
    """Reject accidental normal-home or production forwarding, before subprocess."""
    try:
        directory = directory.resolve(strict=True)
        case = directory.parent.parent
        if directory.parent.name != 'private':
            return False
        data = (case / 'data').resolve(strict=True)
        home = (case / 'codex-home').resolve(strict=True)
        if data.parent != case or home.parent != case:
            return False
        if (Path(env['AGENTOPS_DATA_DIR']).resolve(strict=True) != data or
                Path(env['CODEX_HOME']).resolve(strict=True) != home):
            return False
        settings = load(data / 'config.json')
        u = urlsplit(settings['api_url'])
        return (settings['environment'] == 'test' and u.scheme == 'http'
                and u.port is not None and u.netloc == f'127.0.0.1:{u.port}'
                and u.path in ('', '/') and not u.query and not u.fragment)
    except (KeyError, OSError, ValueError, TypeError):
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    p.add_argument('--receiver', required=True, type=Path)
    a = p.parse_args()
    # Only the approved existing receiver, not a shell command or arbitrary argv.
    if (not a.receiver.is_absolute() or not a.receiver.is_file()
            or a.receiver.name.lower() != 'agentops-capture.exe'):
        return 0
    if not isolated_boundary(a.directory, os.environ):
        return 0  # never forward into a normal or production capture environment
    raw = sys.stdin.buffer.read(MAX_BODY + 1)
    if len(raw) > MAX_BODY:
        return 0  # bounded test harness, not a production receiver
    def forward(data):
        return subprocess.run([str(a.receiver), 'codex'], input=data,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=20, check=False).returncode
    return capture(a.directory, raw, forward)


if __name__ == '__main__':
    sys.exit(main())
