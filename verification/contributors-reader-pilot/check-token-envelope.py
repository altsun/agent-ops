"""Independent literal compatibility oracle for opaque synthetic bytes only."""
import contextlib
import hashlib
import importlib.util
import io
import json
from itertools import product
from pathlib import Path
import sys
import types
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"scripts/run-contributors-reader-pilot.py"
spec=importlib.util.spec_from_file_location("p3test",Path(__file__).with_name("check.py"))
existing=importlib.util.module_from_spec(spec);spec.loader.exec_module(existing)
q=existing.q
ENV=existing.ENV
_,BIND=q.context(ENV)
LEGACY=b"ghs_fixture_only_synthetic_0000"
DOTTED=b"synthetic."+b"A"*500+b".-fixture"+b"Z"
# Literal length checked independently: exactly 520 fictional header bytes.
CAP=4096


def need(ok,msg):
    if not ok:raise RuntimeError(msg)


def accepted_read(mod,value):
    try:return mod.token_from(io.BytesIO(value))==value
    except mod.Hold:return False


def accepted_supervisor(mod,value,receipt):
    calls=[]
    class Child:
        returncode=0
        def communicate(self,data,timeout):
            calls.append(data==value)
            return json.dumps(receipt).encode(),None
        def poll(self):return 0
    with patch.object(mod.subprocess,"Popen",return_value=Child()) as spawn:
        try:
            result=mod.supervise(["fictional"],ENV,value,BIND,synthetic=True,timeout=5)
            need(result==receipt and calls==[True],"positive synthetic child exact bytes")
            return True
        except mod.Hold:
            need(spawn.call_count==0 and not calls,"invalid envelope crossed child boundary")
            return False


def worker(mod,value):
    # Real worker entry, actual HttpsGet constructor / bounded reader / planner.
    # Only the HTTPS exchange is replaced by existing fictional transcript.
    ex,_=existing.fixture(existing_text=True)
    transport=existing.t.t
    def wire(instance,route,timeout,cap):
        need(instance._token.encode("ascii")==value,"opaque worker bytes")
        return ex(route,timeout,cap)
    with patch.object(mod,"modules",return_value=(existing.f.m,transport,existing.p.p,existing.ns)),patch.object(transport.HttpsGet,"__call__",wire),contextlib.redirect_stdout(io.StringIO()) as out:
        rc=mod.main(["--worker"],ENV,io.BytesIO(value))
    raw=out.getvalue()
    need(rc==0 and value.decode("ascii") not in raw,"worker mock entry/opaque leak")
    result=json.loads(raw)
    need(result["status"]=="NO_CHANGE" and result["writer_authority"] is False
         and result["permission_verified"] is False and result["read_count"]==len(ex.calls)==len(ex.entries),
         "worker mocked GET complete exact read count")
    return result["read_count"]


def actual_child(mod,value,receipt):
    # Trusted inert child, digest verifies exact private synthetic stdin.
    digest=hashlib.sha256(value).hexdigest()
    code=("import hashlib,sys;data=sys.stdin.buffer.read();"
          "sys.exit(1) if hashlib.sha256(data).hexdigest()!="+repr(digest)+" else None;"
          "sys.stdout.write("+repr(json.dumps(receipt))+")")
    return mod.supervise([sys.executable,"-I","-B","-c",code],ENV,value,BIND,
                         synthetic=True,timeout=5)==receipt


