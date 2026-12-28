"""Normalize only fabricated, single-target/optional-decision receipt scenarios.

No provider API, telemetry envelope, persistence, routing or billing authority.
A receipt is a self-contained synthetic generation observation, not an invoice.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product, permutations


@dataclass(frozen=True)
class Observation:
    generation: str
    role: str
    provider: str
    model: str
    cost: int | None
    source: str


@dataclass(frozen=True)
class Result:
    state: str
    served: tuple[str, str] | None = None
    decision: tuple[str, str] | None = None
    total: int | None = None


# Only fixed synthetic identities. Never pass real provider/session/prompt data.
TARGET = ("fixture-provider", "fixture-served")
DECISION = ("fixture-router", "fixture-decision")
ALIAS = ("fixture-router", "fixture-auto")
HOLD = Result("HOLD")


def reconcile(observations: tuple[Observation, ...], *, synthetic: bool,
              decision_ran: bool | None, mutant: str = "") -> Result:
    """Merge exact generation observations; never infer cost from an outcome."""
    if synthetic is not True or type(decision_ran) not in (bool, type(None)):
        return HOLD
    seen: dict[str, Observation] = {}
    for o in observations:
        if o.generation not in ("fixture-target", "fixture-decision", "fixture-extra"):
            return HOLD
        if o.source not in ("response", "log") or o.role not in ("served", "decision"):
            return HOLD
        if o.cost is not None and (type(o.cost) is not int or not 0 <= o.cost <= 100):
            return HOLD
        pair = (o.provider, o.model)
        if pair != (TARGET if o.role == "served" else DECISION):
            if mutant != "alias_as_served" or pair != ALIAS or o.role != "served":
                return HOLD
        prior = seen.get(o.generation)
        if prior is not None:
            if (prior.role, prior.provider, prior.model) != (o.role, o.provider, o.model):
                return HOLD
            if prior.cost is not None and o.cost is not None and prior.cost != o.cost:
                if mutant != "ignore_conflict":
                    return HOLD
            # A later exact identity observation can fill a missing cost; it cannot
            # erase a previously observed cost or replace a conflicting amount.
            if prior.cost is not None:
                continue
        seen[o.generation] = o
    served = [o for o in seen.values() if o.role == "served"]
    decisions = [o for o in seen.values() if o.role == "decision"]
    if len(served) != 1 or len(decisions) > 1 or (decision_ran is False and decisions):
        return HOLD
    served_pair = (served[0].provider, served[0].model)
    decision_pair = (decisions[0].provider, decisions[0].model) if decisions else None
    if decision_ran is None or (decision_ran and not decisions):
        if mutant == "missing_decision_zero":
            return Result("KNOWN", served_pair, decision_pair, served[0].cost)
        return Result("UNKNOWN", served_pair, decision_pair)
    if any(o.cost is None for o in seen.values()):
        return Result("UNKNOWN", served_pair, decision_pair)
    total = sum(o.cost for o in seen.values())
    if mutant == "double_count":
        total = sum(o.cost or 0 for o in observations)
    if mutant == "drop_decision":
        total = served[0].cost
    return Result("KNOWN", served_pair, decision_pair, total)


def obs(role: str, cost: int | None, source: str = "response",
        generation: str | None = None) -> Observation:
    pair = TARGET if role == "served" else DECISION
    return Observation(generation or ("fixture-target" if role == "served" else "fixture-decision"),
                       role, *pair, cost, source)


# Independent oracle for valid single/duplicate record shapes: possible cost
# evidence is a set, with conflicting known values rejecting the entire result.
# Role presence and expected call fact are enumerated independently from source.
def oracle(records: tuple[Observation, ...], decision_ran: bool | None) -> Result:
    target_records = [o for o in records if o.role == "served"]
    decision_records = [o for o in records if o.role == "decision"]
    if not target_records or (decision_records and decision_ran is False):
        return HOLD
    target_values = {o.cost for o in target_records} - {None}
    decision_values = {o.cost for o in decision_records} - {None}
    if len(target_values)>1 or len(decision_values)>1:
        return HOLD
    dp = DECISION if decision_records else None
    if decision_ran is None or not target_values or (decision_ran and not decision_values):
        return Result("UNKNOWN",TARGET,dp)
    # False means independently established no decision ran; not inferred from
    # a missing record, pin outcome, or a metadata-only response.
    return Result("KNOWN",TARGET,dp,next(iter(target_values)) +
                  (next(iter(decision_values)) if decision_ran else 0))


def check_receipts() -> None:
    t=obs("served",5); d=obs("decision",2)
    late=obs("decision",None); log=obs("decision",2,"log")
    literals=[
        ((t,),False,Result("KNOWN",TARGET,None,5)),
        ((t,),True,Result("UNKNOWN",TARGET,None)),
        ((t,),None,Result("UNKNOWN",TARGET,None)),
        ((t,d),True,Result("KNOWN",TARGET,DECISION,7)),
        ((d,t,d),True,Result("KNOWN",TARGET,DECISION,7)),
        ((t,late),True,Result("UNKNOWN",TARGET,DECISION)),
        ((t,late,log),True,Result("KNOWN",TARGET,DECISION,7)),
        ((log,late,t),True,Result("KNOWN",TARGET,DECISION,7)),
        ((t,d),False,HOLD),
        ((t,d,obs("decision",3,"log")),True,HOLD),
        ((obs("served",None),d),True,Result("UNKNOWN",TARGET,DECISION)),
        ((d,),True,HOLD),
    ]
    for records,ran,want in literals:
        if reconcile(records,synthetic=True,decision_ran=ran)!=want or oracle(records,ran)!=want:
            raise AssertionError(("literal",records,ran,want))
    # Invalid raw or ambiguous receipt identities, role, cost, source, attempts.
    negatives=[
        ((Observation("fixture-target","served",*ALIAS,5,"response"),),False),
        ((Observation("not-a-fixture","served",*TARGET,5,"response"),),False),
        ((Observation("fixture-target","served",*TARGET,True,"response"),),False),
        ((Observation("fixture-target","served",*TARGET,-1,"response"),),False),
        ((Observation("fixture-target","served",*TARGET,101,"response"),),False),
        ((Observation("fixture-target","served",*TARGET,5,"unknown"),),False),
        ((t,obs("decision",2,generation="fixture-target")),True),
        ((t,obs("served",3,generation="fixture-extra")),False),
        ((t,d,obs("decision",2,generation="fixture-extra")),True),
    ]
    for records,ran in negatives:
        if reconcile(records,synthetic=True,decision_ran=ran)!=HOLD:
            raise AssertionError(("negative",records,ran))
    if reconcile((t,),synthetic=False,decision_ran=False)!=HOLD:
        raise AssertionError("non-synthetic envelope accepted")
    # Bounded complete cross-product of absent/unknown/known/duplicate/conflicting
    # observations for a single served and a single decision generation. Reordering
    # tests commutative replay. Independent oracle never sums duplicate records.
    def scenarios(role: str) -> list[tuple[Observation,...]]:
        vals=(None,0,2,5)
        result=[()]
        result.extend((obs(role,v,s),) for v,s in product(vals,("response","log")))
        result.extend((obs(role,a,"response"),obs(role,b,"log")) for a,b in product(vals,vals))
        return result
    counts={"HOLD":0,"UNKNOWN":0,"KNOWN":0}
    fp=fn=wrong=0
    killed={}
    mutants=("double_count","drop_decision","missing_decision_zero","ignore_conflict","alias_as_served")
    for ts,ds,ran in product(scenarios("served"),scenarios("decision"),(None,False,True)):
        for records in sorted(set(permutations(ts+ds)),key=repr):
            want=oracle(records,ran)
            got=reconcile(records,synthetic=True,decision_ran=ran)
            counts[want.state]+=1
            if got!=want:
                if want.state!="KNOWN" and got.state=="KNOWN":fp+=1
                elif want.state=="KNOWN" and got.state!="KNOWN":fn+=1
                else:wrong+=1
            for m in mutants:
                if m not in killed:
                    bad=reconcile(records,synthetic=True,decision_ran=ran,mutant=m)
                    if bad!=want:killed[m]=(want.state,bad.state)
    for records,ran in negatives:
        for m in mutants:
            if m not in killed:
                bad=reconcile(records,synthetic=True,decision_ran=ran,mutant=m)
                if bad!=HOLD:killed[m]=("HOLD",bad.state)
    if fp or fn or wrong or len(killed)!=len(mutants) or not all(counts.values()):
        raise AssertionError((counts,fp,fn,wrong,killed))
    print(f"synthetic receipt worlds={sum(counts.values())} outcomes={counts}")
    print(f"FP={fp} FN={fn} wrong-result={wrong}; 12 literal controls; 10 invalid/scope controls")
    print(f"receipt mutants killed={len(killed)}/{len(mutants)} {killed}")


if __name__=="__main__":
    check_receipts()
