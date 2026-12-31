"""Actual fixed entry parent/child seam proof, trusted synthetic exchange only."""
import contextlib
import copy
import hashlib
import importlib.util
import io
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import types
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
ENTRY=ROOT/"scripts/run-relationships-contributors-reader-pilot.py"
DORMANT=ROOT/"verification/contributors-relationships-reader"
BASE="8c78e40b62035a327ece133d6b7ad938a3f5bc0b"
REL_MAIN="bc4240dfe76ca7b3c1c6204f54e36738346ae8a4"


def need(ok,msg):
    if not ok:raise RuntimeError(msg)


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args])


D=load("dormant_proof",DORMANT/"check.py")
ENV={**D.ENV,"PILOT_CENTRAL_SHA":BASE}
if os.name=="nt" and os.environ.get("SystemRoot"):
    # Existing V2 child env explicitly allows Windows runtime bootstrap.
    ENV["SystemRoot"]=os.environ["SystemRoot"]
WORKFLOW_REF="altsun/relationships/.github/workflows/contributors-reader-pilot.yml@refs/heads/main"


def exact_entry():
    raw=ENTRY.read_bytes()
    need(blob((ROOT/"scripts/run-contributors-reader-pilot.py").read_bytes())=="cdc37db2fcc40b028642774f232d4db046466c3d",
         "existing DU source unchanged")
    need(blob((DORMANT/"manual-workflow.yml.example").read_bytes())=="d253b191f7e0565c3d82e3428ccd2d27bb9066e5",
         "dormant caller unchanged")
    return raw


def load_fixture(rel):
    if str(rel)=="--ci":
        fixture=load("portable_fictional_ci_fixture",HERE/"ci-fixture.py")
        return fixture,fixture.RAW
    # Public exact README/fixture raw bytes only. No Git provider calls in child.
    raw=(rel/"README.md").read_bytes()
    if b"\r" in raw:
        need(b"\r" not in raw.replace(b"\r\n",b"") and b"\n" not in raw.replace(b"\r\n",b""),"line endings")
        raw=raw.replace(b"\r\n",b"\n")
    need(blob(raw)=="2922703bcaf2067d84175cd29f4498f3755064d0","exact enrolled README")
    p=rel/"verification/contributors-readme-enrollment/check.py"
    need(blob(p.read_bytes())=="76b3b8491e2ea81595051da9e20d9c21f77039fc","exact existing fixture source")
    return load("rel_fixture",p),raw


NEGATIVES=("branch-present","competing","new-open","closed-open","moved-open",
           "overlap","namespace","rename-namespace","rename-mismatch","truncated","compare-link",
           "wrong-head","wrong-base","detail-drift","current-namespace","current-rename-namespace")
POSITIVES=("no-change","proposal","stale-base","rename","dot-sibling","current-dot-sibling")
ROOT_ROUTE="/repos/altsun/relationships"
OPEN=ROOT_ROUTE+"/pulls?state=open&base=main&sort=created&direction=asc&per_page=100&page=1"
REF=ROOT_ROUTE+"/git/ref/heads/main"
DETAIL=ROOT_ROUTE+"/pulls/501"
FILES=DETAIL+"/files?per_page=100&page=1"
COMPARE=ROOT_ROUTE+"/compare/"+"a"*40+"..."+"c"*40+"?per_page=100&page=1"
TARGET=ROOT_ROUTE+"/git/matching-refs/heads/automation/contributors-readme"


