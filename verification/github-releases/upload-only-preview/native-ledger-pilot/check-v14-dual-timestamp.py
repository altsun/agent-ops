"""V14 exact dual-owner schema, read-only full path and historical proof."""
import base64
from datetime import date
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import yaml

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
ACTIVE=".github/workflows/release-ledger-cas-pilot.yml"
WORKFLOW="6c94d472ba532f872abf55517b0dc8978d18ab9ce4d41e393f84760e57132c0b"
OLD_WORKFLOW="c2880b2649331c96e332d2efaa28f4a42da98f08ba1c8e1a4e9f2444085438e9"
HIST={
 "diagnostic_precheck.py":"50ae092606147dc886ef192ec1f005e16466788170a31834402ab0a2dde558df",
 "diagnostic_projection.py":"12629e9d80c7b5efec5c5cc885fa036ba997585c6e103f2dba2d55f95db3dc10",
 "diagnostic_native_entry.py":"871b9e3cc31e7a01efb6ec2fb02432a94bcf261f6903582f9104f61d3f900329",
 "diagnostic_native_entry.py.v11-frozen":"57b0dcc25b844502d033d9cd8aa87a4938f15e884ad87863a943bf44a789696a",
 "diagnostic_native_entry.py.v12-frozen":"f0cc6dc5a82827226ab79cad681eaccd06667dac8085861ab53829f3c3c80af1",
 "expiring_diagnostic_prepare.py":"3640e98294e935209666b61207f7a38415b9c637f3bc63612248011955525409",
 "check-expiring-diagnostic-prepare.py":"aebb80f7fcdb652df72092fddc0965fcaf1229d6803f2807561af5bb8ee91a19",
 "check-v10-registration.py":"41ef17deec18fbb0c44ac1548fb2bc5faefc2d1e61e2a2c60739061a0ab7f070",
 "check-v11-registration.py":"61b88ce831c72712ea73a49e11c1547eba277db3e20244dd352880888929691c",
 "check-v12-ruleset-diagnostic.py":"d50ad2a745158df588d66cbf1596865e2bedbb9e4a5e615f5faad3046147bb5f",
 "check-v13-ruleset-instant.py":"3ae4be8cf9cc80a19c5da18377b13bfbf937d80f619747790b1a42eedb066825",
 "ruleset_diagnostic.py":"49ba11420b0557c67963a05bba2adf3af100499f96910d5e71748a8ef4071ed7",
 "ruleset_semantic.py":"b05dad88b9d9f2281c32a89751c3e0be6e08502b37d224a35d876b3096515062",
}
NEW={
 "diagnostic_precheck_v14.py":"708d817140040653a6def9baaff7cb6546e0ea5934c71cd339f0b6264ef48e41",
 "diagnostic_projection_v14.py":"143e7d2d985a8e114015a4a428560d3ed1ed88c2a2db25aa0b4684b7ea8d7100",
 "diagnostic_native_entry_v14.py":"c905df09643fa93fda8b208b0ed6aaf6e6d996a6db1e009d16213cdaf87849db",
 "ruleset_dual_v14.py":"1c66464d61caa51c993a8e023b287ae9f2d73f515ed4e940e9e2cb1fbf598d3b",
 "diagnostic.workflow.yml.v13-frozen":OLD_WORKFLOW,
}
def need(ok,label):
 if not ok:raise ValueError(label)
def raw(path):
 data=path.read_bytes().replace(b"\r\n",b"\n");need(b"\r" not in data,"canonical LF");return data
def pin(name,want):
 data=raw(HERE/name);need(hashlib.sha256(data).hexdigest()==want,"source pin "+name);return data
def load(name,file):
 spec=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
