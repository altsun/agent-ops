"""Offline Git CAS and inert GitHub explicit-expected-head model. No network."""
import base64
import copy
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

REPO="altsun/agent-ops"
REPO_ID=123456 # synthetic literal, never a claim of actual repository ID
WRITER_ID=654321 # independent synthetic signer principal
REF="refs/heads/release-ledger-v1"
GENESIS="1"*40
MAX_EVENTS=2048
MAX_EVENT_BYTES=1024
HEX=re.compile(r"[0-9a-f]{64}")
OID=re.compile(r"[0-9a-f]{40}")
KEYS={"seq","state","owner","nonce","manifest","approval_receipt","run","draft","tag","scope","reservation","receipt","time"}


def need(ok,message):
    if not ok: raise ValueError(message)


def enc(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")


def h(raw):
    return hashlib.sha256(raw).hexdigest()


def intid(x):
    return type(x) is int and 0<x<=2**63-1


def event_path(seq):
    return "ledger/%06d.json"%seq


def row(owner=9,nonce="a"*64,run=21,draft=31,manifest="b"*64,at=100,tag="v1.2.3",approval_receipt="f"*64):
    return {"seq":1,"state":"RESERVED","owner":owner,"nonce":nonce,"manifest":manifest,"approval_receipt":approval_receipt,
            "run":run,"draft":draft,"tag":tag,"scope":h(enc([REPO_ID,draft,tag])),
            "reservation":None,"receipt":None,"time":at}


def validate_chain(snapshot):
    """Only admitted boundary: complete exact chain from owner-pinned genesis.
    Signed-writer and full tree/diff observations represent trusted synthetic
    inputs; they are not real GitHub claims.
    """
    need(type(snapshot) is dict and set(snapshot)=={"repo","repo_id","ref","genesis","head","complete","events"},
         "snapshot-shape")
    need(snapshot["repo"]==REPO and type(snapshot["repo_id"]) is int and snapshot["repo_id"]==REPO_ID and snapshot["ref"]==REF and snapshot["genesis"]==GENESIS
         and snapshot["complete"] is True and type(snapshot["events"]) is list
         and len(snapshot["events"])<=MAX_EVENTS,"snapshot-boundary")
    prev=GENESIS; grants=set();runs={};active={};last_time={};history={};draft_tags={}
    for seq,record in enumerate(snapshot["events"],1):
        need(type(record) is dict and set(record)=={"oid","parents","signature_verified","writer_id","authenticated_approval_receipt","added","modified","deleted"},
             "commit-shape")
        oid=record["oid"]
        need(type(oid) is str and OID.fullmatch(oid) and oid!=GENESIS and oid not in history
             and record["parents"]==[prev] and record["signature_verified"] is True
             and type(record["writer_id"]) is int and record["writer_id"]==WRITER_ID
             and record["modified"]==[] and record["deleted"]==[]
             and type(record["added"]) is dict and set(record["added"])=={event_path(seq)},
             "commit-append-only")
        raw=record["added"][event_path(seq)]
        need(type(raw) is bytes and 0<len(raw)<=MAX_EVENT_BYTES,"event-bytes")
        d=json.loads(raw)
        need(type(d) is dict and set(d)==KEYS and raw==enc(d) and type(d["seq"]) is int and d["seq"]==seq
             and all(intid(d[k]) for k in ("owner","run","draft","time"))
             and all(type(d[k]) is str and HEX.fullmatch(d[k]) and d[k]!="0"*64 for k in ("nonce","manifest","approval_receipt"))
             and record["authenticated_approval_receipt"]==d["approval_receipt"]
             and type(d["tag"]) is str and len(d["tag"])<=40 and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+",d["tag"])
             and d["scope"]==h(enc([REPO_ID,d["draft"],d["tag"]]))
             and d["tag"]==draft_tags.get(d["draft"],d["tag"])
             and d["time"]>=last_time.get(d["draft"],0),"event-identity")
        draft_tags[d["draft"]]=d["tag"]
        key=(d["owner"],d["nonce"])
        if d["state"]=="RESERVED":
            need(d["reservation"] is None and d["receipt"] is None and key not in grants and d["run"] not in runs and d["draft"] not in active,
                 "reservation-conflict")
            grants.add(key);runs[d["run"]]=oid;active[d["draft"]]=oid
        else:
            need(d["state"] in ("COMPLETE","UNCERTAIN") and type(d["reservation"]) is str
                 and type(d["receipt"]) is str and HEX.fullmatch(d["receipt"]) and d["receipt"]!="0"*64
                 and active.get(d["draft"])==d["reservation"] and runs.get(d["run"])==d["reservation"],
                 "terminal-reservation")
            initial=history[d["reservation"]]
            need(all(d[k]==initial[k] for k in ("owner","nonce","manifest","approval_receipt","run","draft","tag","scope")),"terminal-identity")
            del active[d["draft"]]
        last_time[d["draft"]]=d["time"];history[oid]=d;prev=oid
    need(snapshot["head"]==prev,"head-mismatch")
    return history,active


def proposal(snapshot,event):
    validate_chain(snapshot)
    need(len(snapshot["events"])<MAX_EVENTS,"ledger-cap")
    d=dict(event,seq=len(snapshot["events"])+1)
    raw=enc(d)
    # Inert candidate identity, not a prediction of GitHub's real commit SHA.
    oid=h(snapshot["head"].encode()+raw)[:40]
    record={"oid":oid,"parents":[snapshot["head"]],"signature_verified":True,"writer_id":WRITER_ID,
            "authenticated_approval_receipt":d["approval_receipt"],"added":{event_path(d["seq"]):raw},"modified":[],"deleted":[]}
    fake=copy.deepcopy(snapshot);fake["head"]=oid;fake["events"].append(record)
    validate_chain(fake)
    # Official GraphQL shape: one new file; no deletions, no author spoof and
    # explicit expected head; clientMutationId is not idempotency.
    request={"branch":{"repositoryNameWithOwner":REPO,"refName":REF},
             "expectedHeadOid":snapshot["head"],
             "message":{"headline":"release ledger event"},
             "fileChanges":{"additions":[{"path":event_path(d["seq"]),
                                          "contents":base64.b64encode(raw).decode("ascii")}]}}
    return request,record


class Inert:
    def __init__(self,mode="ok"):
        self.current={"repo":REPO,"repo_id":REPO_ID,"ref":REF,"genesis":GENESIS,"head":GENESIS,"complete":True,"events":[]}
        self.mode=mode;self.calls=0
    def read(self):
        return copy.deepcopy(self.current)
    def append(self,request,record):
        self.calls+=1
        need(request["branch"]=={"repositoryNameWithOwner":REPO,"refName":REF},"wrong target")
        if request["expectedHeadOid"]!=self.current["head"]:return {"error":"conflict"}
        if self.mode=="before-timeout":raise OSError("uncertain")
        need(record["parents"]==[self.current["head"]],"bad parent")
        self.current["events"].append(copy.deepcopy(record));self.current["head"]=record["oid"]
        if self.mode=="after-timeout":raise OSError("uncertain")
        if self.mode=="bad-readback":self.current["events"][-1]["signature_verified"]=False
        if self.mode=="ambiguous-result":return {"error":"unknown"}
        return {"commit":record["oid"],"ref":REF}


def append_once(gateway,snapshot,event):
    """No retry and no authorization based on local proposal or response only."""
    try:
        request,record=proposal(snapshot,event)
        response=gateway.append(request,record)
        need(response=={"commit":record["oid"],"ref":REF},"append-result-unverified")
        after=gateway.read();validate_chain(after)
        need(after["head"]==record["oid"] and after["events"]==snapshot["events"]+[record],
             "readback-not-exact")
        return {"result":"RECORDED_PREVIEW","event_oid":record["oid"],"prior_oid":snapshot["head"],
                "event_path":next(iter(record["added"])),"event_sha256":h(next(iter(record["added"].values()))),
                "write_authority":False}
    except (ValueError,KeyError,TypeError,OSError,RecursionError):
        return {"result":"HOLD","event_oid":None,"write_authority":False}


def read_claim(snapshot,receipt):
    try:
        history,active=validate_chain(snapshot)
        need(type(receipt) is dict and receipt.get("result")=="RECORDED_PREVIEW"
             and receipt.get("write_authority") is False,"claim-shape")
        oid=receipt["event_oid"];event=history[oid]
        record=snapshot["events"][event["seq"]-1]
        need(event["state"]=="RESERVED" and active.get(event["draft"])==oid
             and record["parents"]==[receipt["prior_oid"]]
             and receipt["event_path"]==event_path(event["seq"])
             and receipt["event_sha256"]==h(record["added"][receipt["event_path"]]),"claim-binding")
        return True
    except (ValueError,TypeError,KeyError,IndexError,RecursionError):return False


def model_controls():
    count=0
    for mode in ("ok","before-timeout","after-timeout","bad-readback","ambiguous-result"):
        g=Inert(mode);before=g.read();r=append_once(g,before,row())
        need(r["write_authority"] is False and r["result"]==("RECORDED_PREVIEW" if mode=="ok" else "HOLD")
             and g.calls==1,"reservation result")
        if mode in ("ok","after-timeout","ambiguous-result"):
            g.mode="ok";old=g.calls
            need(append_once(g,g.read(),row())["result"]=="HOLD" and g.calls==old,"same grant/run replay")
            fresh=row(nonce="c"*64,run=22,at=101)
            need(append_once(g,g.read(),fresh)["result"]=="HOLD" and g.calls==old,"crash active draft")
            if mode=="ok":
                # Successful authenticated terminal receipt may be appended.
                reservation=r["event_oid"]
                need(read_claim(g.read(),r),"fresh active claim")
                need(not read_claim(g.read(),dict(r,event_sha256="0"*64)),"wrong claim digest")
                terminal=dict(row(),state="UNCERTAIN",reservation=reservation,receipt="e"*64,time=101)
                need(append_once(g,g.read(),terminal)["result"]=="RECORDED_PREVIEW","terminal")
                need(not read_claim(g.read(),r),"terminal no active claim")
                need(append_once(g,g.read(),row(nonce="d"*64,run=23,at=100))["result"]=="HOLD","rollback")
                need(append_once(g,g.read(),row(nonce="d"*64,run=23,at=102))["result"]=="RECORDED_PREVIEW","fresh run")
                count+=6
            count+=2
        count+=1
    g=Inert();old=g.read()
    need(append_once(g,old,row())["result"]=="RECORDED_PREVIEW","first competitor")
    need(append_once(g,old,row(nonce="c"*64,run=22,draft=32))["result"]=="HOLD" and g.calls==2,"stale competing expected head")
    count+=2
    for mode in ("incomplete","wrong-ref","wrong-repo-id","genesis","head","parent","unsigned","unknown-writer","other-writer","approval-receipt","modified","deleted","extra","malformed"):
        g=Inert();need(append_once(g,g.read(),row())["result"]=="RECORDED_PREVIEW","witness")
        s=g.read();r=s["events"][0]
        if mode=="incomplete":s["complete"]=False
        elif mode=="wrong-ref":s["ref"]="refs/heads/main"
        elif mode=="wrong-repo-id":s["repo_id"]=123457
        elif mode=="genesis":s["genesis"]="f"*40
        elif mode=="head":s["head"]="f"*40
        elif mode=="parent":r["parents"]=["f"*40]
        elif mode=="unsigned":r["signature_verified"]=False
        elif mode=="unknown-writer":r["writer_id"]=None
        elif mode=="other-writer":r["writer_id"]=987654
        elif mode=="approval-receipt":r["authenticated_approval_receipt"]="0"*64
        elif mode=="modified":r["modified"]=["ledger/000001.json"]
        elif mode=="deleted":r["deleted"]=["ledger/000001.json"]
        elif mode=="extra":r["added"]["unexpected"]=b"x"
        elif mode=="malformed":r["added"][event_path(1)]=b'{"x":1}'
        need(append_once(g,s,row(nonce="c"*64,run=22,draft=32))["result"]=="HOLD" and g.calls==1,"invalid chain "+mode)
        count+=1
    # Independent bounded identity oracle: after terminal, admit iff new
    # run+new owner/nonce, not time rollback. No state inference on failure.
    g=Inert();r=append_once(g,g.read(),row());t=dict(row(),state="COMPLETE",reservation=r["event_oid"],receipt="e"*64)
    need(append_once(g,g.read(),t)["result"]=="RECORDED_PREVIEW","oracle anchor")
    base=g.read();fp=fn=admit=worlds=0
    for owner,nonce,run,at in itertools.product((9,10),("a"*64,"c"*64),(21,22),(99,100,101)):
        trial=Inert();trial.current=copy.deepcopy(base)
        want=run==22 and (owner!=9 or nonce!="a"*64) and at>=100
        actual=append_once(trial,trial.read(),row(owner=owner,nonce=nonce,run=run,at=at))["result"]=="RECORDED_PREVIEW"
        fp+=actual and not want;fn+=want and not actual;admit+=actual;worlds+=1
    need((worlds,admit,fp,fn)==(24,6,0,0),"identity oracle")
    return count,worlds,admit,fp,fn


def mutation_controls():
    source=Path(__file__).read_text(encoding="utf-8")
    cases=[
        ('key not in grants','True','grant'),
        ('d["run"] not in runs','True','run'),
        ('d["draft"] not in active','True','active'),
        ('record["modified"]==[]','True','modify'),
        ('record["signature_verified"] is True','True','unsigned'),
        ('record["writer_id"]==WRITER_ID','True','other-writer'),
        ('record["authenticated_approval_receipt"]==d["approval_receipt"]','True','approval-receipt'),
        ('d["time"]>=last_time.get(d["draft"],0)','True','clock'),
        ('d["tag"]==draft_tags.get(d["draft"],d["tag"])','True','tag'),
        ('receipt["event_sha256"]==h(record["added"][receipt["event_path"]])','True','receipt'),
        ('after["head"]==record["oid"] and after["events"]==snapshot["events"]+[record]','True','readback')
    ]
    # mutate only implementation, not mutation list/test string by slicing.
    source=source[:source.index("\ndef mutation_controls")]+source[source.index("\ndef local_git"):source.index('\nif __name__=="__main__"')]
    for old,new,mode in cases:
        need(source.count(old)==1,"mutation anchor "+mode)
        m={"__name__":"inert_mutant"}
        exec(compile(source.replace(old,new),str(__file__),"exec"),m)
        trial=m["Inert"]();append=m["append_once"];mk=m["row"]
        r=append(trial,trial.read(),mk());need(r["result"]=="RECORDED_PREVIEW","mutant baseline")
        if mode=="receipt":
            need(m["read_claim"](trial.read(),dict(r,event_sha256="0"*64)),"wrong receipt admitted")
            continue
        if mode in ("modify","unsigned","other-writer","approval-receipt"):
            snap=trial.read()
            if mode=="modify":snap["events"][0]["modified"]=["prior"]
            elif mode=="unsigned":snap["events"][0]["signature_verified"]=False
            elif mode=="other-writer":snap["events"][0]["writer_id"]=987654
            else:snap["events"][0]["authenticated_approval_receipt"]="0"*64
            m["validate_chain"](snap)
            continue
        if mode=="readback":
            # Trusted-looking but divergent accepted response: readback lacks
            # own new event. Returned metadata alone is insufficient.
            trial=m["Inert"]()
            orig=trial.append
            def fake(req,record):
                response=orig(req,record)
                trial.current["events"].clear();trial.current["head"]=GENESIS
                return response
            trial.append=fake
            need(append(trial,trial.read(),mk())["result"]=="RECORDED_PREVIEW","readback omission witness")
            continue
        if mode!="active":
            t=dict(mk(),state="COMPLETE",reservation=r["event_oid"],receipt="e"*64)
            need(append(trial,trial.read(),t)["result"]=="RECORDED_PREVIEW","mutant terminal")
        kwargs=dict(nonce="c"*64,run=22,at=100)
        if mode=="grant":kwargs["nonce"]="a"*64
        if mode=="run":kwargs["run"]=21
        if mode=="clock":kwargs["at"]=99
        if mode=="tag":kwargs["tag"]="v1.2.4"
        need(append(trial,trial.read(),mk(**kwargs))["result"]=="RECORDED_PREVIEW","admitted invalid "+mode)
    return len(cases)


def local_git():
    # Actual native Git expected-old update-ref race, only a disposable local
    # repository. Never any remote, real signing key or global configuration.
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);repo=root/"repo";template=root/"empty-template";template.mkdir()
        env={k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_SYSTEM=os.devnull,
                   GIT_TERMINAL_PROMPT="0",GIT_ALLOW_PROTOCOL="",GIT_NO_LAZY_FETCH="1",
                   GIT_NO_REPLACE_OBJECTS="1",GIT_AUTHOR_NAME="Synthetic Ledger",GIT_AUTHOR_EMAIL="ledger@example.invalid",
                   GIT_COMMITTER_NAME="Synthetic Ledger",GIT_COMMITTER_EMAIL="ledger@example.invalid",
                   GIT_AUTHOR_DATE="2026-12-31T01:00:00Z",GIT_COMMITTER_DATE="2026-12-31T01:00:00Z")
        def git(*args,data=None,ok=True):
            result=subprocess.run(["git","-C",str(repo),*args],input=data,capture_output=True,env=env,timeout=10)
            if ok:need(result.returncode==0,"local Git call failed "+args[0])
            return result
        repo.mkdir();git("init","--quiet","--template="+str(template))
        need(git("remote").stdout==b"","no remote")
        tree=git("mktree",data=b"").stdout.strip().decode()
        parent=git("commit-tree",tree,data=b"synthetic genesis\n").stdout.strip().decode()
        a=git("commit-tree",tree,"-p",parent,data=b"competing child A\n").stdout.strip().decode()
        b=git("commit-tree",tree,"-p",parent,data=b"competing child B\n").stdout.strip().decode()
        need(a!=b and git("merge-base","--is-ancestor",a,b,ok=False).returncode==1
             and git("merge-base","--is-ancestor",b,a,ok=False).returncode==1,"competing siblings not FF")
        local_ref="refs/heads/disposable-ledger"
        git("update-ref",local_ref,parent,"0"*40)
        # Real concurrent CAS: two child commits, exactly one literal old OID.
        ps=[subprocess.Popen(["git","-C",str(repo),"update-ref",local_ref,child,parent],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env) for child in (a,b)]
        codes=[]
        for proc in ps:
            proc.communicate(timeout=10);codes.append(proc.returncode)
        need(codes.count(0)==1 and len(codes)==2,"exact one concurrent CAS")
        winner=(a,b)[codes.index(0)];loser=(a,b)[codes.index(0)^1]
        head=git("rev-parse",local_ref).stdout.strip().decode()
        need(head==winner and git("merge-base","--is-ancestor",loser,winner,ok=False).returncode==1,"winner exact")
        need(git("update-ref",local_ref,loser,parent,ok=False).returncode!=0,"stale old OID refused")
        child=git("commit-tree",tree,"-p",winner,data=b"fresh child\n").stdout.strip().decode()
        git("update-ref",local_ref,child,winner)
        need(git("rev-parse",local_ref).stdout.strip().decode()==child
             and git("merge-base","--is-ancestor",winner,child).returncode==0,"fresh exact successor")
        return {"local_git_version":git("version").stdout.decode().strip(),"race_successes":codes.count(0),
                "race_conflicts":len(codes)-codes.count(0),"stale_cas_refused":True,"fresh_successor":True}


if __name__=="__main__":
    controls,worlds,admit,fp,fn=model_controls()
    print(json.dumps({"controls":controls,"worlds":worlds,"admitted":admit,"FP":fp,"FN":fn,
                      "git":local_git(),"mutants_killed":mutation_controls(),"native_hosted":False,"write_authority":False},sort_keys=True))
