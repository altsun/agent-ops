"""Native V15 binder: exact source/owner/TTL gates, inert HTTP only."""
import base64
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import check  # historical fixture first, not the fresh no-site runtime
import writer_native_entry_v15 as native
import writer_precheck_v15 as pre
from check import need

def load(name,file):
    s=importlib.util.spec_from_file_location(name,HERE/file)
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
integration=load("v15_integration","check-v15-integration-preview.py")
t=integration.t
RAW=integration.RAW
SHA=hashlib.sha256(RAW).hexdigest()
PINNED=integration.PINNED


def fixture_source(g):
    return {"checkout_sha":g["setup"]["workflow_sha"],"clean":True,"active":RAW,"inactive":RAW,
            "pins":{k:hashlib.sha256((HERE/k).read_text(encoding="utf-8").encode("utf-8")).hexdigest() for k in PINNED}}


class Trace(dict):
    def __init__(self,values):
        super().__init__(values);self.tokens=0
    def __getitem__(self,key):
        if key=="GITHUB_TOKEN":self.tokens+=1
        return super().__getitem__(key)


def run(phase,e,source,q,now=t.NOW,module=native,registered=True):
    out=[]
    args=["--registered-synthetic-only",phase] if registered else [phase]
    code=module.main(args,env=e,source_probe=source,read_connection=q.read_factory,
                     write_connection=q.write_factory,clock=now if callable(now) else lambda:now,emit=out.append)
    need(len(out)==1 and "synthetic-token" not in out[0],"fixed sanitized output")
    r=json.loads(out[0])
    need(r["write_authority"] is False and r["actual_writer_token_scope"]=="UNKNOWN","no role or authority")
    need(code==(0 if r["result"] in {"PREPARED_READ_ONLY","OWNER_REVIEW_REQUIRED","DISCOVERY_WITNESS_PREVIEW"} else 2),"terminal HOLD exit")
    return r


def make_env(q,g,phase,root):
    e=integration.env(q,g,phase,t.NOW)
    e["RUNNER_TEMP"]=str(root)
    if phase!="receipt":e["GITHUB_TOKEN"]="synthetic-token"
    return Trace(e)


def prepared(root):
    q,g,_=integration.setup(root);source=fixture_source(g)
    ep=make_env(q,g,"prepare",root)
    r=run("prepare",ep,lambda:source,q)
    need(r["result"]=="PREPARED_READ_ONLY" and ep.tokens==1 and not q.write_requests,"actual native read-only prepare")
    raw=(root/"ledger-cas-pilot-manifest.json").read_bytes();q.svc.raw=raw
    approval=t.independent_pair(q,g,raw)
    er=make_env(q,g,"receipt",root);er.update(ARTIFACT_ID="83",ARTIFACT_DIGEST=t.sha(raw))
    before=len(q.read_requests)
    r=run("receipt",er,lambda:source,q)
    need(r["result"]=="OWNER_REVIEW_REQUIRED" and er.tokens==0 and before==len(q.read_requests)
         and r["approval_comment"]=="ledger-cas-pilot-grant:"+approval,"tokenless exact owner digest")
    dest=root/"ledger-cas-pilot-manifest";dest.mkdir();shutil.copyfile(root/"ledger-cas-pilot-manifest.json",dest/"ledger-cas-pilot-manifest.json")
    q.svc.phase="pilot";q.read_requests.clear()
    e=make_env(q,g,"pilot",root);e.update(ARTIFACT_ID="83",ARTIFACT_DIGEST=t.sha(raw))
    return q,g,source,e


