"""V13 exact single-field semantic compatibility and historical proof."""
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
V11_ENTRY="57b0dcc25b844502d033d9cd8aa87a4938f15e884ad87863a943bf44a789696a"
V12_ENTRY="f0cc6dc5a82827226ab79cad681eaccd06667dac8085861ab53829f3c3c80af1"
V13_ENTRY="871b9e3cc31e7a01efb6ec2fb02432a94bcf261f6903582f9104f61d3f900329"
FIXED={
 "diagnostic_precheck.py":"50ae092606147dc886ef192ec1f005e16466788170a31834402ab0a2dde558df",
 "diagnostic_projection.py":"12629e9d80c7b5efec5c5cc885fa036ba997585c6e103f2dba2d55f95db3dc10",
 "expiring_diagnostic_prepare.py":"3640e98294e935209666b61207f7a38415b9c637f3bc63612248011955525409",
 "check-expiring-diagnostic-prepare.py":"aebb80f7fcdb652df72092fddc0965fcaf1229d6803f2807561af5bb8ee91a19",
 "check-v10-registration.py":"41ef17deec18fbb0c44ac1548fb2bc5faefc2d1e61e2a2c60739061a0ab7f070",
 "check-v11-registration.py":"61b88ce831c72712ea73a49e11c1547eba277db3e20244dd352880888929691c",
 "check-v12-ruleset-diagnostic.py":"d50ad2a745158df588d66cbf1596865e2bedbb9e4a5e615f5faad3046147bb5f",
 "diagnostic_native_entry.py.v11-frozen":V11_ENTRY,
 "diagnostic_native_entry.py.v12-frozen":V12_ENTRY,
 "diagnostic_native_entry.py":V13_ENTRY,
 "ruleset_diagnostic.py":"49ba11420b0557c67963a05bba2adf3af100499f96910d5e71748a8ef4071ed7",
 "ruleset_semantic.py":"b05dad88b9d9f2281c32a89751c3e0be6e08502b37d224a35d876b3096515062",
}
def need(ok,label):
    if not ok:raise ValueError(label)
def raw(path):
    data=path.read_bytes().replace(b"\r\n",b"\n")
    need(b"\r" not in data,"canonical LF");return data
def pin(name,want):
    data=raw(HERE/name);need(hashlib.sha256(data).hexdigest()==want,"exact source pin "+name);return data
def load(name,file):
    spec=importlib.util.spec_from_file_location(name,HERE/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
for name,want in FIXED.items():pin(name,want)
need(hashlib.sha256(raw(ROOT/ACTIVE)).hexdigest()==WORKFLOW,"unchanged workflow")
prior=load("historical_v10","check-v10-registration.py")
for name,want in {**prior.HISTORICAL,**prior.V10}.items():pin(name,want)

def historical(mode):
    need(mode in ("historical-v10","historical-v11","historical-v12","current-v13"),"mode")
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);folder=root/"verification/github-releases/upload-only-preview/native-ledger-pilot";folder.mkdir(parents=True)
        for name,want in {**prior.HISTORICAL,**prior.V10,**FIXED}.items():
            if name not in ("diagnostic_native_entry.py","check-v11-registration.py"):
                (folder/name).write_bytes(pin(name,want))
        if mode=="current-v13":
            checker=pin("check-v11-registration.py",FIXED["check-v11-registration.py"])
            need(checker.count(V11_ENTRY.encode())==1,"literal current source pin anchor")
            (folder/"check-v11-registration.py").write_bytes(checker.replace(V11_ENTRY.encode(),V13_ENTRY.encode(),1))
            (folder/"diagnostic_native_entry.py").write_bytes(pin("diagnostic_native_entry.py",V13_ENTRY))
            cmd="check-v11-registration.py";extra=[]
        else:
            (folder/"check-v11-registration.py").write_bytes(pin("check-v11-registration.py",FIXED["check-v11-registration.py"]))
            (folder/"diagnostic_native_entry.py").write_bytes(pin("diagnostic_native_entry.py.v12-frozen",V12_ENTRY))
            cmd="check-v12-ruleset-diagnostic.py"
            extra=[] if mode=="historical-v12" else ["--"+mode]
        target=root/ACTIVE;target.parent.mkdir(parents=True);target.write_bytes(raw(ROOT/ACTIVE))
        args=[sys.executable,"-I","-B"]
        if sys.flags.optimize:args.append("-O")
        result=subprocess.run(args+[str(folder/cmd)]+extra,cwd=root,capture_output=True,timeout=300)
        need(result.returncode==0 and not result.stderr,"exact historical/current proof")
        return json.loads(result.stdout)

