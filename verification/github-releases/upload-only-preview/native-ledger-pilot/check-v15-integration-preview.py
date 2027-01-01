"""Independent inactive V15 workflow/inline gate and inert phase integration proof."""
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
import time

import yaml

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import writer_projection_v15 as projection
from v15_shell_fixture import PortableV15Shell
import writer_precheck_v15 as pre
import writer_probe_v15 as core
import writer_probe_entry_v15 as entry
import bridge as b
from check import need

def load(name,file):
    spec=importlib.util.spec_from_file_location(name,HERE/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
t=load("core_test","check-writer-probe-v15.py")
RAW=projection.WORKFLOW.read_bytes()
SHA=hashlib.sha256(RAW).hexdigest()
PINNED=("writer_precheck_v15.py","writer_probe_entry_v15.py","writer_native_entry_v15.py","writer_probe_v15.py",
        "diagnostic_precheck_v14.py","ruleset_dual_v14.py","ruleset_semantic.py","ruleset_diagnostic.py",
        "bridge.py","hosted_cli.py","expiring_preview.py","expiring_precheck.py","native_adapter.py","check.py","check_runtime_v15.py")
PFX="verification/github-releases/upload-only-preview/native-ledger-pilot/"
GUARD="${{ github.actor_id == '23631165' && github.repository == 'altsun/agent-ops' && github.repository_id == '1450053763' && github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' && github.run_attempt == 1 }}"

def verify(raw):
    d=yaml.load(raw.decode("utf-8"),Loader=yaml.BaseLoader)
    need(set(d)=={"name","on","permissions","concurrency","jobs"}
         and d["on"]=={"workflow_dispatch":{"inputs":{"conditional_setup_b64":{
            "description":"Exact canonical V15 conditional synthetic owner envelope","required":"true","type":"string"}}}}
         and d["permissions"]=={} and d["concurrency"]=={
             "group":"mana-release-ledger-cas-pilot-20261231-01","cancel-in-progress":"false"}
         and set(d["jobs"])=={"prepare","pilot"},"literal trigger/scope")
    for phase in ("prepare","pilot"):
        job=d["jobs"][phase];steps=job["steps"]
        need(job["name"]==phase and job["if"]==GUARD and job["runs-on"]=="ubuntu-latest"
             and job["timeout-minutes"]=="5" and job["permissions"]=={
                "contents":"read" if phase=="prepare" else "write","actions":"read"},"literal job")
        need((phase=="prepare" and "environment" not in job and "needs" not in job and len(steps)==6)
             or (phase=="pilot" and job["environment"]=="release-ledger-cas-pilot-20261231-01"
                 and job["needs"]=="prepare" and len(steps)==5),"literal environment/dependency")
        need(steps[0]["id"]=="admission" and set(steps[0]["env"])=={"LEDGER_CONDITIONAL_SETUP_B64"}
             and "GITHUB_TOKEN" not in steps[0]["run"] and "decide("+repr(phase) in steps[0]["run"],"first pretoken gate")
        need(steps[1]["uses"]=="actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
             and steps[1]["with"]=={"ref":"${{ github.workflow_sha }}","persist-credentials":"false"},"checkout")
        check=steps[2]["run"]
        need("GITHUB_TOKEN" not in check and "git rev-parse HEAD" in check and "git status --porcelain" in check
             and "pre.retained" in check and "==grant" in check
             and 'raw==(source/"conditional-writer-v15.workflow.yml.disabled").read_bytes()' in check
             and "hashlib.sha256(raw).hexdigest()" in check,"exact source gate")
        for name in PINNED:
            x=(HERE/name).read_text(encoding="utf-8").encode("utf-8")
            need(check.count(hashlib.sha256(x).hexdigest()+"  "+PFX+name)==1,"exact file pin "+name)
        need(check.count("  "+PFX)==len(PINNED),"no extra source pin")
        token_steps=[i for i,s in enumerate(steps) if "GITHUB_TOKEN" in s.get("env",{})]
        need(token_steps==([3] if phase=="prepare" else [4]),"sole explicit token after source gate")
    a=d["jobs"]["prepare"]["steps"]
    need(a[4]["uses"]=="actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"
         and a[4]["with"]=={"path":"${{ runner.temp }}/ledger-cas-pilot-manifest.json","archive":"false",
                            "overwrite":"false","if-no-files-found":"error","retention-days":"1"}
         and "writer_native_entry_v15.py --registered-synthetic-only receipt" in a[5]["run"]
         and "GITHUB_TOKEN" not in a[5].get("env",{}),"bounded raw artifact/tokenless receipt")
    p=d["jobs"]["pilot"]["steps"]
    need(p[3]["uses"]=="actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333"
         and p[3]["with"]=={"artifact-ids":"${{ needs.prepare.outputs.artifact_id }}",
                            "path":"${{ runner.temp }}/ledger-cas-pilot-manifest",
                            "skip-decompress":"true","digest-mismatch":"error"}
         and "writer_native_entry_v15.py --registered-synthetic-only pilot" in p[4]["run"],"exact transfer/pilot")
    need(b"AGENT_OPS_LEDGER_PILOT_ENABLED" not in raw and b"vars." not in raw
         and b"schedule:" not in raw and b"workflow_run:" not in raw,"no persistent/scheduled activation")
    return d

def setup(root):
    q,g,reader=t.setup(root);q.svc.wf=RAW;g["setup"]["workflow_blob"]=SHA;t.reseal(g)
    q.svc.s=core.legacy_setup(g["setup"])
    return q,g,reader

def env(q,g,phase,now):
    e={k:v for k,v in q.env.items() if k!="GITHUB_TOKEN" and not k.startswith("LEDGER_")}
    e["GITHUB_JOB"]="prepare" if phase=="receipt" else phase
    e["LEDGER_CONDITIONAL_SETUP_B64"]=base64.b64encode(t.canon(g)).decode("ascii")
    e["LEDGER_CONDITIONAL_PREFLIGHT_B64"]=base64.b64encode(t.canon(pre.decide(phase,e,now))).decode("ascii")
    return e

def main():
    need(projection.render_precheck()==projection.PRECHECK.read_bytes()
         and projection.render_workflow()==RAW,"generated exact bytes")
    d=verify(RAW);shells=0;mutants=0;controls=0
    # Real generated first shell step using prior exact Git Bash/WSL harness.
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q,g,_=setup(root);now=int(time.time())
        shell=PortableV15Shell(root/"portable-v15-shell")
        g["setup"].update(issued_at=now-10,expires_at=now+300)
        g["operator"]["checked_at"]=now-5;t.reseal(g)
        for phase in ("prepare","pilot"):
            script=d["jobs"][phase]["steps"][0]["run"]
            f=root/(phase+"-output");f.write_bytes(b"")
            e=env(q,g,phase,now);e.update(GITHUB_OUTPUT=str(f),RUNNER_TEMP=str(root))
            _,r=shell.run_shell(script,e,f,True)
            need(r==pre.decide(phase,e,r["checked_at"]),"literal shell receipt");shells+=1
            for key,val in (("GITHUB_ACTOR_ID","1"),("GITHUB_TRIGGERING_ACTOR","other"),("GITHUB_REF","refs/heads/x"),
                            ("GITHUB_RUN_ATTEMPT","2"),("GITHUB_SHA","9"*40),("RUNNER_DEBUG","1")):
                f.write_bytes(b"");shell.run_shell(script,dict(e,**{key:val}),f,False);shells+=1
            for mode in ("old","role","expired"):
                bad=copy.deepcopy(g)
                if mode=="old":bad["kind"]="ledger-expiring-run-v10"
                if mode=="role":bad["setup"]["actual_writer_token_scope"]="VERIFIED"
                if mode=="expired":bad["setup"]["expires_at"]=now
                t.reseal(bad);be=dict(e,LEDGER_CONDITIONAL_SETUP_B64=base64.b64encode(t.canon(bad)).decode("ascii"))
                f.write_bytes(b"");shell.run_shell(script,be,f,False);shells+=1
            # Real unverified-role guard omission accepts otherwise sealed negative.
            bad=copy.deepcopy(g);bad["setup"]["actual_writer_token_scope"]="VERIFIED";t.reseal(bad)
            be=dict(e,LEDGER_CONDITIONAL_SETUP_B64=base64.b64encode(t.canon(bad)).decode("ascii"))
            anchor='s["actual_writer_token_scope"] == "UNKNOWN"'
            need(script.count(anchor)==1,"shell mutation anchor")
            f.write_bytes(b"");shell.run_shell(script.replace(anchor,"True",1),be,f,True);shells+=1;mutants+=1
    # Real phase integration, no actual token lookup, explicit inert native
    # factories and exact generated source bytes only.
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q,g,reader=setup(root);now=t.NOW
        def transport(l,a):
            return b.DiscoveryNativeHTTP("synthetic-token",l,a,connection_factory=q.write_factory)
        class NoToken(dict):
            def __getitem__(self,k):
                need(k!="GITHUB_TOKEN","token lookup");return super().__getitem__(k)
            def get(self,k,*args):
                need(k!="GITHUB_TOKEN","token lookup");return super().get(k,*args)
        never=lambda *a:(_ for _ in ()).throw(RuntimeError("unexpected factory"))
        e=NoToken(env(q,g,"prepare",now));e["RUNNER_TEMP"]=str(root)
        kw={"workflow_bytes":RAW,"checkout_sha":g["setup"]["workflow_sha"]}
        for bad in (dict(kw,workflow_bytes=RAW+b"\n"),dict(kw,checkout_sha="9"*40)):
            res=entry.invoke("prepare",e,never,never,lambda:now,**bad)
            need(res==entry.HOLD and not (root/"ledger-cas-pilot-manifest.json").exists(),"source before factory");controls+=1
        broken=NoToken(e);broken["LEDGER_CONDITIONAL_PREFLIGHT_B64"]="not-canonical"
        need(entry.invoke("prepare",broken,never,never,lambda:now,**kw)==entry.HOLD,"receipt before factory");controls+=1
        res=entry.invoke("prepare",e,reader,never,lambda:now,**kw)
        need(res["result"]=="PREPARED_READ_ONLY" and not q.write_requests,"phase prepare");controls+=1
        raw=(root/"ledger-cas-pilot-manifest.json").read_bytes();q.svc.raw=raw
        approval=t.independent_pair(q,g,raw)
        er=NoToken(env(q,g,"receipt",now));er.update(RUNNER_TEMP=str(root),ARTIFACT_ID="83",ARTIFACT_DIGEST=t.sha(raw))
        res=entry.invoke("receipt",er,never,never,lambda:now,**kw)
        need(res["result"]=="OWNER_REVIEW_REQUIRED" and res["approval_comment"]=="ledger-cas-pilot-grant:"+approval,"tokenless receipt");controls+=1
        dest=root/"ledger-cas-pilot-manifest";dest.mkdir();shutil.copyfile(root/"ledger-cas-pilot-manifest.json",dest/"ledger-cas-pilot-manifest.json")
        q.svc.phase="pilot";q.read_requests.clear()
        ep=NoToken(env(q,g,"pilot",now));ep.update(RUNNER_TEMP=str(root),ARTIFACT_ID="83",ARTIFACT_DIGEST=t.sha(raw))
        need(entry.invoke("pilot",ep,never,never,lambda:200,**kw)==entry.HOLD and not q.read_requests,"late owner wait before factory");controls+=1
        q.svc.mode="wrong-review"
        need(entry.invoke("pilot",ep,reader,never,lambda:now,**kw)==entry.HOLD and not q.write_requests,"wrong owner digest no pair");controls+=1
        q.svc.mode="ok";q.read_requests.clear()
        res=entry.invoke("pilot",ep,reader,transport,lambda:now,**kw)
        need(res["result"]=="DISCOVERY_HOLD" and res["write_authority"] is False
             and res["actual_writer_token_scope"]=="UNKNOWN" and len(q.write_requests)==2 and len(q.read_requests)==32,"inert exact phases");controls+=1
        need(entry.invoke("pilot",ep,reader,transport,lambda:now,**kw)==entry.HOLD and len(q.write_requests)==2,"no replay");controls+=1
    for old,new in ((b"contents: read",b"contents: write"),(b"environment: release-ledger-cas-pilot-20261231-01",b"environment: production"),
                    (b"archive: false",b"archive: true"),(b"digest-mismatch: error",b"digest-mismatch: warn"),
                    (b"persist-credentials: false",b"persist-credentials: true"),(b"git status --porcelain",b"true"),
                    (b"GITHUB_TOKEN: ${{ github.token }}",b"UNEXPECTED_TOKEN: ${{ github.token }}")):
        need(old in RAW,"workflow mutant anchor")
        try:verify(RAW.replace(old,new,1))
        except ValueError:mutants+=1
        else:raise ValueError("workflow mutant escaped")
    for phase in ("prepare","receipt","pilot"):
        res=subprocess.run([sys.executable,"-I","-B",str(HERE/"writer_probe_entry_v15.py"),phase],capture_output=True,timeout=15)
        need(res.returncode==2 and json.loads(res.stdout)==entry.HOLD,"direct entry HOLD");controls+=1
    print(f"V15 INTEGRATION PASS shells={shells} actual_controls={controls} mutants={mutants} inactive_workflow_sha256={SHA}")
if __name__=="__main__":main()
