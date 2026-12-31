"""Independent manual reader scope, real child and synthetic planner controls."""
import contextlib
import copy
import importlib.util
import io
import json
from itertools import product
from pathlib import Path
import sys
import time
import types
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
q=module("p3",ROOT/"scripts/run-contributors-reader-pilot.py")
p=module("p2test",ROOT/"verification/contributors-reader-p2/check.py")
t=p.t
f=p.f
ns=p.ns
TOKEN=b"ghs_fixture_only_synthetic_0000"
REPO="altsun/dependency-updater"
ENV={"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_EVENT_NAME":"workflow_dispatch",
    "GITHUB_REPOSITORY":REPO,"GITHUB_REPOSITORY_ID":"1385635242","GITHUB_REPOSITORY_OWNER":"altsun",
    "GITHUB_REPOSITORY_OWNER_ID":"23631165","GITHUB_ACTOR":"altsun","GITHUB_ACTOR_ID":"23631165",
    "GITHUB_TRIGGERING_ACTOR":"altsun","GITHUB_REF":"refs/heads/main","GITHUB_REF_TYPE":"branch",
    "GITHUB_WORKFLOW_REF":REPO+"/.github/workflows/contributors-reader-pilot.yml@refs/heads/main",
    "GITHUB_RUN_ATTEMPT":"1","GITHUB_SERVER_URL":"https://github.com","GITHUB_API_URL":"https://api.github.com",
    "PILOT_CONFIRM":"approved-one-read-only-observation","GITHUB_SHA":"a"*40,"GITHUB_WORKFLOW_SHA":"a"*40,
    "GITHUB_RUN_ID":"123456789","PILOT_CENTRAL_SHA":"b"*40}

def need(ok,msg):
    if not ok:raise RuntimeError(msg)

def held(fn):
    try:fn()
    except (q.Hold,p.p.Hold,t.t.Hold,f.m.Hold):return True
    return False

def fixture(**kwargs):
    old,ex,orig,want=p.fixture(REPO,**kwargs)
    meta=copy.deepcopy(ex.entries[0]);base=copy.deepcopy(ex.entries[1])
    known=p.matching(REPO,"main",[p.row(REPO,"main","a"*40,"main_node")])
    ex.entries=[meta,copy.deepcopy(known)]+ex.entries+[copy.deepcopy(known),copy.deepcopy(meta),base]
    return ex,want

def run(mod,ex):
    scope,binding=mod.context(ENV)
    return mod.run_plan(f.m,t.t,p.p,ns,scope,binding,ex,synthetic=True)