for name,want in {**HIST,**NEW}.items():pin(name,want)
need(hashlib.sha256(raw(ROOT/ACTIVE)).hexdigest()==WORKFLOW,"active exact workflow")
prior=load("historical_v10","check-v10-registration.py")
for name,want in {**prior.HISTORICAL,**prior.V10}.items():pin(name,want)
def historical(mode):
 mapping={"historical-v10":["--historical-v10"],"historical-v11":["--historical-v11"],
          "historical-v12":["--historical-v12"],"historical-v13":[],"historical-v13-registration":["--current-v13"]}
 need(mode in mapping,"mode")
 with tempfile.TemporaryDirectory() as td:
  root=Path(td);folder=root/"verification/github-releases/upload-only-preview/native-ledger-pilot";folder.mkdir(parents=True)
  for name,want in {**prior.HISTORICAL,**prior.V10,**HIST}.items():(folder/name).write_bytes(pin(name,want))
  target=root/ACTIVE;target.parent.mkdir(parents=True);target.write_bytes(pin("diagnostic.workflow.yml.v13-frozen",OLD_WORKFLOW))
  args=[sys.executable,"-I","-B"]
  if sys.flags.optimize:args.append("-O")
  result=subprocess.run(args+[str(folder/"check-v13-ruleset-instant.py")]+mapping[mode],cwd=root,capture_output=True,timeout=300)
  need(result.returncode==0 and not result.stderr,"exact historical proof");return json.loads(result.stdout)