def main():
    need(len(DOTTED)==520,"literal rollover fixture length")
    ex,_=existing.fixture(existing_text=True);receipt=existing.run(q,ex)
    # Finite literal table: length classes and byte classes, independently
    # identified from header-safe ASCII contract. No token-format claim.
    cases=((b"A",True),(b"z",True),(b"0",True),(b"_",True),(b".",True),(b"-",True),
           (b" ",False),(b"\t",False),(b"\n",False),(b"\r",False),(b"\0",False),
           (b"\x7f",False),(b"\xff",False),(b"/",False),(b":",False),(b"=",False))
    worlds=fp=fn=read_mismatch=supervisor_mismatch=0
    for length,(char,safe) in product((0,1,16,511,512,513,520,4095,4096,4097),cases):
        value=char*length
        want=safe and 1<=length<=CAP
        read=accepted_read(q,value);got=accepted_supervisor(q,value,receipt)
        fp+=int(read and not want)+int(got and not want)
        fn+=int(want and not read)+int(want and not got)
        read_mismatch+=int(read!=want);supervisor_mismatch+=int(got!=want);worlds+=1
    need(worlds==160 and fp==fn==read_mismatch==supervisor_mismatch==0,"literal compatibility table")
    positives=(LEGACY,DOTTED,b"A"*CAP)
    for value in positives:
        need(accepted_read(q,value) and accepted_supervisor(q,value,receipt)
             and actual_child(q,value,receipt),"actual stdin compatibility")
    negatives=(b"x\r\ny",b"abc def",b"\xc3\xa9",b"token\x00",b"A"*4097,b"")
    for value in negatives:
        need(not accepted_read(q,value) and not accepted_supervisor(q,value,receipt),"negative envelope")
    for value in positives:
        need(worker(q,value)>0,"actual worker mocked complete GET")
    # Non-ASCII/invalid worker fails before module loading and no raw leak.
    with patch.object(q,"modules",side_effect=RuntimeError("unexpected module")) as loader,contextlib.redirect_stdout(io.StringIO()) as out:
        rc=q.main(["--worker"],ENV,io.BytesIO(b"fictional invalid"))
    need(rc==1 and loader.call_count==0 and json.loads(out.getvalue())["failure_stage"]=="TOKEN_FORMAT"
         and "fictional invalid" not in out.getvalue(),"worker negative")
    source=SOURCE.read_text(encoding="utf-8")
    def mutant(old,new):
        need(source.count(old)==1,"mutation anchor")
        mod=types.ModuleType("token_mutant");mod.__file__=str(SOURCE)
        exec(compile(source.replace(old,new),"<token mutant>","exec"),mod.__dict__);return mod
    mutants=0
    for old,new,witness in (
      ('MAX_TOKEN=4096','MAX_TOKEN=512',lambda m:not accepted_read(m,DOTTED)),
      ('rb"[A-Za-z0-9_.-]+"','rb"ghs_[A-Za-z0-9_]+"',lambda m:not accepted_read(m,DOTTED)),
      ('rb"[A-Za-z0-9_.-]+"','rb"[A-Za-z0-9_.]+"',lambda m:not accepted_read(m,DOTTED)),
      ('0<len(data)<=MAX_TOKEN','0<len(data)',lambda m:accepted_read(m,b"A"*4097)),
      ('stream.read(MAX_TOKEN+1)','stream.read(MAX_TOKEN)',lambda m:m.token_from(io.BytesIO(b"A"*4097))==b"A"*4096),
      ('rb"[A-Za-z0-9_.-]+"','rb"[A-Za-z0-9_. -]+"',lambda m:accepted_read(m,b"a b")),
      ('need(token_envelope(token),"token_size")','pass',lambda m:accepted_supervisor(m,b"bad token",receipt)),
      ('need(token_envelope(data),"token")','pass',lambda m:accepted_read(m,b"bad token"))):
        need(witness(mutant(old,new)),"token surviving mutant");mutants+=1
    print(json.dumps({"worlds":worlds,"FP":fp,"FN":fn,"read_mismatch":read_mismatch,
        "supervisor_mismatch":supervisor_mismatch,"actual_child_positive":3,"mixed_negative":len(negatives),
        "actual_worker_mocked_get_positive":3,"actual_worker_negative":1,"mutants_killed":mutants,
        "survivors":0,"actual_provider_calls":0},sort_keys=True))


if __name__=="__main__":main()
