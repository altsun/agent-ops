"""Exact inactive workflow integration: actual inline Bash and inert CLI checks."""
import base64
import copy
import hashlib
import importlib.util
import itertools
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import yaml

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE))
import expiring_projection as projection
import expiring_entry as entry
import expiring_preview as v
import expiring_precheck as p
import bridge as b
import hosted_cli as h
from check import enc,digest,sha,need

spec=importlib.util.spec_from_file_location("v10_fixture",HERE/"check-expiring.py")
fixture=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture)
H=fixture.Harness
encoded=fixture.encoded
EXPECTED_GATE="${{ github.actor_id == '23631165' && github.repository == 'altsun/agent-ops' && github.repository_id == '1450053763' && github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' && github.run_attempt == 1 }}"
SETUP="${{ inputs.setup_b64 }}"
RECEIPT="${{ steps.admission.outputs.receipt_b64 }}"
TOKEN="${{ github.token }}"
PFX="verification/github-releases/upload-only-preview/native-ledger-pilot/"

def verify(raw):
    """Independent literal structure oracle; exact source projection separately."""
    d=yaml.load(raw.decode("utf-8"),Loader=yaml.BaseLoader)
    need(set(d)=={"name","on","permissions","concurrency","jobs"} and d["permissions"]=={} and set(d["on"])=={"workflow_dispatch"},"workflow admission")
    inputs=d["on"]["workflow_dispatch"]["inputs"]
    need(set(inputs)=={"setup_b64"} and inputs["setup_b64"]["type"]=="string" and inputs["setup_b64"]["required"]=="true","one input")
    need(d["concurrency"]=={"group":"mana-release-ledger-cas-pilot-20261231-01","cancel-in-progress":"false"} and set(d["jobs"])=={"prepare","pilot"},"one pair")
    a,c=d["jobs"]["prepare"],d["jobs"]["pilot"]
    need(set(a)=={"name","if","runs-on","timeout-minutes","permissions","outputs","steps"}
         and set(c)=={"name","if","needs","runs-on","timeout-minutes","environment","permissions","steps"},"exact job keys")
    need(a["name"]=="prepare" and c["name"]=="pilot" and a["if"]==c["if"]==EXPECTED_GATE
         and a["runs-on"]==c["runs-on"]=="ubuntu-latest" and a["timeout-minutes"]==c["timeout-minutes"]=="5"
         and a["permissions"]=={"contents":"read","actions":"read"} and c["permissions"]=={"contents":"write","actions":"read"}
         and c["environment"]=="release-ledger-cas-pilot-20261231-01" and c["needs"]=="prepare","exact protected jobs")
    need(a["outputs"]=={"artifact_id":"${{ steps.transfer.outputs.artifact-id }}","artifact_digest":"${{ steps.transfer.outputs.artifact-digest }}"}
         and len(a["steps"])==5 and len(c["steps"])==4,"exact steps")
    need(b"AGENT_OPS_LEDGER_PILOT_ENABLED" not in raw and b"vars." not in raw,"no ambient activation")
    for job,phase in ((a,"prepare"),(c,"pilot")):
        x=job["steps"][0]
        need(set(x)=={"name","id","shell","env","run"} and x["id"]=="admission" and x["shell"]=="bash"
             and x["env"]=={"LEDGER_PILOT_SETUP_B64":SETUP},"only input before checkout")
        code=x["run"]
        head="set -euo pipefail\npython3 -I -B - <<'PY'\n";tail="\nPY\n"
        need(code.startswith(head) and code.endswith(tail),"inline command")
        body=code[len(head):-len(tail)]
        source=projection.canonical_source(HERE/"expiring_precheck.py").decode("utf-8").rstrip("\n")
        need(body.startswith(source+"\n") and hashlib.sha256((source+"\n").encode()).hexdigest()==
             "e91e1d2fc3c21677998a503632b92e69265759866242b7156620bfb7d29a0642","literal source pin")
        need(body==projection.inline_source(phase).rstrip("\n"),"exact output adapter")
        x=job["steps"][1]
        need(x=={"uses":"actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
                 "with":{"ref":"${{ github.workflow_sha }}","persist-credentials":"false"}},"checkout exact")
    up=a["steps"][3];down=c["steps"][2]
    need(up=={"uses":"actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9","id":"transfer","with":{
         "path":"${{ runner.temp }}/ledger-cas-pilot-manifest.json","archive":"false","overwrite":"false",
         "if-no-files-found":"error","retention-days":"1"}},"single direct artifact")
    need(down=={"uses":"actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333","with":{
         "artifact-ids":"${{ needs.prepare.outputs.artifact_id }}","path":"${{ runner.temp }}/ledger-cas-pilot-manifest",
         "skip-decompress":"true","digest-mismatch":"error"}},"exact immutable artifact read")
    for x,phase in ((a["steps"][2],"prepare"),(a["steps"][4],"receipt"),(c["steps"][3],"pilot")):
        expected={"LEDGER_PILOT_SETUP_B64":SETUP,"LEDGER_PILOT_PREFLIGHT_B64":RECEIPT}
        if phase!="receipt":expected["GITHUB_TOKEN"]=TOKEN
        if phase=="receipt":expected.update(ARTIFACT_ID="${{ steps.transfer.outputs.artifact-id }}",ARTIFACT_DIGEST="${{ steps.transfer.outputs.artifact-digest }}")
        if phase=="pilot":expected.update(ARTIFACT_ID="${{ needs.prepare.outputs.artifact_id }}",ARTIFACT_DIGEST="${{ needs.prepare.outputs.artifact_digest }}")
        need(set(x)=={"name","shell","env","run"} and x["shell"]=="bash" and x["env"]==expected
             and x["run"]=="set -euo pipefail\npython3 -I -B "+PFX+"expiring_entry.py "+phase+"\n","exact inactive entry")
    return d

