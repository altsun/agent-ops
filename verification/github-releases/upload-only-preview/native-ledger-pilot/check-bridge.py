"""Inert official read/approval bridge and native mutation integration."""
import base64
import copy
import json
from pathlib import Path
import ssl
import subprocess
import sys
import threading
import yaml
import itertools

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import bridge as b
from check import REPO,REPO_ID,REF,ENV,WF,PILOT,enc,digest,sha,need
from check_native_fixture import Response  # local inert fixture only


class Service:
    def __init__(self):
        self.marker=enc({"pilot":PILOT,"genesis":True})
        self.wf=b"synthetic reviewed workflow"
        self.rules={"ruleset_id":71,"ref":REF,"types":sorted({"deletion","non_fast_forward","required_linear_history","required_signatures"}),"bypass":[]}
        self.env={"id":72,"name":ENV,"owner":73,"prevent_self_review":True,"source_branch":"main"}
        self.updated="2026-12-31T00:01:00Z";self.created="2026-12-31T00:00:00Z"
        self.public_rule={"id":71,"name":"Synthetic pilot","source":REPO,"source_type":"Repository","target":"branch",
                          "enforcement":"active","conditions":{"ref_name":{"include":[REF],"exclude":[]}},
                          "created_at":self.created,"updated_at":self.updated,"types":self.rules["types"]}
        self.s={"repository":REPO,"repository_id":REPO_ID,"owner_id":73,"environment_id":72,"target_ref":REF,
                "environment":ENV,"workflow_sha":"1"*40,"workflow_blob":sha(self.wf),"workflow_ref":f"{REPO}/{WF}@refs/heads/main",
                "genesis":"2"*40,"genesis_tree":"3"*40,"genesis_blob":"4"*40,"rule_id":71,"rules_sha256":digest(self.rules),
                "environment_sha256":digest(self.env),"operator_setup_sha256":"5"*64,"issued_at":100,"expires_at":200,
                "ruleset_public_sha256":digest(self.public_rule),"ruleset_updated_at":self.updated,"environment_updated_at":self.updated,"allow_hidden_bypass_probe":False,
                "exact_two_synthetic_writes_accepted":True,"signer_discovery_accepted":True,"error_discovery_accepted":True,"allow_owner_self_review":False}
        self.c={k:self.s[k] for k in ("repository","repository_id","workflow_sha","workflow_ref")}
        self.c.update(sha=self.s["workflow_sha"],ref="refs/heads/main",event="workflow_dispatch",run_id=74,attempt=1,job="prepare")
        self.phase="prepare";self.mode="ok";self.raw=None;self.head=self.s["genesis"];self.winner=None
        self.reads=[];self.writes=[];self.claims=set();self.lock=threading.Lock();self.envs=None
        self.operator={k:True for k in b.GUARDS}
    def blob(self,oid,raw):
        return {"sha":oid,"encoding":"base64","size":len(raw),"content":base64.b64encode(raw).decode()}
    def response(self,method,path,body):
        s=self.s;prefix=b.PREFIX
        if method=="POST" and path=="/graphql":
            d=json.loads(body)
            if d.get("query")==b.SIGNATURE_QUERY:
                oid=d["variables"]["oid"];unknown=self.mode=="unknown-signer" and oid==self.head and self.winner is not None
                sig={"isValid":not unknown,"state":"UNKNOWN" if unknown else "VALID",
                     "signer":None if unknown else {"databaseId":91}}
                actor={"user":{"databaseId":92}}
                return {"data":{"repository":{"databaseId":REPO_ID,"object":{"oid":oid,"signature":sig,
                        "author":actor,"committer":actor}}}}
            else:
                need(self.envs is not None,"no admitted writes")
                e=next(e for e in self.envs if e["request"]==d)
                with self.lock:
                    self.writes.append(e["label"])
                    if self.head==d["variables"]["input"]["expectedHeadOid"]:
                        self.winner=e;self.head=sha(e["label"].encode())[:40]
                        return {"data":{"createCommitOnBranch":{"commit":{"oid":self.head},
                                "ref":{"name":REF.removeprefix("refs/heads/"),"prefix":"refs/heads/"}}}}
                    return {"data":{"createCommitOnBranch":None},"errors":[{"type":"SYNTHETIC_ONLY","message":"inert mismatch"}]}
        need(method=="GET","read method")
        if path==prefix:return {"id":REPO_ID,"full_name":REPO,"private":False,"archived":False,"fork":False,"owner":{"id":73}}
        if path==prefix+"/actions/runs/74/attempts/1":
            return {"id":74,"run_attempt":1,"event":"workflow_dispatch","head_sha":s["workflow_sha"],"head_branch":"main",
                    "path":WF,"repository":{"id":REPO_ID},"head_repository":{"id":REPO_ID},"actor":{"id":99 if self.mode!="self-review" else 73}}
        if path==prefix+"/actions/runs/74/attempts/1/jobs?per_page=10&page=1":
            prep={"name":"prepare","id":81,"run_id":74,"head_sha":s["workflow_sha"],"status":"in_progress"}
            jobs=[prep]
            if self.phase=="pilot":
                prep.update(status="completed",conclusion="success")
                jobs.append({"name":"pilot","id":82,"run_id":74,"head_sha":s["workflow_sha"],"status":"in_progress"})
            if self.mode=="extra-job":jobs.append(dict(prep,name="extra",id=83))
            return {"total_count":len(jobs),"jobs":jobs}
        if path==prefix+"/actions/runs/74/approvals":
            need(self.raw is not None,"manifest absent")
            comment="ledger-cas-pilot-grant:"+b.approval_digest(self.raw,83,sha(self.raw),74)
            return [{"state":"approved","comment":comment if self.mode!="wrong-review" else "other",
                     "user":{"id":73},"environments":[{"id":72,"name":ENV}]}]
        if path==prefix+"/actions/runs?branch="+REF.removeprefix("refs/heads/")+"&per_page=10&page=1":
            return {"total_count":1,"workflow_runs":[{}]} if self.mode=="unexpected-trigger" else {"total_count":0,"workflow_runs":[]}
        if path==prefix+"/actions/artifacts/83":
            return {"id":83,"name":b.ARTIFACT,"expired":False,"digest":"sha256:"+sha(self.raw),
                    "size_in_bytes":len(self.raw),"workflow_run":{"id":74,"head_sha":s["workflow_sha"],
                    "repository_id":REPO_ID,"head_repository_id":REPO_ID if self.mode!="artifact-repo" else 999}}
        if path==prefix+"/environments/"+ENV:
            e={"id":72,"name":ENV,"updated_at":self.updated,"can_admins_bypass":False,
                    "deployment_branch_policy":{"protected_branches":False,"custom_branch_policies":True},
                    "protection_rules":[{"type":"required_reviewers","prevent_self_review":not s["allow_owner_self_review"],
                      "reviewers":[{"type":"User","reviewer":{"id":73}}]},{"type":"branch_policy"}]}
            if self.mode in ("hidden-both","hidden-env"):del e["can_admins_bypass"]
            if self.mode=="env-bypass":e["can_admins_bypass"]=True
            if self.mode=="env-timestamp":e["updated_at"]="2026-12-31T00:02:00Z"
            return e
        if path==prefix+"/environments/"+ENV+"/deployment-branch-policies?per_page=10&page=1":
            return {"total_count":1,"branch_policies":[{"name":"main","type":"branch"}]}
        if path==prefix+"/rules/branches/"+REF.removeprefix("refs/heads/")+"?per_page=20&page=1":
            return [{"type":x,"ruleset_id":71,"ruleset_source":REPO,"ruleset_source_type":"Repository"} for x in self.rules["types"]]
        if path==prefix+"/rulesets/71":
            r={k:v for k,v in self.public_rule.items() if k!="types"}
            r["rules"]=[{"type":x} for x in self.rules["types"]];r["bypass_actors"]=[]
            if self.mode in ("unknown-bypass","hidden-both"):del r["bypass_actors"]
            if self.mode=="nonempty-bypass":r["bypass_actors"]=[{}]
            if self.mode=="null-bypass":r["bypass_actors"]=None
            if self.mode=="rule-timestamp":r["updated_at"]="2026-12-31T00:02:00Z"
            if self.mode=="post-drift" and self.winner is not None:r["updated_at"]="2026-12-31T00:02:00Z"
            return r
        if path==prefix+"/git/ref/heads/"+REF.removeprefix("refs/heads/"):
            return {"ref":REF,"object":{"type":"commit","sha":self.head}}
        if path==prefix+"/git/commits/"+s["genesis"]:
            return {"sha":s["genesis"],"tree":{"sha":s["genesis_tree"]},"parents":[]}
        if path==prefix+"/git/commits/"+self.head and self.winner:
            return {"sha":self.head,"tree":{"sha":"7"*40},"parents":[{"sha":s["genesis"]}]}
        if path==prefix+"/git/trees/"+s["genesis_tree"]+"?recursive=1":
            return {"sha":s["genesis_tree"],"truncated":False,
                    "tree":[{"path":"pilot","mode":"040000","type":"tree","sha":"8"*40},
                            {"path":"pilot/genesis.json","mode":"100644","type":"blob","sha":s["genesis_blob"]}]}
        if path==prefix+"/git/trees/"+"7"*40+"?recursive=1":
            rows=[{"path":"pilot","mode":"040000","type":"tree","sha":"8"*40},
                  {"path":"pilot/genesis.json","mode":"100644","type":"blob","sha":s["genesis_blob"]},
                  {"path":self.winner["path"],"mode":"100644","type":"blob","sha":"9"*40}]
            if self.mode=="extra-file":rows.append({"path":"other","mode":"100644","type":"blob","sha":"6"*40})
            return {"sha":"7"*40,"truncated":False,"tree":rows}
        if path==prefix+"/git/blobs/"+s["genesis_blob"]:return self.blob(s["genesis_blob"],self.marker)
        if path==prefix+"/git/blobs/"+"9"*40 and self.winner:
            raw=base64.b64decode(self.winner["request"]["variables"]["input"]["fileChanges"]["additions"][0]["contents"])
            return self.blob("9"*40,raw)
        if path==prefix+"/contents/"+WF+"?ref="+s["workflow_sha"]:
            return {**self.blob("6"*40,self.wf),"path":WF}
        raise ValueError("inert route unknown")
    def factory(self,host,port,timeout,context):
        need(host=="api.github.com" and port==443 and context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname and context.keylog_filename is None,"TLS")
        svc=self
        class Conn:
            sock=None
            def request(self,method,path,body,headers):
                need(headers["Authorization"]=="Bearer synthetic-token","inert token")
                svc.reads.append(path)
                d=svc.response(method,path,body)
                self.res=Response(200,enc(d))
                if svc.mode=="paginated":self.res.headers["Link"]="synthetic continuation"
            def getresponse(self):return self.res
            def close(self):pass
        return Conn()
    def reader(self):return b.ReadOnlyHTTP("synthetic-token",self.s,74,connection_factory=self.factory)
    def prepared(self):
        self.raw=b.prepare_manifest(self.reader(),self.s,self.c,120)
        self.phase="pilot";self.c["job"]="pilot"
        return self.raw
    def admitted(self):
        self.prepared()
        a=b.admit(self.reader(),self.s,self.c,self.raw,83,sha(self.raw),self.operator,121)
        self.envs=b.envelopes(self.s,a)
        return a
    def gate(self,claim):
        key=claim["grant_sha256"],claim["run_id"],claim["pilot_job_id"]
        new=key not in self.claims;self.claims.add(key)
        return dict(claim,newly_consumed=new)
    def proof(self,e,raw):
        if self.mode=="unknown-error":return {}
        return {"request_sha256":e["request_sha256"],"response_sha256":sha(raw),
                "expected_head":self.s["genesis"],"normalized_cause":"expected-head-rejection","verified":True}


