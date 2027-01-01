"""Actual adapter calls via fake transport; inactive YAML projection verification."""
import copy
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import zipfile
import yaml

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import adapter as a
from check import raw,assets,approval,observe,names,need,sha,row
from grant_ledger import SyntheticLedger, digest, TimeFence, verify_grant

class Fake:
    def __init__(self,states=("absent","absent","absent"),mode="ok"):
        self.state=observe(states)["draft"];self.calls=[];self.mode=mode;self.uploads=0;self.reads=0
    def require_tag(self,plan):
        self.calls.append(("tag",plan["tag_object"]))
        if self.mode=="tag-drift" and self.uploads:
            raise ValueError("tag drift")
    def draft(self,tag):
        self.calls.append(("read",tag));self.reads+=1
        if self.mode=="inter-read-drift" and self.reads==3:
            self.state["assets"].append(row(names[1],"match"))
        return copy.deepcopy(self.state)
    def upload(self,release,name,data):
        self.calls.append(("upload",name))
        need(release["id"]==123 and data==assets[name],"fake exact input")
        self.uploads+=1
        if self.mode=="before-timeout":raise OSError("transport uncertain")
        self.state["assets"].append(row(name,"match"))
        if self.mode=="after-timeout":raise OSError("transport uncertain")
        if self.mode=="bad-digest":self.state["assets"][-1]["digest"]="sha256:"+"0"*64
        if self.mode=="extra":self.state["assets"].append(row(names[1],"match"))

NOW=1000
def authority(ap=approval,nonce="a"*64):
    grant={"owner_id":501,"grant_nonce":nonce,"issued_at":990,"expires_at":1100,
           "manifest_sha256":digest(ap),"workflow_sha":"b"*40,"environment_id":601,"job":"upload"}
    bridge={"owner_id":501,"workflow_sha":"b"*40,"environment_id":601,"job":"upload",
            "run_id":ap["run_id"],"run_attempt":ap["run_attempt"],"observed_at":995,"complete":True}
    bridge["reviews"]=[{"state":"approved","comment":"release-assets-grant:"+digest(grant),
                        "user":{"id":501},"environments":[{"id":601,"name":"release-assets"}]}]
    return grant,bridge

def context_for(ap=approval):
    return {**{k:v for k,v in observe().items() if k!="draft"},**ap}

def call(fake,ap=approval,ctx=None,ledger=None,grant=None,bridge=None,clock=None,execute=None):
    context=context_for(ap) if ctx is None else ctx
    grant0,bridge0=authority(ap)
    grant=grant0 if grant is None else grant
    bridge=bridge0 if bridge is None else bridge
    clock=(lambda:NOW) if clock is None else clock
    execute=a.execute_upload_only if execute is None else execute
    if ledger is None:
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"ledger.sqlite";SyntheticLedger.initialize(path)
            ledger=SyntheticLedger(path)
            try:result=execute(fake,raw,assets,ap,context,grant,bridge,ledger,clock)
            finally:ledger.close()
    else:result=execute(fake,raw,assets,ap,context,grant,bridge,ledger,clock)
    need(result["publish"] is False,"publish forbidden")
    return result


