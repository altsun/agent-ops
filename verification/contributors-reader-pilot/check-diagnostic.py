"""L3 exact diagnostic failure protocol: independent literal expectations.
No live runner, token, HTTP client, provider call or workflow invocation.
"""
import contextlib
import importlib.util
import io
import json
from itertools import product
from pathlib import Path
import subprocess
import sys
import types
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"scripts/run-contributors-reader-pilot.py"
spec=importlib.util.spec_from_file_location("existing",Path(__file__).with_name("check.py"))
existing=importlib.util.module_from_spec(spec);spec.loader.exec_module(existing)
q=existing.q
ENV=existing.ENV
TOKEN=existing.TOKEN
_,BIND=q.context(ENV)
RAW="SYNTHETIC_DO_NOT_EMIT"
# Independent literal protocol: only these four child failure stages transfer;
# all other nonzero, invalid or ambiguous child receipts stay CHILD_RESULT.
WORKER=("WORKER_LOAD","WORKER_TRANSPORT","WORKER_OBSERVE","RECEIPT")
ALL=("INVOCATION","CONTEXT","TOKEN_FORMAT","CHILD_START","CHILD_DEADLINE",
     "CHILD_RESULT","CHILD_TERMINATION",*WORKER)


def need(ok,message):
    if not ok:raise RuntimeError(message)


def expected(stage):
    return {"status":"HOLD","evidence":"NO_ACCEPTED_RECEIPT",
            "writer_authority":False,"permission_verified":False,
            "actual_provider_calls":"UNKNOWN",
            "diagnostic_schema":"contributors-pilot-hold-v1","failure_stage":stage}


def error():
    raise ValueError(RAW)


class NeverRead:
    def read(self,*args):raise RuntimeError("unexpected stdin read")


def entry(mod,stage):
    args=["--manual"];env=ENV;stream=io.BytesIO(TOKEN)
    if stage=="INVOCATION":args=[];stream=NeverRead()
    if stage=="CONTEXT":env={**ENV,"GITHUB_ACTOR_ID":"0"};stream=NeverRead()
    if stage=="TOKEN_FORMAT":stream=io.BytesIO(b"fictional invalid")
    if stage in WORKER:args=["--worker"]
    # Worker receives synthetic stubs only, no real transport constructor.
    def transport(*args):
        if stage=="WORKER_TRANSPORT":error()
        return object()
    def modules():
        if stage=="WORKER_LOAD":error()
        return object(),types.SimpleNamespace(HttpsGet=transport),object(),object()
    def observe(*args,**kwargs):
        if stage=="WORKER_OBSERVE":error()
        return {"not_a_receipt":RAW}
    def supervisor(*args,**kwargs):
        if stage in ("INVOCATION","CONTEXT","TOKEN_FORMAT"):raise SystemExit("unexpected child")
        raise mod.DiagnosticHold(stage)
    with patch.object(mod,"modules",modules),patch.object(mod,"run_plan",observe),patch.object(mod,"supervise",supervisor),contextlib.redirect_stdout(io.StringIO()) as out:
        rc=mod.main(args,env,stream)
    text=out.getvalue()
    return rc,json.loads(text),text


def subprocess_failure(mod,stage):
    # Actual subprocess, fictional fixed payload only. Never use the live worker.
    payload=json.dumps(expected("WORKER_LOAD"))
    rc=1
    if stage=="CHILD_RESULT":payload=json.dumps({"status":"HOLD","failure_stage":RAW})
    if stage=="RECEIPT":rc=0
    code="import sys;sys.stdin.buffer.read();sys.stdout.write("+repr(payload)+");sys.exit("+str(rc)+")"
    if stage=="CHILD_DEADLINE":
        code="import time;time.sleep(30)"
    cmd=[sys.executable,"-I","-B","-c",code]
    try:mod.supervise(cmd,ENV,TOKEN,BIND,synthetic=True,timeout=0.5 if stage=="CHILD_DEADLINE" else 5)
    except mod.DiagnosticHold as exc:return exc.stage
    raise RuntimeError("failed child admitted")