def call(s,a,clock=None,transport=None,execute=None):
    transport=b.DiscoveryNativeHTTP("synthetic-token",s.s,a,connection_factory=s.factory) if transport is None else transport
    return (b.execute_discovery if execute is None else execute)(s.reader(),s.s,a,transport,s.gate,s.proof,
                    (lambda:122) if clock is None else clock)


def verify_yaml(text):
    y=yaml.load(text,Loader=yaml.BaseLoader)
    need(y["permissions"]=={} and set(y["on"])=={"workflow_dispatch"} and set(y["jobs"])=={"prepare","pilot"},"workflow triggers")
    p=y["jobs"]["prepare"];j=y["jobs"]["pilot"]
    need(p["if"]==j["if"]=="${{ false }}" and p["permissions"]=={"contents":"read","actions":"read"}
         and j["permissions"]=={"contents":"write","actions":"read"} and j["needs"]=="prepare"
         and j["environment"]==ENV and p["timeout-minutes"]==j["timeout-minutes"]=="5","workflow jobs")
    need(p["steps"][0]["with"]==j["steps"][0]["with"]=={"ref":"${{ github.workflow_sha }}","persist-credentials":"false"},"checkout")
    need(p["steps"][0]["uses"]==j["steps"][0]["uses"]=="actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1","checkout pin")
    up=p["steps"][2];down=j["steps"][1]
    need(up["uses"]=="actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"
         and up["with"]["archive"]=="false" and up["with"]["overwrite"]=="false" and up["with"]["if-no-files-found"]=="error"
         and down["uses"]=="actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333"
         and down["with"]["artifact-ids"]=="${{ needs.prepare.outputs.artifact_id }}" and down["with"]["skip-decompress"]=="true"
         and down["with"]["digest-mismatch"]=="error","artifact handoff")
    need(p["steps"][1]["run"].splitlines()[-1]==j["steps"][2]["run"].splitlines()[-1]=="exit 2"
         and p["steps"][1]["env"]["GITHUB_TOKEN"]==j["steps"][2]["env"]["GITHUB_TOKEN"]=="${{ github.token }}"
         and j["steps"][2]["env"]["ARTIFACT_DIGEST"]=="${{ needs.prepare.outputs.artifact_digest }}"
         and "secrets." not in text,"hard hold and native scope")
    return True


