"""Inactive same-repo synthetic pilot request and result projection.
No HTTP client, token, actual GitHub mutation, setup, or release code.
"""
import base64
import copy
import hashlib
import itertools
import json
from pathlib import Path
import re
import threading
import concurrent.futures
import yaml

REPO="altsun/agent-ops"
REPO_ID=1450053763 # public repo metadata from exact current PR #232
REF="refs/heads/mana-release-ledger-cas-pilot-20261231-01"
ENV="release-ledger-cas-pilot-20261231-01"
PILOT="ledger-cas-pilot-20261231-01"
WF=".github/workflows/release-ledger-cas-pilot.yml"
MAX_BODY=512
MAX_CALLS=2
AUTHORITY=False
OID=re.compile(r"[0-9a-f]{40}")
HEX=re.compile(r"[0-9a-f]{64}")
FIELDS={"repository","repository_id","target_ref","environment","environment_id",
        "workflow_sha","workflow_ref","run_id","attempt","owner_id","writer_id",
        "genesis","genesis_tree","rules_sha256","issued_at","expires_at"}
GUARDS=("authoritative_owner_and_environment","exact_approval_history","exact_workflow_and_job",
        "verified_genesis_signature","complete_genesis_tree","verified_runtime_writer_identity",
        "no_bypass_force_delete","exact_branch_rules","no_extra_triggers",
        "one_nonreentrant_attempt","native_token_scope_and_residual_accepted","no_cost_rate_budget")
MUTATION="""mutation LedgerPilot($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit { oid }
    ref { name prefix }
  }
}"""