def make_transcript(enroll,raw,mode):
    new=mode!="no-change"
    orig_row=enroll.row
    def row(n,uid,login,*args,**kwargs):
        if n==999:return orig_row(150,84787330,"JuanWithJunJie",*args,**kwargs)
        return orig_row(n,uid,login,*args,**kwargs)
    if hasattr(enroll,"RAW"):
        sha,entries=enroll.fixture(raw,new=new,branch=(mode=="branch-present"),competing=(mode=="competing"))
    else:
        with patch.object(enroll,"row",row):
            sha,entries=enroll.fixture(raw,new=new,branch=(mode=="branch-present"),competing=(mode=="competing"))
    known={"ref":"refs/heads/main","node_id":"fixture_main","url":"https://api.github.com/repos/altsun/relationships/git/refs/heads/main",
           "object":{"type":"commit","sha":sha,"url":"https://api.github.com/repos/altsun/relationships/git/commits/"+sha}}
    meta=copy.deepcopy(entries[0]);ref=copy.deepcopy(entries[1]);k=(ROOT_ROUTE+"/git/matching-refs/heads/main",[known])
    if new and mode!="competing":
        # Literal route oracle: additional current fence before each open list;
        # terminal same membership before the independent final main fence.
        i=next(i for i,(route,_) in enumerate(entries) if route==OPEN)
        prior=entries[:i];tail=entries[i+1:]
        present=mode not in ("proposal","branch-present")
        stale=present and not mode.startswith("current-")
        r={"id":9100000001,"number":501,"state":"open","head":{"ref":"fictional-change","sha":"c"*40,"repo":{"id":99000001}},
           "base":{"ref":"main","sha":("b"*40 if stale else sha),"repo":{"id":D.RID}}}
        path={"filename":"src/example.txt","status":"modified"}
        if mode in ("rename","rename-mismatch","rename-namespace","current-rename-namespace"):
            path={"filename":"src/new.txt","status":"renamed","previous_filename":"src/old.txt"}
        if mode in ("namespace","current-namespace"):path["filename"]="README.md/fictional-child.txt"
        if mode in ("rename-namespace","current-rename-namespace"):path["previous_filename"]="readme.MD/old.txt"
        if mode=="overlap":path["filename"]="README.md"
        if mode in ("dot-sibling","current-dot-sibling"):path["filename"]="README.md.other"
        detail={**copy.deepcopy(r),"changed_files":1}
        compare={"base_commit":{"sha":sha},"merge_base_commit":{"sha":"b"*40},"status":"diverged",
                 "ahead_by":1,"behind_by":2,"total_commits":1,"commits":[{"sha":"c"*40}],"files":[copy.deepcopy(path)]}
        if mode=="rename-mismatch":compare["files"][0]["previous_filename"]="src/different.txt"
        if mode=="wrong-head":compare["commits"][0]["sha"]="d"*40
        if mode=="wrong-base":compare["merge_base_commit"]["sha"]="d"*40
        if mode=="truncated":compare["truncated"]=True
        terminal=[copy.deepcopy(r)] if present else []
        if mode=="new-open":
            extra=copy.deepcopy(r);extra["id"]+=1;extra["number"]+=1;extra["head"]["sha"]="d"*40
            terminal.append(extra)
        if mode=="closed-open":terminal=[]
        if mode=="moved-open":terminal[0]["head"]["sha"]="d"*40
        middle=([(DETAIL,copy.deepcopy(detail)),(FILES,[copy.deepcopy(path)])]+([(COMPARE,compare)] if stale else [])+[(DETAIL,copy.deepcopy(detail))]) if present else []
        if mode=="detail-drift":middle[0][1]["head"]["sha"]="d"*40
        # P2 branch check four requests, then terminal list+current;
        # existing planner checks current separately once more.
        entries=prior+[ref,(OPEN,[r] if present else [])]+middle+tail[:4]+[(OPEN,terminal),ref]+tail[4:]
    elif new: # early competing namespace refusal after the new initial fence
        i=next(i for i,(route,_) in enumerate(entries) if route==OPEN)
        entries.insert(i,ref)
    # Only the fixed closed listing has the narrower width. Original
    # historical fixture source remains unchanged; this portable test uses
    # one literal short page in each pass, no pagination Link rewriting.
    old_closed=ROOT_ROUTE+"/pulls?state=closed&base=main&sort=created&direction=asc&per_page=100&page=1"
    new_closed=ROOT_ROUTE+"/pulls?state=closed&base=main&sort=created&direction=asc&per_page=50&page=1"
    need(sum(route==old_closed for route,_ in entries)==2 and all(len(rows)<50 for route,rows in entries if route==old_closed),
         "exact historical short closed fixture")
    entries=[(new_closed if route==old_closed else route,rows) for route,rows in entries]
    entries=[copy.deepcopy(meta),copy.deepcopy(k)]+entries+[copy.deepcopy(k),copy.deepcopy(meta),copy.deepcopy(ref)]
    return enroll.Exchange(entries)