def adapter_controls():
    count=0
    f=Fake();r=call(f)
    need(r=={"result":"COMPLETE","reason":"exact-draft-assets","uploaded":names,"publish":False},"all exact uploads")
    need(f.uploads==3,"exactly three writes via fake")
    # Sequence oracle: each asset has fresh tag+draft, tag before upload,
    # tag/read after. Fourth iteration read-only completion.
    expected=[]
    for n in names:expected.extend([("tag","2"*40),("read","v1.2.3"),("tag","2"*40),("upload",n),("tag","2"*40),("read","v1.2.3")])
    expected.extend([("tag","2"*40),("read","v1.2.3")])
    need(f.calls==expected,"actual adapter call order");count+=1
    for states,expected_names in [(("match","absent","absent"),names[1:]),(("match","match","absent"),names[2:]),(("match","match","match"),[])]:
        f=Fake(states);r=call(f);need(r["result"]=="COMPLETE" and r["uploaded"]==expected_names and f.uploads==len(expected_names),"partial/idempotent");count+=1
    for mode in ("before-timeout","after-timeout","bad-digest","extra","tag-drift","inter-read-drift"):
        f=Fake(mode=mode);r=call(f);need(r["result"]=="HOLD" and f.uploads==1,"stop after uncertain/conflict "+mode);count+=1
    # Durable replay controls are executed separately, using the same
    # database across close/reopen and fresh grants.
    for field,v in (("id",124),("target_commitish","main"),("draft",False),("immutable",True)):
        f=Fake();f.state[field]=v;r=call(f);need(r["result"]=="HOLD" and f.uploads==0,"wrong draft");count+=1
    for immutable in (False,True):
        f=Fake(("match","match","match"));f.state.update(draft=False,immutable=immutable)
        need(call(f)["result"]=="HOLD" and f.uploads==0,"published exact release not upload target");count+=1
    f=Fake();ctx={k:v for k,v in observe().items() if k!="draft"};ctx["prior_uncertain"]=True
    need(call(f,ctx=ctx)["result"]=="HOLD" and not f.calls,"preflight before transport");count+=1
    f=Fake();ctx={k:v for k,v in observe().items() if k!="draft"};ctx["guards"]["approval_verified"]=False
    need(call(f,ctx=ctx)["result"]=="HOLD" and not f.calls,"authority before transport");count+=1
    # Native facade calls existing exact endpoint checker with synthetic client.
    old=a.GitHubReleaseClient
    class InertClient:
        def __init__(self,repo,token,url):
            need((repo,token,url)==("altsun/agent-ops","synthetic-token","https://api.github.com"),"native constructor identity")
            self.api_url=url;self.repository=repo;self.calls=[]
        def require_tag(self,plan):self.calls.append("tag")
        def get_release_by_tag(self,tag):self.calls.append("read");return {}
        def upload_asset(self,url,name,data):self.calls.append((url,name,data))
    try:
        a.GitHubReleaseClient=InertClient
        n=a.NativeAssets("synthetic-token")
        url="https://uploads.github.com/repos/altsun/agent-ops/releases/123/assets{?name,label}"
        n.upload({"id":123,"upload_url":url},names[0],assets[names[0]])
        need(n.client.calls==[(url,names[0],assets[names[0]])],"native official upload facade");count+=1
        for bad in ("https://example.invalid/repos/altsun/agent-ops/releases/123/assets{?name,label}",
                    "https://uploads.github.com/repos/altsun/agent-ops/releases/124/assets{?name,label}"):
            try:n.upload({"id":123,"upload_url":bad},names[0],assets[names[0]])
            except ValueError:pass
            else:raise RuntimeError("bad upload URL admitted")
            need(len(n.client.calls)==1,"no illicit upload call");count+=1
    finally:a.GitHubReleaseClient=old
    return count