def workflow_controls():
    text=(HERE/"bridge.workflow.yml.disabled").read_text()
    need(verify_yaml(text),"projection")
    edits=(("if: ${{ false }}","if: ${{ true }}"),("contents: read","contents: write"),
           ("environment: release-ledger-cas-pilot-20261231-01","environment: production"),
           ("persist-credentials: false","persist-credentials: true"),
           ("overwrite: false","overwrite: true"),("digest-mismatch: error","digest-mismatch: warn"),
           ("artifact-ids: ${{ needs.prepare.outputs.artifact_id }}","name: latest"),
           ("          exit 2","          exit 0"))
    for old,new in edits:
        need(old in text,"projection mutation anchor")
        try:verify_yaml(text.replace(old,new,1))
        except (ValueError,KeyError,TypeError):continue
        raise RuntimeError("projection survivor")
    return len(edits)


def approval_oracle():
    s=Service();approval="a"*64;count=fp=fn=admitted=0
    for state,owner,env,comment in itertools.product(("approved","rejected"),(73,99),(72,99),("ledger-cas-pilot-grant:"+approval,"other")):
        row={"state":state,"comment":comment,"user":{"id":owner},"environments":[{"id":env,"name":ENV}]}
        want=(state,owner,env,comment)==("approved",73,72,"ledger-cas-pilot-grant:"+approval)
        try:b.verify_approval([row],s.s,approval);actual=True
        except ValueError:actual=False
        count+=1;admitted+=actual;fp+=actual and not want;fn+=want and not actual
    need((count,admitted,fp,fn)==(16,1,0,0),"approval oracle")
    return count,admitted,fp,fn


def bridge_mutants():
    source=(HERE/"bridge.py").read_text(encoding="utf-8")
    cases=(('r.get("comment")=="ledger-cas-pilot-grant:"+approval','True',"wrong-review"),
           ('s["allow_hidden_bypass_probe"] is True,"ruleset-bypass-hidden"','True,"ruleset-bypass-hidden"',"unknown-bypass"),
           ('a["workflow_run"].get("head_repository_id")==REPO_ID','True',"artifact-repo"),
           ('all(operator[k] is True for k in GUARDS)','True',"operator"),
           ('sig["valid"] is True','True',"unsigned"))
    for old,new,kind in cases:
        # Last anchor occurs only in discovery classification, and signed
        # source check uses gs/ws. Mutant invalid witness is literal.
        need(source.count(old)==1,"bridge mutant anchor")
        ns={"__file__":str(HERE/"bridge.py"),"__name__":"inert_bridge_mutant"}
        exec(compile(source.replace(old,new),str(HERE/"bridge.py"),"exec"),ns)
        s=Service()
        if kind=="unknown-bypass":
            s.mode=kind;need(type(ns["prepare_manifest"](s.reader(),s.s,s.c,120)) is bytes,"missing bypass admitted")
            continue
        if kind=="unsigned":
            # Unknown signer already blocked independently; use observed
            # positive actor but invalid signature state to isolate invariant.
            a=s.admitted();original=s.response
            def response(method,path,body):
                d=original(method,path,body)
                if method=="POST" and path=="/graphql" and json.loads(body).get("query")==b.SIGNATURE_QUERY and s.winner is not None:
                    d["data"]["repository"]["object"]["signature"].update(isValid=False,state="INVALID")
                return d
            s.response=response
            transport=b.DiscoveryNativeHTTP("synthetic-token",s.s,a,connection_factory=s.factory)
            need(ns["execute_discovery"](s.reader(),s.s,a,transport,s.gate,s.proof,lambda:122)["result"]=="DISCOVERY_WITNESS_PREVIEW","unsigned omission")
            continue
        s.prepared()
        if kind=="operator":s.operator["operator_no_bypass_confirmed"]=False
        else:s.mode=kind
        need(ns["admit"](s.reader(),s.s,s.c,s.raw,83,sha(s.raw),s.operator,121)["discovery_only"] is True,"admission omission "+kind)
    return len(cases)