class FakeConnection:
    """Literal HTTPS wire transcript, never connects. Keep actual wire gate."""
    def __init__(self,ex,token,mode,host,port,timeout,context):
        need(host=="api.github.com" and port==443 and 0<timeout<=10 and context=="inert-tls","fixed wire identity")
        self.ex,self.token,self.mode=ex,token,mode
        self.timeout=timeout;self.sock=None
    def request(self,method,route,headers):
        need(method=="GET" and headers["Authorization"]=="Bearer "+self.token.decode("ascii")
             and headers["Accept-Encoding"]=="identity","fixed wire request")
        self.status,self.headers,self.raw=self.ex(route,self.timeout,2*1024*1024)
        if self.mode=="compare-link" and route==COMPARE:
            self.headers.append(("Link",'<https://api.github.com/irrelevant>; rel="next"'))
        self.pos=0
    def getresponse(self):return self
    def getheaders(self):return self.headers
    def read1(self,n):
        v=self.raw[self.pos:self.pos+n];self.pos+=len(v);return v
    def close(self):pass


def child(rel,mode,kind):
    """Trusted test child only. Actual worker, no network exchange."""
    need(mode in POSITIVES+NEGATIVES and kind in ("legacy","opaque"),"fixed fixture")
    exact_entry()
    q=load("actual_entry_child",ENTRY);mods=q.modules()
    planner,transport,p2,ns,fixed,open_scope=mods;enroll,raw=load_fixture(rel)
    token=D.LEGACY if kind=="legacy" else D.OPAQUE
    ex=make_transcript(enroll,raw,mode);captured=[];errors=[]
    original=planner.plan_from_reader
    def witness(*args,**kwargs):
        try:result=original(*args,**kwargs)
        except ValueError as exc:
            errors.append(str(exc));raise
        captured.append((result[1],result[2]));return result
    def wire(*args,**kwargs):
        return FakeConnection(ex,token,mode,*args,**kwargs)
    # Actual fixed wire and bounded reader execute; fake HTTPS socket only.
    with patch.object(q,"modules",return_value=mods),patch.object(transport.http.client,"HTTPSConnection",wire),patch.object(transport,"tls_context",return_value="inert-tls"),patch.object(planner,"plan_from_reader",witness),contextlib.redirect_stdout(io.StringIO()) as out:
        rc=q.main(["--worker"],os.environ,sys.stdin.buffer)
    text=out.getvalue();r=json.loads(text)
    need(token.decode("ascii") not in text and r["writer_authority"] is False and r["permission_verified"] is False,
         "receipt privacy/no authority")
    if mode in NEGATIVES:
        need(rc==1 and r==q.hold_receipt("WORKER_OBSERVE") and captured==[] and len(ex.calls)>0,
             "actual changed scope failure")
    else:
        new=mode!="no-change"
        literal=raw.replace(enroll.START+b"\n"+enroll.END,enroll.START+b"\n"+(enroll.NEW_LINE if hasattr(enroll,"RAW") else D.HYPOTHETICAL)+b"\n"+enroll.END)
        expected={"README.md":literal} if new else {}
        need(rc==0 and r["status"]==("PROPOSAL_ONLY" if new else "NO_CHANGE")
             and r["repository"]==D.REPO and r["repository_id"]==D.RID and r["read_count"]==len(ex.calls)==len(ex.entries)
             and captured==[({"README.md":raw},expected)],"actual worker exact mock result")
        need(not new or literal.index(enroll.NEW_LINE if hasattr(enroll,"RAW") else D.HYPOTHETICAL)<literal.index(b"\n## Contributing and license\n"),"exact section")
    # Only the actual fixed receipt, never mocked route/credentials/raw text.
    sys.stdout.write(text)
    return rc