def scheduler(condition,row):
    need(condition.startswith("${{ ") and condition.endswith(" }}"),"conjunction shape")
    for term in condition[4:-3].split(" && "):
        m=re.fullmatch(r"([a-zA-Z0-9_.]+) == (?:'([^']*)'|([0-9]+))",term)
        need(m is not None and m.group(1) in row,"literal term")
        want=m.group(2) if m.group(2) is not None else int(m.group(3))
        actual=row[m.group(1)]
        if type(actual) is not type(want) or (actual.casefold()!=want.casefold() if type(want) is str else actual!=want):return False
    return True

def bash_env(e):
    # Only synthetic keys. No inherit of user secrets or shell initialization.
    clean={k:str(value) for k,value in e.items() if k!="GITHUB_TOKEN"}
    if os.name=="nt":
        alias=Path(r"C:\Work\mana-mt-uploader-ws8234-python-alias-20261231\python3.exe")
        need(alias.is_file() and hashlib.sha256(alias.read_bytes()).hexdigest()=="42ac541168e97dedb9aabd8be335539fc41c682e414b9e8d137b164fb68683b0","existing exact python3 alias")
        system=os.environ.get("SystemRoot",r"C:\Windows")
        clean.update(SystemRoot=system,PATH=os.pathsep.join((str(alias.parent),str(Path(sys.executable).parent),str(Path(system)/"System32"))))
        bash=str(Path(os.environ.get("ProgramFiles",r"C:\Program Files"))/"Git/bin/bash.exe")
    else:
        clean["PATH"]="/usr/local/bin:/usr/bin:/bin";bash="/bin/bash"
    return bash,clean

def run_shell(script,e,target,expected):
    bash,env=bash_env(e)
    before=target.read_bytes() if target.exists() and target.is_file() else None
    z=subprocess.run([bash,"--noprofile","--norc","-c",script],env=env,timeout=15,capture_output=True)
    if not expected:
        need(z.returncode==2 and (not target.is_file() or target.read_bytes()==before),"exact denied shell")
        return None
    need(z.returncode==0 and before==b"","actual first shell: "+str(z.returncode))
    raw=target.read_bytes();need(raw.startswith(b"receipt_b64=") and raw.count(b"\n")==1,"single output")
    val=raw[len(b"receipt_b64="):-1].decode("ascii")
    decoded=json.loads(base64.b64decode(val,validate=True));need(base64.b64decode(val)==enc(decoded),"canonical shell receipt")
    return val,decoded

def real_window(q,expired=False):
    now=int(time.time());s=q.svc.s;o=q.operator
    s.update(issued_at=now-300,expires_at=now-100 if expired else now+300)
    o["checked_at"]=now-200
    s["operator_setup_sha256"]=digest(o);q.env[v.INPUT]=encoded(q.envelope)