def temporal_controls():
    count=0
    # Exact prior Astra witness: admitted 121, clock 99. Zero claims/writes.
    for now in (99,120,200,True):
        s=Service();a=s.admitted()
        need(call(s,a,clock=lambda:now)["result"]=="HOLD" and not s.writes and not s.claims,"initial temporal witness")
        count+=1
    s=Service();a=s.admitted();need(a["issued_at"]==100 and a["prepared_at"]==120 and a["invocation_started_at"]==121 and a["admitted_at"]==121,"exact admitted time")
    need(a["admission_sha256"]==digest({k:v for k,v in a.items() if k!="admission_sha256"}),"admission digest")
    for e in s.envs:
        data=json.loads(base64.b64decode(e["request"]["variables"]["input"]["fileChanges"]["additions"][0]["contents"]))
        need(data["admission_sha256"]==a["admission_sha256"],"exact request time binding")
    count+=1
    for field,value,rehash in (("admitted_at",99,True),("admitted_at",122,False),("issued_at",99,True),
                               ("prepared_at",123,True),("invocation_started_at",122,True),("expires_at",201,True)):
        bad=dict(a,**{field:value})
        if rehash:bad["admission_sha256"]=digest({k:v for k,v in bad.items() if k!="admission_sha256"})
        try:b.envelopes(s.s,bad)
        except ValueError:count+=1
        else:raise RuntimeError("bad admission time accepted")
    # Ordered clock ticks: before claim, after claim, each thread pre/post,
    # then before and after final read. A regression consumes claim if it
    # happened after claim, never admits a replay or any third write.
    for ticks,max_writes in (([122,121],0),([122,122,121],0),
                             ([122,122,123,122],1),([122,122,123,123,122],2),
                             ([122,122,123,123,123,123,122],2),
                             ([122,122,123,123,123,123,123,200],2)):
        s=Service();a=s.admitted();it=iter(ticks)
        need(call(s,a,clock=lambda:next(it))["result"]=="HOLD" and len(s.writes)<=max_writes,"time regression or expiry")
        old=len(s.writes);need(call(s,a)["result"]=="HOLD" and len(s.writes)==old,"consumed time-failed grant not replayed")
        count+=2
    # Controlled per-thread rollback *after* first uncertain response. The
    # other already in-flight call may finish; no subsequent dispatch/retry.
    s=Service();a=s.admitted();base=b.DiscoveryNativeHTTP("synthetic-token",s.s,a,connection_factory=s.factory)
    local=threading.local();lock=threading.Lock();called=[]
    class Uncertain:
        def post_exact(self,e):
            with lock:called.append(e["label"]);first=(len(called)==1)
            if first:local.rollback=True;return {"status":"transport-hold","body":b"","rate_remaining":None}
            return base.post_exact(e)
    def clock():return 99 if getattr(local,"rollback",False) else 122
    need(call(s,a,clock=clock,transport=Uncertain())["result"]=="HOLD" and 1<=len(called)<=2,"post-uncertain rollback HOLD")
    old=len(called);need(call(s,a,clock=clock,transport=Uncertain())["result"]=="HOLD" and len(called)==old,"no uncertain replay")
    count+=2
    return count


def temporal_mutants():
    source=(HERE/"bridge.py").read_text(encoding="utf-8")
    def mutate(old,new):
        need(source.count(old)==1,"temporal mutant anchor")
        ns={"__file__":str(HERE/"bridge.py"),"__name__":"inert_temporal_mutant"}
        exec(compile(source.replace(old,new),str(HERE/"bridge.py"),"exec"),ns);return ns
    ns=mutate('self.floor<=self.last<=now<self.expiry','now<self.expiry')
    s=Service();a=s.admitted()
    need(call(s,a,clock=lambda:99,execute=ns["execute_discovery"])["result"]=="DISCOVERY_WITNESS_PREVIEW" and len(s.writes)==2,"prior clock regression omission")
    ns=mutate('admission["admission_sha256"]==digest({k:v for k,v in admission.items() if k!="admission_sha256"})','True')
    s=Service();a=s.admitted();bad=dict(a,admitted_at=122)
    need(len(ns["envelopes"](s.s,bad))==2,"admission digest omission")
    ns=mutate('after=fence.tick()\n            observed=normalize','after=before\n            observed=normalize')
    s=Service();a=s.admitted();base=b.DiscoveryNativeHTTP("synthetic-token",s.s,a,connection_factory=s.factory);local=threading.local()
    class After:
        def post_exact(self,e):
            r=base.post_exact(e);local.rollback=True;return r
    need(call(s,a,clock=lambda:99 if getattr(local,"rollback",False) else 122,transport=After(),execute=ns["execute_discovery"])["result"]=="DISCOVERY_WITNESS_PREVIEW","post-mutation fence omission")
    ns=mutate('after=fence.tick();need(read_before<=after','after=read_before;need(read_before<=after')
    s=Service();a=s.admitted();ticks=iter([122]*7+[200])
    need(call(s,a,clock=lambda:next(ticks),execute=ns["execute_discovery"])["result"]=="DISCOVERY_WITNESS_PREVIEW","post-readback expiry omission")
    ns=mutate('before<=observed["observed_at"]==after','True')
    original=ns["normalize"]
    def forged(*args):
        out=original(*args);out["observed_at"]=99;return out
    ns["normalize"]=forged
    s=Service();a=s.admitted()
    need(call(s,a,execute=ns["execute_discovery"])["result"]=="DISCOVERY_WITNESS_PREVIEW","observation time omission")
    # Baseline with injected malformed observation must refuse and make no
    # further dispatch/replay. Same source, only inert normalize result changed.
    ns={"__file__":str(HERE/"bridge.py"),"__name__":"inert_observation"}
    exec(compile(source,str(HERE/"bridge.py"),"exec"),ns);original=ns["normalize"];ns["normalize"]=forged
    s=Service();a=s.admitted();need(call(s,a,execute=ns["execute_discovery"])["result"]=="HOLD","baseline observed time")
    return 5