def parent(q,rel,mode,kind):
    token=D.LEGACY if kind=="legacy" else D.OPAQUE
    actual_popen=subprocess.Popen;started=[]
    def launched(command,*args,**kwargs):
        need(command==[sys.executable,"-I","-B",str(ENTRY),"--worker"] and kwargs["shell"] is False
             and kwargs["env"]==q.sanitized_child_env(ENV)
             and token.decode() not in json.dumps(command),"exact actual parent launch seam")
        need(kwargs["stdin"]==subprocess.PIPE and kwargs["stdout"]==subprocess.PIPE
             and kwargs["stderr"]==subprocess.DEVNULL,"private supervised pipes")
        started.append(True)
        # Only the trusted inert test launcher is substituted, never call
        # the real provider. Actual supervise performs real process/receipt.
        return actual_popen([sys.executable,"-I","-B",str(Path(__file__).resolve()),"--synthetic-child",str(rel),mode,kind],
                            *args,**kwargs)
    with patch.object(q.subprocess,"Popen",launched),contextlib.redirect_stdout(io.StringIO()) as out:
        rc=q.main(["--manual"],ENV,io.BytesIO(token))
    r=json.loads(out.getvalue())
    need(started==[True] and token.decode() not in out.getvalue() and r["writer_authority"] is False
         and r["permission_verified"] is False,"one mock real child and private receipt")
    if mode in NEGATIVES:
        need(rc==1 and r==q.hold_receipt("WORKER_OBSERVE"),"parent propagates fixed worker HOLD")
    else:
        need(rc==0 and r["status"]==("NO_CHANGE" if mode=="no-change" else "PROPOSAL_ONLY"),
             "actual parent validates mock worker receipt")
        q.validate_receipt(r,q.context(ENV)[1],synthetic=False)
    return r


class NeverRead:
    def read(self,*a):raise SystemExit("unexpected token read")


def pretoken(q,env):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        rc=q.main(["--manual"],env,NeverRead())
    return rc,json.loads(out.getvalue())


