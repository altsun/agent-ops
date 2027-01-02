"""Inactive V14 candidate for one registered dual-timestamp read-only diagnostic. No writer."""
import base64
import copy
import hashlib
import http.client
import json
import os
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import bridge as b
from check import need, positive, oid, sha
import diagnostic_precheck_v14 as pre
import diagnostic_projection_v14 as projection
from expiring_diagnostic_prepare import Diagnostic, ReadObserver
import expiring_preview as old
import hosted_cli as h
import ruleset_diagnostic as ruleset_diag
import ruleset_dual_v14 as ruleset_dual
from native_adapter import explicit_tls, strict_json

WORKFLOW_SHA256="6c94d472ba532f872abf55517b0dc8978d18ab9ce4d41e393f84760e57132c0b"
CONTEXT=(
    "GITHUB_ACTOR_ID","GITHUB_ACTOR","GITHUB_TRIGGERING_ACTOR",
    "GITHUB_REPOSITORY","GITHUB_REPOSITORY_ID","GITHUB_REF","GITHUB_EVENT_NAME",
    "GITHUB_RUN_ATTEMPT","GITHUB_JOB","GITHUB_WORKFLOW_REF","GITHUB_ACTIONS",
    "RUNNER_ENVIRONMENT","GITHUB_SERVER_URL","GITHUB_API_URL","GITHUB_GRAPHQL_URL",
    "GITHUB_RUN_ID","GITHUB_SHA","GITHUB_WORKFLOW_SHA","SSLKEYLOGFILE",
    "LEDGER_DUAL_DIAGNOSTIC_B64","LEDGER_DUAL_PREFLIGHT_B64",
)

class BoundEnvironment(dict):
    def __init__(self,source):
        super().__init__((k,source[k]) for k in CONTEXT if k in source)
        self._source=source
        self._token_seen=False
    def __getitem__(self,key):
        if key=="GITHUB_TOKEN":
            need(not self._token_seen,"one-token-lookup")
            self._token_seen=True
            return self._source[key]
        return super().__getitem__(key)

def parse(env, now):
    actual=pre.decide(env,now)
    obj,_=pre.decode(env["LEDGER_DUAL_DIAGNOSTIC_B64"])
    s,o=obj["setup"],obj["operator"]
    need(s["workflow_blob"]==WORKFLOW_SHA256,"exact-reviewed-workflow-bytes")
    # Candidate projection and local checkout must agree before token lookup;
    # hosted contents GET independently verifies exact source bytes later.
    active=HERE.parents[3]/".github/workflows/release-ledger-cas-pilot.yml"
    raw=projection.canonical_source(active)
    need(raw==projection.render() and sha(raw)==WORKFLOW_SHA256,"exact-reviewed-workflow-bytes")
    return s,o,actual

def retained(env,actual,s):
    raw=base64.b64decode(env["LEDGER_DUAL_PREFLIGHT_B64"],validate=True)
    need(0<len(raw)<=2048,"preflight-receipt-cap")
    r=strict_json(raw)
    need(type(r) is dict and raw==pre.canonical(r) and set(r)==set(actual)
         and all(type(r[k]) is type(actual[k]) and r[k]==actual[k]
                 for k in actual if k!="checked_at")
         and positive(r["checked_at"]) and s["issued_at"]<=r["checked_at"]<=actual["checked_at"]<s["expires_at"],
         "preflight-receipt-binding")

class DiagnosticNativeHTTP(b.ReadOnlyHTTP):
    """Retain exact bounded native _read but not the legacy writer grant constructor.
    No artifact/approval/target-run route or arbitrary Git object/query is admitted.
    """
    def __init__(self,token,s,o,run_id,now,connection_factory,monotonic=None):
        pre.validate(s,o,now)
        need(s["workflow_blob"]==WORKFLOW_SHA256 and positive(run_id),"read-run")
        need(type(token) is str and 0<len(token)<=4096 and all(33<=ord(c)<=126 for c in token),"token-shape")
        need(callable(connection_factory),"read-factory")
        self._tls=explicit_tls()
        self.s=copy.deepcopy(s);self.run_id=run_id;self._token=token;self.calls=0
        self._factory=connection_factory
        self._clock=time.monotonic if monotonic is None else monotonic

    def get(self,key,value=None):
        if key=="main_ref":
            need(value is None,"fixed-main-no-input")
            return self._read("GET",b.PREFIX+"/git/ref/heads/main",None)
        fixed={"repo","run","jobs","environment","environment_branches","rules","ruleset","ref","workflow_source"}
        objects={"commit":self.s["genesis"],"tree":self.s["genesis_tree"],"blob":self.s["genesis_blob"]}
        need((key in fixed and value is None) or (key in objects and value==objects[key])
             or (key=="signature" and value in (self.s["genesis"],self.s["workflow_sha"])),"diagnostic-read-route")
        return super().get(key,value)