def hidden_visibility_controls():
    count=0
    for mode in ("unknown-bypass","hidden-env","hidden-both","nonempty-bypass","null-bypass","env-bypass","rule-timestamp","env-timestamp"):
        s=Service();s.mode=mode
        if mode in ("nonempty-bypass","null-bypass","env-bypass","rule-timestamp","env-timestamp"):
            s.s["allow_hidden_bypass_probe"]=True
        try:s.prepared()
        except ValueError:count+=1
        else:raise RuntimeError("unsafe hidden/protection setup "+mode)
        need(not s.writes,"prepare no writes")
    for mode in ("unknown-bypass","hidden-env","hidden-both"):
        s=Service();s.mode=mode;s.s["allow_hidden_bypass_probe"]=True;a=s.admitted()
        pr=a["protection"];need("owner-attested-not-job-visible" in (pr["rules"]["bypass_visibility"],pr["environment"]["admin_bypass_visibility"]),"no fabricated visibility")
        r=call(s,a)
        need(r["result"]=="DISCOVERY_HOLD" and r["post_owner_attestation_required"] is True
             and r["write_authority"] is False and len(s.writes)==2,"hidden probe HOLD even explicit conflict")
        request=r["post_owner_request"]
        fields=("request_sha256","repository_id","setup_sha256","owner_id","run_id","pilot_job_id","target_ref","winner","rule_id","environment_id",
                "ruleset_public_sha256","ruleset_updated_at","environment_sha256","environment_updated_at")
        att={k:request[k] for k in fields};att.update(checked_at=123,evidence_sha256="a"*64,bypass_actors=[],admin_bypass_disabled=True)
        need(b.verify_post_owner_observation(request,att,True)=={"result":"POST_OWNER_OBSERVATION_PREVIEW","write_authority":False},"post-owner exact preview only")
        need(b.verify_post_owner_observation(request,att,False)["result"]=="HOLD","unverified post owner")
        for field,value in (("repository_id",99),("run_id",99),("target_ref","refs/heads/main"),("winner","9"*40),
                            ("bypass_actors",[{}]),("admin_bypass_disabled",False),("checked_at",99)):
            need(b.verify_post_owner_observation(request,dict(att,**{field:value}),True)["result"]=="HOLD","post-owner mismatch "+field)
        count+=9
        need(call(s,a)["result"]=="HOLD" and len(s.writes)==2,"no hidden replay")
        count+=2
    s=Service();s.s["allow_hidden_bypass_probe"]=True;s.prepared();s.mode="hidden-both"
    try:b.admit(s.reader(),s.s,s.c,s.raw,83,sha(s.raw),s.operator,121)
    except ValueError:count+=1
    else:raise RuntimeError("visibility drift admitted")
    s=Service();a=s.admitted();s.mode="post-drift"
    need(call(s,a)["result"]=="HOLD" and len(s.writes)==2,"post rules drift HOLD");count+=1
    return count


def visibility_oracle():
    worlds=admit=fp=fn=0
    # Independent literal domains: visible safe, hidden, visible unsafe/malformed.
    for rv,ev,opt in itertools.product(("empty","hidden","nonempty","null"),("disabled","hidden","enabled"),(False,True)):
        s=Service();s.s["allow_hidden_bypass_probe"]=opt;original=s.response
        def response(method,path,body):
            d=original(method,path,body)
            if path==b.PREFIX+"/rulesets/71":
                if rv=="hidden":del d["bypass_actors"]
                elif rv=="nonempty":d["bypass_actors"]=[{}]
                elif rv=="null":d["bypass_actors"]=None
            elif path==b.PREFIX+"/environments/"+ENV:
                if ev=="hidden":del d["can_admins_bypass"]
                elif ev=="enabled":d["can_admins_bypass"]=True
            return d
        s.response=response
        expected=(rv=="empty" or (rv=="hidden" and opt)) and (ev=="disabled" or (ev=="hidden" and opt))
        try:
            p=b.read_rules(s.reader(),s.s);q=b.read_environment(s.reader(),s.s);actual=True
            need((p["bypass_visibility"]=="job-observed-empty")== (rv=="empty")
                 and (q["admin_bypass_visibility"]=="job-observed-disabled")== (ev=="disabled"),"visibility identity")
        except ValueError:actual=False
        fp+=actual and not expected;fn+=expected and not actual;admit+=actual;worlds+=1
    need((worlds,admit,fp,fn)==(24,5,0,0),"visibility oracle")
    return worlds,admit,fp,fn