def ledger_controls(execute=None):
    count=0
    for mode in ("before-timeout","after-timeout","ok"):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"ledger.sqlite";SyntheticLedger.initialize(path)
            f=Fake(mode=mode);l=SyntheticLedger(path)
            try:
                r=call(f,ledger=l,execute=execute)
                need(r["result"]==("COMPLETE" if mode=="ok" else "HOLD"),"first outcome")
                rows=l.db.execute("SELECT status FROM grant_use").fetchall()
                need(rows==[("COMPLETE" if mode=="ok" else "UNCERTAIN",)],"persistent terminal")
            finally:l.close()
            l=SyntheticLedger(path);f.mode="ok";old=list(f.calls)
            try:
                need(call(f,ledger=l,execute=execute)["reason"]=="grant-or-run-already-reserved" and f.calls==old,"same-run replay across reopen")
                fresh=dict(approval,run_id=999,artifact_id=888)
                g,b=authority(fresh) # same nonce, new run cannot replay grant
                need(call(f,fresh,ledger=l,grant=g,bridge=b,execute=execute)["reason"]=="grant-or-run-already-reserved" and f.calls==old,"same grant new run")
                g,b=authority(approval,"c"*64)
                need(call(f,ledger=l,grant=g,bridge=b,execute=execute)["reason"]=="grant-or-run-already-reserved" and f.calls==old,"same run new grant")
                g,b=authority(fresh,"c"*64)
                need(not l.reserve(fresh,g,NOW-1),"durable draft clock rollback")
                r=call(f,fresh,ledger=l,grant=g,bridge=b,execute=execute)
                expected=names if mode=="before-timeout" else names[1:] if mode=="after-timeout" else []
                need(r["result"]=="COMPLETE" and r["uploaded"]==expected,"fresh grant/run exact reconcile")
                need(l.db.execute("SELECT status FROM grant_use ORDER BY run_id").fetchall()==[(rows[0][0],),("COMPLETE",)],"terminal states preserved")
                count+=7
            finally:l.close()
    # Crash/unclosed reservation and independent SQLite connection exclusion.
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/"ledger.sqlite";SyntheticLedger.initialize(path)
        l=SyntheticLedger(path);g,b=authority()
        try:need(l.reserve(approval,g,NOW),"initial durable reservation")
        finally:l.close()
        l=SyntheticLedger(path);other=SyntheticLedger(path)
        try:
            f=Fake();need(call(f,ledger=l,execute=execute)["reason"]=="grant-or-run-already-reserved" and not f.calls,"crash reservation")
            fresh=dict(approval,run_id=999,artifact_id=888);g,b=authority(fresh,"c"*64)
            need(not other.reserve(fresh,g,NOW),"active draft exclusion")
            need(other.db.execute("SELECT status FROM grant_use").fetchall()==[("RESERVED",)],"crash state preserved");count+=3
        finally:other.close();l.close()
        try:SyntheticLedger.initialize(path)
        except FileExistsError:count+=1
        else:raise RuntimeError("ledger reset")
        try:SyntheticLedger(Path(td)/"missing")
        except FileNotFoundError:count+=1
        else:raise RuntimeError("missing ledger recreated")
    # Literal invalid author/issuance/expiry/run/workflow/environment/job,
    # exact comment, complete history and time fences, no transport calls.
    for field,value in (("owner_id",502),("issued_at",1001),("expires_at",999),("expires_at",4000),
                        ("workflow_sha","c"*40),("environment_id",602),("job","producer"),
                        ("grant_nonce","0"*64),("manifest_sha256","c"*64)):
        f=Fake();g,b=authority();g[field]=value
        b["reviews"][0]["comment"]="release-assets-grant:"+digest(g)
        need(call(f,grant=g,bridge=b,execute=execute)["result"]=="HOLD" and not f.calls,"invalid grant "+field);count+=1
    for field,value in (("owner_id",502),("run_id",999),("run_attempt",2),("run_attempt",True),
                        ("workflow_sha","c"*40),("environment_id",602),("job","producer"),
                        ("observed_at",989),("observed_at",1100),("complete",False)):
        f=Fake();g,b=authority();b[field]=value
        need(call(f,grant=g,bridge=b,execute=execute)["result"]=="HOLD" and not f.calls,"invalid bridge "+field);count+=1
    for mode in ("wrong-user","wrong-comment","wrong-env","rejected","duplicate","missing","bool-id"):
        f=Fake();g,b=authority();r=b["reviews"][0]
        if mode=="wrong-user":r["user"]["id"]=502
        elif mode=="wrong-comment":r["comment"]="other"
        elif mode=="wrong-env":r["environments"][0]["id"]=602
        elif mode=="rejected":r["state"]="rejected"
        elif mode=="duplicate":b["reviews"].append(copy.deepcopy(r))
        elif mode=="missing":b["reviews"]=[]
        elif mode=="bool-id":r["user"]["id"]=True
        need(call(f,grant=g,bridge=b,execute=execute)["result"]=="HOLD" and not f.calls,"invalid review "+mode);count+=1
    for ticks,writes in (([994],0),([1056],0),([True],0),([1100],0),([1000,1001,1000],0),
                         ([1000,1001,1002,1100],1),([1000,1001,1002,1001],1)):
        f=Fake();it=iter(ticks)
        need(call(f,clock=lambda:next(it),execute=execute)["result"]=="HOLD" and f.uploads==writes,"time fence")
        count+=1
    return count


