"""Independent literal preview oracle, in-memory synthetic bytes only."""
from pathlib import Path
import copy
import hashlib
import itertools
import json
import sys

HERE=Path(__file__).resolve().parent
SRC=(HERE/"preview.py").read_text(encoding="utf-8")
def module(source):
    ns={"__file__":str(HERE/"preview.py"),"__name__":"upload_only_preview_fixture"}
    exec(compile(source,str(HERE/"preview.py"),"exec"),ns)
    return ns
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(raw):return hashlib.sha256(raw).hexdigest()
names=sorted(["agent-ops-1.2.3.tar.gz","agent-ops-1.2.3.manifest.json","agent-ops-1.2.3.tar.gz.sha256"])
assets={name:("synthetic "+name).encode("ascii") for name in names}
plan={"schema_version":1,"repository":"altsun/agent-ops","tag":"v1.2.3","commit":"1"*40,
      "tag_object":"2"*40,"name":"synthetic release","body":"synthetic note",
      "assets":[{"name":n,"size":len(b),"sha256":sha(b)} for n,b in assets.items()]}
raw=json.dumps(plan,sort_keys=True,separators=(",",":")).encode()
approval={k:plan[k] for k in ("repository","tag","commit","tag_object")}
approval.update(draft_id=123,plan_sha256=sha(raw),run_id=456,run_attempt=1,artifact_id=789,
                artifact_sha256="3"*64,environment="release-assets")
# Literal independent approved guard witness, not imported from production.
keys=("exact_ci","signed_tag_provenance_tsa","artifact_manifest_verified",
      "approval_verified","environment_verified","permission_no_extra_cost_verified",
      "residual_risk_accepted","no_observed_conflicting_writer","complete_fresh_readback",
      "artifact_run_attempt_verified")
def row(name,state):
    return {"name":name,"size":len(assets[name]),"digest":"sha256:"+sha(assets[name]) if state!="wrong" else "sha256:"+"0"*64,
            "state":"uploaded" if state!="starter" else "starter","id":100+names.index(name)}
def observe(states=("absent","absent","absent")):
    d={"id":123,"draft":True,"immutable":False,"tag_name":plan["tag"],"target_commitish":plan["commit"],
       "name":plan["name"],"body":plan["body"],"prerelease":False,
       "assets":[row(n,s) for n,s in zip(names,states) if s!="absent"]}
    return {**approval,"guards":{k:True for k in keys},"draft":d,"prior_uncertain":False}
def decision(ns,obs,approve=approval,local=assets,plan_bytes=raw):
    out=ns["preview_next"](plan_bytes,local,approve,obs)
    need(out["publish"] is False and out["write_authority"] is False,"authority uplift")
    return out
def verify(ns):
    false_accept=false_reject=wrong=0
    worlds=0;accepted=0
    for states in itertools.product((True,False,None),repeat=len(keys)):
        obs=observe();obs["guards"]=dict(zip(keys,states))
        # Independent exact all-True witness equality, no production guard import.
        expect=states==(True,)*len(keys)
        out=decision(ns,obs);actual=out["action"]=="UPLOAD_ONE_PREVIEW"
        false_accept+=actual and not expect;false_reject+=expect and not actual
        wrong+=actual and out["upload"]!=names[0];worlds+=1;accepted+=actual
    asset_worlds=0
    for states in itertools.product(("absent","match","wrong","starter"),repeat=3):
        out=decision(ns,observe(states))
        bad=bool({"wrong","starter"} & set(states))
        missing=[n for n,s in zip(names,states) if s=="absent"]
        expected="HOLD" if bad else "UPLOAD_ONE_PREVIEW" if missing else "COMPLETE_PREVIEW"
        wrong+=out["action"]!=expected or out["upload"]!=(missing[0] if expected=="UPLOAD_ONE_PREVIEW" else None)
        asset_worlds+=1
    need(worlds==59049 and accepted==1 and asset_worlds==64 and false_accept==false_reject==wrong==0,
         "bounded oracle mismatch")
    return worlds,asset_worlds,accepted
