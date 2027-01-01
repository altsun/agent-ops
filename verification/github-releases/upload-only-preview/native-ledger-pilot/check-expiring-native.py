"""Exact native source candidate: real adapters with inert HTTPS fixtures only."""
import base64
import copy
import hashlib
import importlib.util
import json
import ssl
import subprocess
from pathlib import Path
import shutil
import sys
import tempfile
import time

import yaml

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import expiring_native_entry as native
import expiring_native_policy as policy
import expiring_native_projection as projection
import expiring_projection as previous
import expiring_preview as preview
import expiring_precheck as pre
import bridge as b
from check import enc,digest,sha,need

def load(name,file):
    spec=importlib.util.spec_from_file_location(name,HERE/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
integration=load("previous_integration","check-expiring-integration.py")
H=integration.H
encoded=integration.encoded
Response=integration.fixture.old.fixture_module.Response
RAW=previous.canonical_source(projection.PROJECTION)
# Literal independently observed public setup. No synthetic claim of live state.
EXPECTED={
 "repository":"altsun/agent-ops","repository_id":1450053763,"owner_id":23631165,
 "target_ref":"refs/heads/mana-release-ledger-cas-pilot-20261231-01",
 "environment":"release-ledger-cas-pilot-20261231-01","environment_id":32837533338,
 "rule_id":31013176,"genesis":"17acf2747bb0652b2b18133331c10fb1f1865a88",
 "genesis_tree":"41749d540ac3c8de6baa1f31ebf75105fd83bc13","genesis_blob":"8ae16f33a61c3ba8d9f97cc82ca1056f3a4645f9",
 "rules_sha256":"c4cbfddb6177295acc86ef43d656b4189cd7521c6a9cd43049c2a6570ead358d",
 "ruleset_public_sha256":"dc6d1c03a3f938fa3387e520f7c2de78239b9323219bead8130e4a14b538dc58",
 "environment_sha256":"12fceaec2df6b511a478ac0e3f5431cce89a6a0f4713b83ec5237fec3f782dbe",
 "ruleset_updated_at":"2027-01-01T09:51:55.357+07:00","environment_updated_at":"2027-01-01T02:47:56Z"}
EXPECTED_SHA="07fd72c87b6365fde3d62844689e0d2a781653625edc1ddf0ad7dc64e5ab30b5"
MUTATION="""mutation LedgerPilot($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit { oid }
    ref { name prefix }
  }
}"""
SIGNATURE="""query CommitSignature($oid: GitObjectID!) {
  repository(owner: "altsun", name: "agent-ops") {
    databaseId
    object(oid: $oid) {
      ... on Commit {
        oid signature { isValid state signer { databaseId } }
        author { user { databaseId } } committer { user { databaseId } }
      }
    }
  }
}"""

def verify_projection(raw):
    # Independent exact allowed delta relative to frozen prior projection.
    need(raw==projection.render() and sha(raw)==EXPECTED_SHA and native.WORKFLOW_SHA256==EXPECTED_SHA,
         "native byte identity")
    d=yaml.load(raw.decode("utf-8"),Loader=yaml.BaseLoader)
    old=yaml.load(previous.canonical_source(previous.PROJECTION).decode("utf-8"),Loader=yaml.BaseLoader)
    scope=previous.canonical_source(HERE/"expiring_native_policy.py").decode("utf-8").rstrip("\n")
    old["name"]="Expiring synthetic release ledger CAS (one pair)"
    for phase in ("prepare","pilot"):
        x=d["jobs"][phase]["steps"][0]["run"]
        anchor="import os\nimport stat\n"
        need(x.count(scope+"\n\n"+anchor)==1 and x.count("scope_setup(json.loads(base64.b64decode(os.environ[") == 1,"exact scope before output")
        expected=old["jobs"][phase]["steps"][0]["run"].replace(anchor,scope+"\n\n"+anchor)
        call="    receipt=decide("+repr(phase)+",os.environ,time.time_ns()//1_000_000_000)\n"
        expected=expected.replace(call,call+'    scope_setup(json.loads(base64.b64decode(os.environ["LEDGER_PILOT_SETUP_B64"],validate=True))["setup"])\n')
        need(x==expected,"literal prior gate with exact scope")
        old["jobs"][phase]["steps"][0]["run"]=expected
    for job,i in (("prepare",2),("prepare",4),("pilot",3)):
        x=old["jobs"][job]["steps"][i]
        x["name"]=x["name"].replace("(preview inert entry)","(exact native candidate entry)")
        x["run"]=x["run"].replace("expiring_entry.py ","expiring_native_entry.py ")
    need(d==old,"no other workflow change")
    need(policy.SCOPE==EXPECTED and b"AGENT_OPS_LEDGER_PILOT_ENABLED" not in raw and b"vars." not in raw,"literal exact scope/no flag")
    return d

def run_native_shell(script,e,target,expected):
    # GitHub executes a generated shell file, not a long -c argument. Native
    # Git Bash truncated the initial long command-line fixture before PY;
    # execute the exact complete local script bytes by file instead.
    bash,env=integration.bash_env(e)
    before=target.read_bytes() if target.exists() and target.is_file() else None
    with tempfile.TemporaryDirectory() as temp:
        pth=Path(temp)/"step.sh";data=script.encode("utf-8");pth.write_bytes(data)
        need(pth.read_bytes()==data,"complete exact shell fixture")
        z=subprocess.run([bash,"--noprofile","--norc",pth.as_posix()],env=env,timeout=15,capture_output=True)
    if not expected:
        need(z.returncode==2 and target.read_bytes()==before,"actual denied native inline")
        return None
    need(z.returncode==0 and before==b"","actual native inline shell exit="+str(z.returncode))
    raw=target.read_bytes();need(raw.startswith(b"receipt_b64=") and raw.count(b"\n")==1,"single output")
    val=raw[len(b"receipt_b64="):-1].decode("ascii");d=json.loads(base64.b64decode(val,validate=True))
    need(base64.b64decode(val)==enc(d),"canonical native inline receipt")
    return val,d

class Fixture(H):
    def __init__(self,root):
        super().__init__(root)
        s=self.svc.s;s.update(EXPECTED,workflow_blob=EXPECTED_SHA)
        self.svc.wf=RAW;self.svc.head=s["genesis"]
        self.svc.rules={"ruleset_id":31013176,"ref":EXPECTED["target_ref"],"types":["deletion","non_fast_forward","required_linear_history","required_signatures"],"bypass":[]}
        self.svc.env={"id":32837533338,"name":EXPECTED["environment"],"owner":23631165,"prevent_self_review":False,"source_branch":"main"}
        self.svc.public_rule={"id":31013176,"name":"Synthetic ledger CAS pilot 20261231-01","source":"altsun/agent-ops",
            "source_type":"Repository","target":"branch","enforcement":"active",
            "conditions":{"ref_name":{"include":[EXPECTED["target_ref"]],"exclude":[]}},
            "created_at":"2027-01-01T09:51:55.327+07:00","updated_at":EXPECTED["ruleset_updated_at"],"types":self.svc.rules["types"]}
        need(digest(self.svc.rules)==EXPECTED["rules_sha256"] and digest(self.svc.env)==EXPECTED["environment_sha256"]
             and digest(self.svc.public_rule)==EXPECTED["ruleset_public_sha256"],"independent public setup digest")
        self.operator.update({k:s[k] for k in self.operator if k in s})
        s["operator_setup_sha256"]=digest(self.operator)
        self.env[preview.INPUT]=encoded(self.envelope)
        self.read_requests=[];self.write_requests=[];self.fault=None;self.tokens=0
        prior=self.svc.response
        def response(method,path,body):
            mapped=path.replace("/rulesets/31013176","/rulesets/71") if path.endswith("/rulesets/31013176") else path
            q=prior(method,mapped,body)
            if path.endswith("/rulesets/31013176") and self.svc.mode!="rule-timestamp" and q["updated_at"]!=EXPECTED["ruleset_updated_at"]:
                raise ValueError("literal rule timestamp")
            if path==b.PREFIX+"/rules/branches/"+EXPECTED["target_ref"].removeprefix("refs/heads/")+"?per_page=20&page=1":
                for row in q:row["ruleset_id"]=31013176
            if path.endswith("/environments/"+EXPECTED["environment"]):
                q["id"]=32837533338
                if self.svc.mode!="env-timestamp":q["updated_at"]=EXPECTED["environment_updated_at"]
            if path.endswith("/approvals") and q:
                q[0]["environments"][0]["id"]=32837533338
            return q
        self.svc.response=response
    def reseal(self):
        self.svc.s["operator_setup_sha256"]=digest(self.operator)
        self.env[preview.INPUT]=encoded(self.envelope)
    def valid_window(self,expired=False):
        now=int(time.time());self.svc.s.update(issued_at=now-300,expires_at=now-100 if expired else now+300)
        self.operator["checked_at"]=now-200;self.reseal()
    def read_factory(self,host,port,timeout,context):
        need(host=="api.github.com" and port==443 and timeout==12 and context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname and context.keylog_filename is None,"literal native read TLS")
        inner=self.svc.factory(host,port,timeout,context);q=self
        class Conn:
            sock=None
            def request(self,method,path,body,headers):
                need(headers=={"Authorization":"Bearer synthetic-token","Accept":"application/vnd.github+json","Content-Type":"application/json","X-GitHub-Api-Version":"2026-03-10","User-Agent":"agent-ops-synthetic-ledger-pilot-read"},"literal native read headers")
                base="/repos/altsun/agent-ops";s=q.svc.s
                allowed={base,base+"/actions/runs/74/attempts/1",base+"/actions/runs/74/attempts/1/jobs?per_page=10&page=1",
                    base+"/actions/runs/74/approvals",base+"/actions/artifacts/83",base+"/environments/release-ledger-cas-pilot-20261231-01",
                    base+"/environments/release-ledger-cas-pilot-20261231-01/deployment-branch-policies?per_page=10&page=1",
                    base+"/rules/branches/mana-release-ledger-cas-pilot-20261231-01?per_page=20&page=1",base+"/rulesets/31013176",
                    base+"/git/ref/heads/main",base+"/git/ref/heads/mana-release-ledger-cas-pilot-20261231-01",
                    base+"/git/commits/"+s["genesis"],base+"/git/trees/"+s["genesis_tree"]+"?recursive=1",
                    base+"/git/blobs/"+s["genesis_blob"],base+"/contents/.github/workflows/release-ledger-cas-pilot.yml?ref="+s["workflow_sha"],
                    base+"/actions/runs?branch=mana-release-ledger-cas-pilot-20261231-01&per_page=10&page=1"}
                signed={s["genesis"],s["workflow_sha"]}
                if q.svc.winner is not None:
                    allowed.update((base+"/git/commits/"+q.svc.head,base+"/git/trees/"+"7"*40+"?recursive=1",base+"/git/blobs/"+"9"*40))
                    signed.add(q.svc.head)
                if method=="POST":
                    x=json.loads(body)
                    need(path=="/graphql" and x["query"]==SIGNATURE and set(x["variables"])=={"oid"} and x["variables"]["oid"] in signed,"literal read-only signature query")
                else:
                    need(method=="GET" and body is None and path in allowed,"literal same repo route census")
                q.read_requests.append((method,path))
                inner.request(method,path,body,headers)
                if q.fault=="read403" and len(q.read_requests)==1:inner.res.status=403
                if q.fault=="read-rate" and len(q.read_requests)==1:inner.res.headers["X-RateLimit-Remaining"]="49"
                if q.fault=="read-redirect" and len(q.read_requests)==1:inner.res.status=302
                if q.fault=="read-429" and len(q.read_requests)==1:inner.res.status=429
            def getresponse(self):return inner.getresponse()
            def close(self):inner.close()
        return Conn()
    def write_factory(self,host,port,timeout,context):
        need(host=="api.github.com" and port==443 and timeout==12.0 and context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname and context.keylog_filename is None,"literal native writer TLS")
        q=self;inner=self.svc.factory(host,port,timeout,context)
        class Conn:
            sock=None
            def request(self,method,path,body,headers):
                need(method=="POST" and path=="/graphql" and headers=={"Authorization":"Bearer synthetic-token","Accept":"application/json","Content-Type":"application/json","User-Agent":"agent-ops-synthetic-ledger-pilot"},"one fixed GraphQL endpoint and headers")
                request=json.loads(body)
                need(request["query"]==MUTATION and request in [e["request"] for e in q.svc.envs],"independent literal request")
                q.write_requests.append(request)
                if q.fault=="write-denial":
                    self.res=Response(403,b"{}");return
                if q.fault=="write-timeout":raise OSError("synthetic bounded timeout")
                inner.request(method,path,body,headers);self.res=inner.getresponse()
            def getresponse(self):return self.res
            def close(self):inner.close()
        return Conn()
    def invoke(self,phase,e,now,fn=None):
        q=self
        class Traced(dict):
            def __getitem__(self,k):
                if k=="GITHUB_TOKEN":q.tokens+=1
                return super().__getitem__(k)
        output=[]
        if fn is None:
            code=native.main([phase],env=Traced(e),read_connection=self.read_factory,write_connection=self.write_factory,
                             clock=(now if callable(now) else lambda:now),emit=output.append)
            need(len(output)==1 and "synthetic-token" not in output[0],"one sanitized receipt")
            result=json.loads(output[0])
            need(code==(0 if result["result"] in ("PREPARED_READ_ONLY","OWNER_REVIEW_REQUIRED","DISCOVERY_WITNESS_PREVIEW") else 2),"actual command exit")
            return result
        return fn(phase,Traced(e),read_connection=self.read_factory,write_connection=self.write_factory,
                  clock=(now if callable(now) else lambda:now))
    def receipt_env(self,phase,now):
        e=dict(self.env,GITHUB_JOB="pilot" if phase=="pilot" else "prepare")
        e[preview.RECEIPT]=encoded(pre.decide(phase,e,now));return e
    def native_prepared(self,now,e=None):
        e=self.receipt_env("prepare",now) if e is None else e
        r=self.invoke("prepare",e,now)
        need(r["result"]=="PREPARED_READ_ONLY" and len(self.write_requests)==0,"actual native prepare")
        self.svc.raw=(self.root/"ledger-cas-pilot-manifest.json").read_bytes()
        self.env.update(ARTIFACT_ID="83",ARTIFACT_DIGEST=sha(self.svc.raw))
        self.protection={"rules":{"ruleset_public_sha256":EXPECTED["ruleset_public_sha256"],
                         "ruleset_updated_at":EXPECTED["ruleset_updated_at"],"bypass_visibility":"owner-attested-not-job-visible" if self.svc.mode=="hidden-both" else "job-observed-empty"},
                         "environment":{"environment_sha256":EXPECTED["environment_sha256"],"environment_updated_at":EXPECTED["environment_updated_at"],
                                        "admin_bypass_visibility":"owner-attested-not-job-visible" if self.svc.mode=="hidden-both" else "job-observed-disabled"}}
        literal={"schema":1,"setup":self.svc.s,"run_id":74,"attempt":1,"prepare_id":81,"pilot_name":"pilot","prepared_at":now,"protection":self.protection}
        need(self.svc.raw==enc(literal),"independent actual manifest bytes")
        er=dict(e,ARTIFACT_ID="83",ARTIFACT_DIGEST=sha(self.svc.raw));del er["GITHUB_TOKEN"]
        before=self.tokens;r=self.invoke("receipt",er,now)
        self.approval=digest({"manifest_sha256":sha(self.svc.raw),"artifact_id":83,"artifact_sha256":sha(self.svc.raw),
                               "run_id":74,"attempt":1,"pilot_name":"pilot"})
        need(r["result"]=="OWNER_REVIEW_REQUIRED" and r["approval_comment"]=="ledger-cas-pilot-grant:"+self.approval and self.tokens==before,"actual tokenless digest")
        dest=self.root/"ledger-cas-pilot-manifest";dest.mkdir();shutil.copyfile(self.root/"ledger-cas-pilot-manifest.json",dest/"ledger-cas-pilot-manifest.json")
        self.svc.phase="pilot";self.prepared_at=now
    def literal_pair(self,now):
        # Derive from independent known run/job/artifact/protection records.
        a={"grant_sha256":self.approval,"setup_sha256":digest(self.svc.s),"run_id":74,"attempt":1,"pilot_job_id":82,
           "artifact_id":83,"manifest_sha256":sha(self.svc.raw),"issued_at":self.svc.s["issued_at"],"prepared_at":self.prepared_at,
           "invocation_started_at":now,"admitted_at":now,"expires_at":self.svc.s["expires_at"],"genesis":self.svc.s["genesis"],
           "target_ref":EXPECTED["target_ref"],"discovery_only":True,"protection":self.protection}
        ah=digest(a);rows=[]
        for label in ("a","b"):
            path="pilot/child-"+label+".json"
            raw=enc({"pilot":"ledger-cas-pilot-20261231-01","child":label,"grant_sha256":self.approval,"admission_sha256":ah})
            request={"query":MUTATION,"variables":{"input":{"branch":{"repositoryNameWithOwner":"altsun/agent-ops","refName":EXPECTED["target_ref"]},
                "expectedHeadOid":EXPECTED["genesis"],"message":{"headline":"synthetic ledger CAS child "+label},
                "fileChanges":{"additions":[{"path":path,"contents":base64.b64encode(raw).decode("ascii")}]}}}}
            rows.append({"label":label,"request":request,"path":path,"sha256":sha(raw),"request_sha256":digest(request)})
        self.svc.envs=rows

def checks():
    d=verify_projection(RAW);controls=mutants=shells=0
    # Actual exact scope shallow exhaustive: one literal positive, each field
    # changed and wrong typed value separately rejected independently.
    for k,want in EXPECTED.items():
        valid=dict(EXPECTED);policy.scope_setup(valid);controls+=1
        other=want+1 if type(want) is int else want+"x"
        for bad in (other,None):
            try:policy.scope_setup(dict(valid,**{k:bad}))
            except ValueError:controls+=1;continue
            raise RuntimeError("scope invalid accepted")
    # Actual generated first-step shell and exact native binder, fake
    # connections only. No implicit real default ever exercised.
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));q.valid_window();now=int(time.time())
        for phase in ("prepare","pilot"):
            script=d["jobs"][phase]["steps"][0]["run"]
            f=q.root/(phase+"-output");f.write_bytes(b"");e=dict(q.env,GITHUB_JOB=phase,RUNNER_TEMP=str(q.root),GITHUB_OUTPUT=str(f))
            receipt,parsed=run_native_shell(script,e,f,True);shells+=1
            need(parsed==pre.decide(phase,e,parsed["checked_at"]),"exact inline receipt")
            # The native scope itself refuses a valid-shaped alternate genesis.
            changed=copy.deepcopy(q.envelope);changed["setup"]["genesis"]="9"*40
            bad=dict(e,**{preview.INPUT:encoded(changed)});f.write_bytes(b"")
            run_native_shell(script,bad,f,False);shells+=1
            anchor='    scope_setup(json.loads(base64.b64decode(os.environ["LEDGER_PILOT_SETUP_B64"],validate=True))["setup"])'
            need(script.count(anchor)==1,"scope mutant anchor")
            run_native_shell(script.replace(anchor,"    pass"),bad,f,True);shells+=1;mutants+=1
        # Connect the exact actual first-step receipt (not a recomputed one)
        # through the native executable prepare, receipt and pilot entry.
        prep=d["jobs"]["prepare"]["steps"][0]["run"];pilot=d["jobs"]["pilot"]["steps"][0]["run"]
        f=q.root/"real-output";f.write_bytes(b"")
        e=dict(q.env,GITHUB_JOB="prepare",RUNNER_TEMP=str(q.root),GITHUB_OUTPUT=str(f))
        value,observed=run_native_shell(prep,e,f,True);e[preview.RECEIPT]=value;shells+=1
        q.native_prepared(observed["checked_at"],e)
        f.write_bytes(b"");e=dict(q.env,GITHUB_JOB="pilot",RUNNER_TEMP=str(q.root),GITHUB_OUTPUT=str(f))
        value,observed=run_native_shell(pilot,e,f,True);e[preview.RECEIPT]=value;shells+=1
        now=observed["checked_at"];q.literal_pair(now)
        start_reads=len(q.read_requests);r=q.invoke("pilot",e,now)
        max_reads=len(q.read_requests)-start_reads
        need(r["result"]=="DISCOVERY_HOLD" and r.get("pair_executor_invoked") and len(q.write_requests)==2 and q.svc.winner is not None,"actual native fake pair")
        need(set(json.dumps(x,sort_keys=True) for x in q.write_requests)==set(json.dumps(x["request"],sort_keys=True) for x in q.svc.envs)
             and max_reads==32,"literal requests and cap")
        need(q.invoke("pilot",q.receipt_env("pilot",now),now)["result"]=="HOLD" and len(q.write_requests)==2,"no pair replay");controls+=3
    for mode in ("other-actor","cancelled","main-drift","abandoned","cross-run-grant"):
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td));now=122;q.native_prepared(now);q.literal_pair(now);q.mode=mode
            r=q.invoke("pilot",q.receipt_env("pilot",now),now)
            need(r["result"]=="HOLD" and not q.write_requests,"native "+mode);controls+=1
    for mode in ("env-bypass","nonempty-bypass","extra-job","paginated","rule-timestamp","env-timestamp","artifact-repo"):
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td));now=122;q.native_prepared(now);q.literal_pair(now);q.svc.mode=mode
            need(q.invoke("pilot",q.receipt_env("pilot",now),now)["result"]=="HOLD" and not q.write_requests,"provider ACL/immutable "+mode);controls+=1
    for fault in ("read403","read-rate","read-redirect","read-429"):
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td));q.fault=fault
            need(q.invoke("prepare",q.receipt_env("prepare",122),122)["result"]=="HOLD" and len(q.read_requests)==1 and not q.write_requests,"no retry "+fault);controls+=1
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));now=122;q.native_prepared(now);q.literal_pair(now);q.fault="write-denial"
        need(q.invoke("pilot",q.receipt_env("pilot",now),now)["result"]=="HOLD" and len(q.write_requests)==2 and q.svc.head==EXPECTED["genesis"],"two bounded denied calls")
        need(q.invoke("pilot",q.receipt_env("pilot",now),now)["result"]=="HOLD" and len(q.write_requests)==2,"no retry after denial");controls+=2
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));q.native_prepared(122);q.literal_pair(122)
        e=q.receipt_env("pilot",199)
        before=q.tokens;need(q.invoke("pilot",e,200)["result"]=="HOLD" and q.tokens==before and not q.write_requests,"late approval before token")
        before=q.tokens;need(q.invoke("pilot",dict(e,GITHUB_RUN_ATTEMPT="2"),199)["result"]=="HOLD" and q.tokens==before,"rerun")
        e=q.receipt_env("pilot",122);e["GITHUB_RUN_ID"]="75";before=q.tokens
        need(q.invoke("pilot",e,122)["result"]=="HOLD" and q.tokens==before,"cross-run receipt")
        controls+=3
    # Actual hidden protection visibility path is explicit synthetic HOLD,
    # even with a signed winner. It never upgrades to native authority.
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));q.svc.mode="hidden-both"
        need(q.invoke("prepare",q.receipt_env("prepare",122),122)["result"]=="HOLD" and not q.write_requests,"unapproved hidden settings")
        q.svc.s["allow_hidden_bypass_probe"]=True;q.operator["allow_hidden_bypass_probe"]=True;q.reseal()
        q.native_prepared(122);q.literal_pair(122)
        r=q.invoke("pilot",q.receipt_env("pilot",122),122)
        need(r["result"]=="DISCOVERY_HOLD" and r.get("post_owner_attestation_required") is True and r["write_authority"] is False and len(q.write_requests)==2,"hidden synthetic discovery not authority")
        controls+=2
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));q.native_prepared(122);q.literal_pair(122);q.fault="write-timeout"
        need(q.invoke("pilot",q.receipt_env("pilot",122),122)["result"]=="HOLD" and len(q.write_requests)==2 and q.svc.head==EXPECTED["genesis"],"bounded ambiguous pair")
        need(q.invoke("pilot",q.receipt_env("pilot",122),122)["result"]=="HOLD" and len(q.write_requests)==2,"no retry uncertain pair");controls+=2
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));q.valid_window(expired=True)
        f=q.root/"expired-output";f.write_bytes(b"")
        e=dict(q.env,GITHUB_JOB="pilot",RUNNER_TEMP=str(q.root),GITHUB_OUTPUT=str(f))
        run_native_shell(d["jobs"]["pilot"]["steps"][0]["run"],e,f,False);shells+=1
    # Actual binder mutants with invalid exact input. No real connections.
    text=(HERE/"expiring_native_entry.py").read_text()
    def mutant(before,after):
        need(text.count(before)==1,"actual binder mutant anchor")
        ns={"__name__":"inert_mutant","__file__":str(HERE/"expiring_native_entry.py")}
        exec(compile(text.replace(before,after),str(HERE/"expiring_native_entry.py"),"exec"),ns);return ns["execute"]
    for mode,before,after in (
        ("source",'need(s.get("workflow_blob")==WORKFLOW_SHA256,"exact-reviewed-workflow-bytes")','pass'),
        ("genesis","policy.scope_setup(s)","pass"),
        ("token","self._source=source;self._token_seen=False","source['GITHUB_TOKEN'];self._source=source;self._token_seen=False"),
        ("clock","v.run(phase,bound,reader,transport,time_fence.tick)","v.run(phase,bound,reader,transport,clock)")):
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td))
            if mode=="source":
                q.svc.wf=b"fictional different workflow";q.svc.s["workflow_blob"]=sha(q.svc.wf);q.reseal()
            if mode=="genesis":
                q.svc.s["genesis"]="9"*40;q.svc.head="9"*40;q.reseal()
            e=q.receipt_env("prepare",122)
            if mode=="token":e["GITHUB_ACTOR_ID"]="99"
            def ticks():
                it=iter((122,123,122))
                return lambda:next(it,122)
            before_tokens=q.tokens
            r=q.invoke("prepare",e,ticks() if mode=="clock" else 122)
            need(r["result"]=="HOLD" and q.tokens==before_tokens and not q.write_requests,"actual binder denial "+mode)
            z=q.invoke("prepare",e,ticks() if mode=="clock" else 122,mutant(before,after))
            if mode=="token":need(z["result"]=="HOLD" and q.tokens==before_tokens+1,"premature token witness")
            else:need(z["result"]=="PREPARED_READ_ONLY" and q.tokens==before_tokens+1,"binder omission witness "+mode)
            mutants+=1
    # Fixed read route rejects arbitrary suffix/unknown route without request.
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));r=native.NativeV10ReadOnlyHTTP("synthetic-token",q.svc.s,74,connection_factory=q.read_factory)
        for key,value in (("main_ref","other"),("release",None),("url","https://example.invalid")):
            try:r.get(key,value)
            except ValueError:controls+=1;continue
            raise RuntimeError("unexpected route")
        need(not q.read_requests,"route rejection before network")
    print(json.dumps({"actual_controls":controls,"inline_shell_controls":shells,"source_mutants":mutants,"max_inert_read_calls":max_reads,
                      "literal_native_pair":2,"actual_hosted":False,"write_authority":False},sort_keys=True))

if __name__=="__main__":checks()