sys.path.insert(0,str(HERE))
import diagnostic_native_entry as entry
import diagnostic_precheck as pre
import ruleset_semantic as sem
import ruleset_diagnostic as diag
old=load("original_native_fixture","check-expiring-native.py")
Fixture=old.Fixture
UTC="2027-01-01T02:51:55.357Z"
OWNER_TIME="2027-01-01T09:51:55.357+07:00"
def encode(obj):return base64.b64encode(pre.canonical(obj)).decode("ascii")
def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")).hexdigest()
def fixture(root,hidden=True):
    q=Fixture(root);q.svc.wf=raw(ROOT/ACTIVE);q.svc.s["workflow_blob"]=WORKFLOW
    e={k:q.env[k] for k in entry.CONTEXT if k in q.env and not k.startswith("LEDGER_")}
    s=dict(pre.SCOPE,workflow_sha=q.svc.s["workflow_sha"],workflow_blob=WORKFLOW,issued_at=112,expires_at=182,allow_hidden_bypass_probe=hidden)
    o={k:s[k] for k in pre.SHARED};o.update({k:True for k in pre.FLAGS});o.update(checked_at=117,evidence_sha256="8"*64)
    s["operator_sha256"]=digest(o)
    e["LEDGER_DIAGNOSTIC_SETUP_B64"]=encode({"kind":pre.KIND,"setup":s,"operator":o})
    e["LEDGER_DIAGNOSTIC_PREFLIGHT_B64"]=encode(pre.decide(e,122));e["GITHUB_TOKEN"]="synthetic-token"
    return q,e,s,o
def invoke(q,e,fn=entry.execute,clock=122):
    def adapter(phase,env,**kw):
        return fn(env,read_connection=kw["read_connection"],clock=kw["clock"])
    return q.invoke("prepare",e,clock,adapter)
def mutate_response(q,mutation):
    original=q.svc.response
    def response(method,path,body):
        data=original(method,path,body)
        return mutation(data) if path.endswith("/rulesets/31013176") else data
    q.svc.response=response
def hold(reason,route="ruleset",stage="prepare-snapshot"):
    return {"result":"HOLD","write_authority":False,"stage":stage,"route":route,"reason":reason}
def old_entry():
    ns={"__name__":"historical_v12_inert","__file__":str(HERE/"diagnostic_native_entry.py")}
    exec(compile(pin("diagnostic_native_entry.py.v12-frozen",V12_ENTRY),"historical V12","exec"),ns)
    return ns["execute"]

def expected_comparison(s,o,updated):
    # Literal independently constructed public projection and owner binding.
    # No expected result derived from semantic implementation.
    common={"id":31013176,"name":"Synthetic ledger CAS pilot 20261231-01",
      "source":"altsun/agent-ops","source_type":"Repository","target":"branch",
      "enforcement":"active","conditions":{"ref_name":{"include":["refs/heads/mana-release-ledger-cas-pilot-20261231-01"],"exclude":[]}},
      "created_at":"2027-01-01T09:51:55.327+07:00",
      "types":["deletion","non_fast_forward","required_linear_history","required_signatures"]}
    owner=digest(dict(common,updated_at=OWNER_TIME))
    job=digest(dict(common,updated_at=updated))
    need(owner=="dc6d1c03a3f938fa3387e520f7c2de78239b9323219bead8130e4a14b538dc58","literal owner digest")
    return {"kind":"owner-job-public-ruleset-binding-v13","normalized_field":"updated_at","comparison":"equivalent-instant",
      "owner_raw_public_sha256":owner,"job_raw_public_sha256":job,"projected_public_sha256":owner,
      "owner_raw_updated_at_sha256":hashlib.sha256(OWNER_TIME.encode("ascii")).hexdigest(),
      "job_raw_updated_at_sha256":hashlib.sha256(updated.encode("ascii")).hexdigest(),
      "operator_sha256":s["operator_sha256"],"operator_evidence_sha256":o["evidence_sha256"],
      "expected_owner_history_anchor_sha256":digest({"version_id":65466919,"actor_id":23631165,"updated_at":"2027-01-01T09:51:55.427+07:00"}),
      "history_observed_by_job":False}