def main():
    worlds=fp=fn=admitted=0
    fields=(("GITHUB_REPOSITORY","altsun/forklens"),("GITHUB_REPOSITORY_OWNER_ID","1"),
            ("GITHUB_ACTOR_ID","1"),("GITHUB_EVENT_NAME","schedule"),("GITHUB_REF","refs/heads/other"),
            ("GITHUB_RUN_ATTEMPT","2"),("PILOT_CONFIRM","no"))
    for bits in product((False,True),repeat=7):
        env=dict(ENV)
        for bit,(key,value) in zip(bits,fields):
            if bit:env[key]=value
        expected=not any(bits)
        got=not held(lambda:q.context(env))
        fp+=int(got and not expected);fn+=int(expected and not got);admitted+=int(got);worlds+=1
    need(worlds==128 and admitted==1 and fp==fn==0,"manual context truth table")
    negative=0
    def reject(fn):
        nonlocal negative
        need(held(fn),"negative admitted");negative+=1
    for key,value in (("GITHUB_ACTIONS","false"),("RUNNER_ENVIRONMENT","self-hosted"),
                      ("GITHUB_REPOSITORY_ID","1"),("GITHUB_REPOSITORY_OWNER","other"),
                      ("GITHUB_ACTOR","other"),("GITHUB_TRIGGERING_ACTOR","other"),
                      ("GITHUB_REF_TYPE","tag"),("GITHUB_WORKFLOW_REF","other"),("GITHUB_WORKFLOW_SHA","c"*40),
                      ("GITHUB_SHA","a"*39),("PILOT_CENTRAL_SHA","__REVIEWED_CENTRAL_COMMIT_SHA__"),
                      ("GITHUB_RUN_ID","0"),("GITHUB_API_URL","https://evil.invalid"),
                      ("RUNNER_DEBUG","1"),("ACTIONS_STEP_DEBUG","1"),("ACTIONS_RUNNER_DEBUG","1")):
        reject(lambda:q.context({**ENV,key:value}))
    class NeverRead:
        def read(self,*args):raise RuntimeError("unexpected stdin read")
    for args,env in (([],ENV),(["--manual"],{**ENV,"PILOT_CONFIRM":"no"}),(["--worker"],{**ENV,"GITHUB_ACTOR_ID":"1"})):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            need(q.main(args,env,NeverRead())==1,"inactive")
        expected={**q.HOLD,"diagnostic_schema":"contributors-pilot-hold-v1",
                  "failure_stage":"INVOCATION" if not args else "CONTEXT"}
        need(json.loads(out.getvalue())==expected,"sanitized inactive")
    for data in (b"",b"bad token",b"a"*4097,TOKEN+b"\n",TOKEN+b"\0"):
        reject(lambda:q.token_from(io.BytesIO(data)))
    need(q.token_from(io.BytesIO(TOKEN))==TOKEN,"synthetic token positive")
    sc,bind=q.context(ENV)
    child_env=q.sanitized_child_env({**ENV,"PILOT_READ_TOKEN":"synthetic_private","SSLKEYLOGFILE":"synthetic_path","OTHER_SECRET":"synthetic_private"})
    need(set(child_env)==set(ENV),"clean child environment")

    plan_worlds=0
    for existing,ack,crlf,multi in product((False,True),repeat=4):
        ex,want=fixture(existing_text=existing,ack=ack,crlf=crlf,multipage=multi)
        r=run(q,ex)
        need(r["status"]==("NO_CHANGE" if existing else "PROPOSAL_ONLY") and r["change_count"]==int(not existing)
             and r["branch_absence"]==r["competing_open_scope"]==("NOT_RUN" if existing else "SYNTHETIC_OBSERVED")
             and r["connectivity_only"] is existing and r["permission_verified"] is False and r["writer_authority"] is False
             and r["actual_provider_calls"] is False,"literal scope")
        need(len(ex.calls)==len(ex.entries)==r["read_count"],"complete read scope")
        need(sum("/git/matching-refs/heads/main" in x for x in ex.calls)==(2 if existing else 4)
             and sum("/git/matching-refs/heads/"+p.TARGET in x for x in ex.calls)==(0 if existing else 2),"no-change branch non-vacuity")
        need("FixtureAlice" not in json.dumps(r) and "Historical untouched text" not in json.dumps(r),"privacy")
        plan_worlds+=1
    ex,_=fixture(existing_text=True);r=run(q,ex)
    # Reconstruct independent receipt digest from literal canonical bytes.
    import hashlib
    expected=hashlib.sha256(json.dumps({k:v for k,v in r.items() if k!="receipt_sha256"},sort_keys=True,separators=(",",":")).encode()).hexdigest()
    need(r["receipt_sha256"]==expected,"digest")
    for key,value in (("base","c"*40),("central_sha","c"*40),("run_id","99"),("attempt",True),
                      ("repository_id",1385635242.0),("writer_authority",True),("permission_verified",True),
                      ("actual_provider_calls",True),("branch_absence","SYNTHETIC_OBSERVED"),
                      ("competing_open_scope","SYNTHETIC_OBSERVED"),("change_count",False),("read_count",181),
                      ("receipt_sha256","0"*64),("status","UNVERIFIED"),("extra","synthetic raw")):
        bad={**r,key:value}
        if key!="receipt_sha256":bad["receipt_sha256"]=q.receipt_digest(bad)
        reject(lambda:q.validate_receipt(bad,bind,synthetic=True))
    reject(lambda:q.validate_receipt(r,bind,synthetic=False))
    ex,_=fixture(existing_text=True);ex.entries[1]["value"]=[]
    reject(lambda:run(q,ex));need(len(ex.calls)==2,"positive control stop")
    ex,_=fixture(existing_text=True);ex.entries[-3]["value"].append(p.row(REPO,"main-next","d"*40,"extra_node"))
    reject(lambda:run(q,ex))
    ex,_=fixture(existing_text=False)
    at=next(i for i,x in enumerate(ex.entries) if x["route"].endswith("/git/matching-refs/heads/"+p.TARGET))
    ex.entries[at]["status"]=404
    reject(lambda:run(q,ex))
    # Real subprocess, test-only trusted code and stdin token; never invoke live worker.
    def child(payload,delay=0):
        code=("import sys,os,time; data=sys.stdin.buffer.read(); "
              "assert data.startswith(b'ghs_fixture'); "
              "assert 'PILOT_READ_TOKEN' not in os.environ and 'SSLKEYLOGFILE' not in os.environ; "
              "time.sleep("+str(delay)+"); sys.stdout.write("+repr(payload)+")")
        return [sys.executable,"-I","-B","-c",code]
    text=json.dumps(r)
    need(q.supervise(child(text),{**ENV,"PILOT_READ_TOKEN":"synthetic_private","SSLKEYLOGFILE":"synthetic_path"},TOKEN,bind,
                     synthetic=True,timeout=5.0)==r,"actual supervised child")
    for bad in (text+text,"x"*3000,text.replace('"status": "NO_CHANGE"','"status":"NO_CHANGE","status":"NO_CHANGE"'),json.dumps(dict(r,raw="synthetic_private"))):
        reject(lambda:q.supervise(child(bad),ENV,TOKEN,bind,synthetic=True,timeout=5.0))
    start=time.monotonic();reject(lambda:q.supervise(child(text,delay=30),ENV,TOKEN,bind,synthetic=True,timeout=0.5))
    need(time.monotonic()-start<5.0,"actual blocked child timeout and kill")
    # Exercise actual parent entry with no provider: substitute only the child
    # seam, assert exact interpreter/script argv and private stdin credential.
    def fake_supervise(command,env,token,binding):
        need(command[-1]=="--worker" and TOKEN.decode() not in json.dumps(command)
             and token==TOKEN and binding==bind,"parent private stdin")
        return r
    with patch.object(q,"supervise",fake_supervise),contextlib.redirect_stdout(io.StringIO()) as out:
        need(q.main(["--manual"],ENV,io.BytesIO(TOKEN))==1,"synthetic cannot certify live")
    need(json.loads(out.getvalue())=={**q.HOLD,"diagnostic_schema":"contributors-pilot-hold-v1",
         "failure_stage":"RECEIPT"} and TOKEN.decode() not in out.getvalue(),"entry privacy")
    # Artificial live-shaped receipt validates the parent boundary only;
    # never observed, persisted or presented as actual execution.
    artificial={**r,"evidence":"LIVE_READ_OBSERVATION","actual_provider_calls":True,
                "default_matching_ref":"LIVE_OBSERVED_UNVERIFIED_COMPLETENESS"}
    artificial["receipt_sha256"]=q.receipt_digest(artificial)
    with patch.object(q,"supervise",return_value=artificial),contextlib.redirect_stdout(io.StringIO()) as out:
        need(q.main(["--manual"],ENV,io.BytesIO(TOKEN))==0,"manual entry shape")
    need(json.loads(out.getvalue())==artificial and TOKEN.decode() not in out.getvalue(),"mock entry shape")
    # Actual source mutation controls: independently selected denied witnesses.
    source=(ROOT/"scripts/run-contributors-reader-pilot.py").read_text(encoding="utf-8")
    mutations=[
        ('need(all(env.get(k)==v for k,v in FIXED.items()),"context")','pass',"context"),
        ('and env.get("GITHUB_WORKFLOW_SHA")==sha','and True',"revision"),
        ('need(initial==known_default(p2,api,scope),"default_drift")','known_default(p2,api,scope)',"drift"),
        ('need(r["receipt_sha256"]==receipt_digest(r),"receipt_digest")','pass',"digest"),
        ('and r["competing_open_scope"]==r["branch_absence"]==(obs if changed else "NOT_RUN")','and True',"coverage"),
        ('out={k:env[k] for k in (*FIXED,*DYNAMIC)}','out=dict(env)',"environment")]
    killed=0
    for old,new,case in mutations:
        need(source.count(old)==1,"mutation anchor")
        mod=types.ModuleType("mutant");mod.__file__=str(ROOT/"scripts/run-contributors-reader-pilot.py");exec(compile(source.replace(old,new),"<mutant>","exec"),mod.__dict__)
        if case=="context":mod.context({**ENV,"GITHUB_ACTOR_ID":"1"})
        elif case=="revision":mod.context({**ENV,"GITHUB_WORKFLOW_SHA":"c"*40})
        elif case=="drift":
            ex,_=fixture(existing_text=True);ex.entries[-3]["value"].append(p.row(REPO,"main-next","d"*40,"extra_node"))
            need(run(mod,ex)["status"]=="NO_CHANGE","drift mutant")
        elif case=="digest":mod.validate_receipt({**r,"receipt_sha256":"0"*64},bind,synthetic=True)
        elif case=="coverage":
            bad={**r,"branch_absence":"SYNTHETIC_OBSERVED","competing_open_scope":"SYNTHETIC_OBSERVED"}
            bad["receipt_sha256"]=q.receipt_digest(bad);mod.validate_receipt(bad,bind,synthetic=True)
        else:need("OTHER_SECRET" in mod.sanitized_child_env({**ENV,"OTHER_SECRET":"synthetic_private"}),"env mutant")
        killed+=1
    # Dormant artifact structural invariants with already-installed PyYAML
    # BaseLoader (avoid YAML 1.1 coercion of "on"). Duplicate keys refuse.
    import yaml
    class Strict(yaml.BaseLoader):
        pass
    def mapping(loader,node):
        result={}
        for key_node,value_node in node.value:
            key=loader.construct_object(key_node)
            need(key not in result,"duplicate workflow key")
            result[key]=loader.construct_object(value_node)
        return result
    Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,mapping)
    def workflow_shape(raw):
        doc=yaml.load(raw,Loader=Strict)
        need(set(doc)=={"name","on","permissions","concurrency","jobs"}
             and set(doc["on"])=={"workflow_dispatch"} and doc["permissions"]=={"contents":"read","pull-requests":"read"}
             and doc["concurrency"]=={"group":"contributors-reader-pilot-single-repo","cancel-in-progress":"false"}
             and set(doc["jobs"])=={"observe"},"manual read-only workflow")
        need(doc["name"]=="contributors-reader-pilot"
             and doc["on"]=={"workflow_dispatch":{"inputs":{"confirm":{
                 "description":"Owner-approved one read-only observation; no writer.",
                 "required":"true","type":"string"}}}},"manual dispatch parameters")
        job=doc["jobs"]["observe"]
        expected_if=("github.repository == 'altsun/dependency-updater' && "
                     "github.repository_id == 1385635242 && "
                     "github.repository_owner_id == 23631165 && "
                     "github.actor == 'altsun' && github.triggering_actor == 'altsun' && "
                     "github.ref == 'refs/heads/main' && github.run_attempt == 1 && "
                     "inputs.confirm == 'approved-one-read-only-observation'")
        need(set(job)=={"if","runs-on","timeout-minutes","steps"} and job["runs-on"]=="ubuntu-latest"
             and job["if"]==expected_if and job["timeout-minutes"]=="3"
             and len(job["steps"])==3,"bounded exact owner admission")
        checkout,pre,observe=job["steps"]
        need(set(checkout)=={"name","uses","with"} and checkout["uses"]=="actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
             and checkout["with"]=={"repository":"altsun/agent-ops","ref":"__REVIEWED_CENTRAL_COMMIT_SHA__",
              "path":"pilot-source","persist-credentials":"false","fetch-depth":"1"},"immutable checkout")
        # Independently specified closed command grammar: exact literal
        # sequence, not a substring detector or digest of the input artifact.
        # No extra statements, substitutions, redirects, argv token or logs.
        debug='test -z "${RUNNER_DEBUG:-}${ACTIONS_STEP_DEBUG:-}${ACTIONS_RUNNER_DEBUG:-}"'
        pin='test "$(git -C pilot-source rev-parse HEAD)" = "__REVIEWED_CENTRAL_COMMIT_SHA__"'
        clean='test "$(git -C pilot-source status --porcelain)" = ""'
        expected_pre=["set -euo pipefail",debug,pin,clean]
        env_pairs=(
            ("GITHUB_ACTIONS","RUNNER_ENVIRONMENT"),
            ("GITHUB_EVENT_NAME","GITHUB_REPOSITORY"),
            ("GITHUB_REPOSITORY_ID","GITHUB_REPOSITORY_OWNER"),
            ("GITHUB_REPOSITORY_OWNER_ID","GITHUB_ACTOR"),
            ("GITHUB_ACTOR_ID","GITHUB_TRIGGERING_ACTOR"),
            ("GITHUB_REF","GITHUB_REF_TYPE","GITHUB_WORKFLOW_REF"),
            ("GITHUB_RUN_ATTEMPT","GITHUB_SERVER_URL"),
            ("GITHUB_API_URL","GITHUB_SHA","GITHUB_WORKFLOW_SHA"),
            ("GITHUB_RUN_ID","PILOT_CONFIRM"),
        )
        continuation=" "+chr(92)
        expected_observe=["set -euo pipefail","set +x",debug,pin,clean,
                "printf '%s' \"$PILOT_READ_TOKEN\" | env -i"+continuation]
        expected_observe.extend("  "+" ".join(k+'="$'+k+'"' for k in keys)+continuation for keys in env_pairs)
        expected_observe.extend(['  PILOT_CENTRAL_SHA="__REVIEWED_CENTRAL_COMMIT_SHA__"'+continuation,
             "  /usr/bin/python3 -I -B pilot-source/scripts/run-contributors-reader-pilot.py --manual"])
        need(set(pre)=={"name","shell","run"} and pre["shell"]=="bash"
             and pre["run"]=="\n".join(expected_pre)+"\n","exact preflight commands")
        need(set(observe)=={"name","shell","env","run"} and observe["shell"]=="bash"
             and observe["env"]=={"PILOT_READ_TOKEN":"${{ github.token }}","PILOT_CONFIRM":"${{ inputs.confirm }}"}
             and observe["run"]=="\n".join(expected_observe)+"\n","exact token and forwarding commands")
    # Full hosted schema/activation remains separate future review.
    workflow=(ROOT/"verification/contributors-reader-pilot/manual-workflow.yml.example").read_text()
    need("workflow_dispatch:" in workflow and "schedule:" not in workflow and "pull_request_target:" not in workflow
         and "contents: read" in workflow and "pull-requests: read" in workflow and ": write" not in workflow
         and "persist-credentials: false" in workflow and "__REVIEWED_CENTRAL_COMMIT_SHA__" in workflow
         and "timeout-minutes: 3" in workflow and "env -i" in workflow and "upload-artifact" not in workflow,"dormant workflow")
    workflow_shape(workflow)
    workflow_mutants=0
    for old,new in (("contents: read","contents: write"),
                    ("persist-credentials: false","persist-credentials: true"),
                    ("workflow_dispatch:","schedule:"),
                    ("timeout-minutes: 3","timeout-minutes: 30"),
                    ("contents: read","contents: read\n  contents: write"),
                    ("      github.actor == 'altsun' &&\n",""),
                    ('          set +x\n','          set +x\n          echo "$PILOT_READ_TOKEN"\n'),
                    ('          test "$(git -C pilot-source rev-parse HEAD)" = "__REVIEWED_CENTRAL_COMMIT_SHA__"\n',""),
                    ('          test "$(git -C pilot-source status --porcelain)" = ""\n',""),
                    ('          test -z "${RUNNER_DEBUG:-}${ACTIONS_STEP_DEBUG:-}${ACTIONS_RUNNER_DEBUG:-}"\n',""),
                    ('      inputs.confirm == \'approved-one-read-only-observation\'','      true'),
                    ('      github.ref == \'refs/heads/main\' &&\n',""),
                    ('GITHUB_REPOSITORY_ID="$GITHUB_REPOSITORY_ID"','GITHUB_REPOSITORY_ID="$GITHUB_REPOSITORY_OWNER_ID"'),
                    (' --manual\n',' --manual "$PILOT_READ_TOKEN"\n')):
        need(workflow.count(old) in (1,2),"workflow mutant anchor")
        try:workflow_shape(workflow.replace(old,new))
        except (RuntimeError,yaml.YAMLError):workflow_mutants+=1
        else:raise RuntimeError("workflow mutant admitted")
    print(json.dumps(dict(context_worlds=worlds,context_admitted=admitted,FP=fp,FN=fn,plan_worlds=plan_worlds,
           negative_controls=negative,mutants_killed=killed,survivors=0,actual_child_positive=1,
           actual_child_timeout_killed=1,actual_provider_calls=0,workflow_mutants_killed=workflow_mutants),sort_keys=True))

if __name__=="__main__":main()
