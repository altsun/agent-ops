"""Actual signed synthetic package + staged maintenance adapter. No live API."""

import copy
import hashlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile
import types
import urllib.parse
from email.message import Message
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import release_maintenance as m
import release_publication as pub
import release_gate

def need(ok,message):
    if not ok:raise RuntimeError(message)

def hx(b):return hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode()

# Reuse existing signed gate fixtures and real committed provenance checker.
def signed_fixture(temp):
    h=runpy.run_path(str(ROOT/"verification/github-releases/check.py"))
    repo=temp/"synthetic-repo";repo.mkdir()
    home=temp/"home";home.mkdir()
    env={"PATH":os.environ["PATH"],"HOME":str(home),"GIT_CONFIG_NOSYSTEM":"1",
         "GIT_CONFIG_GLOBAL":os.devnull,"GIT_ALLOW_PROTOCOL":"","GIT_TERMINAL_PROMPT":"0","LC_ALL":"C"}
    def run(*args):
        r=subprocess.run(args,cwd=repo,env=env,capture_output=True,timeout=60,check=False)
        need(r.returncode==0,"signed fixture command failed: "+args[0])
        return r.stdout
    files=h["_base_files"]()
    files["verification/provenance/check.py"]=(ROOT/"verification/provenance/check.py").read_bytes()
    for rel,data in files.items():
        path=repo/rel;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    key=temp/"ephemeral-test-key";run("ssh-keygen","-q","-t","ed25519","-N","","-f",str(key))
    signers=temp/"allowed_signers";signers.write_bytes(b"synthetic-release "+key.with_suffix(".pub").read_bytes())
    run("git","init","-q")
    for k,v in (("user.name","Synthetic Fixture"),("user.email","test@example.invalid"),
                ("core.autocrlf","false"),("gpg.format","ssh"),("user.signingkey",str(key)),
                ("gpg.ssh.allowedSignersFile",str(signers))):
        run("git","config",k,v)
    run("git","add",".");run("git","commit","-qS","-m","synthetic signed release")
    commit=run("git","rev-parse","HEAD").decode().strip();tag="v0.1.0"
    run("git","tag","-s",tag,"-m","synthetic signed tag")
    tag_object=run("git","rev-parse","refs/tags/"+tag).decode().strip()
    run("git","verify-commit",commit);run("git","verify-tag",tag_object)
    archive=temp/"source.tar";archive.write_bytes(run("git","archive","--format=tar",commit))
    evidence=temp/"evidence.json";evidence.write_bytes(b'{"synthetic":true}\n')
    record={"repository":m.REPOSITORY,"tag":tag,"commit":commit,"tag_object":tag_object,
            "source_sha256":hx(archive.read_bytes()),"evidence_sha256":hx(evidence.read_bytes())}
    provenance=temp/"provenance.json";provenance.write_bytes(canon(record))
    ci=temp/"ci.json";ci.write_bytes(canon(h["_ci_evidence"](commit)))
    args=(repo,m.REPOSITORY,tag,commit,ci,provenance,signers,archive,evidence,temp/"out")
    result=release_gate.run_gate(*args)
    need(result["gate"]=="accept","actual signed gate")
    plan=json.loads(Path(result["release_plan"]).read_bytes())
    need(plan["commit"]==commit and plan["tag_object"]==tag_object and len(plan["assets"])==3,
         "independent signed identity")
    for asset in plan["assets"]:
        need(hx((temp/"out"/asset["name"]).read_bytes())==asset["sha256"],"literal asset identity")
    return plan,temp/"out",result,ci.read_bytes(),provenance.read_bytes()


class Response(io.BytesIO):
    def __init__(self,data,status,url,headers):
        super().__init__(data);self.status=status;self._url=url;self.headers=Message()
        for k,v in headers.items():self.headers[k]=v
    def geturl(self):return self._url