def post_owner_binding_controls():
    s=Service();s.mode="unknown-bypass";s.s["allow_hidden_bypass_probe"]=True;a=s.admitted()
    r=call(s,a);request=r["post_owner_request"]
    fields=("request_sha256","repository_id","setup_sha256","owner_id","run_id","pilot_job_id","target_ref","winner","rule_id","environment_id",
            "ruleset_public_sha256","ruleset_updated_at","environment_sha256","environment_updated_at")
    def bind(q):
        q["request_sha256"]=digest({k:v for k,v in q.items() if k!="request_sha256"})
        att={k:q[k] for k in fields};att.update(checked_at=123,evidence_sha256="a"*64,bypass_actors=[],admin_bypass_disabled=True)
        return att
    need(b.verify_post_owner_observation(request,bind(request),True)["result"]=="POST_OWNER_OBSERVATION_PREVIEW","known valid nested receipt")
    changes=(("rules","ruleset_public_sha256","f"*64),("rules","ruleset_updated_at","2026-12-30T00:00:00Z"),
             ("environment","environment_sha256","f"*64),("environment","environment_updated_at","2026-12-30T00:00:00Z"),
             ("rules","bypass_visibility","unknown"),("environment","admin_bypass_visibility","unknown"),
             ("rules","bypass_visibility","job-observed-empty"),("rules","extra",True),
             ("environment","extra",True),("rules","ruleset_public_sha256",None),
             ("environment","admin_bypass_visibility",[]))
    controls=1
    bad=[]
    for group,key,value in changes:
        q=copy.deepcopy(request);q["protection"][group][key]=value
        bad.append(q)
    q=copy.deepcopy(request);del q["protection"]["rules"]["bypass_visibility"];bad.append(q)
    q=copy.deepcopy(request);q["protection"]["environment"]=[];bad.append(q)
    q=copy.deepcopy(request);q["protection"]["extra"]={};bad.append(q)
    q=copy.deepcopy(request);q["protection"]["rules"]["ruleset_public_sha256"]="f"*64
    q["protection"]["rules"]["ruleset_updated_at"]="2026-12-30T00:00:00Z"
    q["protection"]["environment"]["admin_bypass_visibility"]="unknown";bad.append(q)
    for q in bad:
        att=bind(q)
        need(b.verify_post_owner_observation(q,att,True)=={"result":"HOLD","write_authority":False},"rehashed contradictory nested receipt")
        controls+=1
    # Rehashed malformed admission must not enter pair or claim.
    u=Service();u.s["allow_hidden_bypass_probe"]=True;u.mode="unknown-bypass";a=u.admitted()
    a["protection"]["rules"]["ruleset_public_sha256"]="f"*64
    a["admission_sha256"]=digest({k:v for k,v in a.items() if k!="admission_sha256"})
    try:b.envelopes(u.s,a)
    except ValueError:controls+=1
    else:raise RuntimeError("rehashed admission accepted")
    need(not u.writes,"admission no writes")
    src=(HERE/"bridge.py").read_text()
    old='valid_protection(request["protection"],request,require_hidden=True)'
    need(src.count(old)==1,"nested omission anchor")
    ns={"__file__":str(HERE/"bridge.py"),"__name__":"inert_nested_mutant"};exec(compile(src.replace(old,"True"),str(HERE/"bridge.py"),"exec"),ns)
    q=bad[-1];need(ns["verify_post_owner_observation"](q,bind(q),True)["result"]=="POST_OWNER_OBSERVATION_PREVIEW","prior nested false preview omission witness")
    return controls,1


# Actual public rule metadata and environment UTC timestamp observed on the
# approved setup, reused only as literal synthetic fixtures. The alternate
# environment offset pair below is constructed for a raw-binding regression,
# not an observed provider value. No endpoint or credentials.
OBS_CREATED="2027-01-01T09:51:55.327+07:00"
OBS_UPDATED="2027-01-01T09:51:55.357+07:00"
OBS_HISTORY="2027-01-01T09:51:55.427+07:00"
OBS_ENV_UTC="2027-01-01T02:47:56Z"
SYNTH_ENV="2027-01-01T09:52:25.123+07:00"
EQUIV_CREATED="2027-01-01T02:51:55.327Z"
EQUIV_UPDATED="2027-01-01T02:51:55.357Z"
EQUIV_ENV="2027-01-01T02:52:25.123Z"


def timestamp_oracle():
    # Independent literal date/calendar, clock, offset and precision columns.
    # UTC range uses independent whole-second comparisons solely at the two
    # representable calendar endpoints (no regex/datetime from implementation).
    dates=(("0000-01-01",False,""),("0001-01-01",True,"min"),
           ("0001-01-02",True,""),("2024-02-29",True,""),("2023-02-29",False,""),
           ("1900-02-29",False,""),("2000-02-29",True,""),("2027-04-31",False,""),
           ("2027-01-01",True,""),("2027-13-01",False,""),("2027-01-00",False,""),
           ("9999-12-31",True,"max"))
    times=(("00:00:00",True,0),("00:00:01",True,1),("09:51:55",True,35515),
           ("23:59:59",True,86399),("24:00:00",False,0),("00:60:00",False,0),
           ("23:59:60",False,0))
    zones=(("Z",True,0),("+00:00",True,0),("-00:00",False,0),
           ("+07:00",True,25200),("-05:30",True,-19800),("+23:59",True,86340),
           ("-23:59",True,-86340),("+24:00",False,0),("+01:60",False,0),
           ("+0700",False,0),("",False,0))
    fractions=(("",True),(".0",True),(".327",True),(".999999999",True),
               (".1234567890",False),(".",False),(".x",False))
    worlds=admit=fp=fn=0
    for (day,dok,edge),(clock,cok,sec),(zone,zok,offset),(fraction,fok) in itertools.product(dates,times,zones,fractions):
        expected=dok and cok and zok and fok and (edge!="min" or sec-offset>=0) and (edge!="max" or sec-offset<86400)
        actual=b.valid_provider_timestamp(day+"T"+clock+fraction+zone)
        worlds+=1;admit+=actual;fp+=actual and not expected;fn+=expected and not actual
    need(worlds==6468 and 0<admit<worlds and fp==fn==0,"provider timestamp independent bounded oracle")
    return worlds,admit,fp,fn


def raw_provider_fixture():
    s=Service()
    s.created=OBS_CREATED
    s.updated=SYNTH_ENV
    s.public_rule["created_at"]=OBS_CREATED;s.public_rule["updated_at"]=OBS_UPDATED
    s.s["ruleset_public_sha256"]=digest(s.public_rule)
    s.s["ruleset_updated_at"]=OBS_UPDATED;s.s["environment_updated_at"]=SYNTH_ENV
    return s