def enc(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")
def digest(d):return hashlib.sha256(enc(d)).hexdigest()
def sha(b):return hashlib.sha256(b).hexdigest()
def positive(v):return type(v) is int and 0<v<=2**63-1
def need(ok,reason):
    if not ok:raise ValueError(reason)
def oid(v):return type(v) is str and OID.fullmatch(v) is not None and v!="0"*40
def hex64(v):return type(v) is str and HEX.fullmatch(v) is not None and v!="0"*64


def prepare(grant, context):
    """Only exact inert request envelopes. Owner/environment verification is
    an independently trusted synthetic input; no live authority is granted."""
    need(type(grant) is dict and set(grant)==FIELDS,"grant-shape")
    need(grant["repository"]==REPO and type(grant["repository_id"]) is int and grant["repository_id"]==REPO_ID
         and grant["target_ref"]==REF and grant["environment"]==ENV
         and grant["workflow_ref"]==f"{REPO}/{WF}@refs/heads/main"
         and all(positive(grant[k]) for k in ("environment_id","run_id","owner_id","writer_id","issued_at","expires_at"))
         and type(grant["attempt"]) is int and grant["attempt"]==1
         and all(oid(grant[k]) for k in ("workflow_sha","genesis","genesis_tree"))
         and hex64(grant["rules_sha256"]) and 0<grant["expires_at"]-grant["issued_at"]<=900,"grant-binding")
    need(type(context) is dict and set(context)==FIELDS|{"guards","reviews","now","rate_remaining","event","job","dispatch_ref","genesis_head","genesis_tree_only","request_budget"},"context-shape")
    need(all(type(context[k]) is type(grant[k]) and context[k]==grant[k] for k in FIELDS)
         and context["event"]=="workflow_dispatch" and context["job"]=="pilot"
         and context["dispatch_ref"]=="refs/heads/main" and context["genesis_head"]==grant["genesis"]
         and context["genesis_tree_only"] is True and type(context["request_budget"]) is int and context["request_budget"]==MAX_CALLS,
         "context-binding")
    need(type(context["guards"]) is dict and set(context["guards"])==set(GUARDS)
         and all(context["guards"][g] is True for g in GUARDS),"unverified-precondition")
    expect={"state":"approved","user_id":grant["owner_id"],"environment_id":grant["environment_id"],
            "comment":"ledger-cas-pilot-grant:"+digest(grant)}
    need(type(context["reviews"]) is list and context["reviews"]==[expect]
         and positive(context["reviews"][0]["user_id"]) and positive(context["reviews"][0]["environment_id"]),"review-binding")
    need(positive(context["now"]) and grant["issued_at"]<=context["now"]<grant["expires_at"]
         and positive(context["rate_remaining"]) and context["rate_remaining"]>=50,"time-rate")
    out=[]
    for label in ("a","b"):
        raw=enc({"pilot":PILOT,"child":label,"grant_sha256":digest(grant)})
        need(len(raw)<=MAX_BODY,"body-cap")
        name=f"pilot/child-{label}.json"
        request={"query":MUTATION,"variables":{"input":{
            "branch":{"repositoryNameWithOwner":REPO,"refName":REF},
            "expectedHeadOid":grant["genesis"],
            "message":{"headline":"synthetic ledger CAS child "+label},
            "fileChanges":{"additions":[{"path":name,"contents":base64.b64encode(raw).decode("ascii")}]}
        }}}
        out.append({"label":label,"request":request,"request_sha256":digest(request),"path":name,"sha256":sha(raw)})
    return out


def classify(grant, context, envelopes, observations, final):
    """Synthetic normalized observations only. Expected-head rejection is
    not an invented native error enum; unknown actual cause stays HOLD."""
    try:
        need(envelopes==prepare(grant,context),"envelope-drift")
        need(type(observations) is list and len(observations)==2,"pair-count")
        need(all(type(r) is dict and set(r)=={"label","request_sha256","outcome","oid","ref","explicit_expected_head_rejection","observed_at"} for r in observations),"pair-shape")
        by={r["label"]:r for r in observations}
        need(set(by)=={"a","b"} and all(by[e["label"]]["request_sha256"]==e["request_sha256"] for e in envelopes),"pair-identity")
        need(all(positive(r["observed_at"]) and context["now"]<=r["observed_at"]<grant["expires_at"] for r in observations),"pair-time")
        wins=[r for r in observations if r["outcome"]=="success"]
        losses=[r for r in observations if r["outcome"]=="expected-head-rejection"]
        need(len(wins)==len(losses)==1,"pair-outcome")
        w,l=wins[0],losses[0]
        need(oid(w["oid"]) and w["oid"]!=grant["genesis"] and w["ref"]==REF and w["explicit_expected_head_rejection"] is False
             and l["oid"] is None and l["ref"] is None and l["explicit_expected_head_rejection"] is True,"pair-cause")
        winner=next(e for e in envelopes if e["label"]==w["label"])
        need(type(final) is dict and set(final)=={"repo_id","ref","head","parents","signature_verified","signer_id","complete","added","modified","deleted","observed_at","same_rules_sha256","no_unexpected_trigger"},"final-shape")
        need(type(final["repo_id"]) is int and final["repo_id"]==REPO_ID and final["ref"]==REF and final["head"]==w["oid"]
             and final["parents"]==[grant["genesis"]] and final["signature_verified"] is True
             and positive(final["signer_id"]) and final["signer_id"]==grant["writer_id"]
             and final["complete"] is True and final["added"]=={winner["path"]:winner["sha256"]}
             and final["modified"]==final["deleted"]==[] and final["same_rules_sha256"]==grant["rules_sha256"]
             and final["no_unexpected_trigger"] is True and positive(final["observed_at"])
             and max(r["observed_at"] for r in observations)<=final["observed_at"]<grant["expires_at"],"final-binding")
        return {"result":"PASS_PREVIEW","write_authority":False,"hosted":False,"winner":w["label"]}
    except (ValueError,TypeError,KeyError,StopIteration,RecursionError):
        return {"result":"HOLD","write_authority":False,"hosted":False,"winner":None}


def fixture():
    grant={"repository":REPO,"repository_id":REPO_ID,"target_ref":REF,"environment":ENV,
           "environment_id":11,"workflow_sha":"1"*40,"workflow_ref":f"{REPO}/{WF}@refs/heads/main",
           "run_id":12,"attempt":1,"owner_id":13,"writer_id":14,"genesis":"2"*40,"genesis_tree":"3"*40,
           "rules_sha256":"4"*64,"issued_at":100,"expires_at":200}
    ctx={**grant,"guards":{g:True for g in GUARDS},"reviews":[{"state":"approved",
         "user_id":13,"environment_id":11,"comment":"ledger-cas-pilot-grant:"+digest(grant)}],
         "now":120,"rate_remaining":100,"event":"workflow_dispatch","job":"pilot",
         "dispatch_ref":"refs/heads/main","genesis_head":"2"*40,"genesis_tree_only":True,"request_budget":2}
    return grant,ctx


def fake_pair(grant,context,envelopes):
    """Real concurrency of inert calls only, with expected-head compare under
    a lock. This is an independent synthetic service, not GitHub."""
    barrier=threading.Barrier(2);lock=threading.Lock()
    state={"head":grant["genesis"],"winner":None,"calls":0}
    def one(e):
        barrier.wait(timeout=3)
        with lock:
            state["calls"]+=1
            expected=e["request"]["variables"]["input"]["expectedHeadOid"]
            if state["head"]==expected:
                state["head"]=sha(e["label"].encode())[:40];state["winner"]=e["label"]
                out=("success",state["head"],REF,False)
            else:out=("expected-head-rejection",None,None,True)
        return dict(zip(("outcome","oid","ref","explicit_expected_head_rejection"),out),
                    label=e["label"],request_sha256=e["request_sha256"],observed_at=121)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futures=[ex.submit(one,e) for e in envelopes];results=[f.result(timeout=5) for f in futures]
    need(state["calls"]==2,"fake call cap")
    winner=next(e for e in envelopes if e["label"]==state["winner"])
    final={"repo_id":REPO_ID,"ref":REF,"head":state["head"],"parents":[grant["genesis"]],
           "signature_verified":True,"signer_id":grant["writer_id"],"complete":True,
           "added":{winner["path"]:winner["sha256"]},"modified":[],"deleted":[],
           "observed_at":122,"same_rules_sha256":grant["rules_sha256"],"no_unexpected_trigger":True}
    return results,final


def verify_projection(text):
    d=yaml.load(text,Loader=yaml.BaseLoader)
    need(d["permissions"]=={} and set(d["on"])=={"workflow_dispatch"}
         and d["concurrency"]=={"group":"mana-release-ledger-cas-pilot-20261231-01","cancel-in-progress":"false"},
         "project triggers")
    need(set(d["jobs"])=={"pilot"},"project jobs")
    j=d["jobs"]["pilot"]
    need(j["if"]=="${{ false }}" and j["runs-on"]=="ubuntu-latest" and j["timeout-minutes"]=="5"
         and j["environment"]==ENV and j["permissions"]=={"contents":"write","actions":"read"},"project job scope")
    need(type(j["steps"]) is list and len(j["steps"])==1,"project no native steps")
    step=j["steps"][0]
    need(set(step)=={"name","shell","env","run"} and step["shell"]=="bash"
         and step["env"]=={"SYNTHETIC_TARGET_REF":REF}
         and step["run"].splitlines()[-1]=="exit 2" and "GITHUB_RUN_ATTEMPT" in step["run"]
         and all(word not in step["run"] for word in ("curl","gh api","git push","python","GITHUB_TOKEN","secrets.")),
         "project hard hold")
    return True


def check_projection():
    text=Path(__file__).with_name("pilot.workflow.yml.disabled").read_text(encoding="utf-8")
    need(verify_projection(text),"inactive projection")
    edits=(('if: ${{ false }}','if: ${{ true }}'),('contents: write','contents: read'),
           ('actions: read','actions: write'),('timeout-minutes: 5','timeout-minutes: 60'),
           ('environment: release-ledger-cas-pilot-20261231-01','environment: production'),
           ('cancel-in-progress: false','cancel-in-progress: true'),
           ('SYNTHETIC_TARGET_REF: '+REF,'SYNTHETIC_TARGET_REF: refs/heads/main'),
           ('          exit 2','          exit 0'))
    for old,new in edits:
        need(old in text,"projection mutant anchor")
        try:verify_projection(text.replace(old,new,1))
        except (ValueError,KeyError,TypeError):continue
        raise RuntimeError("projection omission survivor")
    return len(edits)


def check():
    grant,ctx=fixture();envs=prepare(grant,ctx)
    need(len(envs)==2 and len({e["request_sha256"] for e in envs})==2,"distinct pair")
    for e in envs:
        i=e["request"]["variables"]["input"]
        need(i["branch"]=={"repositoryNameWithOwner":REPO,"refName":REF} and i["expectedHeadOid"]=="2"*40
             and set(i["fileChanges"])=={"additions"} and len(i["fileChanges"]["additions"])==1,"exact native request shape")
    results,final=fake_pair(grant,ctx,envs)
    need(classify(grant,ctx,envs,results,final)["result"]=="PASS_PREVIEW","one inert winner")
    count=1
    for field,val in (("target_ref","refs/heads/main"),("repository_id",1),("attempt",2),("attempt",True),
                      ("genesis","9"*40),("workflow_sha","9"*40),("environment_id",99),("owner_id",99),
                      ("writer_id",99),("request_budget",3),("rate_remaining",49),("now",200),
                      ("genesis_tree_only",False),("event","push")):
        bad=copy.deepcopy(ctx);bad[field]=val
        try:prepare(grant,bad)
        except ValueError:count+=1
        else:raise RuntimeError("invalid preflight admitted "+field)
    for field,val in (("ref","refs/heads/main"),("head","9"*40),("parents",["9"*40]),
                      ("signature_verified",False),("signer_id",None),("signer_id",99),
                      ("complete",False),("modified",["prior"]),("deleted",["prior"]),
                      ("added",{}),("observed_at",120),("same_rules_sha256","9"*64),("no_unexpected_trigger",False)):
        bad=dict(final,**{field:val})
        need(classify(grant,ctx,envs,results,bad)["result"]=="HOLD","invalid readback "+field);count+=1
    for mode in ("both-success","both-rejected","timeout","generic-error","cause-unknown","bad-identity","duplicate"):
        bad=copy.deepcopy(results);w=next(r for r in bad if r["outcome"]=="success");l=next(r for r in bad if r["outcome"]!="success")
        if mode=="both-success":l["outcome"]="success"
        elif mode=="both-rejected":w["outcome"]="expected-head-rejection"
        elif mode=="timeout":l["outcome"]="timeout"
        elif mode=="generic-error":l["outcome"]="forbidden"
        elif mode=="cause-unknown":l["explicit_expected_head_rejection"]=False
        elif mode=="bad-identity":l["request_sha256"]="0"*64
        else:l["label"]=w["label"]
        need(classify(grant,ctx,envs,bad,final)["result"]=="HOLD","invalid pair "+mode);count+=1
    fp=fn=admitted=worlds=0
    # Independent literal oracle: both observations must be known success vs
    # clear stale-head rejection, never arbitrary non-success. Only one pair
    # corresponding to known exact final winner admits for this readback.
    for a,b,proof in itertools.product(("success","expected-head-rejection","timeout","forbidden"),
                                        ("success","expected-head-rejection","timeout","forbidden"),(True,False)):
        trial=copy.deepcopy(results)
        for r in trial:
            status=a if r["label"]=="a" else b
            r["outcome"]=status
            # Literal receipt shape tied to original winner metadata.
            if status=="expected-head-rejection":r["oid"]=None;r["ref"]=None;r["explicit_expected_head_rejection"]=proof
        actual=classify(grant,ctx,envs,trial,final)["result"]=="PASS_PREVIEW"
        expect=proof and ((a,b)==("success","expected-head-rejection") if final["added"].get("pilot/child-a.json") else (a,b)==("expected-head-rejection","success"))
        fp+=actual and not expect;fn+=expect and not actual;admitted+=actual;worlds+=1
    need((worlds,admitted,fp,fn)==(32,1,0,0),"pair oracle")
    source=Path(__file__).read_text(encoding="utf-8").split("\ndef check():",1)[0]
    mutants=(
        ('grant["target_ref"]==REF','True',"target"),
        ('l["explicit_expected_head_rejection"] is True','True',"cause"),
        ('final["signature_verified"] is True','True',"signature"),
        ('final["signer_id"]==grant["writer_id"]','True',"signer"),
        ('final["parents"]==[grant["genesis"]]','True',"parent"),
        ('final["added"]=={winner["path"]:winner["sha256"]}','True',"asset"),
        ('final["no_unexpected_trigger"] is True','True',"trigger")
    )
    for old,new,kind in mutants:
        need(source.count(old)==1,"mutant anchor")
        ns={"__name__":"inert_mutant"};exec(compile(source.replace(old,new),str(__file__),"exec"),ns)
        if kind=="target":
            g,c=fixture();g["target_ref"]=c["target_ref"]="refs/heads/main"
            c["reviews"][0]["comment"]="ledger-cas-pilot-grant:"+digest(g)
            # Request construction still fixed to pilot ref, but malformed
            # grant must be refused rather than claim it is valid.
            need(len(ns["prepare"](g,c))==2,"target check omission witness");continue
        r=copy.deepcopy(results);f=copy.deepcopy(final)
        if kind=="cause":next(x for x in r if x["outcome"]!="success")["explicit_expected_head_rejection"]=False
        elif kind=="signature":f["signature_verified"]=False
        elif kind=="signer":f["signer_id"]=99
        elif kind=="parent":f["parents"]=["9"*40]
        elif kind=="asset":f["added"]={}
        elif kind=="trigger":f["no_unexpected_trigger"]=False
        need(ns["classify"](grant,ctx,envs,r,f)["result"]=="PASS_PREVIEW","mutant witness")
    print(json.dumps({"projection_mutants_killed":check_projection(),"direct_controls":count,"worlds":worlds,"admitted":admitted,"FP":fp,"FN":fn,
                      "mutants_killed":len(mutants),"synthetic_pair_calls":2,"hosted":False,"write_authority":False},sort_keys=True))


if __name__=="__main__":check()