class Fake(m.MaintenanceClient):
    """Actual adapter methods use independently scripted JSON/binary transport."""
    def __init__(self,plan,authorization_sha,options=None):
        super().__init__(m.REPOSITORY,"synthetic-token")
        self.plan=plan;self.authorization_sha=authorization_sha;self.options=options or {}
        self.calls=[];self.writes=[];self.remote=None;self.bytes={};self.next_id=10
        self.run={"id":9001,"workflow_id":9002,"name":"release","path":m.RELEASE_PATH,
                  "run_attempt":1,"event":"push","status":"in_progress","head_branch":plan["tag"],
                  "head_sha":plan["commit"],"repository":{"id":m.REPOSITORY_ID},
                  "head_repository":{"id":m.REPOSITORY_ID}}
        self.run.update(self.options.get("run",{}))

    def create_draft(self, expected):
        return pub.GitHubReleaseClient.create_draft(self,expected)
    def upload_once(self, remote,name,data,spec):
        return self._checked_upload(remote,name,data,spec)
    def publish_release(self, release_id):
        return pub.GitHubReleaseClient.publish_release(self,release_id)

    def hidden_draft_record(self):
        return {"id":98,"tag_name":self.plan["tag"],"target_commitish":self.plan["commit"],"name":self.plan["name"],
                "body":self.plan["body"],"draft":True,"prerelease":False,"immutable":False,"assets":[],
                "upload_url":"https://uploads.github.com/repos/altsun/agent-ops/releases/98/assets{?name,label}"}

    def _request(self,method,url,*,expected_status,json_body=None,data=None,content_type=None,include_link=False,**kw):
        p=urllib.parse.urlsplit(url)
        need(p.netloc in {"api.github.com","uploads.github.com"},"unexpected destination")
        path=p.path.removeprefix("/repos/"+m.REPOSITORY)
        self.calls.append((method,path))
        link=None
        if method=="GET":
            if path=="/actions/runs/9001":
                r=self.run
            elif path=="/actions/runs" and p.query:
                ci={"id":4242,"name":"checks","path":".github/workflows/ci.yml","event":"push",
                    "head_sha":self.plan["commit"],"head_branch":self.plan["tag"],"run_attempt":1,
                    "status":"completed","conclusion":"success",
                    "repository":{"id":m.REPOSITORY_ID,"full_name":m.REPOSITORY},
                    "head_repository":{"id":m.REPOSITORY_ID,"full_name":m.REPOSITORY},
                    "html_url":"https://github.com/altsun/agent-ops/actions/runs/4242"}
                ci.update(self.options.get("ci",{}));r={"total_count":1,"workflow_runs":[ci]}
            elif path=="/actions/runs/9001/attempts/1/jobs":
                jobs=[{"id":9005,"name":"prepare","status":"completed","conclusion":"success"},
                      {"id":9004,"name":"publish","status":"in_progress","conclusion":None}]
                for j in jobs:j.update(run_id=9001,run_attempt=1,head_sha=self.plan["commit"])
                for i, change in enumerate(self.options.get("jobs", [{},{}])):
                    jobs[i].update(change)
                r={"total_count":self.options.get("job_count",2),"jobs":jobs}
            elif path=="/actions/runs/9001/approvals":
                row={"user":{"id":9000},"state":"approved","comment":"agentops-release-window-v1 sha256:"+self.authorization_sha,
                     "environments":[{"id":9003,"name":m.ENVIRONMENT}]}
                row.update(self.options.get("approval",{}));r=self.options.get("history",[row])
            elif path=="/git/ref/tags/"+self.plan["tag"]:
                r={"ref":"refs/tags/"+self.plan["tag"],"object":{"type":"tag","sha":self.plan["tag_object"]}}
                if self.options.get("wrong_tag"):r["object"]["sha"]="9"*40
            elif path=="/git/tags/"+self.plan["tag_object"]:
                r={"sha":self.plan["tag_object"],"tag":self.plan["tag"],
                   "object":{"type":"commit","sha":self.plan["commit"]},"verification":{"verified":not self.options.get("unsigned_tag",False)}}
            elif path=="/git/commits/"+self.plan["commit"]:
                r={"sha":self.plan["commit"],"verification":{"verified":not self.options.get("unsigned_commit",False)}}
            elif path=="/releases":
                page=int(urllib.parse.parse_qs(p.query)["page"][0])
                if self.options.get("hidden_draft"):
                    if page==1:
                        r=[{"id":99,"tag_name":"old/preview","draft":False}]
                        link='<https://api.github.com/repositories/1450053763/releases?per_page=100&page=2>; rel="next"'
                    else:r=[self.hidden_draft_record()]
                elif self.options.get("bad_link"):
                    r=[];link='<https://other.invalid/releases?per_page=100&page=2>; rel="next"'
                else:r=[self.remote] if self.remote else []
            elif path=="/releases/98" and self.options.get("hidden_draft"):
                r=self.hidden_draft_record()
            elif path=="/releases/98/assets" and self.options.get("hidden_draft"):
                r=[]
            elif path=="/releases/1":
                r=self.remote
            elif path=="/releases/1/assets":
                r=self.remote["assets"]
                if self.options.get("asset_link"):
                    link='<https://api.github.com/repos/altsun/agent-ops/releases/1/assets?per_page=100&page=2>; rel="next"'
            else:raise RuntimeError("unexpected GET "+path)
            r=copy.deepcopy(r)
            return (r,link) if include_link else r
        if method=="POST" and path=="/releases":
            need(self.remote is None,"fake duplicate create")
            self.remote={"id":1,**json_body,"immutable":False,"assets":[],
                         "upload_url":"https://uploads.github.com/repos/altsun/agent-ops/releases/1/assets{?name,label}"}
            self.writes.append("create_draft");r=copy.deepcopy(self.remote)
        elif method=="POST" and path=="/releases/1/assets":
            name=urllib.parse.parse_qs(p.query)["name"][0]
            spec=next(a for a in self.plan["assets"] if a["name"]==name)
            need(hx(data)==spec["sha256"],"literal upload bytes")
            row={"id":self.next_id,"name":name,"size":len(data),"digest":"sha256:"+hx(data),"state":"uploaded"}
            self.next_id+=1;self.remote["assets"].append(row);self.bytes[row["id"]]=data
            self.writes.append("upload:"+name);r=copy.deepcopy(row)
        elif method=="PATCH" and path=="/releases/1":
            need(json_body=={"draft":False},"literal publish mutation")
            self.remote["draft"]=False;self.remote["immutable"]=not self.options.get("mutable_final",False)
            self.writes.append("publish");r=copy.deepcopy(self.remote)
        else:raise RuntimeError("unexpected write "+method+path)
        if len(self.writes)==self.options.get("lost_ack"):
            raise pub.PublicationError("fictional_unknown_ack")
        return r

    def _open_binary(self,request):
        url=request.full_url;p=urllib.parse.urlsplit(url)
        asset_id=int(p.path.split("/")[-1])
        self.calls.append(("binary",p.netloc))
        if p.netloc=="api.github.com":
            need(request.get_header("Authorization")=="Bearer synthetic-token","missing API auth")
            if self.options.get("redirect",True):
                target=("https://evil.invalid" if self.options.get("bad_redirect") else
                        "https://release-assets.githubusercontent.com")+"/asset/"+str(asset_id)+"?fictional=1"
                return Response(b"",302,url,{"Location":target})
        else:
            need(p.netloc=="release-assets.githubusercontent.com" and request.get_header("Authorization") is None,
                 "forwarded credential")
        data=self.bytes[asset_id]
        if self.options.get("corrupt_bytes"):data=bytes([data[0]^1])+data[1:]
        return Response(data,200,url,{"Content-Type":"application/octet-stream"})


