"""Bounded exhaustive gate/transport verification, not an OS or implementation proof."""
from collections import deque
from itertools import product
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from unittest.mock import patch

from collect import atomic, finish_cleanup, observation as load_observation, save_json

from fixture import make_case
from verify import Invalid, verify_case, match_attempt, SURFACES, RECOVERY

# Independent gate fault dimensions, all combinations, not just happy paths.
FAULTS = (
    lambda c: c['observations'][0].update(user_receivers=2),
    lambda c: c['observations'][1].update(receiver_invocations=2),
    lambda c: c['operator'].update(independent_trace=False),
    lambda c: c['observations'][0].update(expected_usage=None),
    lambda c: c['snapshots'][5].update(logon=c['snapshots'][4]['logon']),
    lambda c: c['snapshots'][5]['local'][0].update(state='acked'),
    lambda c: c['snapshots'][6]['sql'][0].update(copies=2),
    lambda c: c['snapshots'][7]['local'][0].update(attempts=c['snapshots'][6]['local'][0]['attempts']),
    lambda c: c['snapshots'][8].update(history_ok=False),
    lambda c: c.update(cleanup_ok=False),
    lambda c: c['snapshots'][7]['local'][0].update(prompt='PRIVATE_FIXTURE_MARKER'),
    lambda c: c['operator'].update(no_manual_sync=False),
)


def gate_check():
    total=accepted=0
    for s,r in product(SURFACES,RECOVERY):
        for mask in product((False,True),repeat=len(FAULTS)):
            c=make_case(s,r)
            for bit,fn in zip(mask,FAULTS,strict=True):
                if bit: fn(c)
            try: verify_case(c); result=True
            except Invalid: result=False
            assert result==not_any(mask), (s,r,mask)
            total+=1; accepted+=result
    return total,accepted


def not_any(mask):
    return not any(mask)

# Explicit finite state model for two independently identified events. Phase:
# 0 offline, 1 after restart, 2 drop committed ACK, 3 normal, 4 settled.
# Per-ID tuple (durable, SQL copies, local ACK, attempts), attempts bounded to 3.
INITIAL=(0,((True,0,False,0),(True,0,False,0)))

def change(state,i,new):
    phase,items=state
    return phase,items[:i]+(new,)+items[i+1:]


def moves(state,defect=None):
    phase,items=state
    if phase==0:
        for i,(d,c,a,n) in enumerate(items):
            if n==0: yield change(state,i,(d,c,a,1))
            if defect=='early_ack': yield change(state,i,(d,c,True,n))
        if defect=='restart_loses_id': yield 1,((False,0,False,0),items[1])
        else: yield 1,items
    elif phase==1:
        yield 2,items
    elif phase==2:
        for i,(d,c,a,n) in enumerate(items):
            if c==0: yield change(state,i,(d,1,False,n+1))
        if all(c==1 for _,c,_,_ in items): yield 3,items
    elif phase==3:
        for i,(d,c,a,n) in enumerate(items):
            if not a: yield change(state,i,(d,c+1 if defect=='double_sql' else c,True,n+1))
        if all(a for _,_,a,_ in items): yield 4,items


def check_model(defect=None):
    seen={INITIAL}; queue=deque(seen); edges=0; reverse={}; goals=set()
    while queue:
        st=queue.popleft(); phase,items=st
        if any(not d or c not in (0,1) or (a and c!=1) or not 0<=n<=3 for d,c,a,n in items): return None
        if phase==4:
            if not all(c==1 and a and n>=2 for _,c,a,n in items): return None
            goals.add(st)
        for nxt in moves(st,defect):
            edges+=1; reverse.setdefault(nxt,set()).add(st)
            if nxt not in seen: seen.add(nxt); queue.append(nxt)
    reachable=set(goals); q=deque(goals)
    while q:
        for prev in reverse.get(q.popleft(),()):
            if prev not in reachable: reachable.add(prev); q.append(prev)
    assert goals and reachable==seen
    return len(seen),edges,len(goals)


def check_task_verdict():
    """Bind the bounded verdict model to the observation script's variables."""
    ps = Path(__file__).with_name('Observe-Windows.ps1').read_text(encoding='utf-8')

    def source_contract(source):
        reports = re.findall(r'task_matches=\[bool\]\$(\w+)', source)
        assert len(reports) == 1
        name = reports[0].casefold()
        assert name != 'matches'
        assert re.findall(rf'\${name}\s*=\s*([^\n;]+)', source, re.I) == [
            '$false', '($sid -eq $identity.User.Value) -and',
        ]
        assert not re.search(r'\$matches\s*=', source, re.I)

    source_contract(ps)
    try:
        source_contract(re.sub(r'\$taskMatches\b', '$Matches', ps, flags=re.I))
    except AssertionError:
        pass
    else:
        raise AssertionError('automatic variable alias survived')
    counterexamples = 0
    for xml_matches, history_active, regex_succeeds in product((False, True), repeat=3):
        found = history_active and regex_succeeds
        automatic = {'0': '0'} if found else xml_matches
        fixed = xml_matches
        assert fixed == xml_matches
        counterexamples += bool(automatic) != xml_matches
    assert counterexamples == 1
    print('8 task verdict states; automatic-variable alias rejected by source check and model')