def grant_oracle():
    # Independent literal finite domains, no production guard import.
    import itertools
    admitted=fp=fn=worlds=0
    for owner,review,run,expiry,seen,now in itertools.product(
            (501,502),("approved","rejected"),(1,2),(999,1100),(989,995),(994,1000,1056,1100)):
        g,b=authority();g["expires_at"]=expiry;b["owner_id"]=owner;b["run_attempt"]=run
        b["observed_at"]=seen;b["reviews"][0]["state"]=review
        b["reviews"][0]["comment"]="release-assets-grant:"+digest(g)
        expected=(owner==501 and review=="approved" and run==1 and expiry==1100
                  and seen==995 and now==1000)
        try:
            verify_grant(approval,g,b);TimeFence(g,b,lambda:now).check();actual=True
        except ValueError:actual=False
        fp+=actual and not expected;fn+=expected and not actual;admitted+=actual;worlds+=1
    need(worlds==128 and admitted==1 and fp==fn==0,"grant finite oracle")
    # Actual guard source omission witnesses, independently chosen literals.
    source=(HERE/"grant_ledger.py").read_text(encoding="utf-8")
    mutations=[
      ('grant["manifest_sha256"] == digest(approval)','True','manifest'),
      ('bridge["run_attempt"] == 1','True','attempt'),
      ('reviews[0] == expected','True','review'),
      ('self.last <= now < self.expiry','self.last <= now','expiry'),
      ('now-self.observed <= MAX_OBSERVATION_AGE','True','age'),
      ('self.issued <= self.observed <= self.last <= now < self.expiry','self.issued <= self.observed <= now < self.expiry','rollback'),
      ('if prior is not None and now < prior:','if False:','durable-rollback')
    ]
    for old,new,kind in mutations:
        need(source.count(old)==1,"grant mutant anchor "+kind)
        ns={"__name__":"inert_grant_mutant"}
        exec(compile(source.replace(old,new),str(HERE/"grant_ledger.py"),"exec"),ns)
        g,b=authority()
        if kind=="manifest":g["manifest_sha256"]="c"*64;b["reviews"][0]["comment"]="release-assets-grant:"+digest(g)
        elif kind=="attempt":b["run_attempt"]=2
        elif kind=="review":b["reviews"][0]["state"]="rejected"
        elif kind in ("expiry","age","rollback"):
            if kind=="expiry":
                g["expires_at"]=1001;b["reviews"][0]["comment"]="release-assets-grant:"+digest(g)
                clock=lambda:1001
            elif kind=="age":clock=lambda:1056
            else:
                ticks=iter([1001,1000]);clock=lambda:next(ticks)
            ns["verify_grant"](approval,g,b)
            t=ns["TimeFence"](g,b,clock);t.check()
            if kind=="rollback":t.check()
            continue
        elif kind=="durable-rollback":
            with tempfile.TemporaryDirectory() as td:
                path=Path(td)/"ledger.sqlite";ns["SyntheticLedger"].initialize(path);lgr=ns["SyntheticLedger"](path)
                try:
                    need(lgr.reserve(approval,g,NOW),"baseline reserve")
                    lgr.finish(approval,g,"UNCERTAIN")
                    fresh=dict(approval,run_id=999,artifact_id=888);g,b=authority(fresh,"c"*64)
                    need(lgr.reserve(fresh,g,NOW-1),"durable rollback omission witness")
                finally:lgr.close()
            continue
        ns["verify_grant"](approval,g,b)
    return worlds,admitted,fp,fn,len(mutations)