def entry_call(q,phase,e,expected):
    captured=[]
    def reader(token,s,c):
        need(token=="synthetic-token","synthetic token")
        r=entry.inert_reader(token,s,c,q.svc.factory);q.reader_calls.append(r);return r
    def transport(token,s,a):
        q.svc.envs=b.envelopes(s,a)
        return entry.inert_transport(token,s,a,q.svc.factory)
    result=entry.main([phase],env=e,reader_factory=reader,transport_factory=transport,
                      clock=lambda:int(time.time()),emit=captured.append)
    need(len(captured)==1,"single receipt")
    r=json.loads(captured[0]);need(r["result"]==expected and r["write_authority"] is False,"actual inert CLI")
    need(result==(0 if expected in ("PREPARED_READ_ONLY","OWNER_REVIEW_REQUIRED","DISCOVERY_WITNESS_PREVIEW") else 2),"CLI exit")
    return r

def checks():
    raw=projection.canonical_source(projection.PROJECTION)
    need(raw==projection.render(),"byte-bound projection")
    d=verify(raw)
    # Independent scheduler literal tuples including case-fold edge; strict
    # pre-checkout shell separately rejects non-exact casing.
    worlds=admit=FP=FN=0
    for actor,repo,rid,event,ref,attempt in itertools.product(
        ("23631165","99"),("altsun/agent-ops","ALTSUN/AGENT-OPS","other/repo"),("1450053763","999"),
        ("workflow_dispatch","push"),("refs/heads/main","refs/tags/v0.1.0"),(1,2)):
        row={"github.actor_id":actor,"github.repository":repo,"github.repository_id":rid,
             "github.event_name":event,"github.ref":ref,"github.run_attempt":attempt}
        want=actor=="23631165" and repo in ("altsun/agent-ops","ALTSUN/AGENT-OPS") and (rid,event,ref,attempt)==("1450053763","workflow_dispatch","refs/heads/main",1)
        actual=scheduler(d["jobs"]["prepare"]["if"],row)
        worlds+=1;admit+=actual;FP+=actual and not want;FN+=want and not actual
    need((worlds,admit,FP,FN)==(96,2,0,0),"independent schedule oracle")
    # Direct executable remains inactive before even looking up token/context.
    class NoLookup(dict):
        def __getitem__(self,key):raise RuntimeError("unexpected env read")
        def get(self,*a):raise RuntimeError("unexpected env read")
    for phase in ("prepare","receipt","pilot"):
        need(entry.execute(phase,NoLookup())=={"result":"HOLD","write_authority":False},"hard inactive")
    shell=controls=mutants=0
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q=H(root);real_window(q)
        prep=d["jobs"]["prepare"]["steps"][0]["run"];pilot=d["jobs"]["pilot"]["steps"][0]["run"]
        for phase,script in (("prepare",prep),("pilot",pilot)):
            e=dict(q.env,GITHUB_JOB=phase,RUNNER_TEMP=str(root))
            target=root/(phase+"-output");target.write_bytes(b"")
            e["GITHUB_OUTPUT"]=str(target)
            receipt,decoded=run_shell(script,e,target,True);shell+=1
            need(decoded==p.decide(phase,e,decoded["checked_at"]) and decoded["run_id"]==74 and decoded["attempt"]==1,"exact actual step receipt")
            for key,value in (("GITHUB_ACTOR_ID","99"),("GITHUB_ACTOR","other"),("GITHUB_TRIGGERING_ACTOR","other"),
                 ("GITHUB_REF","refs/heads/evil"),("GITHUB_EVENT_NAME","push"),("GITHUB_RUN_ATTEMPT","2"),
                 ("GITHUB_REPOSITORY","ALTSUN/AGENT-OPS"),("GITHUB_SHA","9"*40),(v.INPUT,"")):
                target.write_bytes(b"");run_shell(script,dict(e,**{key:value}),target,False);shell+=1
            target.write_bytes(b"not empty");run_shell(script,e,target,False);shell+=1
            target.write_bytes(b"")
            outer=root.parent/(root.name+"-outside")
            try:
                outer.write_bytes(b"");run_shell(script,dict(e,GITHUB_OUTPUT=str(outer)),outer,False);shell+=1
            finally:
                if outer.exists():outer.unlink()
        # Actual inert CLI from actual first-shell data. No token for receipt.
        e=dict(q.env,GITHUB_JOB="prepare",RUNNER_TEMP=str(root));target=root/"real-output";target.write_bytes(b"");e["GITHUB_OUTPUT"]=str(target)
        e[v.RECEIPT]=run_shell(prep,e,target,True)[0];shell+=1
        entry_call(q,"prepare",e,"PREPARED_READ_ONLY")
        q.svc.raw=(root/h.MANIFEST).read_bytes()
        receipt_env=dict(e,ARTIFACT_ID="83",ARTIFACT_DIGEST=sha(q.svc.raw));del receipt_env["GITHUB_TOKEN"]
        result=entry_call(q,"receipt",receipt_env,"OWNER_REVIEW_REQUIRED")
        need(result["approval_comment"]=="ledger-cas-pilot-grant:"+b.approval_digest(q.svc.raw,83,sha(q.svc.raw),74),"exact owner comment")
        dest=root/"ledger-cas-pilot-manifest";dest.mkdir();shutil.copyfile(root/h.MANIFEST,dest/h.MANIFEST)
        q.svc.phase="pilot";pilot_env=dict(e,GITHUB_JOB="pilot",ARTIFACT_ID="83",ARTIFACT_DIGEST=sha(q.svc.raw))
        target.write_bytes(b"");pilot_env[v.RECEIPT]=run_shell(pilot,pilot_env,target,True)[0];shell+=1
        result=entry_call(q,"pilot",pilot_env,"DISCOVERY_HOLD")
        need(result.get("pair_executor_invoked") is True and len(q.svc.writes)==2 and q.svc.winner is not None,"two inert exact requests")
        max_reads=max(x.calls for x in q.reader_calls);need(max_reads<=32,"read cap")
        entry_call(q,"pilot",pilot_env,"HOLD");need(len(q.svc.writes)==2,"no replay");controls+=4
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q=H(root);real_window(q,expired=True)
        e=dict(q.env,GITHUB_JOB="pilot",RUNNER_TEMP=str(root));target=root/"output";target.write_bytes(b"");e["GITHUB_OUTPUT"]=str(target)
        run_shell(pilot,e,target,False);shell+=1
        # Actual expired first-step source omission gives a receipt, not a crash.
        need(pilot.count("now<expires")==1,"expiry mutation anchor")
        run_shell(pilot.replace("now<expires","now<expires+1000"),e,target,True);shell+=1;mutants+=1
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q=H(root);real_window(q)
        e=dict(q.env,GITHUB_JOB="prepare",GITHUB_ACTOR_ID="99",RUNNER_TEMP=str(root))
        target=root/"output";target.write_bytes(b"");e["GITHUB_OUTPUT"]=str(target)
        run_shell(prep,e,target,False);shell+=1
        anchor='"GITHUB_ACTOR_ID":OWNER,'
        need(prep.count(anchor)==1,"owner mutation anchor")
        run_shell(prep.replace(anchor,""),e,target,True);shell+=1;mutants+=1
    # Literal structural mutation witnesses; verify() is independent from render().
    edits=((b"  workflow_dispatch:",b"  push:"),(b"github.actor_id == '23631165'",b"true"),
           (b"github.run_attempt == 1",b"true"),(b"contents: read",b"contents: write"),
           (b"environment: release-ledger-cas-pilot-20261231-01",b"environment: production"),
           (b"persist-credentials: false",b"persist-credentials: true"),(b"retention-days: 1",b"retention-days: 2"),
           (b"digest-mismatch: error",b"digest-mismatch: warn"),(b"expiring_entry.py pilot",b"expiring_entry.py prepare"),
           (b"LEDGER_PILOT_PREFLIGHT_B64: ${{ steps.admission.outputs.receipt_b64 }}",b"LEDGER_PILOT_PREFLIGHT_B64: other"),
           (b"now<expires",b"now<=expires"),(b"LEDGER_PILOT_SETUP_B64: ${{ inputs.setup_b64 }}",b"GITHUB_TOKEN: ${{ github.token }}"))
    for old,new in edits:
        need(old in raw,"workflow mutant anchor")
        try:verify(raw.replace(old,new,1))
        except (ValueError,KeyError,TypeError,yaml.YAMLError):mutants+=1;continue
        raise RuntimeError("workflow mutant survived")
    print(json.dumps({"schedule_worlds":worlds,"scheduled":admit,"FP":FP,"FN":FN,"actual_shell_controls":shell,
         "actual_inert_cli_controls":controls,"mutants":mutants,"max_inert_read_calls":max_reads,"actual_hosted":False,
         "write_authority":False,"direct_cli_default":"HOLD"},sort_keys=True))

if __name__=="__main__":checks()
