"""Phi exact historical known answers and bounded synthetic admission oracle."""
import base64
import copy
import hashlib
import importlib.util
import json
from itertools import product
from pathlib import Path
import types

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


planner=module("planner",ROOT/"scripts/plan-contributors-readme.py")
transport=module("transport",ROOT/"scripts/read-contributors-transport.py")
p2=module("p2",ROOT/"scripts/preview-contributors-reader-p2.py")
phi=module("phi",HERE/"preview.py")
NS=planner.load_pure(planner.SOURCE.read_bytes())
FIX=json.loads((HERE/"public-known-answer.json").read_bytes())
REPO="altsun/phi-calculator"
RID=1493616805
OWNER=23631165
BASE="161a50b6c3e40b643b36ce337371570c5cb792fc"
TREE="00f49743e4ad90a0612561d32162ffb1557b4ff5"
OLD="d30d5243660402c135a08503fb420d590fe670fe"
NEW="c1bb9031d223753f7540b9b91d7c464ca2e121b1"
ADD=b"- [@CalibratedGhosts](https://github.com/CalibratedGhosts) ([#40](https://github.com/altsun/phi-calculator/pull/40)) <!-- contributor-id:261813947 -->\n"
PREVIOUS=b"- [@hamitarsln](https://github.com/hamitarsln) ([#24](https://github.com/altsun/phi-calculator/pull/24)) <!-- contributor-id:98461887 -->\n"
RAW=base64.b64decode(FIX["readme"]["base64"],validate=True)
EXPECTED=RAW.replace(PREVIOUS,ADD+PREVIOUS)
CTX={"repository":REPO,"repository_id":RID,"owner_id":OWNER,"actor":"altsun",
     "actor_id":OWNER,"triggering_actor":"altsun","event":"workflow_dispatch",
     "ref":"refs/heads/main","ref_type":"branch",
     "workflow_ref":REPO+"/.github/workflows/contributors-reader-pilot.yml@refs/heads/main",
     "sha":BASE,"workflow_sha":BASE,"run_id":123456,"attempt":1,"expected_sha":BASE,
     "issued_at":100,"expires_at":200,"confirm":"approved-one-read-only-phi-proposal"}


def need(ok,reason):
    if not ok:
        raise RuntimeError(reason)


def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()


def scope(context=CTX):
    return {k:context[k] for k in ("repository","repository_id","owner_id","ref","sha","event")}


def held(fn):
    try:
        fn()
    except (planner.Hold,transport.Hold,p2.Hold,phi.Hold):
        return True
    return False


def fixture(*,raw=RAW,changed=True):
    """Independent literal route sequence; normalized historical public metadata only."""
    root="/repos/"+REPO
    meta={"full_name":REPO,"id":RID,"private":False,"archived":False,
          "disabled":False,"fork":False,"default_branch":"main","owner":{"id":OWNER}}
    ref={"ref":"refs/heads/main","object":{"type":"commit","sha":BASE}}
    closed=root+"/pulls?state=closed&base=main&sort=created&direction=asc&per_page=100&page=1"
    opened=root+"/pulls?state=open&base=main&sort=created&direction=asc&per_page=100&page=1"
    known={"ref":"refs/heads/main","node_id":"test_main",
           "url":"https://api.github.com"+root+"/git/refs/heads/main",
           "object":{"type":"commit","sha":BASE,
                     "url":"https://api.github.com"+root+"/git/commits/"+BASE}}
    target=root+"/git/matching-refs/heads/automation/contributors-readme"
    matching=root+"/git/matching-refs/heads/main"
    ref_route=root+"/git/ref/heads/main"
    tree=TREE if raw==RAW else "b"*40
    entries=[]
    def add(route,value):
        entries.append({"route":route,"status":200,"value":copy.deepcopy(value),"link":""})
    add(root,meta);add(ref_route,ref)
    add(closed,FIX["closed"]);add(closed,FIX["closed"])
    add(root+"/git/commits/"+BASE,{"sha":BASE,"tree":{"sha":tree}})
    add(root+"/git/trees/"+tree,{"sha":tree,"truncated":False,"tree":[
        {"path":"README.md","type":"blob","mode":"100644","sha":blob(raw)}]})
    add(root+"/contents/README.md?ref="+BASE,{"type":"file","path":"README.md",
        "encoding":"base64","sha":blob(raw),"size":len(raw),"content":base64.b64encode(raw).decode()})
    add(ref_route,ref)
    if changed:
        add(opened,[])
        add(matching,[known]);add(target,[]);add(target,[]);add(matching,[known])
        add(ref_route,ref)
    add(root,meta);add(ref_route,ref)
    return entries


