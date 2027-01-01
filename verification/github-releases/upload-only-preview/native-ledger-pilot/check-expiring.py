"""Rerunnable offline V10 bounded oracle, real inert bridge and omission controls."""
import base64
import copy
import importlib.util
import itertools
import json
from pathlib import Path
import shutil
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import expiring_precheck as p
import expiring_preview as v
import expiring_inert_read as ir
import bridge as b
import hosted_cli as h
from check import enc,sha,digest,need

def load(name,file):
    spec=importlib.util.spec_from_file_location(name,HERE/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
old=load("old_hosted_fixture","check-hosted.py")

def encoded(d):return base64.b64encode(enc(d)).decode("ascii")

class Harness(old.Harness):
    def __init__(self,root,skip=False):
        super().__init__(root,skip)
        self.svc.env.update(owner=23631165,prevent_self_review=False)
        s=self.svc.s;s.update(owner_id=23631165,allow_owner_self_review=True,environment_sha256=digest(self.svc.env))
        self.operator.update(owner_id=23631165,environment_sha256=s["environment_sha256"])
        s["operator_setup_sha256"]=digest(self.operator)
        self.envelope={"kind":"ledger-expiring-run-v10","setup":s,"operator":self.operator}
        self.env.update(GITHUB_ACTOR_ID="23631165",GITHUB_ACTOR="altsun",GITHUB_TRIGGERING_ACTOR="altsun")
        del self.env[h.ENABLE]
        self.env[v.INPUT]=encoded(self.envelope)
        self.mode="valid";self.reader_calls=[];self.token_reads=0
        original=self.svc.response
        def response(method,path,body):
            if path==b.PREFIX+"/git/ref/heads/main":
                return {"ref":"refs/heads/main","object":{"type":"commit",
                    "sha":s["workflow_sha"] if self.mode!="main-drift" else "8"*40}}
            q=original(method,path,body)
            if path==b.PREFIX:q["owner"]["id"]=23631165
            if path.endswith("/attempts/1"):
                q.update(actor={"id":23631165 if self.mode!="other-actor" else 99},
                         triggering_actor={"id":23631165},status="in_progress" if self.mode!="cancelled" else "completed",
                         conclusion=None if self.mode!="cancelled" else "cancelled")
            if path.endswith("/approvals"):
                q[0]["user"]["id"]=23631165
                if self.mode=="cross-run-grant":
                    q[0]["comment"]="ledger-cas-pilot-grant:"+b.approval_digest(self.svc.raw,83,sha(self.svc.raw),75)
                if self.mode=="abandoned":return []
            if path.endswith("/environments/"+b.ENV):
                q["protection_rules"][0]["reviewers"][0]["reviewer"]["id"]=23631165
            return q
        self.svc.response=response
    def reader(self,token,s,c):
        need(token=="synthetic-token" and s==self.svc.s and c["run_id"]==74,"inert exact")
        x=ir.InertV10ReadOnlyHTTP(token,s,74,self.svc.factory)
        self.reader_calls.append(x);return x
    def env_at(self,phase,now=122):
        e=dict(self.env)
        e["GITHUB_JOB"]="pilot" if phase=="pilot" else "prepare"
        e[v.RECEIPT]=encoded(p.decide(phase,e,now))
        return e
    def run_new(self,phase,e=None,fn=None,clock=None):
        q=self.env_at(phase) if e is None else e
        root=self
        class Count(dict):
            def __getitem__(self,key):
                if key=="GITHUB_TOKEN":root.token_reads+=1
                return super().__getitem__(key)
        return (v.run if fn is None else fn)(phase,Count(q),self.reader,self.transport,
                 (lambda:122) if clock is None else clock)
    def prepared_new(self):
        z=self.run_new("prepare")
        need(z["result"]=="PREPARED_READ_ONLY" and not self.svc.writes,"inert prepare")
        pth=self.root/h.MANIFEST;self.svc.raw=pth.read_bytes()
        self.env.update(ARTIFACT_ID="83",ARTIFACT_DIGEST=sha(self.svc.raw))
        e=self.env_at("receipt");del e["GITHUB_TOKEN"]
        z=self.run_new("receipt",e)
        need(z["result"]=="OWNER_REVIEW_REQUIRED" and z["approval_comment"]=="ledger-cas-pilot-grant:"+b.approval_digest(self.svc.raw,83,sha(self.svc.raw),74),"actual receipt")
        target=self.root/"ledger-cas-pilot-manifest";target.mkdir();shutil.copyfile(pth,target/h.MANIFEST)
        self.svc.phase="pilot"

def admitted(fn,phase,e,now):
    try:fn(phase,e,now);return True
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError):return False

