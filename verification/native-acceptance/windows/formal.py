"""Bounded exhaustive gate/transport verification, not an OS or implementation proof."""
from collections import deque
from itertools import product

from fixture import make_case
from verify import Invalid, verify_case, SURFACES, RECOVERY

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


def main():
    st,edges,goals=check_model()
    defects=('early_ack','restart_loses_id','double_sql')
    assert all(check_model(d) is None for d in defects)
    vectors,accepted=gate_check()
    print(f'{st} protocol states, {edges} transitions, {goals} drained terminal states; {len(defects)} model negative controls rejected')
    print(f'{vectors} gate vectors across CLI/VS Code x reboot/logon; {accepted} accepted fixture baselines; {vectors-accepted} rejected')

if __name__=='__main__': main()