def bundle_controls():
    z=a.bundle_bytes(raw,assets);need(z==a.bundle_bytes(raw,assets),"deterministic bundle")
    need(a.unpack_bundle(z,sha(z))==(raw,assets),"actual byte roundtrip")
    count=2
    def fail(data,digest):
        nonlocal count
        try:a.unpack_bundle(data,digest)
        except (ValueError,zipfile.BadZipFile):count+=1;return
        raise RuntimeError("malformed bundle admitted")
    fail(z,"0"*64)
    for changed in ("extra","path","symlink","duplicate","tamper"):
        b=io.BytesIO()
        content={"release-plan.json":raw,**assets}
        if changed=="extra":content["extra"]=b"x"
        if changed=="path":content["../"+names[0]]=content.pop(names[0])
        if changed=="tamper":content[names[0]]=b"wrong"
        with zipfile.ZipFile(b,"w") as f:
            for name,data in content.items():
                info=zipfile.ZipInfo(name)
                info.external_attr=((stat.S_IFLNK if changed=="symlink" and name==names[0] else stat.S_IFREG)|0o644)<<16
                f.writestr(info,data)
            if changed=="duplicate":
                with __import__("warnings").catch_warnings():
                    __import__("warnings").simplefilter("ignore");f.writestr(info,b"x")
        fail(b.getvalue(),sha(b.getvalue()))
    with tempfile.TemporaryDirectory() as td:
        source=Path(td)/"source";source.mkdir()
        for n,data in {"release-plan.json":raw,**assets}.items():(source/n).write_bytes(data)
        target=Path(td)/"handoff.zip"
        result=a.pack_directory(source,target)
        need(target.read_bytes()==z and result=={"bundle_sha256":sha(z),"plan_sha256":sha(raw),"tag_object":"2"*40},"pack command");count+=1
        try:a.pack_directory(source,target)
        except FileExistsError:count+=1
        else:raise RuntimeError("bundle overwrite")
    import base64
    # Exact owner manifest identity is bound to raw bundle and same-run
    # producer observation. Identity validation deliberately has no authority.
    manifest=dict(approval,artifact_sha256=sha(z))
    encoded=base64.b64encode(json.dumps(manifest,sort_keys=True,separators=(",",":")).encode()).decode()
    result=a.inspect_manifest(encoded,z,dict(manifest))
    need(result["authority_verified"] is False and result["bundle_sha256"]==sha(z)
         and result["plan_sha256"]==sha(raw),"manifest identity positive");count+=1
    for field,val in (("draft_id",124),("run_id",457),("run_attempt",2),("artifact_id",790),
                      ("artifact_sha256","4"*64),("plan_sha256","4"*64),("tag_object","4"*40)):
        try:a.inspect_manifest(encoded,z,dict(manifest,**{field:val}))
        except ValueError:count+=1
        else:raise RuntimeError("manifest context mismatch admitted")
    noncanonical=base64.b64encode(json.dumps(manifest,indent=2).encode()).decode()
    try:a.inspect_manifest(noncanonical,z,manifest)
    except ValueError:count+=1
    else:raise RuntimeError("noncanonical manifest admitted")
    rerun=dict(manifest,run_attempt=2)
    enc_rerun=base64.b64encode(json.dumps(rerun,sort_keys=True,separators=(",",":")).encode()).decode()
    try:a.inspect_manifest(enc_rerun,z,rerun)
    except ValueError:count+=1
    else:raise RuntimeError("rerun manifest admitted")
    return count

YAML=(HERE/"upload-only.workflow.yml.disabled").read_text(encoding="utf-8")
def workflow(text):
    v=yaml.load(text,Loader=yaml.BaseLoader)
    need(v["permissions"]=={} and set(v["on"])=={"workflow_dispatch"},"trigger/default permissions")
    jobs=v["jobs"];p=jobs["producer"];u=jobs["upload"]
    need(set(jobs)=={"producer","upload"} and p["if"]==u["if"]=="${{ false }}","inactive both jobs")
    need(p["permissions"]=={"contents":"read","actions":"read"} and
         u["permissions"]=={"contents":"write","actions":"read"} and u["environment"]=="release-assets" and u["needs"]=="producer","job privilege")
    need(v["concurrency"]["cancel-in-progress"]=="false","concurrency")
    actions=[s for j in (p,u) for s in j["steps"] if "uses" in s]
    need([s["uses"] for s in actions]==[
      "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
      "actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9",
      "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
      "actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333"],"immutable actions")
    need(actions[0]["with"]["persist-credentials"]==actions[2]["with"]["persist-credentials"]=="false","credentials persistence")
    up=actions[1]["with"];down=actions[3]["with"]
    need(up["archive"]=="false" and up["overwrite"]=="false" and up["if-no-files-found"]=="error" and up["retention-days"]=="1","artifact transfer")
    need(down.get("artifact-ids")=="${{ needs.producer.outputs.artifact_id }}" and down["skip-decompress"]=="true"
         and down["digest-mismatch"]=="error" and "name" not in down,"download binding")
    need("exit 2" in u["steps"][0]["run"] and u["steps"][0]["env"].get("APPROVAL_B64")=="${{ vars.RELEASE_ASSET_APPROVAL_B64 }}"
         and "release_publication.py" not in text and "gh release create" not in text
         and "gh release upload" not in text and "git push" not in text and "secrets." not in text,"authority hold/no destructive route")
    need("scripts/release_gate.py" in text and "adapter.py pack" in text and "adapter.py upload" in text and a.LIVE_AUTHORITY_BRIDGE is False,"actual wiring")
    return True

