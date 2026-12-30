"""Independent literal P2 reference census / supervised child witnesses."""
import copy
import importlib.util
import json
from itertools import product
from pathlib import Path
import time
import types

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
p=module("p2",ROOT/"scripts/preview-contributors-reader-p2.py")
t=module("p1test",ROOT/"verification/contributors-transport/check.py")
f=t.f
ns=t.ns
TARGET="automation/contributors-readme"
BASE="a"*40
PASS={"status":"PASS","evidence":"SYNTHETIC_SUPERVISOR_ONLY","writer_authority":False,"actual_provider_calls":False}

def need(ok,reason):
    if not ok:raise RuntimeError(reason)

def row(repo,name,sha,node):
    return {"ref":"refs/heads/"+name,"node_id":node,
            "url":"https://api.github.com/repos/"+repo+"/git/refs/heads/"+name,
            "object":{"type":"commit","sha":sha,"url":"https://api.github.com/repos/"+repo+"/git/commits/"+sha}}

def matching(repo,name,rows,link="",status=200):
    return {"route":"/repos/"+repo+"/git/matching-refs/heads/"+name,"status":status,"value":rows,"link":link}

def fixture(repo="altsun/forklens",**kwargs):
    old,orig,want=f.fixture(repo,**kwargs)
    ex=t.Exchange(old)
    if not kwargs.get("existing_text",False):
        idx=next(i for i,e in enumerate(ex.entries) if e["status"]==404)
        known=row(repo,"main",BASE,"main_node")
        ex.entries[idx:idx+1]=[matching(repo,"main",[known]),matching(repo,TARGET,[]),
                                matching(repo,TARGET,[]),matching(repo,"main",[known])]
    return old,ex,orig,want

def preview(mod,old,ex):
    return mod.preview(f.m,t.t,ns,t.scope(old),ex)

def held(fn):
    try:fn()
    except (p.Hold,t.t.Hold,f.m.Hold):return True
    return False

def find(ex,name,occ=0):
    return [e for e in ex.entries if e["route"].endswith("/git/matching-refs/heads/"+name)][occ]

def worker_ok(conn):
    conn.send_bytes(json.dumps(PASS).encode());conn.close()
def worker_hang(conn):
    time.sleep(30)
def worker_extra(conn):
    conn.send_bytes(json.dumps(PASS).encode());conn.send_bytes(b"{}");conn.close()
def worker_big(conn):
    conn.send_bytes(b"x"*4096);conn.close()
def worker_none(conn):
    conn.close()
def worker_bad(conn):
    conn.send_bytes(b'{"status":"PASS","status":"PASS","evidence":"SYNTHETIC_SUPERVISOR_ONLY","writer_authority":false,"actual_provider_calls":false}');conn.close()
def worker_leak(conn):
    conn.send_bytes(json.dumps(dict(PASS,raw="synthetic_private_field")).encode());conn.close()