class TimedReadObserver(ReadObserver):
    """Fence every fixed read before and immediately after its response.

    A physically in-flight HTTPS request may complete after expiry; no
    subsequent response processing/read is authorized after the fence trips.
    The unchanged transport deadline bounds the in-flight request itself.
    """
    def __init__(self,reader,diagnostic,time_fence):
        super().__init__(reader,diagnostic)
        self.time_fence=time_fence

    def _fence(self,route):
        try:
            self.time_fence()
        except Exception:
            # Distinguish clock failure from the provider's read exception.
            self.diagnostic.enter("clock")
            self.diagnostic.route=route
            raise ValueError("invocation-clock") from None

    def get(self,key,value=None):
        route=key if type(key) is str and key in ("repo","run","jobs","environment",
            "environment_branches","rules","ruleset","ref","workflow_source",
            "commit","tree","blob","signature","main_ref") else "none"
        self._fence(route)
        result=super().get(key,value)
        self._fence(route)
        return result

def live_fence(reader,s,run_id):
    # Same V10 exact separate pre/post native fence, no legacy grant fields.
    old.exact_live_fence(reader,s,{"run_id":run_id})

def one_prepare_job(reader,s,run_id):
    r=reader.get("run")
    need(r.get("id")==run_id and r.get("run_attempt")==1 and r.get("event")=="workflow_dispatch"
         and r.get("head_sha")==s["workflow_sha"] and r.get("head_branch")=="main"
         and r.get("path")==b.WF and r.get("repository",{}).get("id")==b.REPO_ID
         and r.get("head_repository",{}).get("id")==b.REPO_ID
         and r.get("actor",{}).get("id")==s["owner_id"],"run-identity")
    rj=reader.get("jobs");jobs=rj.get("jobs")
    need(type(jobs) is list and len(jobs)==1 and rj.get("total_count")==1
         and jobs[0].get("name")==b.PREPARE and positive(jobs[0].get("id"))
         and jobs[0].get("run_id")==run_id and jobs[0].get("head_sha")==s["workflow_sha"],
         "jobs-bound")
    need(jobs[0].get("status")=="in_progress","prepare-job")

def environment(reader,s):
    # Identical V10 factual environment read checks, but no owner approval or
    # self-review grant field: compare the observed exact configuration only.
    e=reader.get("environment")
    if "can_admins_bypass" in e:
        need(e["can_admins_bypass"] is False,"environment-admin-bypass")
    else:
        need(s["allow_hidden_bypass_probe"] is True,"environment-admin-bypass-hidden")
    need(b.valid_provider_timestamp(e.get("updated_at")) and e["updated_at"]==s["environment_updated_at"],"environment-timestamp")
    need(e.get("id")==s["environment_id"] and e.get("name")==b.ENV
         and e.get("deployment_branch_policy")=={"protected_branches":False,"custom_branch_policies":True},"environment-policy")
    pr=e.get("protection_rules")
    need(type(pr) is list and len(pr)==2 and {x.get("type") for x in pr}=={"required_reviewers","branch_policy"},"environment-rules")
    rr=next(x for x in pr if x["type"]=="required_reviewers");reviewers=rr.get("reviewers")
    need(type(rr.get("prevent_self_review")) is bool and rr["prevent_self_review"] is s["environment_prevent_self_review"]
         and type(reviewers) is list and len(reviewers)==1 and reviewers[0].get("type")=="User"
         and reviewers[0]["reviewer"].get("id")==s["owner_id"],"owner-reviewer")
    policies=reader.get("environment_branches")
    need(policies.get("total_count")==1 and len(policies.get("branch_policies",[]))==1
         and policies["branch_policies"][0].get("name")=="main" and policies["branch_policies"][0].get("type")=="branch","environment-branch")
    proof={"id":e["id"],"name":b.ENV,"owner":s["owner_id"],
           "prevent_self_review":s["environment_prevent_self_review"],"source_branch":"main"}
    need(b.digest(proof)==s["environment_sha256"],"environment-drift")