def gate_controls(q):
    planner,transport,p2,ns,fixed,open_scope=q.modules()
    scope=q.context(ENV)[0]
    token=D.OPAQUE.decode("ascii")
    bad_routes=(COMPARE,COMPARE.replace("c"*40,"d"*40),COMPARE.replace("page=1","page=2"),
                COMPARE.replace("altsun/relationships","altsun/dependency-updater"),
                COMPARE+"%20","https://api.github.com"+COMPARE)
    # All actual unarmed route calls must refuse before a wire object exists.
    negatives=0
    for route in bad_routes:
        ex=fixed.https(transport,token,ns,scope)
        api=fixed.reader(transport,ns,scope,ex,open_scope,synthetic=False)
        with patch.object(transport.http.client,"HTTPSConnection",side_effect=SystemExit("unexpected wire")):
            try:ex(route,1.0,1024)
            except ValueError:negatives+=1
            else:raise RuntimeError("unbound wire route admitted")
            try:api.request(route)
            except ValueError:need(api.count==0,"unbound reader consumed read");negatives+=1
            else:raise RuntimeError("unbound reader route admitted")
    for method,body,missing in (("POST",None,False),("GET",b"x",False),("GET",None,True)):
        ex=fixed.https(transport,token,ns,scope)
        api=fixed.reader(transport,ns,scope,ex,open_scope,synthetic=False)
        with patch.object(transport.http.client,"HTTPSConnection",side_effect=SystemExit("unexpected wire")):
            try:api.request(COMPARE,method,body,missing)
            except ValueError:need(api.count==0,"method/body/missing consumed read");negatives+=1
            else:raise RuntimeError("method/body/missing admitted")
    ex=fixed.https(transport,token,ns,scope)
    api=fixed.reader(transport,ns,scope,ex,open_scope,synthetic=False)
    expected=(9100000001,501,99000001,"fictional-change","c"*40,D.RID,"main","b"*40)
    with patch.object(transport.http.client,"HTTPSConnection",side_effect=SystemExit("unexpected wire")):
        try:api.compare_verified(expected,COMPARE)
        except fixed.Hold:need(api.count==0,"missing preceding detail consumed read");negatives+=1
        else:raise RuntimeError("missing preceding detail admitted")
        # Wire cannot run even when armed, before actual reader stage consumes.
        ex.gate.arm(expected,COMPARE)
        try:ex(COMPARE,1.0,1024)
        except fixed.Hold:negatives+=1
        else:raise RuntimeError("wire without reader admitted")
        ex.gate.clear()
        try:ex.gate.arm(expected,COMPARE)
        except fixed.Hold:negatives+=1
        else:raise RuntimeError("one-time gate replay admitted")
    # Explicitly preserve default route deny for unrelated DU.
    du={**scope,"repository":"altsun/dependency-updater","repository_id":1385635242}
    ordinary=transport.HttpsGet(token,ns,du)
    with patch.object(transport.http.client,"HTTPSConnection",side_effect=SystemExit("unexpected wire")):
        try:ordinary(COMPARE.replace("altsun/relationships","altsun/dependency-updater"),1.0,1024)
        except transport.Hold:negatives+=1
        else:raise RuntimeError("DU compare route admitted")
    # Actual omission mutants are witnessed by the independent before-wire
    # oracle (never connect); reader omission still meets initial metadata
    # barrier so supply only the synthetic admissible metadata state.
    source=(ROOT/"scripts/read-relationships-contributors-transport.py").read_bytes()
    mutants=0
    for phase,old,new in ((0,b"gate.consume(route, 0)",b"pass"),
                          (1,b"self.gate.consume(route, 1)",b"pass")):
        need(source.count(old)==1,"gate mutant anchor")
        mut=types.ModuleType("gate_mutant")
        exec(compile(source.replace(old,new),"<gate omission>","exec"),mut.__dict__)
        mx=mut.https(transport,token,ns,scope)
        if phase==0:
            ma=mut.reader(transport,ns,scope,mx,open_scope,synthetic=False)
            ma._metadata=(1,)
            with patch.object(transport.http.client,"HTTPSConnection",side_effect=SystemExit("unexpected wire")):
                try:ma.request(COMPARE)
                except ValueError:need(ma.count==1,"omitted reader gate did not consume read");mutants+=1
                else:raise RuntimeError("mutant unexpectedly passed wire")
        else:
            observed=[]
            def inert(*args,**kwargs):
                observed.append(True);raise SystemExit("inert wire sentinel")
            with patch.object(transport,"tls_context",return_value="inert-tls"),patch.object(transport.http.client,"HTTPSConnection",inert):
                try:mx(COMPARE,1.0,1024)
                except SystemExit:need(observed==[True],"wire mutant nonvacuity");mutants+=1
                else:raise RuntimeError("wire omission not witnessed")
    return negatives,mutants


