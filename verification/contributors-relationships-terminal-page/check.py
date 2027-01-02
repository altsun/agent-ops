"""Actual REL-only bounded terminal-page proof, entirely fictional transport."""
import contextlib
import copy
import importlib.util
import io
import itertools
import json
from pathlib import Path
import sys
import types
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
COMBINED=ROOT/"verification/contributors-relationships-reader-combined"
ENTRY=ROOT/"scripts/run-relationships-contributors-reader-pilot.py"
SOURCE=ROOT/"scripts/read-relationships-contributors-transport.py"

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def need(ok,message):
    if not ok:raise RuntimeError(message)

q=load("terminal_entry",ENTRY)
combined=load("combined_terminal_fixture",COMBINED/"check.py")
cf=load("terminal_fictional_fixture",COMBINED/"ci-fixture.py")
ENV=combined.ENV
TOKEN=combined.D.OPAQUE
PREFIX="/repos/altsun/relationships/pulls?state=closed&base=main&sort=created&direction=asc&per_page=50&page="
HOST="https://api.github.com"
ALT="/repositories/1234370048/pulls?state=closed&base=main&sort=created&direction=asc&per_page=50&page="

def link(*relations,alternate=False):
    return ", ".join(f'<{HOST}{ALT if alternate else PREFIX}{page}>; rel="{rel}"' for rel,page in relations)

class Exchange:
    def __init__(self,entries):self.entries=entries;self.calls=[]
    def __call__(self,route,timeout,cap):
        i=len(self.calls);self.calls.append(route)
        need(i<len(self.entries) and route==self.entries[i][0],"independent exact route mismatch")
        _,value,links,status=self.entries[i]
        data=json.dumps(value,separators=(",",":")).encode()
        need(0<len(data)<=cap and 0<timeout<=10,"fixture wire bound")
        headers=[("Content-Type","application/json"),("Content-Length",str(len(data)))]
        if links:headers.append(("Link",links))
        if status==429:headers.append(("Retry-After","1"))
        return status,headers,data

def rows150():
    rows=[cf.row(1,23631165,"FixtureOwner"),cf.row(2,9000000001,"FixtureHistory"),cf.row(999,9000000002,"FixtureNew")]
    extras=[cf.row(i,23631165,"FixtureOwner") for i in range(3,150)]
    for row in extras[-21:]:row["merged_at"]=None
    return rows+extras

def sequence(rows,probe=([],"",200),terminal_link=None):
    full=[(PREFIX+str(i+1),rows[i*50:(i+1)*50],
        link(*(([("prev",i)] if i else [])+[("next",i+2),("last",3)])) if i<2 else
        (link(("prev",2),("first",1),("last",3)) if terminal_link is None else terminal_link),200)
        for i in range(3)]
    return full+[(PREFIX+"4",*probe)]

def transcript(probe=([],"",200),second=None,terminal_link=None):
    orig=combined.make_transcript(cf,cf.RAW,"stale-base")
    rows=rows150();out=[];seen=0
    for route,value in orig.entries:
        if route==PREFIX+"1":
            seen+=1;out.extend(sequence(rows if seen==1 or second is None else second,probe if seen==1 else ([],"",200),terminal_link))
        else:out.append((route,value,"",200))
    need(seen==2 and len(rows)==150 and sum(r["merged_at"] is not None for r in rows)==129,"literal corpus")
    return Exchange(out)

def run_plan(ex,fixed=None):
    planner,transport,p2,ns,actual,open_scope=q.modules()
    if fixed is not None:
        ns=fixed.relationships_pages(planner.load_pure(planner.SOURCE.read_bytes()),planner.SOURCE.read_bytes());actual=fixed
    scope,binding=q.context(ENV)
    return q.run_plan(planner,transport,p2,ns,actual,open_scope,scope,binding,ex,synthetic=True)

def held(fn):
    try:fn()
    except ValueError as e:return str(e)
    raise RuntimeError("invalid observation admitted")

def mutant(before,after):
    text=SOURCE.read_text(encoding="utf-8");need(text.count(before)==1,"literal source mutant anchor")
    mod=types.ModuleType("synthetic_mutant");exec(compile(text.replace(before,after),"synthetic mutation","exec"),mod.__dict__);return mod

