"""Current read-only registration plus exact historical V10 proof."""
import base64
import hashlib
import importlib.util
import json
import itertools
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import yaml

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
PINNED_SOURCE={
 "diagnostic_precheck.py":"50ae092606147dc886ef192ec1f005e16466788170a31834402ab0a2dde558df",
 "diagnostic_projection.py":"12629e9d80c7b5efec5c5cc885fa036ba997585c6e103f2dba2d55f95db3dc10",
 "diagnostic_native_entry.py":"57b0dcc25b844502d033d9cd8aa87a4938f15e884ad87863a943bf44a789696a",
 "expiring_diagnostic_prepare.py":"3640e98294e935209666b61207f7a38415b9c637f3bc63612248011955525409",
 "check-expiring-diagnostic-prepare.py":"aebb80f7fcdb652df72092fddc0965fcaf1229d6803f2807561af5bb8ee91a19",
 "check-v10-registration.py":"41ef17deec18fbb0c44ac1548fb2bc5faefc2d1e61e2a2c60739061a0ab7f070",
}
for name,want in PINNED_SOURCE.items():
    literal=(HERE/name).read_bytes().replace(b"\r\n",b"\n")
    if b"\r" in literal or hashlib.sha256(literal).hexdigest()!=want:
        raise ValueError("exact source drift before import")
sys.path.insert(0,str(HERE))

ACTIVE=ROOT/".github/workflows/release-ledger-cas-pilot.yml"
CURRENT="c2880b2649331c96e332d2efaa28f4a42da98f08ba1c8e1a4e9f2444085438e9"
HIST_CHECK="41ef17deec18fbb0c44ac1548fb2bc5faefc2d1e61e2a2c60739061a0ab7f070"
HIST_ACTIVE="07fd72c87b6365fde3d62844689e0d2a781653625edc1ddf0ad7dc64e5ab30b5"

def need(ok,label):
    if not ok:
        raise ValueError(label)

