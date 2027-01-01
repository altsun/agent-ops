"""Exact V11 history and V12 read-only fixed-enum ruleset diagnostics."""
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
ACTIVE=".github/workflows/release-ledger-cas-pilot.yml"
WORKFLOW="c2880b2649331c96e332d2efaa28f4a42da98f08ba1c8e1a4e9f2444085438e9"
OLD_ENTRY="57b0dcc25b844502d033d9cd8aa87a4938f15e884ad87863a943bf44a789696a"
NEW_ENTRY="f0cc6dc5a82827226ab79cad681eaccd06667dac8085861ab53829f3c3c80af1"
OLD_CHECK="61b88ce831c72712ea73a49e11c1547eba277db3e20244dd352880888929691c"
NEW_RULES="49ba11420b0557c67963a05bba2adf3af100499f96910d5e71748a8ef4071ed7"
FIXED={
 "diagnostic_precheck.py":"50ae092606147dc886ef192ec1f005e16466788170a31834402ab0a2dde558df",
 "diagnostic_projection.py":"12629e9d80c7b5efec5c5cc885fa036ba997585c6e103f2dba2d55f95db3dc10",
 "expiring_diagnostic_prepare.py":"3640e98294e935209666b61207f7a38415b9c637f3bc63612248011955525409",
 "check-expiring-diagnostic-prepare.py":"aebb80f7fcdb652df72092fddc0965fcaf1229d6803f2807561af5bb8ee91a19",
 "check-v10-registration.py":"41ef17deec18fbb0c44ac1548fb2bc5faefc2d1e61e2a2c60739061a0ab7f070",
 "check-v11-registration.py":OLD_CHECK, "diagnostic_native_entry.py.v11-frozen":OLD_ENTRY,
 "diagnostic_native_entry.py":NEW_ENTRY,"ruleset_diagnostic.py":NEW_RULES,
}

def need(ok,label):
    if not ok:raise ValueError(label)

def raw(path):
    data=path.read_bytes().replace(b"\r\n",b"\n")
    need(b"\r" not in data,"canonical LF")
    return data

def pin(name,want):
    data=raw(HERE/name)
    need(hashlib.sha256(data).hexdigest()==want,"exact source pin "+name)
    return data

def load(name,file):
    spec=importlib.util.spec_from_file_location(name,HERE/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

# Independently literal source pins before importing current/historical code.
for name,want in FIXED.items():pin(name,want)
need(hashlib.sha256(raw(ROOT/ACTIVE)).hexdigest()==WORKFLOW,"unchanged V11 workflow")
prior=load("historical_v10","check-v10-registration.py")
for name,want in {**prior.HISTORICAL,**prior.V10}.items():pin(name,want)

def reconstruct(mode):
    """Exact historical V11; literal one-pin substitution for current V12."""
    need(mode in ("historical-v10","historical-v11","current-v12"),"mode")
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);folder=root/"verification/github-releases/upload-only-preview/native-ledger-pilot"
        folder.mkdir(parents=True)
        for name,want in {**prior.HISTORICAL,**prior.V10,**FIXED}.items():
            if name not in ("diagnostic_native_entry.py","check-v11-registration.py"):
                (folder/name).write_bytes(pin(name,want))
        checker=pin("check-v11-registration.py",OLD_CHECK)
        if mode=="current-v12":
            need(checker.count(OLD_ENTRY.encode())==1,"literal pin substitution anchor")
            checker=checker.replace(OLD_ENTRY.encode(),NEW_ENTRY.encode(),1)
            (folder/"diagnostic_native_entry.py").write_bytes(pin("diagnostic_native_entry.py",NEW_ENTRY))
        else:
            (folder/"diagnostic_native_entry.py").write_bytes(pin("diagnostic_native_entry.py.v11-frozen",OLD_ENTRY))
        (folder/"check-v11-registration.py").write_bytes(checker)
        p=root/ACTIVE;p.parent.mkdir(parents=True);p.write_bytes(raw(ROOT/ACTIVE))
        args=[sys.executable,"-I","-B"]
        if sys.flags.optimize:args.append("-O")
        args.append(str(folder/"check-v11-registration.py"))
        if mode=="historical-v10":args.append("--historical-v10")
        result=subprocess.run(args,cwd=root,capture_output=True,timeout=300)
        need(result.returncode==0 and not result.stderr,"exact historical/current gate proof failed")
        return json.loads(result.stdout)