def candidate_intent(q,enroll,raw):
    """Fresh candidate-only observation binding; old compare core unchanged."""
    bridge=load("historical_compare",ROOT/"verification/contributors-intent-bridge/bridge.py")
    planner,transport,p2,ns,fixed,open_scope=q.modules()
    scope,binding=q.context(ENV)
    source_paths=("scripts/plan-contributors-readme.py","scripts/read-contributors-transport.py",
                  "scripts/read-relationships-contributors-transport.py",
                  "scripts/check-relationships-contributors-open-prs.py",
                  "scripts/run-relationships-contributors-reader-pilot.py")
    source_digest=bridge.sha(bridge.canonical({path:bridge.sha((ROOT/path).read_bytes()) for path in source_paths}))
    literal=raw.replace(enroll.START+b"\n"+enroll.END,enroll.START+b"\n"+(enroll.NEW_LINE if hasattr(enroll,"RAW") else D.HYPOTHETICAL)+b"\n"+enroll.END)
    observations={}
    for mode,run_id in (("no-change",13),("stale-base",11),("stale-base",12)):
        token=D.OPAQUE
        ex=make_transcript(enroll,raw,mode)
        exchange=fixed.https(transport,token.decode("ascii"),ns,scope)
        captured=[]
        original=planner.plan_from_reader
        def capture(*args,**kwargs):
            result=original(*args,**kwargs);captured.append(result);return result
        def wire(*args,**kwargs):return FakeConnection(ex,token,mode,*args,**kwargs)
        with patch.object(transport.http.client,"HTTPSConnection",wire),patch.object(transport,"tls_context",return_value="inert-tls"),patch.object(planner,"plan_from_reader",capture):
            receipt=q.run_plan(planner,transport,p2,ns,fixed,open_scope,scope,{**binding,"run_id":str(run_id)},exchange,synthetic=False)
        need(len(captured)==1 and ex.calls==[r for r,_ in ex.entries],"candidate exact mocked observation")
        plan,old,changes=captured[0]
        expected={} if mode=="no-change" else {"README.md":literal}
        need(old=={"README.md":raw} and changes==expected and receipt["plan_sha256"]==plan["plan_sha256"]
             and receipt["receipt_sha256"]==q.receipt_digest(receipt)
             and receipt["writer_authority"] is False and receipt["permission_verified"] is False,
             "candidate observation exact bytes and receipt")
        observations[(mode,run_id)]=(plan,receipt)
    need(observations[("stale-base",11)][1]["receipt_sha256"]!=observations[("stale-base",12)][1]["receipt_sha256"],"separate actual mock receipts")
    # This verification-only candidate observer derives the intent from actual
    # candidate result bytes; no accepted hosted receipt or real run exists.
    def observe(value,mods):
        bridge.fields(value,("schema","repository","repository_id","base","source_digest","run_id","attempt","observed_at","mode"))
        bridge.need(value["schema"]=="combined-candidate-observation-v1" and value["repository"]==D.REPO
                    and type(value["repository_id"]) is int and value["repository_id"]==D.RID
                    and value["base"]==scope["sha"] and value["source_digest"]==source_digest,
                    "candidate_identity")
        bridge.need(bridge.integer(value["run_id"]) and type(value["attempt"]) is int and value["attempt"]==1
                    and bridge.integer(value["observed_at"]),"run_identity")
        bridge.need(value["mode"] in ("no-change","stale-base"),"candidate_target")
        bridge.need((value["mode"],value["run_id"]) in observations,"candidate_run_binding")
        plan,receipt=observations[(value["mode"],value["run_id"])]
        bridge.need(plan["status"]=="PROPOSAL_ONLY" and receipt["status"]=="PROPOSAL_ONLY","changed_scope")
        expected_changes=[{"path":"README.md","old_blob":blob(raw),"new_blob":blob(literal),
                           "old_sha256":bridge.sha(raw),"new_sha256":bridge.sha(literal)}]
        bridge.need(plan["changes"]==expected_changes,"candidate_render")
        intent={"schema":"combined-candidate-intent-v1","repository":D.REPO,"repository_id":D.RID,
                "owner_id":23631165,"base":scope["sha"],"candidate_source_digest":source_digest,
                "census_sha256":plan["census_sha256"],"baseline":[{"path":"README.md","old_blob":blob(raw),
                "old_sha256":bridge.sha(raw)}],"changes":expected_changes}
        result={"schema":"combined-candidate-intent-receipt-v1","run_id":value["run_id"],
                "attempt":value["attempt"],"observed_at":value["observed_at"],
                "plan_sha256":plan["plan_sha256"],"mock_receipt_sha256":receipt["receipt_sha256"],
                "intent_sha256":bridge.sha(bridge.canonical(intent)),
                "writer_authority":False,"actual_provider_calls":False}
        result["receipt_sha256"]=bridge.sha(bridge.canonical(result))
        return result,intent
    before={"schema":"combined-candidate-observation-v1","repository":D.REPO,"repository_id":D.RID,
            "base":scope["sha"],"source_digest":source_digest,"run_id":11,"attempt":1,"observed_at":1000,"mode":"stale-base"}
    fresh={**before,"run_id":12,"observed_at":1010}
    prior,intent=observe(before,None)
    need(intent["changes"][0]["new_blob"]==blob(literal),"literal new intent")
    req={"schema":"synthetic-intent-handoff-v1","before":before,"fresh":fresh,
         "expected":{"receipt_sha256":prior["receipt_sha256"],"intent_sha256":prior["intent_sha256"]},"now":1020}
    # Reuse exact historical comparison core with the separate candidate
    # observation constructor in this test only. Old pinned modules unchanged.
    negatives=0
    with patch.object(bridge,"observe",observe):
        r=bridge.compare(req,None)
        need(r["status"]=="MATCHED_SYNTHETIC_INTENT_ONLY" and r["writer_authority"] is False
             and r["actual_provider_calls"] is False,"candidate intent compare no authority")
        for bad,reason in (
            ({**req,"now":1100},"freshness"),
            ({**req,"fresh":{**fresh,"run_id":11}},"freshness"),
            ({**req,"fresh":{**fresh,"repository":"altsun/dependency-updater"}},"candidate_identity"),
            ({**req,"fresh":{**fresh,"base":"d"*40}},"candidate_identity"),
            ({**req,"fresh":{**fresh,"source_digest":"0"*64}},"candidate_identity"),
            ({**req,"fresh":{**fresh,"mode":"no-change","run_id":13}},"changed_scope"),
            ({**req,"fresh":{k:v for k,v in fresh.items() if k!="source_digest"}},"shape"),
            ({**req,"expected":{**req["expected"],"intent_sha256":"0"*64}},"receipt_binding"),
            ({**req,"expected":{**req["expected"],"receipt_sha256":"0"*64}},"receipt_binding"),
            ({**req,"fresh":{**fresh,"attempt":2}},"run_identity")):
            try:bridge.compare(bad,None)
            except bridge.Hold as exc:need(str(exc)==reason,"candidate intent literal negative");negatives+=1
            else:raise RuntimeError("candidate intent negative admitted")
    return source_digest,negatives