class FakeProcess:
    def __init__(self,exitcode,payload):self.returncode=exitcode;self.raw=payload
    def communicate(self,*args,**kwargs):return self.raw,None
    def poll(self):return self.returncode


def model_case(mod,stage,rc,shape):
    value=expected(stage)
    if shape=="extra":value["unexpected"]=RAW
    if shape=="numeric_bool":value["writer_authority"]=0
    if shape=="wrong_evidence":value["evidence"]=RAW
    if shape=="wrong_schema":value["diagnostic_schema"]=RAW
    if shape=="wrong_calls":value["actual_provider_calls"]=False
    raw=json.dumps(value).encode()
    if shape=="duplicate":raw=raw[:-1]+b',"failure_stage":"WORKER_LOAD"}'
    if shape=="oversized":raw=b"x"*2049
    if shape=="malformed":raw=b"{"
    proc=FakeProcess(rc,raw)
    with patch.object(mod.subprocess,"Popen",return_value=proc):
        try:mod.supervise(["fictional"],ENV,TOKEN,BIND,synthetic=True,timeout=5)
        except mod.DiagnosticHold as exc:return exc.stage
    return "ADMITTED"


def expected_case(stage,rc,shape):
    # Literal decision table: nonzero is never success. Only exact known
    # worker report from exit1 transfers its category. Zero exit with valid
    # JSON enters success schema validation; invalid JSON never does.
    if shape in ("duplicate","oversized","malformed"):return "CHILD_RESULT"
    if rc==0:return "RECEIPT"
    if rc==1 and shape=="exact" and stage in WORKER:return stage
    return "CHILD_RESULT"


def start_failure(mod):
    with patch.object(mod.subprocess,"Popen",side_effect=OSError(RAW)):
        try:mod.supervise(["fictional"],ENV,TOKEN,BIND,timeout=5)
        except mod.DiagnosticHold as error:return error.stage
    return "ADMITTED"


def termination_failure(mod):
    class Process:
        returncode=None
        def poll(self):return None
        def communicate(self,*args,**kwargs):raise subprocess.TimeoutExpired("fictional",0.01)
        def kill(self):raise OSError(RAW)
    with patch.object(mod.subprocess,"Popen",return_value=Process()):
        try:mod.supervise(["fictional"],ENV,TOKEN,BIND,timeout=5)
        except mod.DiagnosticHold as error:return error.stage
    return "ADMITTED"