sys.path.insert(0,str(HERE))
import diagnostic_native_entry as entry
import diagnostic_precheck as pre
import ruleset_diagnostic as diag
old=load("original_native_fixture","check-expiring-native.py")
Fixture=old.Fixture

def encode(obj):
    return base64.b64encode(pre.canonical(obj)).decode("ascii")

def fixture(root):
    q=Fixture(root);q.svc.wf=raw(ROOT/ACTIVE);q.svc.s["workflow_blob"]=WORKFLOW
    e={k:q.env[k] for k in entry.CONTEXT if k in q.env and not k.startswith("LEDGER_")}
    s=dict(pre.SCOPE,workflow_sha=q.svc.s["workflow_sha"],workflow_blob=WORKFLOW,
           issued_at=112,expires_at=182,allow_hidden_bypass_probe=True)
    o={k:s[k] for k in pre.SHARED};o.update({k:True for k in pre.FLAGS})
    o.update(checked_at=117,evidence_sha256="8"*64)
    s["operator_sha256"]=hashlib.sha256(pre.canonical(o)).hexdigest()
    e["LEDGER_DIAGNOSTIC_SETUP_B64"]=encode({"kind":pre.KIND,"setup":s,"operator":o})
    e["LEDGER_DIAGNOSTIC_PREFLIGHT_B64"]=encode(pre.decide(e,122))
    e["GITHUB_TOKEN"]="synthetic-token"
    return q,e

def invoke(q,e,fn=entry.execute,clock=122):
    def adapter(phase,env,**kw):
        return fn(env,read_connection=kw["read_connection"],clock=kw["clock"])
    return q.invoke("prepare",e,clock,adapter)

def hold(reason):
    return {"result":"HOLD","write_authority":False,
            "stage":"prepare-snapshot","route":"ruleset","reason":reason}

def response_mutation(q,mutate):
    original=q.svc.response
    def response(method,path,body):
        data=original(method,path,body)
        if path.endswith("/rulesets/31013176"):
            return mutate(data)
        return data
    q.svc.response=response

def old_entry():
    ns={"__name__":"historical_entry_inert","__file__":str(HERE/"diagnostic_native_entry.py")}
    exec(compile(pin("diagnostic_native_entry.py.v11-frozen",OLD_ENTRY),"historical entry","exec"),ns)
    return ns["execute"]