def check_cleanup_prefixes():
    # Exhaust the modeled validity/write-failure choices, running the real
    # checkpoint and export function. No native process or real data is used.
    for valid, fail in product((False, True), range(4)):
        with TemporaryDirectory() as temp:
            case = Path(temp)
            checkpoint = case/'state.json'
            evidence = make_case('cli', 'logon')
            evidence['operator']['cleanup_reviewed'] = valid
            state = {'evidence': evidence}
            writes = 0
            def interrupted(path, data):
                nonlocal writes
                writes += 1
                if writes == fail:
                    raise OSError('modeled write failure')
                atomic(path, data)
            try:
                with patch('collect.atomic', side_effect=interrupted):
                    finish_cleanup(case, checkpoint, state, checkpoint=True)
            except Invalid:
                assert not valid and writes == 0
            except OSError:
                assert valid and fail != 0 and writes == fail
            artifacts = ('state.json', 'evidence.json', 'evidence.sha256')
            completed = 0 if not valid else fail-1 if fail else 3
            assert tuple((case/p).exists() for p in artifacts) == tuple(i < completed for i in range(3))
            if valid:
                finish_cleanup(case, checkpoint, state, checkpoint=completed == 0)
                assert all((case/p).exists() for p in artifacts)
    print('8 cleanup validity/write prefixes; invalid terminal and unsafe write ordering rejected')


def check_attempt_inputs():
    """Exercise actual capture validation and evidence verification."""
    obs_faults = (
        lambda o: o.update(independent_attempt_trace=False),
        lambda o: o.update(user_receivers=2),
        lambda o: o.update(receiver_invocations=0),
        lambda o: o.update(expected_usage=None),
    )
    vectors = 0
    for surface, recovery, phase, state in product(SURFACES, RECOVERY, (2,3), ('pending','inflight','acked')):
        case = make_case(surface,recovery)
        for r in case['snapshots'][phase]['local']:
            r['state'] = state
        try:
            verify_case(case)
            accepted = True
        except Invalid as exc:
            assert str(exc) == 'ack_before_recovery'
            accepted = False
        assert accepted == (state != 'acked')
        vectors += 1
    with TemporaryDirectory() as temp:
        path = Path(temp)/'input.json'
        for mask in product((False,True), repeat=len(obs_faults)):
            row = make_case('cli','reboot')['observations'][0]
            for bit, defect in zip(mask,obs_faults,strict=True):
                if bit: defect(row)
            save_json(path,row)
            try:
                assert load_observation(path) == row
                accepted = True
            except Invalid:
                accepted = False
            assert accepted == (not any(mask))
            vectors += 1
    print(f'{vectors} bounded attempt vectors: invalid input and premature ACK rejected')


def check_attempt_binding():
    vectors = 0
    for index, count, usage_matches, state in product((2,3), range(3), (False,True), ('pending','inflight','acked')):
        case = make_case('cli','reboot')
        past = {r['id']:r for r in case['snapshots'][index-1]['local']}
        now = {r['id']:r for r in case['snapshots'][index]['local']}
        candidate = case['observations'][index-2]
        event = next(r for k,r in now.items() if k not in past and r['kind']=='model.request.finished')
        event['state'] = state
        if not usage_matches:
            candidate['expected_usage'] = {**candidate['expected_usage'], 'input_tokens': candidate['expected_usage']['input_tokens'] + 1}
        if count == 0:
            del now[event['id']]
        if count == 2:
            now['e'*64] = {**event,'id':'e'*64}
        try:
            assert match_attempt(past, now, candidate) == event['id']
            ok = True
        except Invalid:
            ok = False
        assert ok == (count == 1 and usage_matches and state != 'acked'), (index, count, usage_matches, state, ok)
        vectors += 1
    print(f'{vectors} bounded attempt binding vectors: same validator at collection and final verification')


def main():
    check_attempt_binding()
    check_attempt_inputs()
    check_cleanup_prefixes()
    check_task_verdict()
    st,edges,goals=check_model()
    defects=('early_ack','restart_loses_id','double_sql')
    assert all(check_model(d) is None for d in defects)
    vectors,accepted=gate_check()
    print(f'{st} protocol states, {edges} transitions, {goals} drained terminal states; {len(defects)} model negative controls rejected')
    print(f'{vectors} gate vectors across CLI/VS Code x reboot/logon; {accepted} accepted fixture baselines; {vectors-accepted} rejected')

if __name__=='__main__': main()