def checks():
    worlds=fp=fn=n=controls=0
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));base=q.env
        # Independent finite oracle: only exact literal identity tuple, valid
        # interval [115,200), correct source and explicit V10 marker admit.
        for actor,login,trigger,event,ref,attempt,source,kind,now in itertools.product(
            ("23631165","99"),("altsun","other"),("altsun","other"),("workflow_dispatch","push"),
            ("refs/heads/main","refs/tags/v0.1.0"),("1","2"),("1"*40,"9"*40),
            ("ledger-expiring-run-v10","old"),(99,114,115,122,199,200,201)):
            e=dict(base,GITHUB_ACTOR_ID=actor,GITHUB_ACTOR=login,GITHUB_TRIGGERING_ACTOR=trigger,
                   GITHUB_EVENT_NAME=event,GITHUB_REF=ref,GITHUB_RUN_ATTEMPT=attempt,GITHUB_SHA=source)
            d=copy.deepcopy(q.envelope);d["kind"]=kind;e[v.INPUT]=encoded(d)
            expected=(actor,login,trigger,event,ref,attempt,source,kind)==(
                "23631165","altsun","altsun","workflow_dispatch","refs/heads/main","1","1"*40,"ledger-expiring-run-v10") and now in (115,122,199)
            observed=admitted(p.decide,"prepare",e,now)
            worlds+=1;n+=observed;fp+=observed and not expected;fn+=expected and not observed
        need((worlds,n,fp,fn)==(1792,3,0,0),"literal worlds")
    # Feed actual first and full gates separately. A held first gate never reads a token.
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));e=q.env_at("prepare")
        for k,val in ((v.INPUT,""),("GITHUB_ACTOR_ID","99"),("GITHUB_TRIGGERING_ACTOR","other"),
                      ("GITHUB_ACTOR","other"),("GITHUB_RUN_ATTEMPT","2"),("GITHUB_SHA","9"*40),
                      ("GITHUB_JOB","other"),("GITHUB_REPOSITORY_ID","99"),("SSLKEYLOGFILE","synthetic"),
                      (v.RECEIPT,""),("GITHUB_RUN_ID","75")):
            need(q.run_new("prepare",dict(e,**{k:val}))["result"]=="HOLD"
                 and q.token_reads==0 and not q.svc.reads,"pre-token negative "+k);controls+=1
        need(q.run_new("prepare",e,clock=lambda:200)["result"]=="HOLD" and q.token_reads==0,"expired");controls+=1
        need(q.run_new("prepare",e,clock=lambda:121)["result"]=="HOLD" and q.token_reads==0,"preflight clock rollback");controls+=1
    for mode in ("other-actor","cancelled","main-drift"):
        with tempfile.TemporaryDirectory() as td:
            q=Harness(Path(td));q.mode=mode
            need(q.run_new("prepare")["result"]=="HOLD" and not q.svc.writes,"native "+mode);controls+=1
    # Real inherited bridge, actual pinned read/GET and GraphQL fake connections.
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));q.prepared_new();z=q.run_new("pilot")
        need(z["result"]=="DISCOVERY_HOLD" and z["pair_executor_invoked"] and len(q.svc.writes)==2,"real inert pair "+str(z))
        max_reads=max(x.calls for x in q.reader_calls)
        need(max_reads<=32 and q.svc.winner is not None and q.svc.head!=q.svc.s["genesis"],"bounded one winner")
        need(q.run_new("pilot")["result"]=="HOLD" and len(q.svc.writes)==2,"post-winner replay");controls+=3
    for mode in ("abandoned","cross-run-grant","cancelled","main-drift","other-actor"):
        with tempfile.TemporaryDirectory() as td:
            q=Harness(Path(td));q.prepared_new();q.mode=mode
            need(q.run_new("pilot")["result"]=="HOLD" and not q.svc.writes,"pilot "+mode);controls+=1
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td),skip=True);q.prepared_new()
        need(q.run_new("pilot")["result"]=="HOLD" and q.attempts==2,"uncertain")
        need(q.run_new("pilot")["result"]=="HOLD" and q.attempts==2,"same-run local claim")
        controls+=2
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));q.prepared_new();e=q.env_at("pilot");e["GITHUB_RUN_ID"]="75"
        need(q.run_new("pilot",e)["result"]=="HOLD" and not q.svc.writes,"retained cross-run receipt");controls+=1
        ticks=iter((122,123,122))
        need(q.run_new("pilot",clock=lambda:next(ticks,122))["result"]=="HOLD" and not q.svc.writes,"sticky rollback");controls+=1
        need(q.run_new("pilot",clock=lambda:200)["result"]=="HOLD" and not q.svc.writes,"abandoned past expiry");controls+=1
    # Same setup can be presented in a different run within the lifetime;
    # the independent owner approval is still exact per run. A new correctly
    # issued preflight receipt cannot transplant the prior artifact/grant.
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));q.prepared_new();e=q.env_at("pilot")
        e["GITHUB_RUN_ID"]="75";e[v.RECEIPT]=encoded(p.decide("pilot",e,122))
        original=q.svc.response
        def another(method,path,body):
            if path.endswith("/actions/runs/75/attempts/1"):
                result=original(method,path.replace("/75/","/74/"),body);result["id"]=75;return result
            return original(method,path,body)
        q.svc.response=another
        def new_reader(token,s,c):
            need(c["run_id"]==75,"exact new run")
            return ir.InertV10ReadOnlyHTTP(token,s,75,q.svc.factory)
        q.reader=new_reader
        need(q.run_new("pilot",e)["result"]=="HOLD" and not q.svc.writes,"fresh cross-run receipt still cannot transplant artifact")
        controls+=1
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));q.prepared_new()
        # Exact owner digest approval exists in the inert provider before 200.
        # It cannot extend the embedded deadline even if runner is late.
        e=q.env_at("pilot",now=199)
        need(q.run_new("pilot",e,clock=lambda:200)["result"]=="HOLD" and not q.svc.writes,"approved before deadline but job starts at expiry")
        need(q.run_new("pilot",e,clock=lambda:201)["result"]=="HOLD" and not q.svc.writes,"approved before deadline but job starts after expiry")
        controls+=2

    # Actual first gate source omission witnesses, independently chosen invalid literals.
    text=(HERE/"expiring_precheck.py").read_text()
    mutants=0
    for oldstr,newstr,kind in (
        ('"GITHUB_ACTOR_ID":OWNER,','',"actor"),
        ('"GITHUB_RUN_ATTEMPT":"1",','',"attempt"),
        ('now<expires','now<=expires',"expiry"),
        ('obj["kind"]==KIND','True',"kind"),
        ('env.get("GITHUB_SHA")==env.get("GITHUB_WORKFLOW_SHA")==source','True',"source")):
        need(text.count(oldstr)==1,"mutant anchor")
        ns={"__name__":"inert_mutant"};exec(compile(text.replace(oldstr,newstr),str(HERE/"expiring_precheck.py"),"exec"),ns)
        with tempfile.TemporaryDirectory() as td:
            q=Harness(Path(td));e=dict(q.env);now=122
            if kind=="actor":e["GITHUB_ACTOR_ID"]="99"
            if kind=="attempt":e["GITHUB_RUN_ATTEMPT"]="2"
            if kind=="expiry":now=200
            if kind=="kind":
                d=copy.deepcopy(q.envelope);d["kind"]="old";e[v.INPUT]=encoded(d)
            if kind=="source":e["GITHUB_SHA"]="9"*40
            need(not admitted(p.decide,"prepare",e,now) and admitted(ns["decide"],"prepare",e,now),"actual omission "+kind)
            mutants+=1
    # Malformed rehashed operator/setup cannot enter even checkout.
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td))
        for field,value in (("admin_bypass_disabled",False),("free_budget_confirmed",False),
                            ("checked_at",201),("owner_id",99),("evidence_sha256","0"*64)):
            d=copy.deepcopy(q.envelope);d["operator"][field]=value
            d["setup"]["operator_setup_sha256"]=digest(d["operator"])
            e=dict(q.env,**{v.INPUT:encoded(d)})
            need(not admitted(p.decide,"prepare",e,122),"malformed operator "+field);controls+=1
        for field,value in (("expires_at",1001),("ruleset_updated_at","2026-12-31T00:01:00-00:00"),
                            ("allow_owner_self_review",False),("genesis","0"*40),("workflow_blob","0"*64)):
            d=copy.deepcopy(q.envelope);d["setup"][field]=value
            if field in d["operator"]:d["operator"][field]=value;d["setup"]["operator_setup_sha256"]=digest(d["operator"])
            need(not admitted(p.decide,"prepare",dict(q.env,**{v.INPUT:encoded(d)}),122),"malformed setup "+field);controls+=1
    # Actual removed native cancellation/main/receipt gates must produce the
    # unwanted pair with exact literal witnesses (not crashes).
    runtime=(HERE/"expiring_preview.py").read_text()
    for before,after,mode in (
        ('r.get("status")=="in_progress" and r.get("conclusion") is None','True',"cancelled"),
        ('ref["object"].get("sha")==s["workflow_sha"]','True',"main-drift"),
        ('s["issued_at"]<=r["checked_at"]<=actual["checked_at"]<s["expires_at"]',
         's["issued_at"]<=r["checked_at"]<s["expires_at"]',"rollback")):
        need(runtime.count(before)==1,"runtime mutant anchor")
        ns={"__name__":"inert_mutant","__file__":str(HERE/"expiring_preview.py")}
        exec(compile(runtime.replace(before,after),str(HERE/"expiring_preview.py"),"exec"),ns)
        with tempfile.TemporaryDirectory() as td:
            q=Harness(Path(td));q.prepared_new()
            e=q.env_at("pilot",now=123 if mode=="rollback" else 122)
            if mode!="rollback":q.mode=mode
            need(q.run_new("pilot",e)["result"]=="HOLD" and not q.svc.writes,"runtime named negative "+mode)
            z=q.run_new("pilot",e,fn=ns["run"])
            need(z.get("pair_executor_invoked") is True and len(q.svc.writes)==2,"runtime mutant witness "+mode)
            mutants+=1
    # Actual inherited approval omission: wrong-run digest must not authorize
    # either mutation. Independently replace only the admission call site.
    source=(HERE/"bridge.py").read_text()
    anchor='verify_approval(reader.get("approvals"),s,approval)'
    need(source.count(anchor)==1,"approval omission anchor")
    ns={"__name__":"inert_mutant_bridge","__file__":str(HERE/"bridge.py")}
    exec(compile(source.replace(anchor,'reader.get("approvals")'),str(HERE/"bridge.py"),"exec"),ns)
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));q.prepared_new();q.mode="cross-run-grant"
        need(q.run_new("pilot")["result"]=="HOLD" and not q.svc.writes,"actual cross-run denial")
        original=b.admit
        try:
            b.admit=ns["admit"]
            z=q.run_new("pilot")
            need(z.get("pair_executor_invoked") is True and len(q.svc.writes)==2,"inherited approval mutation")
            mutants+=1
        finally:b.admit=original

    print(json.dumps({"worlds":worlds,"admitted":n,"FP":fp,"FN":fn,"actual_controls":controls,"actual_gate_mutants":mutants,
        "max_inert_read_calls":max_reads,"actual_hosted":False,"write_authority":False},sort_keys=True))

if __name__=="__main__":checks()