sys.path.insert(0,str(HERE))
import diagnostic_precheck_v14 as pre
import diagnostic_projection_v14 as projection
import diagnostic_native_entry_v14 as entry
import ruleset_dual_v14 as dual
import ruleset_diagnostic as diag
old=load("original_native_fixture","check-expiring-native.py")
Fixture=old.Fixture
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")).hexdigest()
def enc(v):return base64.b64encode(json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")).decode("ascii")
OWNER={"id":31013176,"name":"Synthetic ledger CAS pilot 20261231-01","source":"altsun/agent-ops","source_type":"Repository",
 "target":"branch","enforcement":"active","conditions":{"ref_name":{"include":["refs/heads/mana-release-ledger-cas-pilot-20261231-01"],"exclude":[]}},
 "created_at":"2027-01-01T09:51:55.327+07:00","updated_at":"2027-01-01T09:51:55.357+07:00",
 "types":["deletion","non_fast_forward","required_linear_history","required_signatures"]}
HISTORY={"version_id":65466919,"actor_id":23631165,"updated_at":"2027-01-01T09:51:55.427+07:00"}
SECOND=date(2027,1,1).toordinal()*86400+2*3600+51*60+55
SEMANTIC=digest({"kind":"ruleset-public-instants-v14","public":dict(OWNER,created_at=[SECOND,327000000],updated_at=[SECOND,357000000])})
UTC_CREATED="2027-01-01T02:51:55.327Z";UTC_UPDATED="2027-01-01T02:51:55.357Z"
def fixture(root,now=122,hidden=True):
 q=Fixture(root);q.svc.wf=raw(ROOT/ACTIVE);q.svc.s["workflow_blob"]=WORKFLOW
 e={k:q.env[k] for k in entry.CONTEXT if k in q.env and not k.startswith("LEDGER_")}
 s=dict(pre.SCOPE,workflow_sha=q.svc.s["workflow_sha"],workflow_blob=WORKFLOW,issued_at=now-10,expires_at=now+60,
        owner_public_raw=OWNER,ruleset_semantic_public_sha256=SEMANTIC,owner_history=HISTORY,owner_history_sha256=digest(HISTORY),
        allow_hidden_bypass_probe=hidden)
 o={k:s[k] for k in pre.SHARED};o.update({k:True for k in pre.FLAGS});o.update(checked_at=now-5,evidence_sha256="8"*64)
 s["operator_sha256"]=digest(o)
 e["LEDGER_DUAL_DIAGNOSTIC_B64"]=enc({"kind":pre.KIND,"setup":s,"operator":o})
 e["LEDGER_DUAL_PREFLIGHT_B64"]=enc(pre.decide(e,now))
 e["GITHUB_TOKEN"]="synthetic-token";return q,e,s,o
def invoke(q,e,fn=entry.execute,clock=122):
 def adapter(phase,env,**kw):return fn(env,read_connection=kw["read_connection"],clock=kw["clock"])
 return q.invoke("prepare",e,clock,adapter)
def hold(reason,route="ruleset",stage="prepare-snapshot"):
 return {"result":"HOLD","write_authority":False,"stage":stage,"route":route,"reason":reason}
def response_mutation(q,mutate):
 prior=q.svc.response
 def response(method,path,body):
  data=prior(method,path,body)
  return mutate(data) if path.endswith("/rulesets/31013176") else data
 q.svc.response=response
def literal_receipt(s,o,created,updated):
 times={}
 for k,v in (("created_at",created),("updated_at",updated)):
  times[k]={"comparison":"raw-exact" if v==OWNER[k] else "equivalent-instant",
            "owner_raw_sha256":hashlib.sha256(OWNER[k].encode("ascii")).hexdigest(),
            "job_raw_sha256":hashlib.sha256(v.encode("ascii")).hexdigest()}
 return {"kind":"owner-job-dual-timestamp-binding-v14","owner_raw_public_sha256":digest(OWNER),
         "job_raw_public_sha256":digest(dict(OWNER,created_at=created,updated_at=updated)),
         "projected_raw_public_sha256":digest(OWNER),"owner_semantic_public_sha256":SEMANTIC,
         "job_semantic_public_sha256":SEMANTIC,"timestamps":times,"operator_sha256":s["operator_sha256"],
         "operator_evidence_sha256":o["evidence_sha256"],"owner_attested_history_sha256":digest(HISTORY),
         "history_observed_by_job":False}
def shape(data):
 need(hashlib.sha256(data).hexdigest()==WORKFLOW and data==projection.render(),"exact workflow")
 d=yaml.load(data.decode(),Loader=yaml.BaseLoader)
 need(set(d["on"])=={"workflow_dispatch"} and set(d["on"]["workflow_dispatch"]["inputs"])=={"dual_diagnostic_b64"}
      and d["permissions"]=={} and set(d["jobs"])=={"prepare"},"one manual diagnostic")
 j=d["jobs"]["prepare"];need(j["permissions"]=={"contents":"read","actions":"read"} and j["timeout-minutes"]=="5"
       and j["runs-on"]=="ubuntu-latest" and "environment" not in j and len(j["steps"])==3,"single read-only job")
 first,checkout,last=j["steps"]
 need(first["env"]=={"LEDGER_DUAL_DIAGNOSTIC_B64":"${{ inputs.dual_diagnostic_b64 }}"}
      and checkout["uses"]=="actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
      and checkout["with"]=={"ref":"${{ github.workflow_sha }}","persist-credentials":"false"}
      and last["env"]=={"LEDGER_DUAL_DIAGNOSTIC_B64":"${{ inputs.dual_diagnostic_b64 }}",
                       "LEDGER_DUAL_PREFLIGHT_B64":"${{ steps.admission.outputs.receipt_b64 }}","GITHUB_TOKEN":"${{ github.token }}"}
      and "diagnostic_native_entry_v14.py --registered-read-only" in last["run"],"exact gate token order")
 need(not any(v in data for v in (b"contents: write",b"upload-artifact",b"download-artifact",b"createCommitOnBranch",b"vars.",b"exact_two_synthetic_writes_accepted")),"no writer")
 return first["run"]
def shell_run(shell,script,e,p,expected):
 env=dict(shell.env);env.update({k:str(v) for k,v in e.items() if k in set(entry.CONTEXT)|{"RUNNER_TEMP","GITHUB_OUTPUT"}})
 need("GITHUB_TOKEN" not in env,"no shell token")
 before=p.read_bytes()
 with tempfile.TemporaryDirectory() as td:
  f=Path(td)/"step.sh";f.write_bytes(script.encode())
  result=subprocess.run([shell.bash,"--noprofile","--norc",f.as_posix()],env=env,timeout=15,capture_output=True)
 if expected:
  need(result.returncode==0 and not result.stdout and not result.stderr,"actual shell admit")
  value=p.read_bytes();need(value.startswith(b"receipt_b64=") and value.count(b"\n")==1,"fixed receipt")
  return value[len(b"receipt_b64="):-1].decode()
 need(result.returncode==2 and p.read_bytes()==before and not result.stderr,"actual shell refusal")
 need(json.loads(result.stdout)==hold("dual-read-only-diagnostic-denied","none","context"),"fixed refusal")
def controls():
 script=shape(raw(ROOT/ACTIVE));positive=negative=mutants=shells=0
 basic={"result":"DIAGNOSTIC_READ_ONLY","write_authority":False,"stage":"complete","route":"none","reason":"none"}
 need(digest(OWNER)=="dc6d1c03a3f938fa3387e520f7c2de78239b9323219bead8130e4a14b538dc58"
      and pre.digest(pre.semantic_public(OWNER))==SEMANTIC,"independent literal owner and UTC ordinal oracle")
 # Both raw exact and both equivalent must preserve entire actual chain.
 raw_hashes=[]
 for created,updated in ((OWNER["created_at"],OWNER["updated_at"]),(UTC_CREATED,UTC_UPDATED),
                         ("2026-12-31T21:51:55.327000000-05:00","2026-12-31T21:51:55.357000000-05:00"),
                         (UTC_CREATED,OWNER["updated_at"])):
  with tempfile.TemporaryDirectory() as td:
   q,e,s,o=fixture(Path(td));response_mutation(q,lambda r:dict(r,created_at=created,updated_at=updated))
   result=invoke(q,e);expected=dict(basic,ruleset_comparison=literal_receipt(s,o,created,updated))
   need(result==expected and len(q.read_requests)==18 and q.tokens==1 and not q.write_requests,"full dual path")
   need(created not in json.dumps(result) and updated not in json.dumps(result),"no raw timestamp")
   raw_hashes.append(result["ruleset_comparison"]["job_raw_public_sha256"]);positive+=1
 need(len(set(raw_hashes))==4,"repeated observations retain distinct raw digests, same semantic digest")
 cases=(
  (lambda r:dict(r,created_at="2027-01-01T02:51:55.327000001Z",updated_at=UTC_UPDATED),"ruleset-created-at-different-instant"),
  (lambda r:dict(r,created_at=UTC_CREATED,updated_at="2027-01-01T02:51:55.357000001Z"),"ruleset-updated-at-different-instant"),
  (lambda r:dict(r,created_at="2027-01-01T02:51:55.327-00:00",updated_at=UTC_UPDATED),"ruleset-created-at-invalid"),
  (lambda r:dict(r,created_at=UTC_CREATED,updated_at="2027-01-01T02:51:60Z"),"ruleset-updated-at-invalid"),
  (lambda r:dict(r,created_at="2027-01-01T02:51:55.3270000001Z",updated_at=UTC_UPDATED),"ruleset-created-at-invalid"),
  (lambda r:dict(r,created_at=UTC_CREATED,updated_at=UTC_UPDATED,name="wrong"),"ruleset-name-mismatch"),
  (lambda r:dict(r,created_at=UTC_CREATED,updated_at=UTC_UPDATED,bypass_actors=[{}]),"ruleset-bypass-present"),
  (lambda r:dict(r,created_at=UTC_CREATED,updated_at=UTC_UPDATED,conditions={}),"ruleset-conditions"),
 )
 for change,reason in cases:
  with tempfile.TemporaryDirectory() as td:
   q,e,s,o=fixture(Path(td));response_mutation(q,change)
   need(invoke(q,e)==hold(reason) and len(q.read_requests)==7 and not q.write_requests,"fixed dual negative "+reason);negative+=1
 def hidden(r):
  z=dict(r,created_at=UTC_CREATED,updated_at=UTC_UPDATED);del z["bypass_actors"];return z
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td));response_mutation(q,hidden);need(invoke(q,e)==dict(basic,ruleset_comparison=literal_receipt(s,o,UTC_CREATED,UTC_UPDATED)),"owner-attested positive");positive+=1
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td),hidden=False);response_mutation(q,hidden);need(invoke(q,e)==hold("ruleset-bypass-hidden"),"unapproved hidden");negative+=1
 # Before-token owner proof/schema/digest/extra-field/old-kind tampering.
 for case in ("owner-created","owner-name","raw-digest","semantic-digest","history-actor","history-time","history-digest","extra","old-kind","operator","ttl"):
  with tempfile.TemporaryDirectory() as td:
   q,e,s,o=fixture(Path(td));obj=json.loads(base64.b64decode(e["LEDGER_DUAL_DIAGNOSTIC_B64"]));a=obj["setup"];b=obj["operator"]
   if case=="owner-created":a["owner_public_raw"]["created_at"]=UTC_CREATED
   elif case=="owner-name":a["owner_public_raw"]["name"]="wrong"
   elif case=="raw-digest":a["ruleset_public_sha256"]=b["ruleset_public_sha256"]="9"*64
   elif case=="semantic-digest":a["ruleset_semantic_public_sha256"]=b["ruleset_semantic_public_sha256"]="9"*64
   elif case=="history-actor":a["owner_history"]["actor_id"]=9
   elif case=="history-time":a["owner_history"]["updated_at"]="2027-01-01T02:51:55.427Z"
   elif case=="history-digest":a["owner_history_sha256"]=b["owner_history_sha256"]="9"*64
   elif case=="extra":a["exact_two_synthetic_writes_accepted"]=True
   elif case=="old-kind":obj["kind"]="ledger-expiring-diagnostic-v11"
   elif case=="operator":b["read_only_scope_confirmed"]=False
   else:a["expires_at"]=1030
   a["operator_sha256"]=digest(b);e["LEDGER_DUAL_DIAGNOSTIC_B64"]=enc(obj)
   need(invoke(q,e)["result"]=="HOLD" and q.tokens==0 and not q.read_requests,"typed tamper "+case);negative+=1
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td));e["GITHUB_RUN_ID"]="75"
  need(invoke(q,e)==hold("preflight-receipt-binding","none","receipt") and q.tokens==0,"cross-run receipt before token");negative+=1
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td));obj=json.loads(base64.b64decode(e["LEDGER_DUAL_DIAGNOSTIC_B64"]));obj["setup"]["workflow_blob"]="9"*64
  e["LEDGER_DUAL_DIAGNOSTIC_B64"]=enc(obj)
  e["LEDGER_DUAL_PREFLIGHT_B64"]=enc(pre.decide(e,122))
  need(invoke(q,e)["result"]=="HOLD" and q.tokens==0,"exact workflow source binding");negative+=1
 # Actual duplicate owner envelope and raw wire response strict rejection.
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td));raw_input=base64.b64decode(e["LEDGER_DUAL_DIAGNOSTIC_B64"])
  e["LEDGER_DUAL_DIAGNOSTIC_B64"]=base64.b64encode(raw_input.replace(b'"kind":',b'"kind":"duplicate","kind":',1)).decode()
  need(invoke(q,e)["result"]=="HOLD" and q.tokens==0,"duplicate owner JSON");negative+=1
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td));prior_factory=q.read_factory
  def factory(*args,**kwargs):
   inner=prior_factory(*args,**kwargs)
   class Conn:
    sock=None
    def request(self,method,path,body,headers):self.path=path;inner.request(method,path,body,headers)
    def getresponse(self):
     response=inner.getresponse()
     if self.path.endswith("/rulesets/31013176"):
      response.body=response.body[:-1]+b',"created_at":"2027-01-01T02:51:55.327Z"}';response.headers["Content-Length"]=str(len(response.body))
     return response
    def close(self):inner.close()
   return Conn()
  q.read_factory=factory
  need(invoke(q,e)==hold("provider-read-unverified") and len(q.read_requests)==7,"duplicate provider raw");negative+=1
 # Later failure or sticky clock never emits comparison.
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td));original=q.svc.response
  def response(method,path,body):
   data=original(method,path,body)
   if path.endswith("/rulesets/31013176"):return dict(data,created_at=UTC_CREATED,updated_at=UTC_UPDATED)
   if path.endswith("/environments/release-ledger-cas-pilot-20261231-01"):return dict(data,can_admins_bypass=True)
   return data
  q.svc.response=response
  need(invoke(q,e)==hold("environment-admin-bypass","environment") and len(q.read_requests)==8,"later failure no receipt");negative+=1
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td));now=[122]
  def expire(r):now[0]=182;return dict(r,created_at=UTC_CREATED,updated_at=UTC_UPDATED)
  response_mutation(q,expire)
  need(invoke(q,e,clock=lambda:now[0])==hold("invocation-clock","ruleset","clock") and len(q.read_requests)==7,"clock priority");negative+=1
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td));original=q.svc.response;n=[0]
  def response(method,path,body):
   data=original(method,path,body)
   if path.endswith("/rulesets/31013176"):return dict(data,created_at=UTC_CREATED,updated_at=UTC_UPDATED)
   if path.endswith("/git/ref/heads/main"):
    n[0]+=1
    if n[0]==2:data["object"]["sha"]="9"*40
   return data
  q.svc.response=response
  need(invoke(q,e)==hold("native-main-fence","main_ref","live-fence-after") and len(q.read_requests)==18,"final source fence no receipt");negative+=1
 # Bounded independent admission conjunction, all eight facts required.
 worlds=admitted=fp=fn=0
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td))
  for facts in itertools.product((False,True),repeat=8):
   owner,attempt,source,kind,history,operator,clock,receipt=facts
   env=dict(e);obj=json.loads(base64.b64decode(e["LEDGER_DUAL_DIAGNOSTIC_B64"]))
   if not owner:env["GITHUB_ACTOR_ID"]="9"
   if not attempt:env["GITHUB_RUN_ATTEMPT"]="2"
   if not source:env["GITHUB_SHA"]="9"*40
   if not kind:obj["kind"]="ledger-expiring-diagnostic-v11"
   if not history:obj["setup"]["owner_history"]["version_id"]=0
   if not operator:obj["operator"]["read_only_scope_confirmed"]=False
   obj["setup"]["operator_sha256"]=digest(obj["operator"])
   env["LEDGER_DUAL_DIAGNOSTIC_B64"]=enc(obj)
   if not receipt:env["LEDGER_DUAL_PREFLIGHT_B64"]="e30="
   try:
    actual=pre.decide(env,122 if clock else 182);entry.retained(env,actual,obj["setup"]);got=True
   except Exception:got=False
   want=all(facts);worlds+=1;admitted+=got;fp+=got and not want;fn+=want and not got
 need((worlds,admitted,fp,fn)==(256,1,0,0),"finite owner admission")
 # Actual shell first gate and exact runtime from its receipt.
 with tempfile.TemporaryDirectory() as td:
  root=Path(td);shell=prior.PortableShell(root/"shell");q,e,s,o=fixture(root,int(time.time()))
  f=root/"output";f.write_bytes(b"");e.update(RUNNER_TEMP=str(root),GITHUB_OUTPUT=str(f))
  value=shell_run(shell,script,e,f,True);shells+=1
  e["LEDGER_DUAL_PREFLIGHT_B64"]=value;observed=json.loads(base64.b64decode(value))
  need(invoke(q,e,clock=observed["checked_at"])["result"]=="DIAGNOSTIC_READ_ONLY","actual shell-to-native")
  for k,v in (("GITHUB_ACTOR_ID","9"),("GITHUB_RUN_ATTEMPT","2"),("LEDGER_DUAL_DIAGNOSTIC_B64",q.env["LEDGER_PILOT_SETUP_B64"])):
   f.write_bytes(b"");shell_run(shell,script,dict(e,**{k:v}),f,False);shells+=1
 # Actual source/workflow omission controls. A hash pin alone is not proof
 # of semantic admission, so mutate actual pure source and cached gate.
 source=raw(HERE/"diagnostic_precheck_v14.py").decode()
 for anchor,replacement,case in (
  (' and obj["kind"]==KIND','',"kind"),
  ('and s["issued_at"]<=o["checked_at"]<=now<s["expires_at"]','and s["issued_at"]<=o["checked_at"]<=now',"expiry"),
 ):
  need(source.count(anchor)==1,"source gate mutant")
  ns={"__name__":"inert_precheck_mutant"};exec(compile(source.replace(anchor,replacement),"inert mutant","exec"),ns)
  with tempfile.TemporaryDirectory() as td:
   q,e,s,o=fixture(Path(td));now=122
   if case=="kind":
    obj=json.loads(base64.b64decode(e["LEDGER_DUAL_DIAGNOSTIC_B64"]));obj["kind"]="ledger-expiring-diagnostic-v11";e["LEDGER_DUAL_DIAGNOSTIC_B64"]=enc(obj)
   else:now=182
   try:pre.decide(e,now)
   except ValueError:pass
   else:raise RuntimeError("original gate escaped")
   need(ns["decide"](e,now)["kind"]==pre.KIND,"actual omission");mutants+=1
 # Typed history and separate semantic digest mutation witnesses. Recompute
 # legitimate attacker-controlled digest fields so the intended omitted
 # validation, not a stale binding, is the reason a mutant admits.
 for anchor,replacement,case in (
  ("and canonical(hist)==canonical(OWNER_HISTORY)","and True","history"),
  ('and digest(semantic_public(owner))==s["ruleset_semantic_public_sha256"]',"and True","semantic"),
 ):
  need(source.count(anchor)==1,"typed source mutant")
  ns={"__name__":"inert_typed_mutant"};exec(compile(source.replace(anchor,replacement),"inert mutant","exec"),ns)
  with tempfile.TemporaryDirectory() as td:
   q,e,s,o=fixture(Path(td));obj=json.loads(base64.b64decode(e["LEDGER_DUAL_DIAGNOSTIC_B64"]));a=obj["setup"];b=obj["operator"]
   if case=="history":
    a["owner_history"]["actor_id"]=9;a["owner_history_sha256"]=b["owner_history_sha256"]=digest(a["owner_history"])
   else:a["ruleset_semantic_public_sha256"]=b["ruleset_semantic_public_sha256"]="9"*64
   a["operator_sha256"]=digest(b);e["LEDGER_DUAL_DIAGNOSTIC_B64"]=enc(obj)
   try:pre.decide(e,122)
   except ValueError:pass
   else:raise RuntimeError("typed original escaped")
   need(ns["decide"](e,122)["kind"]==pre.KIND,"typed mutant witness");mutants+=1
 # Exact cached original-gate omission on bypass must be detected.
 source=raw(HERE/"ruleset_dual_v14.py").decode();anchor="result=diag.read_rules(replay,s)"
 need(source.count(anchor)==1,"cached gate mutant anchor")
 ns={"__name__":"inert_gate_mutant"};exec(compile(source.replace(anchor,'result={"synthetic":"omitted"};replay.index=2'),"inert mutant","exec"),ns)
 with tempfile.TemporaryDirectory() as td:
  q,e,s,o=fixture(Path(td));response_mutation(q,lambda r:dict(r,created_at=UTC_CREATED,updated_at=UTC_UPDATED,bypass_actors=[{}]))
  reader=entry.DiagnosticNativeHTTP("synthetic-token",s,o,74,122,q.read_factory)
  got=ns["read_rules"](reader,s,o);need(got[1]["timestamps"]["created_at"]["comparison"]=="equivalent-instant","bypass omission");mutants+=1
 # Coordinated omission of independent/compensating dual-instant checks
 # admits genuine created-at nanosecond drift in the mutant. Individual
 # omissions remain bounded safety survivors, not claimed killed.
 a=('if not equal:',"if False:")
 b=('owner_semantic==job_semantic==s["ruleset_semantic_public_sha256"]','owner_semantic==s["ruleset_semantic_public_sha256"]')
 c=('need(pre.instant(observed)==pre.instant(expected),"dual-instant")','pass')
 def dual_mutant(changes):
  text=source
  for before,after in changes:
   need(text.count(before)==1,"dual omission anchor")
   text=text.replace(before,after)
  namespace={"__name__":"inert_dual_mutant"};exec(compile(text,"inert dual mutant","exec"),namespace)
  return namespace["read_rules"]
 redundant_worlds=redundant_fp=redundant_fn=reason_differences=survivors=0
 variants=(
  (lambda r:r,True),
  (lambda r:dict(r,created_at=UTC_CREATED,updated_at=UTC_UPDATED),True),
  (lambda r:dict(r,created_at="2027-01-01T02:51:55.327000001Z",updated_at=UTC_UPDATED),False),
  (lambda r:dict(r,created_at=UTC_CREATED,updated_at="2027-01-01T02:51:55.357000001Z"),False),
  (lambda r:dict(r,created_at=UTC_CREATED,updated_at=UTC_UPDATED,bypass_actors=[{}]),False),
 )
 def direct(fn,change):
  with tempfile.TemporaryDirectory() as td:
   q,e,s,o=fixture(Path(td));response_mutation(q,change)
   reader=entry.DiagnosticNativeHTTP("synthetic-token",s,o,74,122,q.read_factory)
   try:result=fn(reader,s,o);accepted=True;reason=None
   except Exception as error:
    accepted=False;result=None;reason=error.code if type(error) is diag.RulesetFieldDiagnostic else "unknown"
   need(len(q.read_requests)==2 and not q.write_requests,"dual redundant actual read bound")
   return accepted,result,reason
 for change in (a,b,c):
  mutant=dual_mutant((change,));survivors+=1
  for variant,want in variants:
   original,old_result,old_reason=direct(dual.read_rules,variant)
   accepted,result,reason=direct(mutant,variant)
   need(original is want,"independent literal dual acceptance")
   redundant_worlds+=1;redundant_fp+=accepted and not want;redundant_fn+=want and not accepted
   if accepted:need(result==old_result,"unchanged accepted raw evidence")
   else:reason_differences+=reason!=old_reason
 need((redundant_worlds,redundant_fp,redundant_fn)==(15,0,0),"bounded compensating dual guards")
 coordinated=dual_mutant((a,b,c))
 accepted,result,_=direct(coordinated,variants[2][0])
 need(accepted and result[1]["owner_semantic_public_sha256"]!=result[1]["job_semantic_public_sha256"],"coordinated real drift omission")
 mutants+=1
 for a,b in ((b"contents: read",b"contents: write"),(b"workflow_dispatch:",b"push:"),(b"timeout-minutes: 5",b"timeout-minutes: 6")):
  data=raw(ROOT/ACTIVE);need(a in data,"workflow mutant")
  try:shape(data.replace(a,b,1))
  except ValueError:mutants+=1
  else:raise RuntimeError("workflow mutant escaped")
 output=[];need(entry.main([],env={},emit=output.append)==2 and json.loads(output[0])==hold("unknown","none","unknown"),"default CLI HOLD");negative+=1
 return {"admission_worlds":worlds,"admitted":admitted,"FP":fp,"FN":fn,"positive":positive,"negative":negative,"actual_shell":shells,"mutants":mutants,"redundant_single_guard_survivors":survivors,"redundant_worlds":redundant_worlds,"redundant_FP":redundant_fp,"redundant_FN":redundant_fn,"redundant_reason_differences":reason_differences,"writer_calls":0,"actual_hosted":False,"write_authority":False}

if __name__=="__main__":
 args=sys.argv[1:]
 if len(args)==1 and args[0].startswith("--historical-"):print(json.dumps(historical(args[0][2:]),sort_keys=True))
 elif not args:print(json.dumps(controls(),sort_keys=True))
 else:raise SystemExit(2)