def controls(ns):
    count=0
    def held(obs,reason,approve=approval,local=assets,plan_bytes=raw):
        nonlocal count
        result=decision(ns,obs,approve,local,plan_bytes)
        need(result["action"]=="HOLD" and result["reason"]==reason,"wrong HOLD: "+str(result))
        count+=1
    for field,val in (("draft_id",124),("tag_object","4"*40),("commit","4"*40),("run_id",457),
                      ("run_attempt",2),("artifact_id",790),("artifact_sha256","4"*64),
                      ("environment","other"),("plan_sha256","4"*64)):
        obs=observe();obs[field]=val;held(obs,"observation-binding")
    obs=observe();obs["prior_uncertain"]=True;held(obs,"prior-write-uncertain")
    for field,val in (("id",124),("draft",False),("immutable",True),("immutable",None)):
        obs=observe();obs["draft"][field]=val;held(obs,"not-exact-mutable-draft")
    for field,val,reason in (("tag_name","v1.2.4","tag_mismatch"),("target_commitish","main","target_mismatch"),
                             ("name","other","name_mismatch"),("body","other","body_mismatch"),
                             ("prerelease",True,"prerelease_mismatch")):
        obs=observe();obs["draft"][field]=val;held(obs,"canonical-"+reason)
    obs=observe();obs["draft"]["assets"]=[{"name":"extra","size":1,"digest":"sha256:"+"0"*64,"state":"uploaded"}]
    held(obs,"canonical-unexpected_asset")
    bad=dict(assets);bad[names[0]]=b"changed";held(observe(),"local-asset-bytes",local=bad)
    bad=dict(assets);del bad[names[0]];held(observe(),"local-asset-set",local=bad)
    held(observe(),"approval-binding",approve=dict(approval,draft_id=0))
    held(observe(),"approval-binding",approve=dict(approval,plan_sha256="9"*64))
    # Normal exact one upload readback, no subsequent upload or publish action.
    first=observe();second=observe(("match","absent","absent"))
    rec=ns["reconcile"](raw,assets,approval,first,second,"success")
    need(rec["action"]=="EXACT_READBACK_PREVIEW" and rec["upload"] is None and rec["publish"] is False,"readback positive");count+=1
    # Uncertain response, even if matching asset appeared, still HOLD this run.
    for outcome in ("uncertain","failed"):
        rec=ns["reconcile"](raw,assets,approval,first,second,outcome)
        need(rec["action"]=="HOLD" and rec["reason"]=="attempt-uncertain-or-failed","uncertain control");count+=1
    for after in (observe(),observe(("match","match","absent")),observe(("absent","match","absent"))):
        rec=ns["reconcile"](raw,assets,approval,first,after,"success")
        need(rec["action"]=="HOLD" and rec["reason"]=="readback-delta","delta control");count+=1
    before=observe(("match","absent","absent"));after=observe(("match","match","absent"));after["draft"]["assets"][0]["id"]=999
    need(ns["reconcile"](raw,assets,approval,before,after,"success")["reason"]=="readback-delta","prior asset replacement");count+=1
    for states,want in [(("match","absent","absent"),names[1]),(("match","match","absent"),names[2]),(("match","match","match"),None)]:
        # Fresh independently approved observation; no blind retry, no publish.
        fresh=dict(approval,run_id=999,artifact_id=888);obs=observe(states);obs.update(run_id=999,artifact_id=888)
        out=decision(ns,obs,approve=fresh);need(out["upload"]==want and out["action"]==("COMPLETE_PREVIEW" if want is None else "UPLOAD_ONE_PREVIEW"),"fresh resume");count+=1
    return count
def main():
    n=module(SRC);w,a,admit=verify(n);count=controls(n)
    # Actual omission mutants tested with one reason-specific counterexample.
    mutations=[
      ('all(guards[k] is True for k in GUARDS)','True',lambda m:decision(m,{**observe(),"guards":{k:False for k in keys}})["action"]=="UPLOAD_ONE_PREVIEW"),
      ('need(observed["prior_uncertain"] is False,"prior-write-uncertain")','need(True,"prior-write-uncertain")',lambda m:decision(m,{**observe(),"prior_uncertain":True})["action"]=="UPLOAD_ONE_PREVIEW"),
      ('draft["id"]==approval["draft_id"]','True',lambda m:decision(m,{**observe(),"draft":{**observe()["draft"],"id":124}})["action"]=="UPLOAD_ONE_PREVIEW"),
      ('sha(raw)==row["sha256"]','True',lambda m:decision(m,observe(),local={**assets,names[0]:b"x"*len(assets[names[0]])})["action"]=="UPLOAD_ONE_PREVIEW"),
      ('if outcome!="success":','if False:',lambda m:m["reconcile"](raw,assets,approval,observe(),observe(("match","absent","absent")),"uncertain")["action"]=="EXACT_READBACK_PREVIEW"),
      ('if set(new)-set(old)!={first["upload"]} or any(new.get(k)!=v for k,v in old.items()):','if False:',lambda m:m["reconcile"](raw,assets,approval,observe(),observe(("match","match","absent")),"success")["action"]=="EXACT_READBACK_PREVIEW"),
    ]
    for old,new,mutant in mutations:
        need(SRC.count(old)==1,"mutation anchor")
        need(mutant(module(SRC.replace(old,new))),"mutation survivor")
    print(json.dumps({"guard_worlds":w,"asset_worlds":a,"admitted_guard_worlds":admit,
                      "FP":0,"FN":0,"wrong":0,"direct_controls":count,"actual_mutants_killed":len(mutations)},sort_keys=True))
if __name__=="__main__":main()
