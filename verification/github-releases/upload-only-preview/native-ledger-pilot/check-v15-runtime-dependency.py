"""Stdlib runtime projection equivalence, no-site and inert native proof."""
import copy
import hashlib
import importlib
import importlib.abc
import importlib.util
import inspect
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import check as historical
import writer_projection_v15 as projection
from check import need


def load(name,file):
    spec=importlib.util.spec_from_file_location(name,HERE/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def child(code,*args,cwd=HERE):
    # Existing Python only, no site packages or credential environment.
    env={k:os.environ[k] for k in ("PATH","SystemRoot","WINDIR","PATHEXT","COMSPEC") if k in os.environ}
    cmd=[sys.executable,"-I","-B","-S"]
    if sys.flags.optimize:cmd.append("-O")
    return subprocess.run(cmd+["-c",code,*map(str,args)],cwd=cwd,env=env,capture_output=True,timeout=30)


IMPORT=r'''
import importlib.util, pathlib, sys
p=pathlib.Path(sys.argv[1])
spec=importlib.util.spec_from_file_location("native_candidate",p/"writer_native_entry_v15.py")
m=importlib.util.module_from_spec(spec)
try:spec.loader.exec_module(m)
except ImportError as e:
 if str(e)=="v15-runtime-import-denied":print("REJECT");raise SystemExit(2)
 raise
if pathlib.Path(sys.modules["check"].__file__).resolve()!=(p/"check_runtime_v15.py").resolve() or "yaml" in sys.modules:
 raise SystemExit(3)
print("STDLIB")
'''


def main():
    runtime=load("runtime_equivalence","check_runtime_v15.py")
    need(projection.render_runtime_check()==(HERE/"check_runtime_v15.py").read_bytes(),"generated stdlib bytes")
    for name in ("enc","digest","sha","positive","need","oid","hex64","prepare","classify"):
        need(inspect.getsource(getattr(runtime,name))==inspect.getsource(getattr(historical,name)),"literal runtime function "+name)
    grant,context=historical.fixture()
    envs=historical.prepare(grant,context)
    need(runtime.prepare(grant,context)==envs,"actual valid old runtime equivalence")
    observations,final=historical.fake_pair(grant,context,envs)
    need(runtime.classify(grant,context,envs,observations,final)==historical.classify(grant,context,envs,observations,final)
         and runtime.classify(grant,context,envs,observations,final)["result"]=="PASS_PREVIEW","actual valid classify")
    controls=1
    for field,value in (("attempt",True),("run_id",12.0),("now",200),("genesis_head","9"*40),("request_budget",3)):
        changed=copy.deepcopy(context);changed[field]=value
        for mod in (historical,runtime):
            try:mod.prepare(grant,changed)
            except ValueError:pass
            else:raise ValueError("runtime negative equality")
        controls+=1
    for field,value in (("signature_verified",False),("signer_id",14.0),("complete",False),("no_unexpected_trigger",False)):
        changed=copy.deepcopy(final);changed[field]=value
        a=historical.classify(grant,context,envs,observations,changed)
        b=runtime.classify(grant,context,envs,observations,changed)
        need(a==b and a["result"]=="HOLD","actual classifier negative");controls+=1
    # Actual no-site import, no PyYAML/legacy path, even with decoy path.
    z=child(IMPORT,HERE);need(z.returncode==0 and z.stdout.strip()==b"STDLIB" and not z.stderr,"actual no-site import");controls+=1
    for alias in ("check","check_runtime_v15"):
        prefix=f'import sys,types;sys.modules[{alias!r}]=types.ModuleType({alias!r})\n'
        z=child(prefix+IMPORT,HERE)
        need(z.returncode==2 and z.stdout.strip()==b"REJECT" and not z.stderr,"actual alias collision");controls+=1
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);(root/"check.py").write_text('raise RuntimeError("synthetic decoy must not import")\n',encoding="utf-8")
        z=child("import sys;sys.path.insert(0,sys.argv[2])\n"+IMPORT,HERE,root)
        need(z.returncode==0 and z.stdout.strip()==b"STDLIB" and not z.stderr,"fixed import path");controls+=1
    # Real mutated runtime and old source bytes are refused before import.
    # Copy only pinned source fixture files; no credentials or network.
    for target in ("check_runtime_v15.py","check.py"):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            n=load("native_pin_names","writer_native_entry_v15.py")
            for name in n.PINNED:shutil.copyfile(HERE/name,root/name)
            changed=root/target
            changed.write_bytes(changed.read_bytes()+b"\n# synthetic drift\n")
            z=child(IMPORT,root)
            need(z.returncode==2 and z.stdout.strip()==b"REJECT" and not z.stderr,"runtime pin mutation");controls+=1
    # Standalone no-site bound mode without owner context is fixed HOLD.
    env={k:os.environ[k] for k in ("PATH","SystemRoot","WINDIR","PATHEXT","COMSPEC") if k in os.environ}
    for args in ([],["--registered-synthetic-only","prepare"]):
        z=subprocess.run([sys.executable,"-I","-B","-S",str(HERE/"writer_native_entry_v15.py"),*args],
                         env=env,capture_output=True,timeout=30)
        need(z.returncode==2 and json.loads(z.stdout)=={"actual_writer_token_scope":"UNKNOWN","result":"HOLD","write_authority":False}
             and not z.stderr,"actual no-site CLI HOLD");controls+=1
    # Existing neutral HTTP fixture is loaded in test environment first.
    # Re-import every actual broker module with PyYAML import forbidden and
    # the fixed stdlib alias, then exercise full actual native phases.
    fixture=load("native_neutral_fixture","check-v15-native-preview.py")
    names=("check","check_runtime_v15","bridge","hosted_cli","native_adapter","writer_probe_v15",
           "writer_probe_entry_v15","writer_native_entry_v15","ruleset_dual_v14","ruleset_semantic",
           "ruleset_diagnostic","expiring_preview")
    saved={name:sys.modules.pop(name) for name in names if name in sys.modules}
    yaml_saved={name:sys.modules.pop(name) for name in tuple(sys.modules) if name=="yaml" or name.startswith("yaml.")}
    class DenyYaml(importlib.abc.MetaPathFinder):
        def find_spec(self,fullname,path=None,target=None):
            if fullname=="yaml" or fullname.startswith("yaml."):raise ImportError("synthetic third-party unavailable")
            return None
    blocker=DenyYaml();sys.meta_path.insert(0,blocker)
    try:
        fresh=importlib.import_module("writer_native_entry_v15")
        need(Path(sys.modules["check"].__file__).resolve()==(HERE/"check_runtime_v15.py").resolve()
             and "yaml" not in sys.modules,"fresh exact stdlib alias")
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);q,g,_=fixture.integration.setup(root);source=fixture.fixture_source(g)
            e=fixture.make_env(q,g,"prepare",root)
            r=fixture.run("prepare",e,lambda:source,q,module=fresh)
            need(r["result"]=="PREPARED_READ_ONLY" and e.tokens==1 and not q.write_requests,"stdlib actual native prepare")
            raw=(root/"ledger-cas-pilot-manifest.json").read_bytes();q.svc.raw=raw
            approval=fixture.t.independent_pair(q,g,raw)
            er=fixture.make_env(q,g,"receipt",root);er.update(ARTIFACT_ID="83",ARTIFACT_DIGEST=fixture.t.sha(raw))
            r=fixture.run("receipt",er,lambda:source,q,module=fresh)
            need(r["result"]=="OWNER_REVIEW_REQUIRED" and er.tokens==0 and
                 r["approval_comment"]=="ledger-cas-pilot-grant:"+approval,"stdlib tokenless receipt")
            dest=root/"ledger-cas-pilot-manifest";dest.mkdir()
            shutil.copyfile(root/"ledger-cas-pilot-manifest.json",dest/"ledger-cas-pilot-manifest.json")
            q.svc.phase="pilot";q.read_requests.clear()
            ep=fixture.make_env(q,g,"pilot",root);ep.update(ARTIFACT_ID="83",ARTIFACT_DIGEST=fixture.t.sha(raw))
            r=fixture.run("pilot",ep,lambda:source,q,module=fresh)
            need(r["result"]=="DISCOVERY_HOLD" and ep.tokens==1 and len(q.write_requests)==2 and len(q.read_requests)==32
                 and "yaml" not in sys.modules,"stdlib actual native inert pair")
            controls+=3
    finally:
        sys.meta_path.remove(blocker)
        for name in names:sys.modules.pop(name,None)
        sys.modules.update(saved);sys.modules.update(yaml_saved)
    print(f"V15 STDLIB PASS controls={controls} exact_functions=9 no_site=true runtime_sha256={hashlib.sha256((HERE/'check_runtime_v15.py').read_bytes()).hexdigest()}")
if __name__=="__main__":main()