class Exchange:
    def __init__(self,entries):
        self.entries=copy.deepcopy(entries)
        self.calls=[]
    def __call__(self,route,timeout,cap):
        i=len(self.calls);self.calls.append(route)
        need(i<len(self.entries) and route==self.entries[i]["route"],"read sequence")
        e=self.entries[i]
        raw=e.get("wire",json.dumps(e["value"],separators=(",",":")).encode())
        need(0<timeout<=10 and len(raw)<=cap,"wire bounds")
        headers=[("Content-Type","application/json"),("Content-Length",str(len(raw)))]
        if e["link"]:headers.append(("Link",e["link"]))
        return e["status"],headers,raw


def run(context=CTX,entries=None,clock=lambda:120,mod=phi,tr=transport,read_p2=p2):
    ex=Exchange(fixture() if entries is None else entries)
    result=mod.preview(planner,tr,read_p2,NS,context,ex,clock)
    return result,ex


def mutant(mod,path,old,new):
    src=path.read_text(encoding="utf-8")
    need(src.count(old)==1,"mutation anchor: "+old)
    m=types.ModuleType(mod);m.__file__=str(path)
    exec(compile(src.replace(old,new),str(path),"exec"),m.__dict__)
    return m


def main():
    need(FIX["schema"]=="phi-known-answer-v1" and FIX["evidence"]=="INERT_PUBLIC_HISTORICAL_FIELDS"
         and FIX["repository"]==REPO and FIX["repository_id"]==RID
         and FIX["base"]==BASE and FIX["tree"]==TREE and FIX["readme"]["blob"]==OLD,"fixture")
    need(blob(RAW)==OLD and RAW.count(PREVIOUS)==1 and ADD not in RAW
         and blob(EXPECTED)==NEW and EXPECTED.replace(ADD,b"",1)==RAW,"literal README oracle")
    need(len(FIX["closed"])==32 and len({r["id"] for r in FIX["closed"]})==32,"census size")
    # Independent known-answer census counts, not derived from implementation.
    merged=[r for r in FIX["closed"] if r["merged_at"] is not None]
    need(len(merged)==31 and sum(r["user"]["id"]==OWNER for r in merged)==28
         and sum(r["user"]["type"]=="Bot" for r in merged)==1,"literal census")
    r,ex=run()
    plan=r["plan"]
    need(r["status"]=="PROPOSAL_ONLY" and r["writer_authority"] is False
         and r["permission_verified"] is False and r["actual_provider_calls"] is False
         and plan["eligible_contributors"]==2 and plan["closed_count"]==32
         and plan["changes"]==[{"path":"README.md","old_blob":OLD,"new_blob":NEW,
                              "old_sha256":hashlib.sha256(RAW).hexdigest(),
                              "new_sha256":hashlib.sha256(EXPECTED).hexdigest()}]
         and len(ex.calls)==len(ex.entries)==16 and plan["read_count"]==16
         and plan["branch_absence"]==plan["competing_open_scope"]=="SYNTHETIC_VERIFIED",
         "literal proposal")
    need(not any(x in json.dumps(r) for x in ("CalibratedGhosts","hamitarsln","261813947","98461887")),
         "no contributor payload in receipt")
    # Actual pure planner preserves bytes, not merely the expected digest.
    rr,o,c=planner.plan_from_reader(NS,REPO,RID,"main",False,("README.md",),BASE,
       transport.BoundedReads(NS,scope(),Exchange(fixture()),synthetic=True),
       check_branch=p2.branch_absent)
    need(o=={"README.md":RAW} and c=={"README.md":EXPECTED},"exact byte preservation")
    for raw,expected in ((EXPECTED,EXPECTED),(RAW.replace(b"\n",b"\r\n"),EXPECTED.replace(b"\n",b"\r\n"))):
        change=raw!=expected
        r,ex=run(entries=fixture(raw=raw,changed=change))
        need(r["status"]==("PROPOSAL_ONLY" if change else "NO_CHANGE")
             and (r["plan"]["changes"][0]["new_blob"]==blob(expected) if change else r["plan"]["changes"]==[]),
             "no-change/CRLF")
    # Independent truth table over six admission axes. Invalid contexts never read.
    worlds=fp=fn=valid=0
    for owner,attempt,branch,sha,ttl,manual in product((False,True),repeat=6):
        v={**CTX,"actor_id":OWNER if owner else 1,"attempt":1 if attempt else 2,
           "ref":"refs/heads/main" if branch else "refs/heads/other",
           "expected_sha":BASE if sha else "c"*40,"expires_at":200 if ttl else 120,
           "event":"workflow_dispatch" if manual else "schedule"}
        ex=Exchange(fixture());expected=owner and attempt and branch and sha and ttl and manual
        got=not held(lambda:phi.preview(planner,transport,p2,NS,v,ex,lambda:120))
        fp+=int(got and not expected);fn+=int(expected and not got);valid+=int(got);worlds+=1
        need(len(ex.calls)==(16 if expected else 0),"admission wire count")
    need((worlds,valid,fp,fn)==(64,1,0,0),"oracle")
    negatives=0
    def reject_context(k,v):
        nonlocal negatives
        ex=Exchange(fixture())
        need(held(lambda:phi.preview(planner,transport,p2,NS,{**CTX,k:v},ex,lambda:120))
             and not ex.calls,"exact context negative "+k);negatives+=1
    for k,v in (("repository","altsun/relationships"),("repository_id",True),("repository_id",RID+1),
                ("owner_id",1),("actor","other"),("triggering_actor","other"),("ref_type","tag"),
                ("workflow_ref","wrong"),("workflow_sha","c"*40),("sha","bad"),("run_id",0),
                ("run_id",True),("issued_at",121),("expires_at",701),("confirm","false")):
        reject_context(k,v)
    for k,v in (("repository","altsun/agent-ops"),("repository_id",1),("owner_id",1),
                ("ref","refs/heads/other"),("event","schedule")):
        ex=Exchange(fixture())
        need(held(lambda:transport.BoundedReads(NS,{**scope(),k:v},ex,synthetic=True))
             and not ex.calls,"transport scope "+k);negatives+=1
    # Phi live transport remains hard HOLD even with a literal fake token.
    ex=Exchange(fixture())
    need(held(lambda:transport.HttpsGet("synthetic_fixture_token",NS,scope()))
         and held(lambda:transport.BoundedReads(NS,scope(),ex,synthetic=False))
         and not ex.calls,"no live adapter");negatives+=2
    # Generic offline planner schedule also explicitly rejected.
    entries=fixture()
    legacy_entries=entries[:9]+[{"route":"/repos/"+REPO+"/git/ref/heads/automation/contributors-readme",
        "status":404,"value":None,"link":""},entries[13]]
    f={"schema":"contributors-planner-synthetic-v1","evidence":"synthetic_only",
       "repository":REPO,"event":"workflow_dispatch","ref":"refs/heads/main","sha":BASE,"reads":legacy_entries}
    need(planner.plan(f,NS)[0]["status"]=="PROPOSAL_ONLY","manual planner nonvacuity")
    scheduled={**f,"event":"schedule"}
    need(held(lambda:planner.plan(scheduled,NS)),"planner no schedule");negatives+=1
    for case in ("census_drift","unknown_user","duplicate","full_partial","bad_blob",
                 "wrong_repo","branch_present","wrong_link","malformed_json"):
        entries=fixture()
        if case=="census_drift":entries[3]["value"].pop()
        elif case=="unknown_user":entries[2]["value"][0]["user"]=None
        elif case=="duplicate":entries[2]["value"].append(copy.deepcopy(entries[2]["value"][0]))
        elif case=="full_partial":
            # A full terminal page without a next-link is not complete.
            entries[2]["value"]=(entries[2]["value"]*4)[:100]
        elif case=="bad_blob":entries[6]["value"]["sha"]="d"*40
        elif case=="wrong_repo":entries[0]["value"]["id"]=1
        elif case=="branch_present":
            row={"ref":"refs/heads/automation/contributors-readme","node_id":"node_target",
                 "object":{"type":"commit","sha":BASE,"url":"https://api.github.com/repos/"+REPO+"/git/commits/"+BASE},
                 "url":"https://api.github.com/repos/"+REPO+"/git/refs/heads/automation/contributors-readme"}
            entries[10]["value"]=[row];entries[11]["value"]=[row]
        elif case=="wrong_link":entries[2]["link"]='<https://other.invalid/next>; rel="next"'
        elif case=="malformed_json":entries[0]["wire"]=b'{"id":1,"id":2}'
        ex=Exchange(entries)
        need(held(lambda:phi.preview(planner,transport,p2,NS,CTX,ex,lambda:120)),"negative "+case)
        need(ex.calls and len(ex.calls)<16,"fail closed before terminal "+case);negatives+=1
    # Real inert exchange crosses an expired or rolled-back grant after one read.
    for terminal in (119,200):
        ex=Exchange(fixture());ticks=iter((120,120))
        def clock():return next(ticks,terminal)
        need(held(lambda:phi.preview(planner,transport,p2,NS,CTX,ex,clock)) and len(ex.calls)==1,
             "post-I/O terminal");negatives+=1
    # Actual source mutations: invalid witnesses that would pass if omitted.
    killed=0
    for old,new,field,value in (
       ('"actor_id": OWNER, "triggering_actor"','"triggering_actor"', "actor_id",1),
       ('"attempt": 1,\n         "confirm"','"confirm"', "attempt",2),
       ('and context["expected_sha"] == sha','', "expected_sha","c"*40),
       ('and context["workflow_sha"] == sha','', "workflow_sha","c"*40),
       ('and 0 < end - start <= MAX_TTL','', "expires_at",701)):
        mod=mutant("mutant_phi",HERE/"preview.py",old,new)
        bad={**CTX,field:value}
        ex=Exchange(fixture())
        # Retain independent literal expected failure and observe the omission admits.
        need(held(lambda:phi.preview(planner,transport,p2,NS,bad,Exchange(fixture()),lambda:120))
             and mod.preview(planner,transport,p2,NS,bad,ex,lambda:120)["status"]=="PROPOSAL_ONLY",
             "mutant escaped witness "+field);killed+=1
    mod=mutant("mutant_phi",HERE/"preview.py",'last <= t < context["expires_at"]','t < context["expires_at"]')
    ticks=iter((120,120));ex=Exchange(fixture())
    need(mod.preview(planner,transport,p2,NS,CTX,ex,lambda:next(ticks,119))["status"]=="PROPOSAL_ONLY",
         "clock rollback mutant");killed+=1
    p=ROOT/"scripts/read-contributors-transport.py"
    mod=mutant("mutant_transport",p,'and (repo != "altsun/phi-calculator" or scope["event"] == "workflow_dispatch")','')
    need(mod.validated_scope(NS,{**scope(),"event":"schedule"})[0]==REPO,"schedule mutant");killed+=1
    mod=mutant("mutant_transport",p,'need(repo != "altsun/phi-calculator", "phi_live_disabled")','pass')
    need(type(mod.HttpsGet("synthetic_fixture_token",NS,scope())) is mod.HttpsGet,"live adapter mutant");killed+=1
    mod=mutant("mutant_transport",p,'need(repo != "altsun/phi-calculator" or synthetic, "phi_live_disabled")','pass')
    need(mod.BoundedReads(NS,scope(),Exchange(fixture()),synthetic=False).synthetic is False,
         "live reader mutant");killed+=1
    mod=mutant("mutant_planner",ROOT/"scripts/plan-contributors-readme.py",
       'and (repo != "altsun/phi-calculator" or value["event"] == "workflow_dispatch")','')
    need(mod.plan(scheduled,mod.load_pure(mod.SOURCE.read_bytes()))[0]["status"]=="PROPOSAL_ONLY",
         "planner schedule mutant");killed+=1
    # Existing shared profiles retain both original event modes.
    for name,rid in (("altsun/relationships",1234370048),("altsun/dependency-updater",1385635242)):
        for event in ("schedule","workflow_dispatch"):
            need(transport.validated_scope(NS,{**scope(),"repository":name,"repository_id":rid,"event":event})[:2]==(name,rid),
                 "existing profile")
    print(json.dumps({"status":"PASS","evidence":"SYNTHETIC_PHI_ONLY","worlds":worlds,"valid":valid,
       "false_positive":fp,"false_negative":fn,"negative_controls":negatives,"mutants_killed":killed,
       "actual_provider_calls":False,"writer_authority":False,"known_closed":32,"known_eligible":2,
       "old_blob":OLD,"new_blob":NEW,"proposal_reads":16},sort_keys=True))


if __name__=="__main__":main()