def timestamp_controls():
    for value in (OBS_CREATED,OBS_UPDATED,OBS_HISTORY,OBS_ENV_UTC,SYNTH_ENV,"2027-01-01T02:51:55.357Z",
                  "2027-01-01T02:51:55.357000000+00:00","2027-01-01T00:00:00-05:30"):
        need(b.valid_provider_timestamp(value),"literal positive timestamp")
    invalid=(None,True,7,[],{},"2027-01-01T09:51:55","2027-01-01 09:51:55Z",
             "2027-01-01t09:51:55z","2027-01-01T9:51:55Z","2027-01-01T09:51:55Z ",
             "２０２７-01-01T09:51:55Z","2027-01-01T09:51:55.1234567890Z",
             "2027-01-01T09:51:55-00:00","0001-01-01T00:00:00+00:01","9999-12-31T23:59:59-00:01")
    for value in invalid:need(not b.valid_provider_timestamp(value),"literal invalid timestamp")
    controls=8+len(invalid)
    s=raw_provider_fixture();s.mode="hidden-both";s.s["allow_hidden_bypass_probe"]=True;a=s.admitted()
    m=b.strict_json(s.raw);pr=a["protection"]
    need(m["setup"]["ruleset_updated_at"]==OBS_UPDATED and m["setup"]["environment_updated_at"]==SYNTH_ENV
         and m["protection"]==pr and pr["rules"]["ruleset_public_sha256"]==digest(s.public_rule)
         and pr["rules"]["ruleset_updated_at"]==OBS_UPDATED and pr["environment"]["environment_updated_at"]==SYNTH_ENV,
         "exact raw provider input survives manifest and admission")
    r=call(s,a);request=r["post_owner_request"]
    need(r["result"]=="DISCOVERY_HOLD" and r["write_authority"] is False and len(s.writes)==2
         and request["ruleset_updated_at"]==OBS_UPDATED and request["environment_updated_at"]==SYNTH_ENV
         and request["protection"]==pr,"exact raw receipt no authority")
    controls+=2
    fields=("request_sha256","repository_id","setup_sha256","owner_id","run_id","pilot_job_id","target_ref","winner","rule_id","environment_id",
            "ruleset_public_sha256","ruleset_updated_at","environment_sha256","environment_updated_at")
    att={k:request[k] for k in fields};att.update(checked_at=123,evidence_sha256="a"*64,bypass_actors=[],admin_bypass_disabled=True)
    need(b.verify_post_owner_observation(request,att,True)["result"]=="POST_OWNER_OBSERVATION_PREVIEW","post-owner accepts exact fraction/offset")
    need(b.verify_post_owner_observation(request,dict(att,ruleset_updated_at=EQUIV_UPDATED),True)["result"]=="HOLD","owner attestation representation drift");controls+=2
    # Unknown encoding even for equal instant and actual one-digit fractional drift
    # cannot alter the independent owner-observed raw digest/timestamp authority.
    for field,value in (("created_at",EQUIV_CREATED),("updated_at",EQUIV_UPDATED),("updated_at","2027-01-01T09:51:55.358+07:00"),
                        ("updated_at","2027-01-01T09:51:55.3570+07:00")):
        s=raw_provider_fixture();s.public_rule[field]=value
        try:s.prepared()
        except ValueError:controls+=1
        else:raise RuntimeError("raw ruleset timestamp drift accepted")
        need(not s.writes and not s.claims,"drift before write")
    for value in (EQUIV_ENV,"2027-01-01T09:52:25.124+07:00"):
        s=raw_provider_fixture();s.prepared();s.updated=value
        try:b.admit(s.reader(),s.s,s.c,s.raw,83,sha(s.raw),s.operator,121)
        except ValueError:controls+=1
        else:raise RuntimeError("raw env timestamp drift accepted")
        need(not s.writes and not s.claims,"env drift before write")
    for key in ("ruleset_updated_at","environment_updated_at"):
        s=raw_provider_fixture();s.s[key]="2027-01-01T09:51:55.1234567890Z"
        try:b.validate_setup(s.s)
        except ValueError:controls+=1
        else:raise RuntimeError("invalid timestamp setup accepted")
        need(not s.reads and not s.writes,"setup failure no access")
    src=(HERE/"bridge.py").read_text()
    mutations=(('    if type(value) is not str or not 20<=len(value)<=35:return False','    return True',"invalid-setup"),
               ('[0-9]{1,9}','[0-9]{1,10}',"fraction"),
               ('civil-delta if zone[0]=="+" else civil+delta','pass',"overflow"),
               ('and e["updated_at"]==s["environment_updated_at"]','and True',"raw-env"))
    for old,new,kind in mutations:
        need(src.count(old)==1,"provider timestamp mutant anchor")
        ns={"__file__":str(HERE/"bridge.py"),"__name__":"inert_timestamp_mutant"}
        exec(compile(src.replace(old,new),str(HERE/"bridge.py"),"exec"),ns)
        s=raw_provider_fixture()
        if kind=="invalid-setup":
            s.s["ruleset_updated_at"]="not-a-time";ns["validate_setup"](s.s)
            need(not s.reads and not s.writes,"invalid setup omission exposed")
        elif kind=="fraction":
            need(ns["valid_provider_timestamp"]("2027-01-01T09:51:55.1234567890Z"),"precision omission exposed")
        elif kind=="overflow":
            need(ns["valid_provider_timestamp"]("0001-01-01T00:00:00+00:01"),"UTC overflow omission exposed")
        else:
            s.updated=EQUIV_ENV
            need(ns["read_environment"](s.reader(),s.s)["environment_updated_at"]==EQUIV_ENV,"raw equality omission exposed")
    return controls,len(mutations)


def visibility_mutants():
    src=(HERE/"bridge.py").read_text()
    cases=(('rule["bypass_actors"]==[]','True',"visible-bypass"),
           ('e["can_admins_bypass"] is False','True',"env-bypass"),
           ('digest(public)==s["ruleset_public_sha256"]','True',"public-digest"),
           ('rule["updated_at"]==s["ruleset_updated_at"]','True',"rule-time"),
           ('jobs["protection"]==m["protection"]','True',"prepare-drift"),
           ('exact and not hidden','exact',"post-hidden-hold"))
    for old,new,kind in cases:
        need(src.count(old)==1,"visibility mutant anchor")
        ns={"__file__":str(HERE/"bridge.py"),"__name__":"inert_visibility_mutant"};exec(compile(src.replace(old,new),str(HERE/"bridge.py"),"exec"),ns)
        s=Service();s.s["allow_hidden_bypass_probe"]=True
        if kind=="visible-bypass":
            s.mode="nonempty-bypass";need(ns["read_rules"](s.reader(),s.s)["bypass_visibility"]=="job-observed-empty","visible-bypass omission")
        elif kind=="env-bypass":
            s.mode="env-bypass";need(ns["read_environment"](s.reader(),s.s)["admin_bypass_visibility"]=="job-observed-disabled","env-bypass omission")
        elif kind=="public-digest":
            s.public_rule["name"]="changed"
            need(ns["read_rules"](s.reader(),s.s)["bypass_visibility"]=="job-observed-empty","public digest omission")
        elif kind=="rule-time":
            s.s["ruleset_updated_at"]="2026-12-31T00:02:00Z"
            need(ns["read_rules"](s.reader(),s.s)["bypass_visibility"]=="job-observed-empty","timestamp omission")
        elif kind=="prepare-drift":
            s.prepared();s.mode="hidden-both"
            need(ns["admit"](s.reader(),s.s,s.c,s.raw,83,sha(s.raw),s.operator,121)["discovery_only"] is True,"pre/admit drift omission")
        else:
            s.mode="hidden-both";a=s.admitted()
            need(call(s,a,execute=ns["execute_discovery"])["result"]=="DISCOVERY_WITNESS_PREVIEW","hidden hold omission")
    return len(cases)