def terminal_oracle():
    # Independent acceptance table for fixed observation categories, not the
    # implementation predicates. Cases are constructed before the test.
    _,_,_,_,fixed,_=q.modules(); worlds=fp=fn=admitted=0
    values=[([],True),([{}],False),(None,False),({},False)]
    links=[("",True),(link(("prev",3),("first",1),("last",3)),True),
           (link(("prev",3),alternate=True),True),(link(("next",5)),False),
           (link(("prev",2)),False),(link(("prev",3),("last",4)),False),
           (link(("prev",3),("prev",3)),False),(link(("last",3)),False),
           ("malformed",False),(link(("prev",3)).replace("per_page=50","per_page=100"),False)]
    for (value,vok),(header,lok),failed,scope_ok in itertools.product(values,links,(False,True),(False,True)):
        calls=[]
        class API:
            def request(self,route):
                calls.append(route)
                if failed:raise ValueError("SYNTHETIC_DO_NOT_EMIT")
                return copy.deepcopy(value),header
        expected=vok and lok and not failed and scope_ok
        try:
            fixed.prove_full_terminal(API(),fixed.REPO,fixed.RID,"/repos/altsun/relationships/pulls","/repositories/1234370048/pulls",{**fixed.CLOSED_QUERY,"per_page":"50","page":"3"},3,20 if scope_ok else 3)
            got=True
        except fixed.TerminalPageHold as exc:
            need(str(exc)=="closed_terminal_unverified","fixed terminal diagnostic");got=False
        need(calls==([PREFIX+"4"] if scope_ok else []),"exact one computed request")
        worlds+=1;admitted+=got;fp+=got and not expected;fn+=expected and not got
    # Exact fixed last-page boundary: 19 may corroborate with page20,
    # while page20 must hold before constructing page21.
    calls=[]
    class BoundaryAPI:
        def request(self,route):calls.append(route);return [],""
    args=(BoundaryAPI(),fixed.REPO,fixed.RID,"/repos/altsun/relationships/pulls","/repositories/1234370048/pulls")
    fixed.prove_full_terminal(*args,{**fixed.CLOSED_QUERY,"per_page":"50","page":"19"},19,20)
    need(calls==[PREFIX+"20"],"last permitted probe")
    try:fixed.prove_full_terminal(*args,{**fixed.CLOSED_QUERY,"per_page":"50","page":"20"},20,20)
    except fixed.TerminalPageHold:need(calls==[PREFIX+"20"],"page21 never requested")
    else:raise RuntimeError("page cap bypass")
    return worlds,admitted,fp,fn

def worker(ex,expected):
    mods=q.modules();_,transport,_,_,fixed,_=mods
    def wire(*args,**kwargs):return combined.FakeConnection(ex,TOKEN,"proposal",*args,**kwargs)
    with patch.object(q,"modules",return_value=mods),patch.object(transport.http.client,"HTTPSConnection",wire),patch.object(transport,"tls_context",return_value="inert-tls"),contextlib.redirect_stdout(io.StringIO()) as out:
        code=q.main(["--worker"],ENV,io.BytesIO(TOKEN))
    result=json.loads(out.getvalue())
    if expected is None:
        need(code==0 and result["status"]=="PROPOSAL_ONLY" and result["closed_count"]==150
             and result["eligible_contributors"]==2 and result["writer_authority"] is False
             and result["permission_verified"] is False and len(ex.calls)==len(ex.entries),"actual full worker positive")
    else:
        need(code==1 and result==q.hold_receipt(expected) and q.worker_stage(result)==expected,"actual fixed worker terminal diagnostic")
    need(TOKEN.decode() not in out.getvalue() and "SYNTHETIC_DO_NOT_EMIT" not in out.getvalue(),"diagnostic privacy")
    return result