def scenario(plan,assets_dir,gate_result,ci_bytes,provenance_bytes,options=None,
             receipt_change=None,authority_change=None,trust_change=None,clock=101,shared=None,execute=m.execute_window):
    # Independent literal run/slot identities; no user/live data.
    options=options or {}
    start=Fake(plan,"",options)
    prepared=m.prepared_material(plan,assets_dir,gate_result,ci_bytes,provenance_bytes,start.run)
    p=json.loads(prepared)
    literal={"schema":1,"kind":"prepared_observation_only","publication_approved":False,
             "repository_id":1450053763,"repository":"altsun/agent-ops","version":"0.1.0",
             "tag":"v0.1.0","commit":plan["commit"],"tag_object":plan["tag_object"],
             "plan_sha":hx(canon(plan)),"assets":sorted(plan["assets"],key=lambda a:a["name"]),
             "ci_sha":hx(ci_bytes),"ci_run_id":4242,"ci_attempt":1,"provenance_sha":hx(provenance_bytes),
             "source_sha":json.loads(provenance_bytes)["source_sha256"],
             "evidence_sha":json.loads(provenance_bytes)["evidence_sha256"],
             "release_workflow":".github/workflows/release.yml","run_id":9001,"workflow_id":9002,"attempt":1}
    need(prepared==canon(literal) and p==literal,"literal canonical preparation")
    operations=["create_draft",*["upload:"+x["name"] for x in literal["assets"]],"publish"]
    row={"schema":1,"risk":"owner-window-not-exclusive-lock","owner_id":9000,"environment_id":9003,
         "writer_id":9009,"repository_id":1450053763,"repository":"altsun/agent-ops",
         "prepared_sha":hx(prepared),"plan_sha":literal["plan_sha"],"commit":plan["commit"],
         "tag":plan["tag"],"tag_object":plan["tag_object"],"workflow_id":9002,"run_id":9001,
         "attempt":1,"job_id":9004,"issued":100,"expires":160,"nonce":"a"*64,"operations":operations}
    good=copy.deepcopy(row)
    row.update(receipt_change or {})
    authorization=canon(row);start.authorization_sha=hx(authorization)
    state={k:good[k] for k in ("owner_id","environment_id","writer_id","job_id","repository_id","tag",
           "commit","tag_object","workflow_id","run_id","attempt","prepared_sha")}
    state.update(protected_environment=True,protections_fresh=True,immutable_releases=True,
                 draft_visibility=True,writer_inventory_complete=True,observable_writer_count=1,owner_window_current=True,clock_trusted=True)
    state.update(authority_change or {})
    claim_map=shared if shared is not None else {}
    timing=[clock]
    def reserve(scope,receipt_sha,expires):
        if scope in claim_map:return {"state":"refused"}
        c={"scope":scope,"receipt_sha":receipt_sha,"expires":expires,"state":"reserved","claim_id":"b"*64}
        claim_map[scope]=c
        if options.get("lost_reservation"):raise pub.PublicationError("fictional_unknown_claim")
        return copy.deepcopy(c)
    def read_claim(scope):
        c=copy.deepcopy(claim_map.get(scope))
        if c and options.get("changed_claim"):c["claim_id"]="e"*64
        return c
    def observe_authority():
        start.calls.append(("trust","observe_authority"))
        return copy.deepcopy(state)
    trust={"owner_id":9000,"environment_id":9003,"writer_id":9009,"job_id":9004,
           "now":lambda:timing[0],"observe_authority":observe_authority,
           "reserve":reserve,"read_claim":read_claim}
    trust.update(trust_change or {})
    def once():
        return execute(plan,assets_dir,prepared,authorization,gate_result,ci_bytes,provenance_bytes,start,trust)
    return start,once,state,timing,claim_map,operations