def check():
    s=Service();a=s.admitted()
    need(a["pilot_job_id"]==82 and a["discovery_only"] is True and b.strict_json(s.raw)["prepare_id"]==81,"artifact+job binding")
    need("pilot_id" not in b.strict_json(s.raw) and "artifact_id" not in b.strict_json(s.raw),"no circular artifact/job")
    r=call(s,a);need(r["result"]=="DISCOVERY_WITNESS_PREVIEW" and r["signer"]["signer_id"]==91 and len(s.writes)==2
                    and r["write_authority"] is False,"actual integrated discovery")
    need(call(s,a)["result"]=="HOLD" and len(s.writes)==2,"no replay")
    controls=3
    for mode in ("self-review","extra-job","unknown-bypass","paginated"):
        s=Service();s.mode=mode
        try:s.prepared()
        except ValueError:controls+=1
        else:raise RuntimeError("unsafe prepare "+mode)
        need(not s.writes,"prepare never writes")
    for mode in ("wrong-review","artifact-repo"):
        s=Service();s.prepared();s.mode=mode
        try:b.admit(s.reader(),s.s,s.c,s.raw,83,sha(s.raw),s.operator,121)
        except ValueError:controls+=1
        else:raise RuntimeError("unsafe admit "+mode)
        need(not s.writes,"admit never writes")
    for field,value in (("attempt",2),("job","other"),("repository_id",99),("workflow_sha","9"*40)):
        s=Service();s.prepared();s.c[field]=value
        try:b.admit(s.reader(),s.s,s.c,s.raw,83,sha(s.raw),s.operator,121)
        except ValueError:controls+=1
        else:raise RuntimeError("bad context "+field)
    for field in b.GUARDS:
        s=Service();s.prepared();s.operator[field]=False
        try:b.admit(s.reader(),s.s,s.c,s.raw,83,sha(s.raw),s.operator,121)
        except ValueError:controls+=1
        else:raise RuntimeError("unknown authority "+field)
    for mode in ("unknown-signer","unknown-error","extra-file","unexpected-trigger"):
        s=Service();a=s.admitted();s.mode=mode;r=call(s,a)
        need(r["result"]==("HOLD" if mode in ("extra-file","unexpected-trigger") else "DISCOVERY_HOLD") and len(s.writes)==2 and r["write_authority"] is False,"discovery HOLD "+mode)
        if mode=="unknown-signer":need(r["signer"]["signer_id"] is None,"unknown signer retained")
        if mode=="unknown-error":need(r["error"]["category"]=="SYNTHETIC_ONLY" and "message" not in r["error"],"sanitized error only")
        controls+=1
    # Explicit same-owner dispatch/review is a documented environment option,
    # never inferred or equivalent to independent reviewer. Exact owner grant
    # must include it if the owner chooses that sole-user configuration.
    s=Service();s.mode="self-review";s.s["allow_owner_self_review"]=True
    s.env["prevent_self_review"]=False;s.s["environment_sha256"]=digest(s.env)
    a=s.admitted();need(a["discovery_only"] is True and not s.writes,"explicit same-owner option");controls+=1
    # Read adapter has fixed symbolic endpoints and rejects unsafe path input.
    s=Service();rd=s.reader()
    try:rd.get("https://invalid.example")
    except ValueError:controls+=1
    else:raise RuntimeError("arbitrary read")
    need(not s.reads,"no external call")
    proc=subprocess.run([sys.executable,"-I","-B",str(HERE/"bridge.py")],capture_output=True,text=True,timeout=5)
    need(proc.returncode==2 and proc.stdout.strip()=="HOLD: native operator setup and source activation not independently established","bridge CLI hold")
    w,a,fp,fn=approval_oracle();tc=temporal_controls();tm=temporal_mutants();hc=hidden_visibility_controls();vw,va,vfp,vfn=visibility_oracle();vm=visibility_mutants()
    nc,nm=post_owner_binding_controls();pw,pa,pfp,pfn=timestamp_oracle();pc,pm=timestamp_controls()
    print(json.dumps({"provider_timestamp_worlds":pw,"provider_timestamp_admitted":pa,"provider_timestamp_FP":pfp,"provider_timestamp_FN":pfn,"provider_timestamp_controls":pc,"provider_timestamp_mutants":pm,"nested_binding_controls":nc,"nested_binding_mutants":nm,"approval_worlds":w,"admitted":a,"FP":fp,"FN":fn,"bridge_mutants":bridge_mutants(),"bridge_direct_controls":controls,"visibility_controls":hc,"visibility_worlds":vw,"visibility_admitted":va,"visibility_FP":vfp,"visibility_FN":vfn,"visibility_mutants":vm,"temporal_controls":tc,"temporal_mutants":tm,"bridge_projection_mutants":workflow_controls(),"integrated_fake_mutation_calls":2,
                      "actual_reads":"inert-only","bridge_cli_hold":True,"hosted":False,"write_authority":False},sort_keys=True))


if __name__=="__main__":check()