def snapshot(reader,s,o,run_id):
    repo=reader.get("repo")
    need(repo.get("id")==b.REPO_ID and repo.get("full_name")==b.REPO
         and repo.get("private") is False and repo.get("archived") is False
         and repo.get("fork") is False and repo.get("owner",{}).get("id")==s["owner_id"],"repo-identity")
    one_prepare_job(reader,s,run_id)
    _,ruleset_comparison=ruleset_dual.read_rules(reader,s,o)
    environment(reader,s)
    need(b.current_ref(reader)==s["genesis"],"genesis-head")
    genesis=reader.get("commit",s["genesis"])
    need(genesis.get("sha")==s["genesis"] and genesis.get("tree",{}).get("sha")==s["genesis_tree"]
         and genesis.get("parents")==[],"genesis-identity")
    gs=b.signature(reader,s["genesis"]);ws=b.signature(reader,s["workflow_sha"])
    need(gs["valid"] is True and positive(gs["signer_id"]) and ws["valid"] is True and positive(ws["signer_id"]),"signed-source-genesis")
    files=b.tree(reader,s["genesis_tree"],{"pilot/genesis.json"})
    need(files["pilot/genesis.json"]==s["genesis_blob"],"genesis-blob")
    raw=b.strict_blob(reader.get("blob",s["genesis_blob"]),s["genesis_blob"])
    need(raw==b.enc({"pilot":b.PILOT,"genesis":True}),"genesis-marker")
    wf=reader.get("workflow_source")
    need(type(wf) is dict and wf.get("path")==b.WF and oid(wf.get("sha")),"workflow-path")
    need(sha(b.strict_blob(wf,wf["sha"]))==s["workflow_blob"],"workflow-source")
    return ruleset_comparison

def execute(env,*,read_connection,clock=None):
    d=Diagnostic()
    if not callable(read_connection):
        return d.held()
    outer=h.InvocationClock((lambda:time.time_ns()//1_000_000_000) if clock is None else clock)
    try:
        d.enter("context");bound=BoundEnvironment(env)
        d.enter("clock");now=outer.tick()
        d.enter("context");s,o,actual=parse(bound,now)
        d.enter("clock");outer.arm(s)
        d.enter("receipt");retained(bound,actual,s)
        d.enter("clock");outer.tick()
        # Sticky time fence and exact second parse before token lookup.
        inner=h.InvocationClock(outer.tick)
        d.enter("clock");now=inner.tick()
        d.enter("context");s,o,actual=parse(bound,now)
        d.enter("clock");inner.arm(s)
        d.enter("receipt");retained(bound,actual,s)
        d.enter("clock");now=inner.tick()
        d.enter("token");token=bound["GITHUB_TOKEN"]
        d.enter("reader-construction")
        native=DiagnosticNativeHTTP(token,s,o,actual["run_id"],now,read_connection)
        reader=TimedReadObserver(native,d,inner.tick)
        d.enter("live-fence-before");live_fence(reader,s,actual["run_id"])
        d.enter("clock");inner.tick()
        d.enter("prepare-snapshot");comparison=snapshot(reader,s,o,actual["run_id"])
        d.enter("live-fence-after");live_fence(reader,s,actual["run_id"])
        d.enter("clock");inner.tick()
        result={"result":"DIAGNOSTIC_READ_ONLY","write_authority":False,
                "stage":"complete","route":"none","reason":"none"}
        if comparison is not None:
            result["ruleset_comparison"]=comparison
        return result
    except Exception as error:
        return ruleset_diag.receipt(error,d.stage,d.route) or d.held(error)

def main(argv=None,*,env=None,read_connection=None,clock=None,emit=print):
    argv=sys.argv[1:] if argv is None else argv
    if argv!=["--registered-read-only"]:
        result=Diagnostic().held()
    else:
        factory=http.client.HTTPSConnection if read_connection is None else read_connection
        result=execute(os.environ if env is None else env,read_connection=factory,clock=clock)
    emit(json.dumps(result,sort_keys=True))
    return 0 if result["result"]=="DIAGNOSTIC_READ_ONLY" else 2

if __name__=="__main__":
    sys.exit(main())