def main():
    preview_worlds=0
    for repo,existing,ack,crlf,multipage in product(f.ALLOWED,(False,True),(False,True),(False,True),(False,True)):
        old,ex,orig,want=fixture(repo,existing_text=existing,ack=ack,crlf=crlf,multipage=multipage)
        r=preview(p,old,ex)
        need(r["status"]==("NO_CHANGE" if existing else "PROPOSAL_ONLY"),"literal plan status")
        if not existing:
            expected={x:f.blob(y) for x,y in want.items()}
            need({x["path"]:x["new_blob"] for x in r["changes"]}==expected,"literal candidate bytes digest")
        else:need(r["changes"]==[],"no change")
        need(r["branch_absence"]==r["competing_open_scope"]==("NOT_RUN" if existing else "SYNTHETIC_VERIFIED")
             and r["connectivity_only"] is existing and r["writer_authority"] is False and r["actual_provider_calls"] is False,"scope")
        need(sum("/git/matching-refs/" in x for x in ex.calls)==(0 if existing else 4)
             and len(ex.calls)==len(ex.entries),"exact bounded reads")
        need("FixtureAlice" not in json.dumps(r),"privacy")
        preview_worlds+=1

    # Independent truth table: exact branch equality, prefix siblings, positive
    # control, foreign object URL and independently observed repeated census.
    ref_worlds=fp=fn=admitted=0
    for known,target,sibling,foreign,drift,namespace in product((False,True),repeat=6):
        old,ex,*_=fixture()
        repo=old["repository"]
        known_rows=[row(repo,"main",BASE,"main_node")] if known else []
        target_rows=[]
        if target:target_rows.append(row(repo,TARGET,"c"*40,"target_node"))
        if sibling:target_rows.append(row(repo,TARGET+"-next","d"*40,"sibling_node"))
        if namespace:target_rows.append(row(repo,TARGET+"/child","e"*40,"child_node"))
        if foreign:
            target_rows.append(row("altsun/agent-ops",TARGET+"-foreign","f"*40,"foreign_node"))
        for occ in (0,1):
            find(ex,"main",occ)["value"]=copy.deepcopy(known_rows)
            find(ex,TARGET,occ)["value"]=copy.deepcopy(target_rows)
        if drift:find(ex,TARGET,1)["value"].append(row(repo,TARGET+"-drift","b"*40,"drift_node"))
        expected=known and not(target or foreign or drift or namespace)
        got=not held(lambda:preview(p,old,ex))
        fp+=int(got and not expected);fn+=int(expected and not got);admitted+=int(got);ref_worlds+=1
    need(ref_worlds==64 and admitted==2 and fp==fn==0,"ref oracle")
    negatives=0
    def reject(fn):
        nonlocal negatives
        need(held(fn),"negative admitted");negatives+=1
    for case in ("link","404","409","500","wrong_type","wrong_sha","wrong_url","foreign_name","duplicate_node","duplicate_name",
                 "too_many","missing_ref","missing_node","float_sha","main_sha","main_prefix_only","main_drift","target_drift",
                 "mixed_prefix","query_route"):
        old,ex,*_=fixture();repo=old["repository"]
        e=find(ex,TARGET,0);e["value"]=[row(repo,TARGET+"-next","d"*40,"sibling")]
        if case=="link":e["link"]='<https://api.github.com/repos/'+repo+'/git/matching-refs/heads/'+TARGET+'?page=2>; rel="next"'
        elif case in ("404","409","500"):e["status"]=int(case)
        elif case=="wrong_type":e["value"][0]["object"]["type"]="tag"
        elif case=="wrong_sha":e["value"][0]["object"]["sha"]="d"*39
        elif case=="wrong_url":e["value"][0]["object"]["url"]="https://evil.invalid/commit"
        elif case=="foreign_name":e["value"][0]["ref"]="refs/tags/"+TARGET
        elif case=="duplicate_node":e["value"].append(row(repo,TARGET+"-other","e"*40,"sibling"))
        elif case=="duplicate_name":e["value"].append(row(repo,TARGET+"-next","e"*40,"other_node"))
        elif case=="too_many":e["value"]=[row(repo,TARGET+"-"+str(i),"d"*40,"node"+str(i)) for i in range(100)]
        elif case=="missing_ref":del e["value"][0]["ref"]
        elif case=="missing_node":del e["value"][0]["node_id"]
        elif case=="float_sha":e["value"][0]["object"]["sha"]=1.0
        elif case=="main_sha":
            for occ in (0,1):find(ex,"main",occ)["value"]=[row(repo,"main","d"*40,"main_node")]
        elif case=="main_prefix_only":
            for occ in (0,1):find(ex,"main",occ)["value"]=[row(repo,"main-next",BASE,"main_node")]
        elif case=="main_drift":find(ex,"main",1)["value"]=[]
        elif case=="target_drift":pass
        elif case=="mixed_prefix":e["value"].append(row(repo,"unrelated","d"*40,"foreign_node"))
        elif case=="query_route":
            api=t.t.BoundedReads(ns,t.scope(old),ex,synthetic=True)
            reject(lambda:api.request("/repos/"+repo+"/git/matching-refs/heads/"+TARGET+"?page=1"))
            need(not ex.calls,"query zero wire");continue
        # Except dedicated drift cases, keep the second view identical so
        # each malformed case distinguishes its own property.
        if case not in ("target_drift","main_drift"):
            find(ex,TARGET,1)["value"]=copy.deepcopy(e["value"])
        reject(lambda:preview(p,old,ex))
    # Independent malformed sibling witnesses, not target descendants:
    # native git check-ref-format rejects both; -next remains valid.
    for malformed in (TARGET+"-next.lock",TARGET+"-next/.hidden"):
        old,ex,*_=fixture();repo=old["repository"]
        for occ in (0,1):find(ex,TARGET,occ)["value"]=[row(repo,malformed,"d"*40,"sibling")]
        reject(lambda:preview(p,old,ex))
    old,ex,*_=fixture();repo=old["repository"]
    for occ in (0,1):find(ex,TARGET,occ)["value"]=[row(repo,TARGET+"-next","d"*40,"sibling")]
    need(preview(p,old,ex)["status"]=="PROPOSAL_ONLY","valid exact sibling")
    # Actual ordinary spawn/receipt and timeout kill. No external child.
    need(p.supervised(worker_ok,timeout=5.0)==PASS,"supervised positive")
    started=time.monotonic()
    reject(lambda:p.supervised(worker_hang,timeout=0.5))
    need(time.monotonic()-started<5.0,"actual bounded blocked child")
    for worker in (worker_extra,worker_big,worker_none,worker_bad,worker_leak):
        reject(lambda:p.supervised(worker,timeout=5.0))

    source=(ROOT/"scripts/preview-contributors-reader-p2.py").read_text(encoding="utf-8")
    mutations=[
      ('need(known==known_again and target==again,"ref_drift")','pass',"drift"),
      ('need(len([r for r in known if r[0]==control and r[2]==sha])==1,"ref_positive_control")','pass',"control"),
      ('need(not any(r[0]==expected for r in target),"branch_present")','pass',"present"),
      ('need(not any(r[0].startswith(expected+"/") for r in target),"branch_namespace_conflict")','pass',"namespace"),
      ('need(row.get("url")==HOST+"/repos/"+repo+"/git/"+name\n             and obj.get("url")==HOST+"/repos/"+repo+"/git/commits/"+sha,"ref_identity")','pass',"foreign"),
      ('need(_eof(recv),"extra_receipt")','pass',"extra"),
      ('need(exercised==changed,"scope_claim")','pass',"scope"),
      ('and all(not part.startswith(".") and not part.endswith(".lock") for part in name.split("/"))','and True',"ref_component") ]
    killed=0
    for old,new,case in mutations:
        need(source.count(old)==1,"mutation anchor")
        mod=types.ModuleType("mutant");exec(compile(source.replace(old,new),"<mutant>","exec"),mod.__dict__)
        oldf,ex,*_=fixture();repo=oldf["repository"]
        if case=="extra":need(mod.supervised(worker_extra,timeout=5.0)==PASS,"extra mutant")
        elif case=="scope":
            # A trusted synthetic fake core intentionally skips branch check
            # while claiming proposal, exposing the omitted scope witness.
            class Fake:
                digest=staticmethod(f.m.digest);canonical=staticmethod(f.m.canonical)
                @staticmethod
                def plan_from_reader(*args,**kwargs):return {"status":"PROPOSAL_ONLY"},{},{}
            need(mod.preview(Fake,t.t,ns,t.scope(oldf),ex)["status"]=="PROPOSAL_ONLY","scope mutant")
        elif case=="ref_component":
            for malformed in (TARGET+"-next.lock",TARGET+"-next/.hidden"):
                oldf,ex,*_=fixture();repo=oldf["repository"]
                for occ in (0,1):find(ex,TARGET,occ)["value"]=[row(repo,malformed,"d"*40,"sibling")]
                need(preview(mod,oldf,ex)["status"]=="PROPOSAL_ONLY","component mutant")
        else:
            if case=="drift":find(ex,TARGET,1)["value"]=[row(repo,TARGET+"-next","d"*40,"sibling")]
            elif case=="control":
                for occ in (0,1):find(ex,"main",occ)["value"]=[]
            else:
                r=row(repo if case!="foreign" else "altsun/agent-ops",
                      TARGET if case=="present" else TARGET+"/child" if case=="namespace" else TARGET+"-next",
                      "d"*40,"target_node")
                for occ in (0,1):find(ex,TARGET,occ)["value"]=[r]
            need(preview(mod,oldf,ex)["status"]=="PROPOSAL_ONLY","mutant admitted witness")
        killed+=1
    print(json.dumps(dict(preview_worlds=preview_worlds,ref_worlds=ref_worlds,ref_FP=fp,ref_FN=fn,
          ref_admitted=admitted,negative_controls=negatives,mutants_killed=killed,survivors=0,
          process_positive=1,process_timeout_killed=1,actual_provider_calls=0),sort_keys=True))

if __name__=="__main__":main()
