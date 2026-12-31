"""Disposable process fixture. Never executes Docker or other external program."""
import json
import os
import sys
import time
from pathlib import Path

IMAGE="semgrep/semgrep:1.188.0@sha256:6b9720fe4840fd9469f9189ce61a8cfa5ff6200c786e7ef5a822c3ec58f880c8"
DIGEST="semgrep/semgrep@sha256:"+IMAGE.rsplit("@sha256:",1)[1]
path=Path(os.environ["MOCK_STATE"])
mode=os.environ["MOCK_MODE"]
state=json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"containers":{},"trace":[]}
a=sys.argv[1:]; state["trace"].append(a)
if "SYNTHETIC_UNWANTED" in os.environ:
    raise SystemExit(77)
cs=state["containers"]


def save():
    path.write_text(json.dumps(state),encoding="utf-8")


def emit(data=b"",rc=0,err=b""):
    save(); sys.stdout.buffer.write(data); sys.stderr.buffer.write(err); raise SystemExit(rc)


if a[:2]==["image","inspect"]:
    emit(json.dumps([DIGEST if mode!="image" else "other"]).encode())
elif a[0]=="ps":
    name=a[4][7:-1]
    emit("".join(k+"\n" for k,v in cs.items() if v["name"]==name).encode())
elif a[0]=="create":
    name=a[2]
    fixture=name.endswith("-fixture")
    bad=(mode.removeprefix("fixture-") if fixture and mode.startswith("fixture-") else
         mode.removeprefix("source-") if not fixture and mode.startswith("source-") else "ok")
    if bad=="ambiguous":
        save(); time.sleep(4); emit()
    cid=("a" if fixture else "b")*64
    cs[cid]={"name":name,"label":name if bad!="foreign" else "foreign","running":False,"bad":bad}
    if bad=="partial": emit(rc=1,err=b"dummy")
    emit((cid+"\n").encode())
elif a[:2]==["container","inspect"]:
    cid=a[-1]; v=cs[cid]
    if a[-2]=="{{.State.Running}}":
        emit(b"true\n" if v["running"] else b"false\n")
    emit(f'{cid} /{v["name"]} {v["label"]} {IMAGE}\n'.encode())
elif a[0]=="start":
    cid=a[-1]; v=cs[cid]
    if v["bad"]=="timeout":
        v["running"]=True; save(); time.sleep(4); emit()
    if v["name"].endswith("-fixture"):
        source="src/fixture.mjs"
        results=[{"check_id":"rules.browser-raw-html","path":"source/"+source,"start":{"line":4}},
                 {"check_id":"rules.browser-dynamic-code","path":"source/"+source,"start":{"line":5}}]
        if v["bad"]=="badreceipt": results[0]["start"]["line"]=3
    else:
        source="src/a.mjs"; results=[]
        if v["bad"]=="badreceipt": source="src/missing.js"
    emit(json.dumps({"errors":[],"paths":{"scanned":["source/"+source],"skipped":[]},"results":results}).encode())
elif a[0]=="stop":
    cid=a[-1]; cs[cid]["running"]=False; emit((cid+"\n").encode())
elif a[0]=="rm":
    cid=a[-1]
    if cs[cid]["bad"]=="rmfail": emit(rc=1,err=b"dummy")
    if cs[cid]["running"]: emit(rc=1,err=b"dummy")
    del cs[cid]; emit((cid+"\n").encode())
else:
    emit(rc=2,err=b"unsupported fixture command")
