"""Dormant Relationships manual reader. No active workflow installs this."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
REPO="altsun/relationships"
RID="1234370048"
OWNER="23631165"
WORKFLOW=REPO+"/.github/workflows/contributors-reader-pilot.yml@refs/heads/main"
CONFIRM="approved-one-read-only-observation"
FIXED={
    "GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted",
    "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REPOSITORY":REPO,
    "GITHUB_REPOSITORY_ID":RID,"GITHUB_REPOSITORY_OWNER":"altsun",
    "GITHUB_REPOSITORY_OWNER_ID":OWNER,"GITHUB_ACTOR":"altsun",
    "GITHUB_ACTOR_ID":OWNER,"GITHUB_TRIGGERING_ACTOR":"altsun",
    "GITHUB_REF":"refs/heads/main","GITHUB_REF_TYPE":"branch",
    "GITHUB_WORKFLOW_REF":WORKFLOW,"GITHUB_RUN_ATTEMPT":"1",
    "GITHUB_SERVER_URL":"https://github.com","GITHUB_API_URL":"https://api.github.com",
    "PILOT_CONFIRM":CONFIRM,
}
DYNAMIC=("GITHUB_SHA","GITHUB_WORKFLOW_SHA","GITHUB_RUN_ID","PILOT_CENTRAL_SHA")
MAX_TOKEN=4096
MAX_RECEIPT=2048
MAX_TIMEOUT=125.0
KILL_WAIT=2.0
HOLD={"status":"HOLD","evidence":"NO_ACCEPTED_RECEIPT","writer_authority":False,
      "permission_verified":False,"actual_provider_calls":"UNKNOWN"}


class Hold(ValueError):
    pass


# Closed failure vocabulary. Never copy exception messages, provider fields,
# or arbitrary child strings into the public receipt.
WORKER_STAGES=frozenset(("WORKER_LOAD","WORKER_TRANSPORT","WORKER_OBSERVE","WORKER_PAGE_TERMINAL","RECEIPT"))
STAGES=WORKER_STAGES | frozenset(("INVOCATION","CONTEXT","TOKEN_FORMAT",
    "CHILD_START","CHILD_DEADLINE","CHILD_RESULT","CHILD_TERMINATION"))


def hold_receipt(stage):
    return {**HOLD,"diagnostic_schema":"contributors-pilot-hold-v1",
            "failure_stage":stage if type(stage) is str and stage in STAGES else "CHILD_RESULT"}


class DiagnosticHold(Hold):
    def __init__(self,stage):
        self.stage=hold_receipt(stage)["failure_stage"]
        super().__init__("diagnostic_hold")


def worker_stage(value):
    """Recognize only exact fixed worker failure receipts (not arbitrary text)."""
    if type(value) is not dict:
        return None
    stage=value.get("failure_stage")
    if type(stage) is not str or stage not in WORKER_STAGES:
        return None
    expected=hold_receipt(stage)
    if set(value)!=set(expected) or any(type(value[k]) is not type(v) or value[k]!=v
                                       for k,v in expected.items()):
        return None
    return stage


def need(ok,reason):
    if not ok:raise Hold(reason)


def oid(x):
    return type(x) is str and re.fullmatch(r"[0-9a-f]{40}",x) is not None


def context(env):
    """Runner fields are prerequisites, not independently authenticated authority."""
    need(all(env.get(k)==v for k,v in FIXED.items()),"context")
    sha=env.get("GITHUB_SHA")
    central=env.get("PILOT_CENTRAL_SHA")
    run=env.get("GITHUB_RUN_ID")
    need(oid(sha) and oid(central) and env.get("GITHUB_WORKFLOW_SHA")==sha
         and type(run) is str and re.fullmatch(r"[1-9][0-9]{0,19}",run) is not None
         and not env.get("RUNNER_DEBUG") and not env.get("ACTIONS_STEP_DEBUG")
         and not env.get("ACTIONS_RUNNER_DEBUG"),"revision")
    scope={"repository":REPO,"repository_id":int(RID),"owner_id":int(OWNER),
           "ref":"refs/heads/main","sha":sha,"event":"workflow_dispatch"}
    return scope,{"base":sha,"central_sha":central,"run_id":run,"attempt":1}


def token_envelope(data):
    # Opaque authorization input: match the existing HTTPS adapter's bounded
    # header-safe ASCII envelope, not a legacy prefix or JWT interpretation.
    return (type(data) is bytes and 0<len(data)<=MAX_TOKEN
            and re.fullmatch(rb"[A-Za-z0-9_.-]+",data) is not None)


def token_from(stream):
    data=stream.read(MAX_TOKEN+1)
    need(token_envelope(data),"token")
    return data


def module(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/"scripts"/file)
    obj=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def modules():
    planner=module("pilot_planner","plan-contributors-readme.py")
    transport=module("pilot_transport","read-contributors-transport.py")
    p2=module("pilot_refs","preview-contributors-reader-p2.py")
    fixed=module("relationships_fixed_transport","read-relationships-contributors-transport.py")
    open_scope=module("relationships_open_scope","check-relationships-contributors-open-prs.py")
    raw=planner.SOURCE.read_bytes()
    ns=fixed.relationships_pages(planner.load_pure(raw),raw)
    return planner,transport,p2,ns,fixed,open_scope


def known_default(p2,api,scope):
    rows=p2.refs(api,REPO,"main")
    need(len([r for r in rows if r[0]=="refs/heads/main" and r[2]==scope["sha"]])==1,"default_control")
    return rows


def run_plan(planner,transport,p2,ns,fixed,open_scope,scope,binding,exchange,*,synthetic):
    """Same actual planner path through trusted mock or the fixed HTTPS reader."""
    need(type(synthetic) is bool and (isinstance(exchange,transport.HttpsGet) is not synthetic),
         "exchange")
    need(scope["repository"]==REPO and scope["repository_id"]==int(RID)
         and scope["owner_id"]==int(OWNER) and scope["event"]=="workflow_dispatch"
         and scope["sha"]==binding["base"],"pilot_scope")
    api=fixed.reader(transport,ns,scope,exchange,open_scope,synthetic=synthetic)
    api.request("/repos/"+REPO)
    initial=known_default(p2,api,scope)
    used=False
    def check_branch(api,repo,base,sha):
        nonlocal used
        p2.branch_absent(api,repo,base,sha)
        used=True
    rid,base,fork,files=ns["REPOS"][REPO]
    plan,_,_=planner.plan_from_reader(ns,REPO,rid,base,fork,files,api.sha,api,
            evidence="SYNTHETIC_PILOT_ONLY" if synthetic else "LIVE_READ_OBSERVATION",
            provider_calls=not synthetic,check_branch=check_branch,
            relationships_open_scope=open_scope.open_scope_relationships)
    need(initial==known_default(p2,api,scope),"default_drift")
    api.finish()
    changed=plan["status"]=="PROPOSAL_ONLY"
    need(changed==used,"scope_claim")
    # A public repo read proves connectivity, not actual effective token permissions.
    # The real receipt records observation only; independent hosted check is required.
    observation="SYNTHETIC_OBSERVED" if synthetic else "LIVE_OBSERVED_UNVERIFIED_COMPLETENESS"
    receipt={"schema":"contributors-pilot-receipt-v1","repository":REPO,"repository_id":int(RID),
             **binding,"status":plan["status"],"evidence":plan["evidence"],
             "read_count":api.count,"closed_count":plan["closed_count"],
             "eligible_contributors":plan["eligible_contributors"],
             "change_count":len(plan["changes"]),"plan_sha256":plan["plan_sha256"],
             "default_matching_ref":observation,"competing_open_scope":observation if changed else "NOT_RUN",
             "branch_absence":observation if changed else "NOT_RUN","connectivity_only":not changed,
             "actual_provider_calls":not synthetic,"permission_verified":False,"writer_authority":False}
    receipt['receipt_sha256']=receipt_digest(receipt)
    validate_receipt(receipt,binding,synthetic=synthetic)
    return receipt


def receipt_digest(r):
    return hashlib.sha256(json.dumps({k:v for k,v in r.items() if k!='receipt_sha256'},sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def validate_receipt(r,binding,*,synthetic):
    fields={"schema","repository","repository_id","base","central_sha","run_id","attempt","status","evidence",
            "read_count","closed_count","eligible_contributors","change_count","plan_sha256",
            "default_matching_ref","competing_open_scope","branch_absence","connectivity_only",
            "actual_provider_calls","permission_verified","writer_authority","receipt_sha256"}
    need(type(r) is dict and set(r)==fields and r["schema"]=="contributors-pilot-receipt-v1"
         and r["repository"]==REPO and type(r["repository_id"]) is int and r["repository_id"]==int(RID)
         and all(type(r[k]) is type(v) and r[k]==v for k,v in binding.items()),"receipt_identity")
    need(r["status"] in ("NO_CHANGE","PROPOSAL_ONLY")
         and r["evidence"]==("SYNTHETIC_PILOT_ONLY" if synthetic else "LIVE_READ_OBSERVATION")
         and r["actual_provider_calls"] is (not synthetic)
         and r["writer_authority"] is False and r["permission_verified"] is False,"receipt_authority")
    need(type(r["read_count"]) is int and 0<r["read_count"]<=180
         and type(r["closed_count"]) is int and 0<=r["closed_count"]<=2000
         and type(r["eligible_contributors"]) is int and 0<r["eligible_contributors"]<=r["closed_count"]
         and type(r["change_count"]) is int and type(r["plan_sha256"]) is str
         and re.fullmatch(r"[0-9a-f]{64}",r["plan_sha256"]) is not None,"receipt_bounds")
    changed=r["status"]=="PROPOSAL_ONLY"
    obs="SYNTHETIC_OBSERVED" if synthetic else "LIVE_OBSERVED_UNVERIFIED_COMPLETENESS"
    need(r["change_count"]==int(changed) and r["connectivity_only"] is (not changed)
         and r["default_matching_ref"]==obs
         and r["competing_open_scope"]==r["branch_absence"]==(obs if changed else "NOT_RUN"),"receipt_scope")
    need(r["receipt_sha256"]==receipt_digest(r),"receipt_digest")
    return r


def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,"duplicate_json")
        out[k]=v
    return out


def sanitized_child_env(env):
    # All inputs are explicitly known runner metadata. No token, path,
    # SSLKEYLOGFILE, third-party configuration, or other credential inherited.
    context(env)
    out={k:env[k] for k in (*FIXED,*DYNAMIC)}
    if os.name=="nt" and env.get("SystemRoot"):
        out["SystemRoot"]=env["SystemRoot"]
    return out


def supervise(command,env,token,binding,*,synthetic=False,timeout=MAX_TIMEOUT):
    """Known fixed trusted child; stdin token; never log command or child stderr."""
    need(type(timeout) in (float,int) and 0<timeout<=MAX_TIMEOUT,"timeout")
    need(token_envelope(token),"token_size")
    deadline=time.monotonic()+timeout
    proc=None
    stage="CHILD_START"
    try:
        proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL,env=sanitized_child_env(env),shell=False)
        stage="CHILD_DEADLINE"
        left=deadline-time.monotonic()
        need(left>0,"deadline")
        raw,_=proc.communicate(token,timeout=left)
        need(time.monotonic()<=deadline,"deadline")
        stage="CHILD_RESULT"
        need(0<len(raw)<=MAX_RECEIPT,"child_receipt")
        r=json.loads(raw,object_pairs_hook=unique)
        if proc.returncode!=0:
            # Worker exit1 is the only fixed failure protocol. Even a valid
            # diagnostic never permits acceptance of a nonzero child.
            found=worker_stage(r) if proc.returncode==1 else None
            raise DiagnosticHold(found or stage)
        stage="RECEIPT"
        return validate_receipt(r,binding,synthetic=synthetic)
    except DiagnosticHold:
        raise
    except subprocess.TimeoutExpired:
        raise DiagnosticHold("CHILD_DEADLINE") from None
    except (OSError,ValueError,TypeError,OverflowError):
        raise DiagnosticHold(stage) from None
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
                proc.communicate(timeout=KILL_WAIT)
                need(proc.poll() is not None,"termination_unverified")
            except (OSError,ValueError,subprocess.TimeoutExpired):
                raise DiagnosticHold("CHILD_TERMINATION") from None


def main(argv=None,env=None,stream=None):
    argv=sys.argv[1:] if argv is None else argv
    env=os.environ if env is None else env
    stream=sys.stdin.buffer if stream is None else stream
    stage="INVOCATION"
    try:
        need(argv in (["--manual"],["--worker"]),"inactive")
        stage="CONTEXT"
        scope,binding=context(env)
        # Read stdin only after the exact manual context guard.
        stage="TOKEN_FORMAT"
        token=token_from(stream)
        if argv==["--manual"]:
            stage="CHILD_RESULT"
            result=supervise([sys.executable,"-I","-B",str(Path(__file__).resolve()),"--worker"],
                             env,token,binding)
        else:
            stage="WORKER_LOAD"
            planner,transport,p2,ns,fixed,open_scope=modules()
            stage="WORKER_TRANSPORT"
            exchange=fixed.https(transport,token.decode("ascii"),ns,scope)
            stage="WORKER_OBSERVE"
            result=run_plan(planner,transport,p2,ns,fixed,open_scope,scope,binding,exchange,synthetic=False)
        stage="RECEIPT"
        validate_receipt(result,binding,synthetic=False)
        raw=json.dumps(result,sort_keys=True,separators=(",",":"))
        need(len(raw.encode())<=MAX_RECEIPT,"receipt_size")
        print(raw)
        return 0
    except Exception as error:
        # Only the fixed supervisor can propagate a recognized worker stage.
        if argv==["--manual"] and stage=="CHILD_RESULT" and type(error) is DiagnosticHold:
            stage=error.stage
        elif stage=="WORKER_OBSERVE" and type(error) is getattr(fixed,"TerminalPageHold",None):
            stage="WORKER_PAGE_TERMINAL"
        print(json.dumps(hold_receipt(stage),sort_keys=True,separators=(",",":")))
        return 1


if __name__=="__main__":
    sys.exit(main())