def main():
    need(native.expected_pins(RAW)==fixture_source({"setup":{"workflow_sha":"1"*40}})["pins"],"independent literal pin map")
    need(set(native.PINNED)==set(PINNED) and len(PINNED)==15,"independent exact closure")
    # Full native binding through official adapters, neutral inert HTTP fixture.
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q,g,source,e=prepared(root);result=run("pilot",e,lambda:source,q)
        need(result["result"]=="DISCOVERY_HOLD" and e.tokens==1 and len(q.write_requests)==2
             and len(q.read_requests)==32 and q.svc.head!=t.GENESIS,"native one winner, generic loser HOLD")
        need(result["winner"]["parent"]==t.GENESIS,"native winner parent")
        before=len(q.write_requests);e.tokens=0
        need(run("pilot",e,lambda:source,q)==native.HOLD and len(q.write_requests)==before,"replay stopped")
    controls=4
    # Source and admission gates must all fail before token lookup or provider
    # factory. Stronger actual local V14 source refusal also tested below.
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q,g,_=integration.setup(root);source=fixture_source(g)
        for mode in ("dirty","checkout","active","inactive","pin","missing-pin","extra-pin","bool-clean","source-exception"):
            bad=copy.deepcopy(source)
            if mode=="dirty":bad["clean"]=False
            if mode=="checkout":bad["checkout_sha"]="9"*40
            if mode=="active":bad["active"]=RAW+b"\n"
            if mode=="inactive":bad["inactive"]=RAW+b"\n"
            if mode=="pin":bad["pins"][PINNED[0]]="9"*64
            if mode=="missing-pin":del bad["pins"][PINNED[0]]
            if mode=="extra-pin":bad["pins"]["extra.py"]="9"*64
            if mode=="bool-clean":bad["clean"]=1
            def observe():
                if mode=="source-exception":raise RuntimeError("private-customer-record-synthetic")
                return bad
            e=make_env(q,g,"prepare",root);r=run("prepare",e,observe,q)
            need(r==native.HOLD and e.tokens==0 and not q.read_requests and not q.write_requests,"pretoken source "+mode);controls+=1
        # Both active/inactive source bytes altered and the grant fully
        # resealed: independent exact projected file still refuses pretoken.
        changed=copy.deepcopy(g);bad=copy.deepcopy(source)
        bad["active"]=bad["inactive"]=RAW+b"\n"
        changed["setup"]["workflow_blob"]=hashlib.sha256(bad["active"]).hexdigest();t.reseal(changed)
        e=make_env(q,changed,"prepare",root)
        need(run("prepare",e,lambda:bad,q)==native.HOLD and e.tokens==0 and not q.read_requests,"coherent wrong workflow")
        controls+=1
        for key,val in (("GITHUB_ACTOR_ID","1"),("GITHUB_TRIGGERING_ACTOR","other"),("GITHUB_RUN_ATTEMPT","2"),
                        ("GITHUB_JOB","pilot"),("GITHUB_SHA","9"*40),("RUNNER_DEBUG","1"),
                        ("LEDGER_CONDITIONAL_PREFLIGHT_B64","not-canonical")):
            e=make_env(q,g,"prepare",root);e[key]=val
            called=[]
            def observe():called.append(True);return source
            r=run("prepare",e,observe,q)
            need(r==native.HOLD and e.tokens==0 and not called and not q.read_requests,"pretoken owner/context "+key);controls+=1
        e=make_env(q,g,"prepare",root)
        r=run("prepare",e,lambda:source,q,now=200)
        need(r==native.HOLD and e.tokens==0 and not q.read_requests,"expiry before token");controls+=1
        # Actual current local source is inactive and staged, not hypothetical
        # registered source. No actual network default is ever reached.
        e=make_env(q,g,"prepare",root);r=run("prepare",e,native.local_source,q)
        need(r==native.HOLD and e.tokens==0 and not q.read_requests,"actual inactive checkout");controls+=1
        e=make_env(q,g,"prepare",root);r=run("prepare",e,lambda:source,q,registered=False)
        need(r==native.HOLD and e.tokens==0 and not q.read_requests,"direct mode HOLD");controls+=1
    # A valid owner gate allows only bounded readback. Invalid actual owner
    # review, artifact, rule etc cannot construct/supply native mutation.
    for mode in ("wrong-review","artifact-repo","env-bypass","nonempty-bypass","main-drift","cancelled"):
        with tempfile.TemporaryDirectory() as td:
            q,g,source,e=prepared(Path(td))
            if mode in ("main-drift","cancelled"):q.mode=mode
            else:q.svc.mode=mode
            r=run("pilot",e,lambda:source,q)
            need(r==native.HOLD and e.tokens==1 and not q.write_requests and q.svc.head==t.GENESIS,"provider gate "+mode);controls+=1
    # No-side-effect transport denial/timeout retains consume marker and never
    # retries the exact pair, even after the fake fault disappears.
    for fault in ("write-denial","write-timeout"):
        with tempfile.TemporaryDirectory() as td:
            q,g,source,e=prepared(Path(td));q.fault=fault
            r=run("pilot",e,lambda:source,q)
            n=len(q.write_requests)
            need(r==native.HOLD and n<=2 and q.svc.head==t.GENESIS,"uncertain native fault");controls+=1
            q.fault=None;e.tokens=0
            need(run("pilot",e,lambda:source,q)==native.HOLD and len(q.write_requests)==n,"no native retry");controls+=1
    # Actual inert commit then lost acknowledgement: both requests may
    # be sent, one provider-side fake commit survives, no false success
    # or rollback and no second pair.
    with tempfile.TemporaryDirectory() as td:
        q,g,source,e=prepared(Path(td))
        original=q.write_factory
        def lost(*args,**kwargs):
            c=original(*args,**kwargs)
            class Conn:
                sock=None
                def request(self,*a,**kw):c.request(*a,**kw)
                def getresponse(self):raise OSError("synthetic lost ACK after effect")
                def close(self):c.close()
            return Conn()
        q.write_factory=lost
        r=run("pilot",e,lambda:source,q)
        need(r==native.HOLD and len(q.write_requests)==2 and q.svc.head!=t.GENESIS,"partial side effect HOLD")
        q.write_factory=original;e.tokens=0
        need(run("pilot",e,lambda:source,q)==native.HOLD and len(q.write_requests)==2,"partial no retry or rollback")
        controls+=2
    # Actual local source subprocess receives no token/credential/GIT_ env.
    # Neutral subprocess spy wraps the existing function, no network.
    seen=[];original=native.subprocess.run
    def spy(*args,**kwargs):
        env=kwargs.get("env")
        need(type(env) is dict and set(env)<= {"PATH","SystemRoot","WINDIR","PATHEXT","COMSPEC"},"clean local child env")
        seen.append(True)
        return original(*args,**kwargs)
    native.subprocess.run=spy
    try:
        e=native.local_source();need(e["clean"] is False or e["active"]!=e["inactive"] or e["checkout_sha"]!="1"*40,
             "actual checkout cannot satisfy inert fixture source")
    finally:native.subprocess.run=original
    need(len(seen)==3,"actual finite local metadata");controls+=1
    # Source pin/checkout omissions are actual pretoken mutants: otherwise
    # fully valid closed fixture attempts the original read-only prepare.
    source_code=(HERE/"writer_native_entry_v15.py").read_text(encoding="utf-8")
    edits=(('and evidence["clean"] is True and evidence["checkout_sha"]==s["workflow_sha"]',
            'and evidence["checkout_sha"]==s["workflow_sha"]',"clean",False),
           ('and evidence["checkout_sha"]==s["workflow_sha"]','',"checkout_sha","9"*40),
           ('pre.canonical(evidence["pins"])==pre.canonical(pins)','True',"pins",{}))
    mutants=0
    for a,z,field,val in edits:
        need(source_code.count(a)==1,"native mutation anchor")
        ns={"__name__":"native_binder_mutant","__file__":str(HERE/"writer_native_entry_v15.py")}
        exec(compile(source_code.replace(a,z,1),"native_binder_mutant","exec"),ns)
        class Mut:
            main=staticmethod(ns["main"])
        with tempfile.TemporaryDirectory() as td:
            q,g,_=integration.setup(Path(td));source=fixture_source(g);source[field]=val
            e=make_env(q,g,"prepare",Path(td));r=run("prepare",e,lambda:source,q,module=Mut)
            # Checkout drift is also independently checked by entry; omission
            # alone may survive because it still fails before token. Record
            # the redundant guard explicitly below, never call it killed.
            if field=="checkout_sha":
                need(r==native.HOLD and e.tokens==0 and not q.read_requests,"redundant source checkout guard")
                controls+=1
            else:
                need(r["result"]=="PREPARED_READ_ONLY" and e.tokens==1 and q.read_requests,"native source omission killed")
                mutants+=1
    # Actual standalone without mode always hard HOLD, no provider.
    for args in ([],["prepare"],["receipt"],["pilot"]):
        z=subprocess.run([sys.executable,"-I","-B",str(HERE/"writer_native_entry_v15.py"),*args],capture_output=True,timeout=15)
        need(z.returncode==2 and json.loads(z.stdout)==native.HOLD,"standalone hard HOLD");controls+=1
    print(f"V15 NATIVE PASS controls={controls} killed_mutants={mutants} redundant_survivors=1 native_workflow_sha256={SHA}")
if __name__=="__main__":main()