def main():
    for stage in ALL:
        rc,obj,text=entry(q,stage)
        need(rc==1 and obj==expected(stage) and len(text.encode())<=2048 and RAW not in text
             and TOKEN.decode() not in text,"entry literal "+stage)
    need(start_failure(q)=="CHILD_START","start")
    need(termination_failure(q)=="CHILD_TERMINATION","termination")
    for stage in ("WORKER_LOAD","CHILD_RESULT","RECEIPT","CHILD_DEADLINE"):
        need(subprocess_failure(q,stage)==stage,"actual child "+stage)
    shapes=("exact","extra","numeric_bool","wrong_evidence","wrong_schema","wrong_calls","duplicate","oversized","malformed")
    worlds=fp=fn=wrong=0
    for stage,rc,shape in product((*ALL,RAW),(0,1,2,-9),shapes):
        want=expected_case(stage,rc,shape)
        got=model_case(q,stage,rc,shape)
        fp+=int(got=="ADMITTED");fn+=int(want=="ADMITTED" and got!="ADMITTED");wrong+=int(want!=got);worlds+=1
    need(worlds==432 and fp==fn==wrong==0,"bounded independent table")
    # Existing checker separately witnesses valid live-shaped parent success
    # and actual synthetic child success, so failure-only table is nonvacuous.
    # Mutate actual stage assignments and protocol guards, never live authority.
    source=SOURCE.read_text(encoding="utf-8")
    prefix,main_source=source.split("def main(argv=None,env=None,stream=None):",1)
    mutants=0
    def mutant(text):
        m=types.ModuleType("diagnostic_mutant");m.__file__=str(SOURCE)
        exec(compile(text,"<diagnostic mutant>","exec"),m.__dict__);return m
    for stage in ("INVOCATION","CONTEXT","TOKEN_FORMAT","WORKER_LOAD","WORKER_TRANSPORT","WORKER_OBSERVE","RECEIPT"):
        anchor='stage="'+stage+'"'
        need(main_source.count(anchor)==1,"entry mutation anchor")
        alt="CHILD_RESULT" if stage!="CHILD_RESULT" else "INVOCATION"
        m=mutant(prefix+"def main(argv=None,env=None,stream=None):"+main_source.replace(anchor,'stage="'+alt+'"'))
        need(entry(m,stage)[1]!=expected(stage),"entry stage surviving mutant");mutants+=1
    for old,new,witness,want in (
      ('stage="CHILD_START"','stage="CHILD_RESULT"',start_failure,"CHILD_START"),
      ('raise DiagnosticHold("CHILD_DEADLINE") from None','raise DiagnosticHold("CHILD_RESULT") from None',lambda m:subprocess_failure(m,"CHILD_DEADLINE"),"CHILD_DEADLINE"),
      ('stage="CHILD_RESULT"\n        need(0<len(raw)','stage="RECEIPT"\n        need(0<len(raw)',lambda m:model_case(m,"WORKER_LOAD",1,"malformed"),"CHILD_RESULT"),
      ('raise DiagnosticHold("CHILD_TERMINATION") from None','raise DiagnosticHold("CHILD_RESULT") from None',termination_failure,"CHILD_TERMINATION"),
      ('stage="RECEIPT"\n        return validate_receipt','stage="CHILD_RESULT"\n        return validate_receipt',lambda m:model_case(m,"WORKER_LOAD",0,"exact"),"RECEIPT"),
      ('stage not in WORKER_STAGES','stage not in STAGES',lambda m:model_case(m,"TOKEN_FORMAT",1,"exact"),"CHILD_RESULT"),
      ('type(value[k]) is not type(v) or value[k]!=v','value[k]!=v',lambda m:model_case(m,"WORKER_LOAD",1,"numeric_bool"),"CHILD_RESULT"),
      ('if proc.returncode==1 else None','if proc.returncode!=0 else None',lambda m:model_case(m,"WORKER_LOAD",2,"exact"),"CHILD_RESULT"),
      ('found or stage','stage',lambda m:model_case(m,"WORKER_LOAD",1,"exact"),"WORKER_LOAD"),
      ('set(value)!=set(expected) or any','False or any',lambda m:model_case(m,"WORKER_LOAD",1,"extra"),"CHILD_RESULT")):
        need(source.count(old)==1,"supervisor mutation anchor")
        need(witness(mutant(source.replace(old,new)))!=want,"supervisor surviving mutant");mutants+=1
    need(q.hold_receipt(RAW)==expected("CHILD_RESULT"),"unknown stage refused")
    for old,new,witness in (
      ('stage=error.stage','stage="CHILD_RESULT"',lambda m:entry(m,"CHILD_START")[1]!=expected("CHILD_START")),
      ('stage if type(stage) is str and stage in STAGES else "CHILD_RESULT"','stage',lambda m:m.hold_receipt(RAW)!=expected("CHILD_RESULT")),
      ('"actual_provider_calls":"UNKNOWN"','"actual_provider_calls":False',lambda m:entry(m,"CONTEXT")[1]!=expected("CONTEXT"))):
        need(source.count(old)==1,"privacy mutation anchor")
        need(witness(mutant(source.replace(old,new))),"privacy surviving mutant");mutants+=1
    print(json.dumps({"worlds":worlds,"FP":fp,"FN":fn,"wrong_stage":wrong,"entry_controls":len(ALL),
          "actual_child_controls":4,"start_termination_controls":2,"mutants_killed":mutants,
          "survivors":0,"actual_provider_calls":0},sort_keys=True))


if __name__=="__main__":main()
