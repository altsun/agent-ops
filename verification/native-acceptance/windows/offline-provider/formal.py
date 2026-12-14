"""Bounded explicit-state check and executable gate refinement checks.
No TLC dependency. This proves only the stated finite evidence model.
"""
from collections import deque
from dataclasses import dataclass, replace
from email.errors import MessageDefect
from email.message import Message
from itertools import product
from pathlib import Path
import tempfile

from common import Blocked, load, write
from gate import reviewed_observation, REVIEW_KEYS
from common import init, sha
from provider import admitted_content_length, make_server
from test_provider import dispatch_accounting_fixture, make_attempt, edit


@dataclass(frozen=True)
class State:
    requests: int = 0
    callbacks_started: int = 0
    callbacks_finished: int = 0
    sealed: bool = False
    reviewed: bool = False
    surface_matches: bool = False
    usage_matches: bool = False
    native_origin: bool = False
    bound: bool = False


def transitions(s):
    if not s.sealed and s.requests < 2:
        yield 'provider_request', replace(s, requests=s.requests+1)
    if s.callbacks_started < 2:
        yield 'receiver_start', replace(s, callbacks_started=s.callbacks_started+1)
    if s.callbacks_finished < s.callbacks_started:
        yield 'receiver_finish', replace(s, callbacks_finished=s.callbacks_finished+1)
    if not s.sealed:
        yield 'seal_provider', replace(s, sealed=True)
    for k in ('reviewed', 'surface_matches', 'usage_matches', 'native_origin', 'bound'):
        if not getattr(s, k):
            yield 'observe_'+k, replace(s, **{k:True})


def gates(s):
    return dict(request=s.requests==1, receiver=s.callbacks_started==s.callbacks_finished==1,
                sealed=s.sealed, review=s.reviewed, surface=s.surface_matches,
                usage=s.usage_matches, origin=s.native_origin, binding=s.bound)


def verdict(s, omit=None):
    return all(v for k,v in gates(s).items() if k != omit)


def invariant(s):
    # Independent formulation: accepted evidence has precisely one complete
    # model attempt from the selected native surface and no unknown gates.
    return (s.requests, s.callbacks_started, s.callbacks_finished)==(1,1,1) and (
        s.sealed and s.reviewed and s.surface_matches and s.usage_matches and s.native_origin and s.bound)


def model_check():
    initial = State()
    pending = deque([initial]); paths = {initial: ()}; edges = 0; accepted = 0
    negatives = {}
    while pending:
        s = pending.popleft()
        if verdict(s):
            assert invariant(s)
            accepted += 1
            # A late duplicate receiver invocation invalidates a prior consistent result.
            assert not verdict(replace(s, callbacks_started=2))
        assert verdict(s) == invariant(s)
        for omitted in gates(s):
            if verdict(s, omitted) and not invariant(s):
                negatives.setdefault(omitted, paths[s])
        for action, t in transitions(s):
            edges += 1
            if t not in paths:
                paths[t] = paths[s]+(action,)
                pending.append(t)
    assert accepted > 0 and set(negatives)==set(gates(initial))
    print(f'Finite model: {len(paths)} states, {edges} transitions, {accepted} accepting states')
    for omitted, path in sorted(negatives.items()):
        print('Negative control:', omitted, 'counterexample:', ' -> '.join(path) or 'initial')
    return len(paths), edges


def executable_gate_check():
    # A real HTTP fixture generates each independent trace once. Mutate the
    # sanitized files, not the production receiver. Exercise the actual gate.
    with tempfile.TemporaryDirectory() as tmp:
        d, _, _ = make_attempt(Path(tmp))
        provider = next(p for p in d.glob('provider-*.json') if p.name not in
                        ('provider-started.json','provider-stopped.json'))
        finished = next(d.glob('callback-finished-*.json'))
        review = d/'review.json'
        stop = d/'provider-stopped.json'
        originals = {p:load(p) for p in (provider, finished, review, stop)}
        # 10 independent boolean predicates in the concrete evidence schema.
        # Expected gate result is exactly all predicates true.
        count = accepted = rejected = 0
        for vector in product((False,True), repeat=10):
            for p,o in originals.items():
                p.unlink(); write(p,o)
            if not vector[0]: edit(provider,lambda r:r.update(status=400))
            if not vector[1]: edit(provider,lambda r:r.update(originator='vscode'))
            if not vector[2]: edit(provider,lambda r:r.update(completed=False))
            if not vector[3]: edit(finished,lambda r:r.update(valid=False))
            if not vector[4]: edit(finished,lambda r:r.update(receiver_ok=False))
            if not vector[5]: edit(finished,lambda r:r['binding'].update(phase='attempt2'))
            if not vector[6]: edit(finished,lambda r:r['usage'].update(output_tokens=1))
            if not vector[7]: edit(stop,lambda r:r.update(request_count=2))
            if not vector[8]: edit(review,lambda r:r.update(egress_blocked=False))
            if not vector[9]: edit(review,lambda r:r.update(project_receivers=1))
            try:
                reviewed_observation(d, fixture=True)
                result = True
            except Blocked:
                result = False
            assert result == all(vector), vector
            count+=1; accepted+=int(result); rejected+=int(not result)
        print(f'Executable gate: {count} vectors; {accepted} accepted, {rejected} rejected (fixtures only)')