def main():
    c=adapter_controls();b=bundle_controls();l=ledger_controls();gw,admit,fp,fn,gm=grant_oracle()
    need(workflow(YAML),"workflow projection")
    mutants=[
        ('if: ${{ false }}','if: ${{ true }}'),
        ('contents: read','contents: write'),
        ('environment: release-assets','environment: unknown'),
        ('overwrite: false','overwrite: true'),
        ('digest-mismatch: error','digest-mismatch: warn'),
        ('artifact-ids: ${{ needs.producer.outputs.artifact_id }}','name: latest'),
        ('persist-credentials: false','persist-credentials: true'),
        ('          exit 2','          exit 0'),
        ('actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333','actions/download-artifact@v8'),
    ]
    for old,new in mutants:
        need(old in YAML,"workflow mutation anchor")
        try:workflow(YAML.replace(old,new,1))
        except RuntimeError:pass
        else:raise RuntimeError("workflow mutant survived")
    source=(HERE/"adapter.py").read_text(encoding="utf-8")
    def mutated(old,new):
        need(source.count(old)==1,"adapter mutation anchor")
        ns={"__file__":str(HERE/"adapter.py"),"__name__":"inert_adapter_mutant"}
        exec(compile(source.replace(old,new),str(HERE/"adapter.py"),"exec"),ns)
        return ns["execute_upload_only"]
    ctx={k:v for k,v in observe().items() if k!="draft"}
    f=Fake()
    changed=mutated("            transport.require_tag(plan)\n            fence.check()\n            transport.upload(before,name,assets[name])",
                    "            transport.upload(before,name,assets[name])")
    result=call(f,ctx=ctx,execute=changed)
    need(result["result"]=="COMPLETE" and f.calls[2][0]=="upload","pre-write tag omission witness")
    f=Fake(mode="inter-read-drift")
    changed=mutated("if previous is not None and before!=previous:","if False:")
    result=call(f,ctx=ctx,execute=changed)
    need(result["result"]=="COMPLETE" and f.uploads==2,"inter-read drift omission witness")
    f=Fake(mode="extra")
    changed=mutated('if confirmed["action"]!="EXACT_READBACK_PREVIEW":','if False:')
    result=call(f,ctx=ctx,execute=changed)
    need(result["result"]!="HOLD" or f.uploads>1,"exact readback omission witness")
    # Reservation omitted: same persisted grant is attempted again, visible
    # in actual transport calls even if terminal ledger update fails.
    changed=mutated('if not ledger.reserve(approval,grant,fence.check()):',
                    'if False:')
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/"ledger.sqlite";SyntheticLedger.initialize(path);lgr=SyntheticLedger(path)
        try:
            f=Fake(mode="before-timeout");call(f,ledger=lgr,execute=changed)
            f.mode="ok";call(f,ledger=lgr,execute=changed)
            need(f.uploads==4,"reservation omission witness")
        finally:lgr.close()
    changed=mutated("            fence.check()\n            transport.upload(before,name,assets[name])",
                    "            transport.upload(before,name,assets[name])")
    f=Fake();ticks=iter([1000,1001,1100])
    call(f,clock=lambda:next(ticks),execute=changed)
    need(f.uploads==1,"pre-write time fence omission witness")
    import subprocess
    cli=subprocess.run([sys.executable,"-I","-B",str(HERE/"adapter.py"),"upload","--bundle","synthetic-does-not-exist.zip"],
                       capture_output=True,text=True,timeout=10)
    need(cli.returncode==2 and cli.stdout.strip()=="HOLD: exact live authority bridge not configured","native CLI inactive")
    print(json.dumps({"actual_adapter_controls":c,"bundle_controls":b,"ledger_controls":l,"grant_worlds":gw,"grant_admitted":admit,"grant_FP":fp,"grant_FN":fn,"grant_mutants_killed":gm,"workflow_projection":True,"native_cli_hold":True,
                      "workflow_omission_mutants_killed":len(mutants),"adapter_omission_mutants_killed":5,"live_authority":False},sort_keys=True))
if __name__=="__main__":main()