def fictional_remote(plan):
    return {"id":1,"upload_url":"https://uploads.github.com/repos/altsun/agent-ops/releases/1/assets{?name,label}"}


def main():
    with tempfile.TemporaryDirectory(prefix="synthetic-agentops-maintenance-") as d:
        plan,asset_dir,gate_result,ci,provenance=signed_fixture(Path(d))
        args=(plan,asset_dir,gate_result,ci,provenance)
        # The real staged class cannot issue even a first write. The fake
        # class above alone delegates through synthetic transport.
        blocked=m.MaintenanceClient(m.REPOSITORY,"synthetic-token")
        def forbidden(*a,**k):raise RuntimeError("live transport must not execute")
        original_request=pub.GitHubReleaseClient._request
        pub.GitHubReleaseClient._request=forbidden
        for call in (lambda:blocked.create_draft(plan),lambda:blocked.upload_once({}, "x", b"x", {}),
                     lambda:blocked.publish_release(1),
                     lambda:blocked.upload_asset("https://uploads.github.com/repos/altsun/agent-ops/releases/1/assets{?name,label}","x",b"x"),
                     lambda:blocked._request("POST","https://api.github.com/repos/altsun/agent-ops/releases",expected_status=(201,)),
                     lambda:blocked._checked_upload(fictional_remote(plan), "x", b"x", {"size":1,"sha256":hx(b"x")})):
            try:call()
            except pub.PublicationError as e:need(e.reason=="live_maintenance_authority_unconfigured","live hold")
            else:raise RuntimeError("live staged mutation accepted")
        # Direct lower-level transports are also closed, not only wrappers.
        remote_api="https://api.github.com/repos/altsun/agent-ops/releases/assets/1"
        allowed_json="https://api.github.com/repos/altsun/agent-ops/releases?per_page=100&page=1"
        asset_headers={"Authorization":"Bearer synthetic-token"}
        def probe_error(label,reason,fn):
            try:fn()
            except pub.PublicationError as e:need(e.reason==reason,label+" reason")
            else:raise RuntimeError(label+" accepted")
        original_opener=urllib.request.build_opener
        urllib.request.build_opener=forbidden
        try:
            for method in ("POST","PATCH","DELETE","PUT","HEAD"):
                probe_error(method,"live_maintenance_authority_unconfigured",
                    lambda:blocked._open_binary(urllib.request.Request(remote_api,method=method,headers=asset_headers)))
            probe_error("binary GET body","maintenance_read_body",
                lambda:blocked._open_binary(urllib.request.Request(remote_api,data=b"x",method="GET",headers=asset_headers)))
            for url in ("http://api.github.com/repos/altsun/agent-ops/releases/assets/1",
                        "https://other.invalid/asset/1","https://api.github.com/repos/other/repo/releases/assets/1",
                        remote_api+"?x=1","https://release-assets.githubusercontent.com/asset/../1"):
                probe_error(url,"maintenance_binary_read_scope",
                    lambda:blocked._open_binary(urllib.request.Request(url,method="GET",headers=asset_headers)))
            probe_error("redirect auth","maintenance_binary_read_identity",
                lambda:blocked._open_binary(urllib.request.Request("https://release-assets.githubusercontent.com/asset/1",method="GET",headers=asset_headers)))
            probe_error("missing API auth","maintenance_binary_read_identity",
                lambda:blocked._open_binary(urllib.request.Request(remote_api,method="GET")))
            probe_error("GET JSON body","maintenance_read_body",
                lambda:blocked._request("GET",allowed_json,expected_status=(200,),json_body={}))
            probe_error("GET raw body","maintenance_read_body",
                lambda:blocked._request("GET",allowed_json,expected_status=(200,),data=b"x"))
            probe_error("GET arbitrary url","maintenance_read_scope",
                lambda:blocked._request("GET","https://other.invalid/abc",expected_status=(200,)))
        finally:urllib.request.build_opener=original_opener
        try:blocked.read("/unexpected")
        except pub.PublicationError as e:need(e.reason=="maintenance_read_scope","read scope")
        else:raise RuntimeError("unexpected read accepted")
        pub.GitHubReleaseClient._request=original_request
        f,once,_,_,_,ops=scenario(*args)
        need(once()["result"]=="published-verified" and f.writes==ops,"five exact writes")
        need(once()["result"]=="already-published-verified" and f.writes==ops,"exact immutable noop")
        need(any(x==("binary","release-assets.githubusercontent.com") for x in f.calls),"redirect witness")
        direct,run,*_=scenario(*args,options={"redirect":False})
        need(run()["result"]=="published-verified" and direct.writes==ops,"direct byte witness")
        negatives=0
        for bad_plan,bad_run in (({**plan,"body":"wrong body, same assets"},f.run),
                                 (plan,{**f.run,"run_attempt":2}),(plan,{**f.run,"head_sha":"9"*40})):
            try:m.prepared_material(bad_plan,asset_dir,gate_result,ci,provenance,bad_run)
            except pub.PublicationError:negatives+=1
            else:raise RuntimeError("invalid prepare accepted")
        def refuse(label,expected=0,**kw):
            nonlocal negatives
            f,run,*_=scenario(*args,**kw)
            result=run()
            need(result["result"]=="hold" and len(f.writes)==expected,label+" unexpected result")
            negatives+=1
            return f,run
        # Literal type-sensitive checks; no numeric normalization of external IDs.
        numeric_controls=0
        def exact_refuse(label,reason,fn):
            nonlocal negatives,numeric_controls
            try:fn()
            except pub.PublicationError as error:need(error.reason==reason,label+" reason")
            else:raise RuntimeError(label+" accepted")
            negatives+=1;numeric_controls+=1
        for field in ("repository","head_repository"):
            for malformed in (1450053763.0,True,False):
                bad={**f.run,field:{"id":malformed}}
                exact_refuse(field,"release_run_identity",lambda:m.run_identity(bad,plan))
        for field,value in (("id",9001.0),("workflow_id",9002.0),("run_attempt",1.0),("run_attempt",True)):
            exact_refuse(field,"release_run_identity",lambda:m.run_identity({**f.run,field:value},plan))
        for field,value in (("ci_run_id",4242.0),("ci_run_attempt",1.0),("ci_run_attempt",True)):
            exact_refuse(field,"ci_attempt_identity",lambda:m.prepared_material(plan,asset_dir,{**gate_result,field:value},ci,provenance,f.run))
        approval_row={"run_id":9001,"workflow_id":9002,"job_id":9004,"owner_id":9000,"environment_id":9003}
        for opts,reason in (
            ({"approval":{"user":{"id":9000.0}}},"approval_identity"),
            ({"approval":{"user":{"id":True}}},"approval_identity"),
            ({"approval":{"environments":[{"id":9003.0,"name":m.ENVIRONMENT}]}},"approval_identity"),
            ({"approval":{"environments":[{"id":False,"name":m.ENVIRONMENT}]}},"approval_identity"),
            ({"jobs":[{},{"id":9004.0}]},"approval_jobs"),
            ({"jobs":[{},{"id":True}]},"approval_jobs"),
            ({"jobs":[{"id":9005.0},{}]},"approval_jobs"),
            ({"jobs":[{"run_id":9001.0},{}]},"approval_jobs"),
            ({"jobs":[{},{"run_id":9001.0}]},"approval_jobs"),
            ({"jobs":[{},{"run_attempt":1.0}]},"approval_jobs"),
            ({"jobs":[{"run_attempt":True},{}]},"approval_jobs"),
            ({"job_count":2.0},"approval_jobs"),
        ):
            probe=Fake(plan,"a"*64,opts)
            exact_refuse(str(opts),reason,lambda:probe.exact_approval(plan,approval_row,"a"*64))
            need(not probe.writes,"approval negative writes")
        for k,v in (("repository_id",1450053763),("owner_id",9000),("environment_id",9003),("writer_id",9009),
                    ("job_id",9004),("run_id",9001),("workflow_id",9002),("attempt",1)):
            for malformed in (float(v),True,False):
                refuse("typed row "+k,receipt_change={k:malformed});numeric_controls+=1
                refuse("typed observed "+k,authority_change={k:malformed});numeric_controls+=1
        for k,v in (("owner_id",9000),("environment_id",9003),("writer_id",9009),("job_id",9004)):
            for malformed in (float(v),True,False):
                refuse("typed trusted "+k,trust_change={k:malformed});numeric_controls+=1
        for key,value in (("owner_id",8),("environment_id",8),("writer_id",8),("repository_id",8),
                          ("repository","wrong/repo"),("prepared_sha","9"*64),("plan_sha","9"*64),
                          ("tag","v9.9.9"),("commit","9"*40),("tag_object","9"*40),("workflow_id",8),
                          ("run_id",8),("attempt",2),("job_id",8),("issued",102),("expires",101),
                          ("nonce","bad"),("operations",["publish"]),("risk","hard-lock")):
            refuse("receipt "+key,receipt_change={key:value})
        for key,value in (("protected_environment",False),("protections_fresh",False),("immutable_releases",False),
                          ("draft_visibility",False),("writer_inventory_complete",False),("observable_writer_count",2),
                          ("owner_window_current",False),("clock_trusted",False),("writer_id",8),("commit","9"*40),("prepared_sha","9"*64)):
            refuse("authority "+key,authority_change={key:value})
        for option in ({"approval":{"user":{"id":8}}},{"approval":{"comment":"wrong"}},{"approval":{"state":"rejected"}},
                       {"history":[]},{"wrong_tag":True},{"unsigned_tag":True},{"unsigned_commit":True},
                       {"ci":{"run_attempt":2}},{"bad_link":True},{"hidden_draft":True},{"changed_claim":True},
                       {"asset_link":True},{"corrupt_bytes":True},{"bad_redirect":True},{"mutable_final":True}):
            expected=5 if option.get("mutable_final") else 2 if option.get("corrupt_bytes") or option.get("bad_redirect") else 1 if option.get("asset_link") else 0
            refuse(str(option),expected=expected,options=option)
        refuse("expiry equality",clock=160)
        for i in range(1,6):
            f,run=refuse("lost acknowledgement "+str(i),expected=i,options={"lost_ack":i})
            result=run()
            need(result["result"]==("already-published-verified" if i==5 else "hold") and len(f.writes)==i,
                 "lost acknowledgement replay")
        for mode in ("clock","clock-backward","competitor","source"):
            lf,lr,ls,lt,_,_=scenario(*args)
            actual=lf.upload_once
            def changed(*a,**k):
                result=actual(*a,**k)
                if mode=="clock":lt[0]=160
                elif mode=="clock-backward":lt[0]=100
                elif mode=="competitor":ls["observable_writer_count"]=2
                else:ls["commit"]="9"*40
                return result
            lf.upload_once=changed
            need(lr()["result"]=="hold" and len(lf.writes)==2,"late guard "+mode);negatives+=1
        shared={}
        refuse("unknown reserve acknowledgement",options={"lost_reservation":True},shared=shared)
        refuse("same scope remains consumed",shared=shared)
        # Actual omission mutants using frozen source. No live provider.
        source=(ROOT/"scripts/release_maintenance.py").read_text()
        for anchor,replacement,kwargs,writes in (
            ('row["prepared_sha"]==publication.sha256_hex(prepared_raw)','True',
             {"receipt_change":{"prepared_sha":"9"*64},"authority_change":{"prepared_sha":"9"*64}},5),
            ('observed["observable_writer_count"]==1','True',{"authority_change":{"observable_writer_count":2}},5),
            ('a.get("comment") == "agentops-release-window-v1 sha256:" + receipt_sha','True',
             {"options":{"approval":{"comment":"wrong"}}},5),
        ):
            need(source.count(anchor)==1,"mutation anchor")
            ns={"__name__":"synthetic_mutant"};exec(compile(source.replace(anchor,replacement),"<mutant>","exec"),ns)
            f,run,*_=scenario(*args,execute=ns["execute_window"],**kwargs)
            if "approval" in kwargs.get("options",{}):
                # Adapter method comes from the actually mutated class.
                f.exact_approval=types.MethodType(ns["MaintenanceClient"].exact_approval,f)
            need(run()["result"]=="published-verified" and len(f.writes)==writes,"mutation survived")
        anchor='publication.sha256_hex(data)==digest,"download_digest"'
        need(source.count(anchor)==1,"download mutation anchor")
        ns={"__name__":"synthetic_digest_mutant"};exec(compile(source.replace(anchor,'True,"download_digest"'),"<mutant>","exec"),ns)
        f,run,*_=scenario(*args,options={"corrupt_bytes":True},execute=ns["execute_window"])
        f._read_binary=ns["MaintenanceClient"]._read_binary
        need(run()["result"]=="published-verified" and len(f.writes)==5,"omitted bytes check mutant")
        anchor='tag.get("verification", {}).get("verified") is True'
        need(source.count(anchor)==1,"signed tag mutation anchor")
        ns={"__name__":"synthetic_tag_mutant"};exec(compile(source.replace(anchor,"True"),"<mutant>","exec"),ns)
        f,run,*_=scenario(*args,options={"unsigned_tag":True},execute=ns["execute_window"])
        f.require_signed_tag=types.MethodType(ns["MaintenanceClient"].require_signed_tag,f)
        need(run()["result"]=="published-verified" and len(f.writes)==5,"omitted signed tag mutant")
        anchor='row["issued"]<=now<row["expires"]'
        need(source.count(anchor)==1,"expiry mutation anchor")
        ns={"__name__":"synthetic_time_mutant"};exec(compile(source.replace(anchor,"True"),"<mutant>","exec"),ns)
        f,run,*_=scenario(*args,clock=160,execute=ns["execute_window"])
        need(run()["result"]=="published-verified" and len(f.writes)==5,"omitted expiry mutant")
        numeric_mutants=0
        # Individually weaken externally-bound identity classes. The
        # independently literal equal-valued float is admitted only by mutant.
        for target,kwargs in (
            ('same_positive(row["repository_id"],REPOSITORY_ID)',{"receipt_change":{"repository_id":1450053763.0}}),
            ('same_positive(row[k],trust[k])',{"trust_change":{"owner_id":9000.0}}),
            ('same_positive(observed.get(k),row[k])',{"authority_change":{"owner_id":9000.0}}),
            ('same_positive(a.get("user", {}).get("id"),row["owner_id"])',{"options":{"approval":{"user":{"id":9000.0}}}}),
            ('same_positive(a["environments"][0].get("id"),row["environment_id"])',{"options":{"approval":{"environments":[{"id":9003.0,"name":m.ENVIRONMENT}]}}}),
            ('same_positive(w[0].get("id"),row["job_id"])',{"options":{"jobs":[{},{"id":9004.0}]}}),
            ('same_positive(j.get("run_id"),run_id)',{"options":{"jobs":[{},{"run_id":9001.0}]}}),
            ('same_positive(j.get("run_attempt"),1)',{"options":{"jobs":[{},{"run_attempt":True}]}}),
        ):
            need(source.count(target)==1,"numeric mutation anchor")
            ns={"__name__":"synthetic_identity_mutant"}
            exec(compile(source.replace(target,"True"),"<mutant>","exec"),ns)
            f,run,*_=scenario(*args,execute=ns["execute_window"],**kwargs)
            f.exact_approval=types.MethodType(ns["MaintenanceClient"].exact_approval,f)
            result=run()
            if target=='same_positive(row["repository_id"],REPOSITORY_ID)':
                need(result["result"]=="hold" and not f.writes and
                     ("trust","observe_authority") in f.calls,"receipt gate omission reached independent authority guard")
                original,original_run,*_=scenario(*args,**kwargs)
                need(original_run()["result"]=="hold" and not original.writes and
                     ("trust","observe_authority") not in original.calls,"receipt rejected before authority read")
            else:need(result["result"]=="published-verified" and len(f.writes)==5,"identity mutant not distinguished: "+target)
            numeric_mutants+=1
        for target,field in (
            ('same_positive(run.get("repository", {}).get("id"), REPOSITORY_ID)',"repository"),
            ('same_positive(run.get("head_repository", {}).get("id"), REPOSITORY_ID)',"head_repository"),
        ):
            need(source.count(target)==1,"repo mutation anchor")
            ns={"__name__":"synthetic_repo_mutant"}
            exec(compile(source.replace(target,"True"),"<mutant>","exec"),ns)
            need(ns["run_identity"]({**f.run,field:{"id":1450053763.0}},plan)["run_id"]==9001,"repo mutant")
            numeric_mutants+=1
        # Source mutation of default write fence reaches ONLY a synthetic
        # sentinel parent transport, never actual network.
        guard='need(method == "GET", "live_maintenance_authority_unconfigured")'
        need(source.count(guard)==1,"transport mutation anchor")
        ns={"__name__":"synthetic_transport_mutant"};exec(compile(source.replace(guard,"pass"),"<mutant>","exec"),ns)
        sent=[]
        def sentinel(self,method,url,**kwargs):sent.append(method);return {}
        pub.GitHubReleaseClient._request=sentinel
        try:
            ns["MaintenanceClient"](m.REPOSITORY,"synthetic-token")._request("POST",allowed_json,expected_status=(201,))
            need(sent==["POST"],"transport omission mutant")
        finally:pub.GitHubReleaseClient._request=original_request
        numeric_mutants+=1
        target='    def upload_asset(self, upload_url, name, data):\n        raise publication.PublicationError("live_maintenance_authority_unconfigured")\n\n'
        need(source.count(target)==1,"inherited upload omission anchor")
        ns={"__name__":"synthetic_inherited_upload_mutant"};exec(compile(source.replace(target,""),"<mutant>","exec"),ns)
        c=ns["MaintenanceClient"](m.REPOSITORY,"synthetic-token")
        attempts=[]
        def blocked_probe(method,url,**kwargs):
            attempts.append(method)
            raise pub.PublicationError("synthetic_transport_refusal")
        c._request=blocked_probe
        try:c.upload_asset(fictional_remote(plan)["upload_url"],"x",b"x")
        except pub.PublicationError as error:need(error.reason=="synthetic_transport_refusal","inherited upload mutant reached transport")
        else:raise RuntimeError("inherited upload mutant unexpected")
        need(attempts==["POST"],"inherited upload omission distinguished")
        numeric_mutants+=1
        # Omission mutant reaches a fake opener, not a real request.
        binary_guard='need(isinstance(request,urllib.request.Request) and request.get_method() == "GET",\n             "live_maintenance_authority_unconfigured")'
        need(source.count(binary_guard)==1,"binary method mutant anchor")
        ns={"__name__":"synthetic_binary_method_mutant"}
        exec(compile(source.replace(binary_guard,"pass"),"<mutant>","exec"),ns)
        binary_calls=[]
        class BinarySentinel:
            def open(self,request,**kwargs):
                binary_calls.append(request.get_method())
                return object()
        urllib.request.build_opener=lambda *a,**k:BinarySentinel()
        try:
            mutant=ns["MaintenanceClient"](m.REPOSITORY,"synthetic-token")
            mutant._open_binary(urllib.request.Request(remote_api,method="POST",headers=asset_headers))
            need(binary_calls==["POST"],"binary omission mutant")
            # Both allowed real-helper GET branches also reach only the sentinel.
            blocked._open_binary(urllib.request.Request(remote_api,method="GET",headers=asset_headers))
            blocked._open_binary(urllib.request.Request("https://release-assets.githubusercontent.com/asset/1?fictional=1",
                                                       method="GET"))
            need(binary_calls==["POST","GET","GET"],"binary helper positive controls")
        finally:urllib.request.build_opener=original_opener
        numeric_mutants+=1
        for anchor, kind in (
            ('need(request.data is None,"maintenance_read_body")',"binary"),
            ('need(kwargs.get("data") is None and kwargs.get("json_body") is None,\n             "maintenance_read_body")',"json"),
        ):
            need(source.count(anchor)==1,"body mutation anchor")
            ns={"__name__":"synthetic_body_mutant"}
            exec(compile(source.replace(anchor,"pass"),"<mutant>","exec"),ns)
            mutant=ns["MaintenanceClient"](m.REPOSITORY,"synthetic-token")
            if kind=="binary":
                binary_calls.clear()
                urllib.request.build_opener=lambda *a,**k:BinarySentinel()
                try:
                    mutant._open_binary(urllib.request.Request(remote_api,data=b"x",method="GET",headers=asset_headers))
                    need(binary_calls==["GET"],"body omission binary")
                finally:urllib.request.build_opener=original_opener
            else:
                observed=[]
                def read_sentinel(self,method,url,**kwargs):observed.append((method,kwargs.get("data")));return {}
                pub.GitHubReleaseClient._request=read_sentinel
                try:
                    mutant._request("GET",allowed_json,expected_status=(200,),data=b"x")
                    blocked._request("GET",allowed_json,expected_status=(200,))
                    need(observed==[("GET",b"x"),("GET",None)],"body omission JSON and allowed read")
                finally:pub.GitHubReleaseClient._request=original_request
            numeric_mutants+=1
        print(json.dumps({"actual_signed_gate":True,"synthetic_positive":2,"read_only_replay":1,
                          "negative":negatives,"unknown_write_ack_cases":5,"mutants_killed":6+numeric_mutants,"numeric_controls":numeric_controls,"live_hard_hold_controls":11,"fixed_read_scope_control":1,"transport_negative_controls":16,"binary_get_positive_controls":2,"json_get_positive_controls":1,
                          "original_bytes":True,"hard_exclusive":False,"provider_calls":0,"release_writes":0},sort_keys=True))


if __name__=="__main__":
    main()