def main(rel):
    if str(rel)!="--ci":need(git(rel,"rev-parse","HEAD").decode().strip()==REL_MAIN,"exact public Relationships checkout")
    source=exact_entry();q=load("actual_entry",ENTRY)
    route_negatives,route_mutants=gate_controls(q)
    need(q.context(ENV)[0]["repository"]=="altsun/relationships" and ENV["GITHUB_WORKFLOW_REF"]==WORKFLOW_REF,"fixed caller identity")
    # Direct actual CLI default/incomplete context cannot read token or run
    # worker. Empty environment except Windows runtime bootstrap SystemRoot.
    empty={}
    if os.name=="nt" and os.environ.get("SystemRoot"):empty["SystemRoot"]=os.environ["SystemRoot"]
    for argv,stage in (([],"INVOCATION"),(["--manual"],"CONTEXT"),(["--worker"],"CONTEXT")):
        proc=subprocess.run([sys.executable,"-I","-B",str(ENTRY),*argv],env=empty,input=b"",
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
        need(proc.returncode==1 and proc.stderr==b"" and json.loads(proc.stdout)==q.hold_receipt(stage),
             "actual direct entry default deny")
    cases=(("GITHUB_REPOSITORY","altsun/dependency-updater"),("GITHUB_REPOSITORY_ID","1385635242"),
           ("GITHUB_REPOSITORY_OWNER_ID","1"),("GITHUB_ACTOR_ID","1"),("GITHUB_EVENT_NAME","schedule"),
           ("GITHUB_REF","refs/heads/other"),("GITHUB_RUN_ATTEMPT","2"),("PILOT_CONFIRM","no"))
    worlds=fp=fn=admitted=0
    for bits in itertools.product((False,True),repeat=8):
        env=dict(ENV)
        for bit,(k,v) in zip(bits,cases):
            if bit:env[k]=v
        want=not any(bits)
        try:q.context(env);got=True
        except q.Hold:got=False
        fp+=int(got and not want);fn+=int(want and not got);admitted+=int(got);worlds+=1
        if not want:need(pretoken(q,env)==(1,q.hold_receipt("CONTEXT")),"actual pre-token context denial")
    need(worlds==256 and admitted==1 and fp==fn==0,"literal admission truth table")
    for k,v in (("GITHUB_WORKFLOW_REF","other"),("GITHUB_WORKFLOW_SHA","b"*40),("GITHUB_RUN_ID","0"),
                ("GITHUB_TRIGGERING_ACTOR","other"),("RUNNER_DEBUG","1"),("GITHUB_API_URL","https://invalid.example")):
        need(pretoken(q,{**ENV,k:v})==(1,q.hold_receipt("CONTEXT")),"extra context negative")
    for value in (b"",b"bad token",b"A"*4097,b"x\r\ny"):
        with patch.object(q,"supervise",side_effect=SystemExit("unexpected child")),contextlib.redirect_stdout(io.StringIO()) as out:
            rc=q.main(["--manual"],ENV,io.BytesIO(value))
        need(rc==1 and json.loads(out.getvalue())==q.hold_receipt("TOKEN_FORMAT"),"pre-child invalid token")
    for kind,mode in itertools.product(("legacy","opaque"),POSITIVES):
        parent(q,rel,mode,kind)
    for mode in NEGATIVES:
        parent(q,rel,mode,"opaque")
    # Reuse existing dormant proof's actual independent intent bridge witness,
    # still synthetic and separate from the mock-shaped reader receipt.
    enroll,raw=load_fixture(rel)
    source_digest,intent_negatives=candidate_intent(q,enroll,raw)
    # Historical intent proof pins old shared planner/transport byte-for-byte.
    # The new runtime candidate changes those two files only to add explicit
    # fixed hooks; never silently repin the historical verifier.
    try:load("historical_pin",ROOT/"verification/contributors-intent-bridge/bridge.py").modules()
    except ValueError as exc:need(str(exc)=="pinned_source","historical intent pin")
    else:raise RuntimeError("historical intent pin unexpectedly accepted changed bytes")
    # The actual historical check is intentionally scoped to absence of an
    # installed script; it cannot be silently claimed to pass this transition.
    try:D.exact_profile((DORMANT/(D.PROFILE+".example")).read_bytes(),(DORMANT/"manual-workflow.yml.example").read_bytes())
    except RuntimeError as e:need(str(e)=="dormant exact manual profile","historical expected scope hold")
    else:raise RuntimeError("historical absent-entry condition unexpectedly passed")
    anchor=b'need(all(env.get(k)==v for k,v in FIXED.items()),"context")'
    need(source.count(anchor)==1,"scope mutation anchor")
    mut=types.ModuleType("entry_mutant");mut.__file__=str(ENTRY)
    exec(compile(source.replace(anchor,b"pass"),"<entry scope omission>","exec"),mut.__dict__)
    need(mut.context(dict(ENV,GITHUB_ACTOR_ID="1"))[0]["repository"]==D.REPO,"scope omission nonvacuity")
    print(json.dumps({"worlds":worlds,"admitted":admitted,"FP":fp,"FN":fn,"pre_token_context_denials":255,
          "extra_context_negatives":6,"token_negatives":4,"direct_cli_negatives":3,
          "actual_mock_parent_child_NO_CHANGE":2,"actual_mock_parent_child_PROPOSAL_ONLY":10,
          "actual_mock_parent_child_scope_HOLD":len(NEGATIVES),"historical_intent_pin_HOLD":1,"candidate_intent_match":1,"candidate_intent_negatives":intent_negatives,"candidate_source_digest":source_digest,
          "historical_scope_HOLD":1,"route_negatives":route_negatives,"mutants_killed":1+route_mutants,"survivors":0,"actual_provider_calls":0,
          "writer_authority":False,"hypothetical_pr_150_only":str(rel)!="--ci","portable_fictional_ci":str(rel)=="--ci"},sort_keys=True))


if __name__=="__main__":
    if len(sys.argv)==5 and sys.argv[1]=="--synthetic-child":sys.exit(child(Path(sys.argv[2]),sys.argv[3],sys.argv[4]))
    if len(sys.argv)!=2:raise SystemExit(1)
    main(Path(sys.argv[1]))