def request_accounting_check():
    """Refine the bounded request-disposition model against the real handler."""
    dispositions = ('idle', 'discovery', 'undispatched', 'refused',
                    'failed_discovery', 'responses', 'defective_discovery',
                    'defective_responses', 'ambiguous_responses')

    def expected(sequence):
        counted = [item for item in sequence if item not in ('idle', 'discovery')]
        trace = [(i, i == 1 and item == 'responses') for i, item in enumerate(counted, 1)]
        return len(counted), trace

    def observe(root, sequence, *, omit_undispatched=False):
        d = root / 'attempt'
        init(d, case_id=sha('accounting'), surface='cli', recovery='reboot',
             phase='attempt1', mode='fixture')
        with make_server(d) as server:
            dispatch_accounting_fixture(server, sequence, omit_undispatched=omit_undispatched)
            records = [load(p) for p in d.glob('provider-*.json')
                       if p.name != 'provider-started.json']
            return server.request_count, sorted((r['ordinal'], r['completed']) for r in records)

    count = 0
    for length in range(4):
        for sequence in product(dispositions, repeat=length):
            with tempfile.TemporaryDirectory() as tmp:
                assert observe(Path(tmp), sequence) == expected(sequence), sequence
            count += 1
    witness = ('undispatched', 'responses')
    with tempfile.TemporaryDirectory() as tmp:
        assert observe(Path(tmp), witness, omit_undispatched=True) != expected(witness)
    print(f'Request accounting: {count} bounded traces; omitted-accounting control rejected')


def header_admission_check():
    """Cross-check finite parsed-header states against an independent policy."""
    lengths = {
        'absent': (), 'zero': ('0',), 'valid': ('32',), 'nondecimal': ('+1',),
        'duplicate': ('32', '32'), 'out_of_range': ('4000001',),
    }
    checked = 0
    negative_controls = set()
    for discovery, defect, auth, proxy_auth, encoding, length_kind in product(
        (False, True), (False, True), range(3), range(3), range(3), lengths,
    ):
        headers = Message()
        if defect:
            headers.defects.append(MessageDefect())
        for name, count in (('Authorization', auth), ('Proxy-Authorization', proxy_auth),
                            ('Transfer-Encoding', encoding)):
            for _ in range(count):
                headers[name] = ''
        for value in lengths[length_kind]:
            headers['Content-Length'] = value

        safe_length = (0 if length_kind in ('absent', 'zero') else None) if discovery else (
            32 if length_kind == 'valid' else None)
        expected = None if defect or auth + proxy_auth + encoding else safe_length
        actual = admitted_content_length(headers, discovery=discovery)
        assert actual == expected
        if not auth + proxy_auth + encoding and safe_length != expected:
            negative_controls.add('ignore_parser_defects')
        if not defect:
            # Suppressing presence checks for any one header family must allow
            # some otherwise valid finite case, including empty duplicates.
            for name, count, others in (
                ('ignore_authorization', auth, proxy_auth + encoding),
                ('ignore_proxy_authorization', proxy_auth, auth + encoding),
                ('ignore_transfer_encoding', encoding, auth + proxy_auth),
            ):
                if count == 2 and others == 0 and safe_length != expected:
                    negative_controls.add(name)
            if (auth + proxy_auth + encoding == 0 and not discovery
                    and length_kind == 'duplicate' and expected is None):
                negative_controls.add('accept_duplicate_length')
        checked += 1

    assert negative_controls == {
        'ignore_parser_defects', 'ignore_authorization', 'ignore_proxy_authorization',
        'ignore_transfer_encoding', 'accept_duplicate_length',
    }
    print(f'Header admission: {checked} finite vectors; {len(negative_controls)} weakened-gate controls rejected')


if __name__ == '__main__':
    model_check()
    executable_gate_check()
    request_accounting_check()
    header_admission_check()