def main():
    worlds,admitted,fp,fn=terminal_oracle();need((worlds,admitted,fp,fn)==(160,3,0,0),"independent finite oracle counts")
    ex=transcript();result=run_plan(ex)
    need(result["status"]=="PROPOSAL_ONLY" and result["closed_count"]==150 and result["eligible_contributors"]==2 and result["change_count"]==1 and result["writer_authority"] is False and result["permission_verified"] is False,"literal actual full-census proposal")
    need(ex.calls.count(PREFIX+"4")==2 and len(ex.calls)==len(ex.entries),"two independent census terminal witnesses")
    ex=transcript(([],link(("prev",3),("last",3),("first",1),alternate=True),200));need(run_plan(ex)["status"]=="PROPOSAL_ONLY","valid terminal Link evidence")
    # Exact previous pinned terminal statement restored in the actual
    # specialization; this is the old 150/50 no-next rejection, not a crash.
    old=mutant("source = source.replace(terminal,", 'source = source.replace("never present anchor",')
    ex=transcript();need(held(lambda:run_plan(ex,old))=="full_terminal_page_unverified" and PREFIX+"4" not in ex.calls,"old actual rejection")
    negatives=0
    for probe in (([{}],"",200),(None,"",200),([],link(("next",5)),200),([],link(("prev",3),("last",4)),200),([],link(("prev",3),("prev",3)),200),([],"",403),([],"",429),([],"",404)):
        ex=transcript(probe);need(held(lambda:run_plan(ex))=="closed_terminal_unverified" and ex.calls.count(PREFIX+"4")==1,"bounded exact probe refusal, no retry");negatives+=1
    ex=transcript(terminal_link=link(("prev",2),("last",4)));need(held(lambda:run_plan(ex))=="pagination_last_drift" and PREFIX+"4" not in ex.calls,"contradictory last retained");negatives+=1
    changed=rows150();changed[-1]["merged_at"]="2026-01-01T00:00:00Z"
    ex=transcript(second=changed);need(held(lambda:run_plan(ex))=="census_drift" and ex.calls.count(PREFIX+"4")==2,"repeated census drift");negatives+=1
    duplicate=rows150();duplicate[-1]=copy.deepcopy(duplicate[0]);ex=transcript(second=duplicate);need(held(lambda:run_plan(ex))=="duplicate_pr","duplicate membership refusal");negatives+=1
    # Actual bounded reader cap/clock before physical extra page.
    for mode in ("read-cap","clock"):
        planner,transport,p2,ns,fixed,open_scope=q.modules();scope,_=q.context(ENV)
        corpus=transcript();meta=corpus.entries[0];ex=Exchange([meta]+sequence(rows150()));api=fixed.reader(transport,ns,scope,ex,open_scope,synthetic=True);api.request(meta[0])
        if mode=="clock":
            post=[0]
            def clock():
                if len(ex.calls)==4:
                    post[0]+=1
                    return 121.0 if post[0]>=3 else 0.0
                return 0.0
            api.started=0;api.clock=clock
            reason=held(lambda:ns["pages"](api,fixed.REPO,fixed.RID,"pulls",fixed.CLOSED_QUERY));need(reason=="closed_terminal_unverified","pre-probe clock refusal")
        else:
            with patch.object(transport,"MAX_READS",4):reason=held(lambda:ns["pages"](api,fixed.REPO,fixed.RID,"pulls",fixed.CLOSED_QUERY));need(reason=="closed_terminal_unverified","read cap refusal")
        need(PREFIX+"4" not in ex.calls,"cap or time cannot cause extra read");negatives+=1
    # The actual live-worker protocol is exercised with a fictional HTTPS
    # wire and synthetic token only. No actual provider calls are made.
    ex=transcript();worker(ex,None);need(ex.calls.count(PREFIX+"4")==2,"actual wire full positive")
    ex=transcript(([{}],"",200));worker(ex,"WORKER_PAGE_TERMINAL");need(ex.calls.count(PREFIX+"4")==1,"worker no retry")
    # Actual child exit failure protocol, no live worker or real credential.
    _,binding=q.context(ENV);payload=json.dumps(q.hold_receipt("WORKER_PAGE_TERMINAL"))
    cmd=[sys.executable,"-I","-B","-c","import sys;sys.stdin.buffer.read();print("+repr(payload)+");sys.exit(1)"]
    try:q.supervise(cmd,ENV,TOKEN,binding,synthetic=True,timeout=5)
    except q.DiagnosticHold as exc:need(exc.stage=="WORKER_PAGE_TERMINAL","typed parent failure receipt")
    else:raise RuntimeError("nonzero child accepted")

    mutations=0
    for before,after,probe in (("and len(values) == 0","and len(values) >= 0",([{}],"",200)),
                               ('match[2] in ("prev", "first", "last")','match[2] in ("prev", "first", "last", "next")',([],link(("prev",3),("next",3)),200)),
                               ('and number == [str(expected)]','and bool(number)',([],link(("prev",2)),200))):
        mod=mutant(before,after);ex=transcript(probe);need(run_plan(ex,mod)["status"]=="PROPOSAL_ONLY","actual omission mutant accepted invalid observation");mutations+=1
    print(json.dumps({"terminal_worlds":worlds,"page_boundary_controls":2,"admitted":admitted,"FP":fp,"FN":fn,"full_census":150,"merged_fixture":129,"probe_per_census":1,"positive_plans":2,"plan_negatives":negatives,"actual_mutants_killed":mutations,"old_actual_HOLD":1,"actual_worker_terminal_hold":1,"actual_worker_full_positive":1,"actual_parent_terminal_hold":1,"actual_provider_calls":0,"writer_authority":False,"permission_verified":False},sort_keys=True))

if __name__=="__main__":main()