def controls():
    positive=negative=mutants=surviving=0
    basic={"result":"DIAGNOSTIC_READ_ONLY","write_authority":False,"stage":"complete","route":"none","reason":"none"}
    with tempfile.TemporaryDirectory() as td:
        q,e,s,o=fixture(Path(td))
        need(invoke(q,e)==basic and len(q.read_requests)==18 and not q.write_requests,"exact raw success unchanged")
        positive+=1
    for value in (UTC,"2026-12-31T21:51:55.357000000-05:00","2027-01-01T02:51:55.357000000+00:00"):
        with tempfile.TemporaryDirectory() as td:
            q,e,s,o=fixture(Path(td));mutate_response(q,lambda r:dict(r,updated_at=value))
            expect=dict(basic,ruleset_comparison=expected_comparison(s,o,value));got=invoke(q,e)
            need(got==expect and len(q.read_requests)==18 and not q.write_requests,"actual exact same-instant proceed")
            encoded=json.dumps(got);need(value not in encoded and OWNER_TIME not in encoded,"no raw timestamp output")
            positive+=1
        with tempfile.TemporaryDirectory() as td:
            q,e,s,o=fixture(Path(td));mutate_response(q,lambda r:dict(r,updated_at=value))
            need(invoke(q,e,old_entry())==hold("ruleset-updated-at-equivalent-instant") and len(q.read_requests)==7,"historical V12 HOLD exact")
            negative+=1
    # Only updated_at may differ. All later raw/public/bypass gates stay.
    cases=(
      (lambda r:dict(r,updated_at="2027-01-01T02:51:55.357000001Z"),"ruleset-updated-at-different-instant"),
      (lambda r:dict(r,updated_at="2027-01-02T02:51:55.357Z"),"ruleset-updated-at-different-instant"),
      (lambda r:dict(r,updated_at="2027-01-01T02:51:55.357+01:00"),"ruleset-updated-at-different-instant"),
      (lambda r:dict(r,updated_at="2027-01-01T02:51:55.357-00:00"),"ruleset-updated-at-invalid"),
      (lambda r:dict(r,updated_at="2027-01-01T02:51:55.3570000001Z"),"ruleset-updated-at-invalid"),
      (lambda r:dict(r,updated_at="2027-01-01T02:51:60Z"),"ruleset-updated-at-invalid"),
      (lambda r:dict(r,updated_at="2027-01-01T02:51:55"),"ruleset-updated-at-invalid"),
      (lambda r:dict(r,updated_at=UTC,created_at="2027-01-01T02:51:55.327Z"),"ruleset-created-at-equivalent-instant"),
      (lambda r:dict(r,updated_at=UTC,created_at="2027-01-01T02:51:55.327000001Z"),"ruleset-created-at-different-instant"),
      (lambda r:dict(r,updated_at=UTC,name="changed"),"ruleset-name-mismatch"),
      (lambda r:dict(r,updated_at=UTC,bypass_actors=[{}]),"ruleset-bypass-present"),
      (lambda r:dict(r,updated_at=UTC,conditions={}),"ruleset-conditions"),
      (lambda r:dict(r,updated_at=UTC,rules=r["rules"][:-1]),"ruleset-rules-count"),
      (lambda r:dict(r,updated_at=UTC,source_type="Other"),"ruleset-source-type"),
    )
    for mutate,reason in cases:
        with tempfile.TemporaryDirectory() as td:
            q,e,s,o=fixture(Path(td));mutate_response(q,mutate)
            need(invoke(q,e)==hold(reason) and len(q.read_requests)==7 and not q.write_requests,"literal later/invalid gate "+reason)
            negative+=1
    # Actual wire duplicate-key malformed response: both top-level
    # updated_at and nested conditions duplicate rejected before any
    # semantic comparison. No dict-level fixture hides the duplicate.
    for kind in ("timestamp","conditions"):
        with tempfile.TemporaryDirectory() as td:
            q,e,s,o=fixture(Path(td));previous=q.read_factory
            def factory(*args,**kwargs):
                inner=previous(*args,**kwargs)
                class Conn:
                    sock=None
                    def request(self,method,path,body,headers):
                        self.path=path;inner.request(method,path,body,headers)
                    def getresponse(self):
                        response=inner.getresponse()
                        if self.path.endswith("/rulesets/31013176"):
                            if kind=="timestamp":
                                response.body=response.body[:-1]+b',"updated_at":"2027-01-01T02:51:55.357Z"}'
                            else:
                                needle=b'"exclude":[]';need(response.body.count(needle)==1,"nested duplicate anchor")
                                response.body=response.body.replace(needle,b'"exclude":[],"exclude":[]')
                            response.headers["Content-Length"]=str(len(response.body))
                        return response
                    def close(self):inner.close()
                return Conn()
            q.read_factory=factory
            got=invoke(q,e)
            need(got==hold("provider-read-unverified") and len(q.read_requests)==7 and not q.write_requests,"raw duplicate before projection")
            negative+=1
    # Hidden allowed only by separate owner attestation.
    def hidden(r):
        r=dict(r,updated_at=UTC);del r["bypass_actors"];return r
    with tempfile.TemporaryDirectory() as td:
        q,e,s,o=fixture(Path(td));mutate_response(q,hidden)
        need(invoke(q,e)==dict(basic,ruleset_comparison=expected_comparison(s,o,UTC)) and len(q.read_requests)==18,"explicit hidden read-only")
        positive+=1
    with tempfile.TemporaryDirectory() as td:
        q,e,s,o=fixture(Path(td),hidden=False);mutate_response(q,hidden)
        need(invoke(q,e)==hold("ruleset-bypass-hidden") and len(q.read_requests)==7,"hidden refusal")
        negative+=1
    # Later real read failure MUST discard comparison result and preserve fixed HOLD.
    with tempfile.TemporaryDirectory() as td:
        q,e,s,o=fixture(Path(td));original=q.svc.response
        def response(method,path,body):
            data=original(method,path,body)
            if path.endswith("/rulesets/31013176"):return dict(data,updated_at=UTC)
            if path.endswith("/environments/release-ledger-cas-pilot-20261231-01"):return dict(data,can_admins_bypass=True)
            return data
        q.svc.response=response
        need(invoke(q,e)==hold("environment-admin-bypass","environment") and len(q.read_requests)==8,"later env HOLD no receipt")
        negative+=1
    with tempfile.TemporaryDirectory() as td:
        q,e,s,o=fixture(Path(td));now=[122]
        def exp(r):now[0]=182;return dict(r,updated_at=UTC)
        mutate_response(q,exp)
        need(invoke(q,e,clock=lambda:now[0])==hold("invocation-clock","ruleset","clock") and len(q.read_requests)==7,"clock precedence")
        negative+=1
    # Direct actual inert reader tests wrong expected public digest and
    # owner evidence mismatch without changing registered scope validator.
    for changed in ("digest","operator"):
        with tempfile.TemporaryDirectory() as td:
            q,e,s,o=fixture(Path(td));mutate_response(q,lambda r:dict(r,updated_at=UTC))
            reader=entry.DiagnosticNativeHTTP("synthetic-token",s,o,74,122,q.read_factory)
            altered=dict(s);op=dict(o)
            if changed=="digest":altered["ruleset_public_sha256"]="9"*64
            else:op["evidence_sha256"]="9"*64
            try:sem.read_rules(reader,altered,op)
            except Exception as error:
                # exact original public digest or explicit fresh operator digest gate
                if changed=="digest":need(type(error) is diag.RulesetFieldDiagnostic and error.code=="ruleset-public-digest-mismatch","digest substitution")
                else:need(type(error) is ValueError and error.args==("semantic-owner-attestation",),"owner evidence disagreement")
            else:raise RuntimeError("wrong digest accepted")
            need(len(q.read_requests)==2 and not q.write_requests,"cached replay not provider")
            negative+=1
    # Fictional role timestamp with distinct digits beyond microsecond
    # precision. Direct authoritative read-gate control only: the real
    # registered scope pins its own exact owner timestamp and would
    # reject this changed setup before any token. Recompute literal
    # hypothetical owner raw public digest to isolate the 1 ns question.
    owner_literal="2027-01-01T09:51:55.123456701+07:00"
    equal_literal="2027-01-01T02:51:55.123456701Z"
    drift_literal="2027-01-01T02:51:55.123456702Z"
    need(diag.instant(owner_literal)==diag.instant(equal_literal)
         and diag.instant(owner_literal)!=diag.instant(drift_literal),"literal nanosecond role boundary")
    with tempfile.TemporaryDirectory() as td:
        q,e,s,o=fixture(Path(td));mutate_response(q,lambda r:dict(r,updated_at=drift_literal))
        reader=entry.DiagnosticNativeHTTP("synthetic-token",s,o,74,122,q.read_factory)
        hypothetical=dict(s,ruleset_updated_at=owner_literal,
                          ruleset_public_sha256=digest(dict(q.svc.public_rule,updated_at=owner_literal)))
        try:sem.read_rules(reader,hypothetical,o)
        except diag.RulesetFieldDiagnostic as error:
            need(error.code=="ruleset-updated-at-different-instant","1 ns not truncated")
        else:raise RuntimeError("hypothetical one-nanosecond drift accepted")
        need(len(q.read_requests)==2 and not q.write_requests,"direct full original read gate stopped")
        negative+=1
    # Actual source omission mutants, explicitly distinguish redundant
    # single guard survivors from coordinated omission witness.
    source=raw(HERE/"ruleset_semantic.py").decode()
    def mutated(replacements):
        text=source
        for a,b in replacements:
            need(text.count(a)==1,"mutant anchor")
            text=text.replace(a,b)
        ns={"__name__":"inert_semantic_mutant"}
        exec(compile(text,"inert semantic mutant","exec"),ns)
        return ns
    def direct(q,s,o,ns):
        reader=entry.DiagnosticNativeHTTP("synthetic-token",s,o,74,122,q.read_factory)
        return ns["read_rules"](reader,s,o)
    a=('        if error.code!="ruleset-updated-at-equivalent-instant":\n            raise','        if False:raise')
    b=('and diagnostic.instant(raw["updated_at"])==diagnostic.instant(s["ruleset_updated_at"])','and True')
    for replacements in ((a,),(b,),(a,b)):
        ns=mutated(replacements)
        with tempfile.TemporaryDirectory() as td:
            q,e,s,o=fixture(Path(td));mutate_response(q,lambda r:dict(r,updated_at="2027-01-01T02:51:55.357000001Z"))
            try:result=direct(q,s,o,ns)
            except Exception:
                need(len(replacements)==1,"coordinated guard omission not killed")
                surviving+=1
            else:
                need(len(replacements)==2 and result[1]["comparison"]=="equivalent-instant","invalid drift mutant witness")
                mutants+=1
    # Exhaust the bounded actual-response safety-equivalence slice for
    # each individually omitted redundant guard. This is not proof of
    # full diagnostic-output equivalence: a weakened guard may change
    # which fixed reason is returned while the compensating guard still
    # denies. Explicitly count such differences.
    redundant_worlds=redundant_fp=redundant_fn=reason_differences=0
    response_worlds=(
        (lambda r:r,True),
        (lambda r:dict(r,updated_at=UTC),True),
        (lambda r:dict(r,updated_at="2026-12-31T21:51:55.357000000-05:00"),True),
        (lambda r:dict(r,updated_at="2027-01-01T02:51:55.357000001Z"),False),
        (lambda r:dict(r,updated_at="2027-01-01T02:51:55.357-00:00"),False),
        (lambda r:dict(r,updated_at=UTC,created_at="2027-01-01T02:51:55.327Z"),False),
        (lambda r:dict(r,updated_at=UTC,bypass_actors=[{}]),False),
        (lambda r:dict(r,updated_at=UTC,name="different"),False),
    )
    def observe(fn,change):
        with tempfile.TemporaryDirectory() as td:
            q,e,s,o=fixture(Path(td));mutate_response(q,change)
            reader=entry.DiagnosticNativeHTTP("synthetic-token",s,o,74,122,q.read_factory)
            try:result=fn(reader,s,o);accepted=True;reason=None
            except Exception as error:
                accepted=False;result=None
                reason=error.code if type(error) is diag.RulesetFieldDiagnostic else "unknown"
            need(len(q.read_requests)==2 and not q.write_requests,"actual redundant world bounded reads")
            return accepted,result,reason
    for replacements in ((a,),(b,)):
        ns=mutated(replacements)
        for change,want in response_worlds:
            original,old_result,old_reason=observe(sem.read_rules,change)
            changed,changed_result,changed_reason=observe(ns["read_rules"],change)
            need(original is want,"literal original redundant world")
            redundant_worlds+=1;redundant_fp+=changed and not want;redundant_fn+=want and not changed
            if changed:
                need(changed_result==old_result,"same accepted evidence")
            else:
                reason_differences+=changed_reason!=old_reason
    need((redundant_worlds,redundant_fp,redundant_fn)==(16,0,0),"bounded safety compensation")
    ns=mutated((('result=diagnostic.read_rules(replay,s)','result={"synthetic":"omitted"};replay.index=2'),))
    with tempfile.TemporaryDirectory() as td:
        q,e,s,o=fixture(Path(td));mutate_response(q,lambda r:dict(r,updated_at=UTC,bypass_actors=[{}]))
        got=direct(q,s,o,ns);need(got[1]["comparison"]=="equivalent-instant","later bypass omission witness")
        mutants+=1
    ns=mutated((('projected["updated_at"]=s["ruleset_updated_at"]','projected["created_at"]=s["ruleset_updated_at"]'),))
    with tempfile.TemporaryDirectory() as td:
        q,e,s,o=fixture(Path(td));mutate_response(q,lambda r:dict(r,updated_at=UTC))
        try:direct(q,s,o,ns)
        except Exception:mutants+=1
        else:raise RuntimeError("wrong field projection mutant escaped")
    ns=mutated((('and b.digest(o)==s["operator_sha256"]','and True'),))
    with tempfile.TemporaryDirectory() as td:
        q,e,s,o=fixture(Path(td));mutate_response(q,lambda r:dict(r,updated_at=UTC))
        reader=entry.DiagnosticNativeHTTP("synthetic-token",s,o,74,122,q.read_factory)
        altered=dict(o,evidence_sha256="9"*64)
        got=ns["read_rules"](reader,s,altered);need(got[1]["operator_evidence_sha256"]=="9"*64,"owner digest omission witness")
        mutants+=1
    return {"positive":positive,"negative":negative,"mutants_killed":mutants,"redundant_single_guard_survivors":surviving,
            "redundant_worlds":redundant_worlds,"redundant_FP":redundant_fp,"redundant_FN":redundant_fn,
            "redundant_reason_differences":reason_differences,"FP":0,"FN":0,"writer_calls":0,"actual_hosted":False,"write_authority":False}

if __name__=="__main__":
    args=sys.argv[1:]
    if len(args)==1 and args[0] in ("--historical-v10","--historical-v11","--historical-v12","--current-v13"):
        print(json.dumps(historical(args[0][2:]),sort_keys=True))
    elif not args:print(json.dumps(controls(),sort_keys=True))
    else:raise SystemExit(2)