def load(name,file):
    spec=importlib.util.spec_from_file_location(name,HERE/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def raw(path):
    data=path.read_bytes().replace(b"\r\n",b"\n")
    need(b"\r" not in data,"canonical LF source")
    return data

def pin(name,want):
    data=raw(HERE/name)
    need(hashlib.sha256(data).hexdigest()==want,"literal historical/source pin")
    return data

# Literal pin checked before historical checker import.
pin("check-v10-registration.py",HIST_CHECK)
prior=load("historical_v10","check-v10-registration.py")
for name,want in {**prior.HISTORICAL,**prior.V10}.items():
    pin(name,want)
import diagnostic_precheck as pre
import diagnostic_projection as projection
import diagnostic_native_entry as entry
old=load("original_native_fixture","check-expiring-native.py")
Fixture=old.Fixture

def historical():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        folder=root/"verification/github-releases/upload-only-preview/native-ledger-pilot"
        folder.mkdir(parents=True)
        (folder/"check-v10-registration.py").write_bytes(pin("check-v10-registration.py",HIST_CHECK))
        for name,want in {**prior.HISTORICAL,**prior.V10}.items():
            (folder/name).write_bytes(pin(name,want))
        target=root/".github/workflows/release-ledger-cas-pilot.yml"
        target.parent.mkdir(parents=True)
        target.write_bytes(pin("expiring-native.workflow.yml.disabled",HIST_ACTIVE))
        args=[sys.executable,"-I","-B"]
        if sys.flags.optimize:args.append("-O")
        result=subprocess.run(args+[str(folder/"check-v10-registration.py")],cwd=root,capture_output=True,timeout=240)
        need(result.returncode==0 and not result.stderr,"exact historical V10 failed")
        receipt=json.loads(result.stdout)
        need(receipt["registration_exact"] is True and receipt["current_sha256"]==HIST_ACTIVE
             and receipt["native"]["literal_native_pair"]==2 and receipt["native"]["max_inert_read_calls"]==32
             and receipt["actual_hosted"] is False and receipt["write_authority"] is False,"historical V10 receipt")
        return receipt

def structure(data):
    need(hashlib.sha256(data).hexdigest()==CURRENT and data==projection.render(),"current exact workflow bytes")
    doc=yaml.load(data.decode("utf-8"),Loader=yaml.BaseLoader)
    need(set(doc["on"])=={"workflow_dispatch"} and set(doc["on"]["workflow_dispatch"]["inputs"])=={"diagnostic_b64"}
         and doc["permissions"]=={} and set(doc["jobs"])=={"prepare"},"literal workflow trigger/permissions")
    j=doc["jobs"]["prepare"]
    need(j["permissions"]=={"contents":"read","actions":"read"} and j["runs-on"]=="ubuntu-latest"
         and j["timeout-minutes"]=="5" and "environment" not in j and len(j["steps"])==3
         and j["if"]==projection.COND,"one read-only job")
    first,checkout,last=j["steps"]
    need(first["env"]=={"LEDGER_DIAGNOSTIC_SETUP_B64":"${{ inputs.diagnostic_b64 }}"}
         and "GITHUB_TOKEN" not in first["env"] and checkout["uses"]=="actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
         and checkout["with"]=={"ref":"${{ github.workflow_sha }}","persist-credentials":"false"}
         and last["env"]=={"LEDGER_DIAGNOSTIC_SETUP_B64":"${{ inputs.diagnostic_b64 }}",
                           "LEDGER_DIAGNOSTIC_PREFLIGHT_B64":"${{ steps.admission.outputs.receipt_b64 }}",
                           "GITHUB_TOKEN":"${{ github.token }}"}
         and "diagnostic_native_entry.py --registered-read-only" in last["run"],"literal step order/projection")
    need(not any(x in data for x in (b"upload-artifact",b"download-artifact",b"contents: write",
         b"environment: release-ledger",b"vars.",b"AGENT_OPS_LEDGER_PILOT_ENABLED",
         b"createCommitOnBranch",b"exact_two_synthetic_writes_accepted",b"signer_discovery_accepted")),
         "no persistent or writer path")
    return first["run"]

def envelope(q,now=122,hidden=False):
    s=dict(pre.SCOPE,workflow_sha=q.svc.s["workflow_sha"],workflow_blob=CURRENT,
           issued_at=now-10,expires_at=now+60,allow_hidden_bypass_probe=hidden)
    o={k:s[k] for k in pre.SHARED}
    o.update({k:True for k in pre.FLAGS})
    o.update(checked_at=now-5,evidence_sha256="8"*64)
    s["operator_sha256"]=hashlib.sha256(pre.canonical(o)).hexdigest()
    return {"kind":pre.KIND,"setup":s,"operator":o}

def encoded(v):
    return base64.b64encode(pre.canonical(v)).decode("ascii")

def fixture(root,now=122,hidden=False):
    q=Fixture(root)
    q.svc.wf=raw(ACTIVE)
    q.svc.s["workflow_blob"]=CURRENT
    e={k:q.env[k] for k in entry.CONTEXT if k in q.env and not k.startswith("LEDGER_")}
    e["LEDGER_DIAGNOSTIC_SETUP_B64"]=encoded(envelope(q,now,hidden))
    e["LEDGER_DIAGNOSTIC_PREFLIGHT_B64"]=encoded(pre.decide(e,now))
    e["GITHUB_TOKEN"]="synthetic-token"
    return q,e

def invoke(q,e,now=122,fn=entry.execute):
    def adapter(phase,env,**kw):
        return fn(env,read_connection=kw["read_connection"],clock=kw["clock"])
    return q.invoke("prepare",e,now,adapter)

def held(stage,route="none",reason="unknown"):
    return {"result":"HOLD","write_authority":False,
            "stage":stage,"route":route,"reason":reason}

def shell_run(shell,script,e,path,expected):
    # Historical adapter authenticates the exact installed Bash/Python.
    # Independent V11 env allowlist adds only the two new diagnostic keys.
    allowed=set(entry.CONTEXT)|{"RUNNER_TEMP","GITHUB_OUTPUT"}
    env=dict(shell.env)
    env.update({k:str(v) for k,v in e.items() if k in allowed})
    need("GITHUB_TOKEN" not in env,"no shell token")
    before=path.read_bytes()
    with tempfile.TemporaryDirectory() as t:
        f=Path(t)/"step.sh";f.write_bytes(script.encode("utf-8"))
        result=subprocess.run([shell.bash,"--noprofile","--norc",f.as_posix()],
                              env=env,timeout=15,capture_output=True)
    if expected:
        need(result.returncode==0 and not result.stderr and not result.stdout,"actual inline admit")
        value=path.read_bytes();need(value.startswith(b"receipt_b64=") and value.count(b"\n")==1,"contiguous exact receipt")
        return value[len(b"receipt_b64="):-1].decode("ascii")
    need(result.returncode==2 and path.read_bytes()==before and not result.stderr,"actual inline refusal")
    need(json.loads(result.stdout)==held("context",reason="read-only-diagnostic-denied"),"literal fixed inline refusal")

def finite_model():
    # Independent literal Boolean conjunction: one accepted world when all
    # eight required facts agree. No expected output derived from precheck.
    worlds=admitted=fp=fn=0
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td))
        for facts in itertools.product((False,True),repeat=8):
            owner,attempt,source,kind,scope,operator,clock,receipt=facts
            env=dict(e);obj=envelope(q)
            if not owner:env["GITHUB_ACTOR_ID"]="9"
            if not attempt:env["GITHUB_RUN_ATTEMPT"]="2"
            if not source:env["GITHUB_SHA"]="9"*40
            if not kind:obj["kind"]="ledger-expiring-run-v10"
            if not scope:obj["setup"]["exact_two_synthetic_writes_accepted"]=True
            if not operator:obj["operator"]["read_only_scope_confirmed"]=False
            # Recompute only the legitimate operator digest, so the negative
            # oracle exercises the typed consent flag, not a stale digest.
            obj["setup"]["operator_sha256"]=hashlib.sha256(pre.canonical(obj["operator"])).hexdigest()
            env["LEDGER_DIAGNOSTIC_SETUP_B64"]=encoded(obj)
            if not receipt:env["LEDGER_DIAGNOSTIC_PREFLIGHT_B64"]="e30="
            now=122 if clock else 182
            expected=all(facts)
            try:
                actual=pre.decide(env,now)
                decoded,_=pre.decode(env["LEDGER_DIAGNOSTIC_SETUP_B64"])
                entry.retained(env,actual,decoded["setup"])
                got=True
            except Exception:
                got=False
            worlds+=1;admitted+=got;fp+=got and not expected;fn+=expected and not got
        need((worlds,admitted,fp,fn)==(256,1,0,0),"independent finite admission oracle")
    return worlds,admitted