def controls():
    # Literal expected codes are independently specified, not from classifier.
    cases=(
        ("null",lambda r:None,"ruleset-shape"),
        ("list",lambda r:[],"ruleset-shape"),
        ("id",lambda r:dict(r,id=0),"ruleset-id"),
        ("source",lambda r:dict(r,source="fictional/repo"),"ruleset-source"),
        ("source-type",lambda r:dict(r,source_type=None),"ruleset-source-type"),
        ("target",lambda r:dict(r,target="tag"),"ruleset-target"),
        ("enforcement",lambda r:dict(r,enforcement="disabled"),"ruleset-enforcement"),
        ("conditions",lambda r:dict(r,conditions={}),"ruleset-conditions"),
        ("rules-null",lambda r:dict(r,rules=None),"ruleset-rules-shape"),
        ("rules-row-null",lambda r:dict(r,rules=[None]+r["rules"][1:]),"ruleset-rules-shape"),
        ("rules-count",lambda r:dict(r,rules=r["rules"][:-1]),"ruleset-rules-count"),
        ("rules-type",lambda r:dict(r,rules=[dict(r["rules"][0],type=["fictional"])]+r["rules"][1:]),"ruleset-rule-types"),
        ("rules-duplicate",lambda r:dict(r,rules=[r["rules"][1]]+r["rules"][1:]),"ruleset-rule-types"),
        ("parameters",lambda r:dict(r,rules=[dict(r["rules"][0],parameters={"invalid":True})]+r["rules"][1:]),"ruleset-rule-parameters"),
        ("name-format",lambda r:dict(r,name=""),"ruleset-name-format"),
        ("created-invalid",lambda r:dict(r,created_at="2027-02-30T02:51:55.327Z"),"ruleset-created-at-invalid"),
        ("updated-invalid",lambda r:dict(r,updated_at="2027-01-01T02:51:55.357-00:00"),"ruleset-updated-at-invalid"),
        ("updated-utc",lambda r:dict(r,updated_at="2027-01-01T02:51:55.357Z"),"ruleset-updated-at-equivalent-instant"),
        ("updated-offset-fraction",lambda r:dict(r,updated_at="2026-12-31T21:51:55.357000000-05:00"),"ruleset-updated-at-equivalent-instant"),
        ("updated-nanosecond-drift",lambda r:dict(r,updated_at="2027-01-01T02:51:55.357000001Z"),"ruleset-updated-at-different-instant"),
        ("updated-second-drift",lambda r:dict(r,updated_at="2027-01-01T02:51:54.357Z"),"ruleset-updated-at-different-instant"),
        ("name-drift",lambda r:dict(r,name="fictional label"),"ruleset-name-mismatch"),
        ("created-utc",lambda r:dict(r,created_at="2027-01-01T02:51:55.327Z"),"ruleset-created-at-equivalent-instant"),
        ("created-nanosecond-drift",lambda r:dict(r,created_at="2027-01-01T02:51:55.327000001Z"),"ruleset-created-at-different-instant"),
    )
    positives=negatives=mutants=0
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));result=invoke(q,e)
        need(result=={"result":"DIAGNOSTIC_READ_ONLY","write_authority":False,"stage":"complete","route":"none","reason":"none"}
             and len(q.read_requests)==18 and not q.write_requests,"exact positive")
        positives+=1
    for label,mutate,want in cases:
        # Both old and new use same authoritative exact rules gate. No
        # changed acceptance even for equivalent UTC instant.
        with tempfile.TemporaryDirectory() as td:
            q,e=fixture(Path(td));response_mutation(q,mutate)
            observed=invoke(q,e)
            need(observed==hold(want) and len(q.read_requests)==7 and not q.write_requests,"actual subfield "+label+":"+str(observed))
        with tempfile.TemporaryDirectory() as td:
            q,e=fixture(Path(td));response_mutation(q,mutate)
            old_result=invoke(q,e,old_entry())
            need(old_result["result"]=="HOLD" and old_result["write_authority"] is False
                 and len(q.read_requests)==7 and not q.write_requests,"historical gate unchanged "+label)
        negatives+=1
    # Transport error cannot be interpreted as metadata, and a clock
    # failure on ruleset response stays a clock error, not a subfield.
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td))
        def fail(r):raise ValueError("ghp_SYNTHETIC_PRIVATE_NOT_REAL")
        response_mutation(q,fail)
        result=invoke(q,e)
        need(result==hold("provider-read-unverified") and len(q.read_requests)==7 and not q.write_requests,"provider failure")
        negatives+=1
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));now=[122]
        def expire(r):now[0]=182;return dict(r,updated_at="2027-01-01T02:51:55.357Z")
        response_mutation(q,expire)
        result=invoke(q,e,clock=lambda:now[0])
        need(result=={"result":"HOLD","write_authority":False,"stage":"clock","route":"ruleset","reason":"invocation-clock"}
             and len(q.read_requests)==7 and not q.write_requests,"clock precedence")
        negatives+=1
    # Literal independent exact instant checks, including nanoseconds and
    # offset crossing a date boundary. No timestamp output.
    for a,b,want in (
        ("2027-01-01T09:51:55.357+07:00","2027-01-01T02:51:55.357Z",True),
        ("2027-01-01T09:51:55.357+07:00","2026-12-31T21:51:55.357000000-05:00",True),
        ("2027-01-01T09:51:55.357+07:00","2027-01-01T02:51:55.357000001Z",False),
        ("2027-01-01T09:51:55.357+07:00","2027-01-01T02:51:55.357000000+01:00",False),
    ):
        need((diag.instant(a)==diag.instant(b)) is want,"literal timestamp oracle")
        positives+=int(want);negatives+=int(not want)
    # Actual source omissions: disable subfield wrapper, ignore offset,
    # discard sub-microsecond difference, or remove final enum check.
    source=raw(HERE/"ruleset_diagnostic.py").decode()
    def mutation(before,after):
        need(source.count(before)==1,"actual mutant anchor")
        ns={"__name__":"inert_ruleset_mutant"}
        exec(compile(source.replace(before,after),"inert ruleset mutant","exec"),ns)
        return ns
    a="2027-01-01T09:51:55.357+07:00";b="2027-01-01T02:51:55.357Z"
    m=mutation('seconds=seconds-offset if zone[0]=="+" else seconds+offset',"seconds=seconds")
    need(diag.instant(a)==diag.instant(b) and m["instant"](a)!=m["instant"](b),"offset omission")
    mutants+=1
    m=mutation('int((m.group(7) or "").ljust(9,"0"))','int((m.group(7) or "").ljust(9,"0")[:6])')
    drift="2027-01-01T02:51:55.357000001Z"
    need(diag.instant(a)!=diag.instant(drift) and m["instant"](a)==m["instant"](drift),"precision omission")
    mutants+=1
    m=mutation('type(error.code) is str and error.code in CODES','True')
    arbitrary="ghp_SYNTHETIC_ONLY"
    e=diag.RulesetFieldDiagnostic("ruleset-id");e.code=arbitrary
    z=m["RulesetFieldDiagnostic"]("ruleset-id");z.code=arbitrary
    need(diag.receipt(e,"prepare-snapshot","ruleset")==hold("ruleset-observable-unknown")
         and m["receipt"](z,"prepare-snapshot","ruleset")==hold(arbitrary),"closed enum omission")
    mutants+=1
    text=raw(HERE/"diagnostic_native_entry.py").decode()
    anchor="ruleset_diag.read_rules(reader,s)";need(text.count(anchor)==1,"wrapper mutation anchor")
    ns={"__name__":"inert_entry_mutant","__file__":str(HERE/"diagnostic_native_entry.py")}
    exec(compile(text.replace(anchor,"b.read_rules(reader,s)"),"inert entry mutant","exec"),ns)
    with tempfile.TemporaryDirectory() as td:
        q,e=fixture(Path(td));response_mutation(q,lambda r:dict(r,updated_at="2027-01-01T02:51:55.357Z"))
        need(invoke(q,e,ns["execute"])==hold("ruleset-observable") and not q.write_requests,"wrapper omission retains HOLD but loses fact")
    mutants+=1
    return {"positive":positives,"negative":negatives,"mutants":mutants,"FP":0,"FN":0,
            "writer_calls":0,"actual_hosted":False,"write_authority":False}

if __name__=="__main__":
    argv=sys.argv[1:]
    if argv==["--historical-v10"]:
        print(json.dumps(reconstruct("historical-v10"),sort_keys=True))
    elif argv==["--historical-v11"]:
        print(json.dumps(reconstruct("historical-v11"),sort_keys=True))
    elif argv==["--current-v12"]:
        print(json.dumps(reconstruct("current-v12"),sort_keys=True))
    elif not argv:
        print(json.dumps(controls(),sort_keys=True))
    else:
        raise SystemExit(2)