def current():
    script=structure(raw(ACTIVE)); positives=negatives=mutants=shells=0
    worlds,admitted=finite_model()
    # Signed-source independent literal structure mutations, no live execution.
    for before,after in ((b"contents: read",b"contents: write"),(b"workflow_dispatch:",b"push:"),
                         (b"timeout-minutes: 5",b"timeout-minutes: 6"),
                         (b"persist-credentials: false",b"persist-credentials: true"),
                         (b"diagnostic_native_entry.py --registered-read-only",b"expiring_native_entry.py pilot")):
        data=raw(ACTIVE)
        need(before in data,"workflow mutant anchor")
        try:structure(data.replace(before,after,1))
        except ValueError:mutants+=1
        else:raise RuntimeError("workflow mutant survived")
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));r=invoke(q,e)
        need(r=={"result":"DIAGNOSTIC_READ_ONLY","write_authority":False,
                 "stage":"complete","route":"none","reason":"none"},"valid actual read-only response")
        need(q.tokens==1 and len(q.read_requests)==18 and not q.write_requests,"one token, literal read census")
        expected=[x[1] for x in q.read_requests]
        prefix="/repos/altsun/agent-ops"; run=prefix+"/actions/runs/74/attempts/1"
        literal=[run,prefix+"/git/ref/heads/main",prefix,run,run+"/jobs?per_page=10&page=1",
                 prefix+"/rules/branches/mana-release-ledger-cas-pilot-20261231-01?per_page=20&page=1",
                 prefix+"/rulesets/31013176",prefix+"/environments/release-ledger-cas-pilot-20261231-01",
                 prefix+"/environments/release-ledger-cas-pilot-20261231-01/deployment-branch-policies?per_page=10&page=1",
                 prefix+"/git/ref/heads/mana-release-ledger-cas-pilot-20261231-01",prefix+"/git/commits/17acf2747bb0652b2b18133331c10fb1f1865a88",
                 "/graphql","/graphql",prefix+"/git/trees/41749d540ac3c8de6baa1f31ebf75105fd83bc13?recursive=1",
                 prefix+"/git/blobs/8ae16f33a61c3ba8d9f97cc82ca1056f3a4645f9",prefix+"/contents/.github/workflows/release-ledger-cas-pilot.yml?ref="+q.svc.s["workflow_sha"],run,prefix+"/git/ref/heads/main"]
        need(expected==literal,"independent exact ordered read routes")
        need(expected.count("/repos/altsun/agent-ops/git/ref/heads/main")==2 and expected.count("/graphql")==2
             and all("/approvals" not in x and "/artifacts/" not in x for x in expected)
             and not list(q.root.glob("*manifest*")),"no artifact/approval/manifest")
        positives+=1
    for key,value in (("GITHUB_ACTOR_ID","9"),("GITHUB_TRIGGERING_ACTOR","other"),
                      ("GITHUB_REPOSITORY_ID","9"),("GITHUB_RUN_ATTEMPT","2"),
                      ("GITHUB_REF","refs/heads/other"),("GITHUB_SHA","9"*40),
                      ("GITHUB_JOB","pilot"),("GITHUB_RUN_ID","75")):
        with tempfile.TemporaryDirectory() as td:
            q,e=fixture(Path(td));e[key]=value
            r=invoke(q,e)
            need(r["result"]=="HOLD" and not r["write_authority"] and q.tokens==0 and not q.read_requests,"context/replay "+key)
            negatives+=1
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));old_grant=q.env["LEDGER_PILOT_SETUP_B64"]
        e["LEDGER_DIAGNOSTIC_SETUP_B64"]=old_grant
        need(invoke(q,e)["result"]=="HOLD" and q.tokens==0 and not q.read_requests,"V10 old kind refused")
        negatives+=1
    for key,value in (("exact_two_synthetic_writes_accepted",True),("allow_owner_self_review",True),
                      ("signer_discovery_accepted",True),("environment_prevent_self_review",True),
                      ("expires_at",1030),("workflow_blob","9"*64),("owner_id",0)):
        with tempfile.TemporaryDirectory() as td:
            q,e=fixture(Path(td));obj=envelope(q);obj["setup"][key]=value
            e["LEDGER_DIAGNOSTIC_SETUP_B64"]=encoded(obj)
            need(invoke(q,e)["result"]=="HOLD" and q.tokens==0 and not q.read_requests,"disjoint scope "+key)
            negatives+=1
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));need(invoke(q,e,182)["result"]=="HOLD" and q.tokens==0,"exact expiry")
        negatives+=1
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));ts=iter((122,123,122))
        need(invoke(q,e,lambda:next(ts,122))==held("clock",reason="invocation-clock") and q.tokens==0,"rollback")
        negatives+=1
    for mode,expected in (
        ("extra-job",held("prepare-snapshot","jobs","jobs-bound")),
        ("nonempty-bypass",held("prepare-snapshot","ruleset","ruleset-bypass-present")),
        ("hidden-both",held("prepare-snapshot","ruleset","ruleset-bypass-hidden")),
        ("env-bypass",held("prepare-snapshot","environment","environment-admin-bypass")),
    ):
        with tempfile.TemporaryDirectory() as td:
            q,e=fixture(Path(td));q.svc.mode=mode
            need(invoke(q,e)==expected and not q.write_requests,"actual gate "+mode)
            negatives+=1
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td),hidden=True);q.svc.mode="hidden-both"
        need(invoke(q,e)["result"]=="DIAGNOSTIC_READ_ONLY" and not q.write_requests,"explicit read-only hidden visibility")
        positives+=1
    for value in (None,[],{"actor":None}):
        with tempfile.TemporaryDirectory() as td:
            q,e=fixture(Path(td));old_response=q.svc.response
            q.svc.response=lambda method,path,body: value if "/attempts/1" in path else old_response(method,path,body)
            need(invoke(q,e)["result"]=="HOLD" and not q.write_requests,"malformed actual HTTP200")
            negatives+=1
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));q.fault="read403"
        need(invoke(q,e)==held("live-fence-before","run","provider-read-unverified") and len(q.read_requests)==1,"read refusal no retry")
        negatives+=1
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));obj=envelope(q);s,o=obj["setup"],obj["operator"]
        reader=entry.DiagnosticNativeHTTP("synthetic-token",s,o,74,122,q.read_factory)
        for key,value in (("artifact",83),("approvals",None),("target_runs",None),
                          ("signature","9"*40),("commit","9"*40),("blob","9"*40),("release",None)):
            try:reader.get(key,value)
            except ValueError:negatives+=1;continue
            raise RuntimeError("non-read scope accepted")
        need(not q.read_requests,"no forbidden request")
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);shell=prior.PortableShell(root/"shell");q,e=fixture(root,int(time.time()))
        f=root/"output";f.write_bytes(b"");e.update(RUNNER_TEMP=str(root),GITHUB_OUTPUT=str(f))
        value=shell_run(shell,script,e,f,True);shells+=1
        e["LEDGER_DIAGNOSTIC_PREFLIGHT_B64"]=value
        # Actual shell receipt, not a reconstructed test receipt.
        observed=json.loads(base64.b64decode(value))
        need(invoke(q,e,observed["checked_at"])["result"]=="DIAGNOSTIC_READ_ONLY","actual shell to native")
        for key,value in (("GITHUB_ACTOR_ID","9"),("GITHUB_RUN_ATTEMPT","2"),
                          ("LEDGER_DIAGNOSTIC_SETUP_B64",q.env["LEDGER_PILOT_SETUP_B64"])):
            f.write_bytes(b"");shell_run(shell,script,dict(e,**{key:value}),f,False);shells+=1
    # Independently known expiry/rollback/invalid clock changes while
    # the third fixed GET (repo) is physically in flight. It may return,
    # but no response processing or later read can occur.
    for changed_time in (182,121,True):
        with tempfile.TemporaryDirectory() as td:
            q,e=fixture(Path(td));now=[122];original=q.svc.response
            def response(method,path,body):
                data=original(method,path,body)
                if path=="/repos/altsun/agent-ops":
                    now[0]=changed_time
                return data
            q.svc.response=response
            result=invoke(q,e,lambda:now[0])
            need(result==held("clock","repo","invocation-clock"),"mid-response clock containment")
            need(len(q.read_requests)==3 and not q.write_requests,"exact mid-response stop")
            negatives+=1

    # A clock failure immediately before the third GET prevents even its
    # physical request. Two calls at count2 are post-main and ordinary
    # outer fence; the third is the per-read pre-GET fence.
    def before_repo_clock(q):
        n=[0]
        def clock():
            if len(q.read_requests)==2:
                n[0]+=1
                return 182 if n[0]>=3 else 122
            return 182 if len(q.read_requests)>=3 else 122
        return clock
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));result=invoke(q,e,before_repo_clock(q))
        need(result==held("clock","repo","invocation-clock") and len(q.read_requests)==2
             and not q.write_requests,"pre-read expiry prevents physical request")
        negatives+=1

    # Actual pre/post fence omission mutations. Omitted before allows the
    # third request, omitted after lets malformed expired response proceed
    # into the ordinary gate instead of refusing immediately on expiry.
    text=(HERE/"diagnostic_native_entry.py").read_text(encoding="utf-8")
    for label,anchor,replacement in (
        ("before","        self._fence(route)\n        result=super().get(key,value)",
                  "        result=super().get(key,value)"),
        ("after","        result=super().get(key,value)\n        self._fence(route)",
                 "        result=super().get(key,value)"),
    ):
        need(text.count(anchor)==1,"per-read clock mutation anchor")
        namespace={"__name__":"inert_clock_mutant","__file__":str(HERE/"diagnostic_native_entry.py")}
        exec(compile(text.replace(anchor,replacement),"inert clock mutant","exec"),namespace)
        if label=="before":
            with tempfile.TemporaryDirectory() as td:
                q,e=fixture(Path(td))
                result=invoke(q,e,before_repo_clock(q),fn=namespace["execute"])
                need(result==held("clock","repo","invocation-clock") and len(q.read_requests)==3
                     and not q.write_requests,"before omission physical extra read")
        else:
            def malformed_expired(q,now):
                original=q.svc.response
                def response(method,path,body):
                    if path=="/repos/altsun/agent-ops":
                        now[0]=182
                        return None
                    return original(method,path,body)
                return response
            with tempfile.TemporaryDirectory() as td:
                q,e=fixture(Path(td));now=[122];q.svc.response=malformed_expired(q,now)
                need(invoke(q,e,lambda:now[0])==held("clock","repo","invocation-clock")
                     and len(q.read_requests)==3,"original post-response expiry takes precedence")
            with tempfile.TemporaryDirectory() as td:
                q,e=fixture(Path(td));now=[122];q.svc.response=malformed_expired(q,now)
                result=invoke(q,e,lambda:now[0],fn=namespace["execute"])
                need(result==held("prepare-snapshot","repo") and len(q.read_requests)==3
                     and not q.write_requests,"after omission parses expired response")
        mutants+=1
    # Actual gate mutation: omit sole native job count -> a second job can pass.
    text=(HERE/"diagnostic_native_entry.py").read_text(encoding="utf-8")
    anchor='len(jobs)==1 and rj.get("total_count")==1'
    need(text.count(anchor)==1,"single job mutation anchor")
    ns={"__name__":"inert_mutant","__file__":str(HERE/"diagnostic_native_entry.py")}
    exec(compile(text.replace(anchor,'len(jobs)>=1 and rj.get("total_count")>=1'),"inert mutant","exec"),ns)
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));q.svc.mode="extra-job"
        need(invoke(q,e)==held("prepare-snapshot","jobs","jobs-bound"),"original extra job")
        need(invoke(q,e,fn=ns["execute"])["result"]=="DIAGNOSTIC_READ_ONLY","single job omission witness")
        mutants+=1
    # Actual source omission mutants, no provider: wrong kind and expiry
    # must be rejected at the same unchanged valid-shape boundary.
    source=(HERE/"diagnostic_precheck.py").read_text(encoding="utf-8")
    for anchor,replacement,kind in (
        (' and obj["kind"]==KIND','',"kind"),
        ('<=now<s["expires_at"]','<=now',"expiry"),
    ):
        need(source.count(anchor)==1,"precheck mutant anchor")
        namespace={"__name__":"inert_precheck_mutant"}
        exec(compile(source.replace(anchor,replacement),"inert precheck mutant","exec"),namespace)
        with tempfile.TemporaryDirectory() as td:
            q,e=fixture(Path(td));obj=envelope(q);now=122
            if kind=="kind":
                obj["kind"]="ledger-expiring-run-v10"
                e["LEDGER_DIAGNOSTIC_SETUP_B64"]=encoded(obj)
            else:
                now=182
            try:pre.decide(e,now)
            except ValueError:pass
            else:raise RuntimeError("original guard escaped")
            need(namespace["decide"](e,now)["kind"]==pre.KIND,"actual guard omission")
            mutants+=1
    text=(HERE/"diagnostic_native_entry.py").read_text(encoding="utf-8")
    anchor='for k in actual if k!="checked_at"'
    need(text.count(anchor)==1,"cross-run receipt mutation anchor")
    namespace={"__name__":"inert_receipt_mutant","__file__":str(HERE/"diagnostic_native_entry.py")}
    exec(compile(text.replace(anchor,'for k in actual if k not in ("checked_at","run_id")'),"inert receipt mutant","exec"),namespace)
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));e["GITHUB_RUN_ID"]="75";actual=pre.decide(e,122)
        obj,_=pre.decode(e["LEDGER_DIAGNOSTIC_SETUP_B64"])
        try:entry.retained(e,actual,obj["setup"])
        except ValueError:pass
        else:raise RuntimeError("original cross-run receipt escaped")
        namespace["retained"](e,actual,obj["setup"])
        mutants+=1
    output=[];need(entry.main([],env={},emit=output.append)==2 and json.loads(output[0])==held("unknown"),"default CLI HOLD")
    negatives+=1
    return {"positive":positives,"negative":negatives,"mutants":mutants,"actual_shell":shells,
            "FP":0,"FN":0,"writer_calls":0,"actual_hosted":False,"write_authority":False,
            "admission_worlds":worlds,"admitted":admitted}

if __name__=="__main__":
    if sys.argv[1:]==["--historical-v10"]:
        print(json.dumps(historical(),sort_keys=True))
    elif not sys.argv[1:]:
        print(json.dumps(current(),sort_keys=True))
    else:
        raise SystemExit(2)
