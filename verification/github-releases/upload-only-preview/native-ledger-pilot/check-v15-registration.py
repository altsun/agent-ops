"""V15 exact local registration and pinned historical V14 replay, no provider."""
import ast
import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
ACTIVE=ROOT/".github/workflows/release-ledger-cas-pilot.yml"
OLD="6c94d472ba532f872abf55517b0dc8978d18ab9ce4d41e393f84760e57132c0b"
NEW="fb740152652315b1b963dc6cc48577cfd160f4763d545562b48ac118c6d6511f"
OLD_CHECK="add5a0cee1a33b6f2ae8f731f7cd6d06e7e48fc6e10dfa0142a135db8e3aa9a8"
V10_CHECK="41ef17deec18fbb0c44ac1548fb2bc5faefc2d1e61e2a2c60739061a0ab7f070"
FROZEN=HERE/"diagnostic.workflow.yml.v14-frozen"
DISABLED=HERE/"conditional-writer-v15.workflow.yml.disabled"
MODES={"historical-v10","historical-v11","historical-v12","historical-v13","historical-v13-registration","historical-v14"}


def need(ok,why):
    if not ok:raise ValueError(why)


def sha(b):return hashlib.sha256(b).hexdigest()


def raw(path):
    data=path.read_bytes().replace(b"\r\n",b"\n")
    need(b"\r" not in data,"canonical LF")
    return data


def pinned(name,want):
    data=raw(HERE/name)
    need(sha(data)==want,"historical code identity "+name)
    return data


def verify_bytes(active,frozen,disabled):
    need(sha(active)==NEW and active==disabled and sha(frozen)==OLD
         and active!=frozen,"exact current/old registration")


def literal_assignment(tree,name):
    values=[stmt.value for stmt in tree.body if isinstance(stmt,ast.Assign)
            and any(isinstance(t,ast.Name) and t.id==name for t in stmt.targets)]
    need(len(values)==1,"one exact manifest assignment "+name)
    return values[0]


def pin_dict(tree,name,known):
    value=literal_assignment(tree,name)
    need(isinstance(value,ast.Dict),"literal historical pin map")
    out={}
    for k,v in zip(value.keys,value.values):
        key=ast.literal_eval(k)
        val=known[v.id] if isinstance(v,ast.Name) else ast.literal_eval(v)
        need(type(key) is str and "/" not in key and "\\" not in key and key not in out
             and type(val) is str and len(val)==64 and all(c in "0123456789abcdef" for c in val),"literal historical pin")
        out[key]=val
    return out


def historical_manifest():
    # Parse exact independently pinned historical source as data, do not
    # import it against the new active workflow or repin unknown files.
    v14=ast.parse(pinned("check-v14-dual-timestamp.py",OLD_CHECK))
    v10=ast.parse(pinned("check-v10-registration.py",V10_CHECK))
    v14old=ast.literal_eval(literal_assignment(v14,"OLD_WORKFLOW"))
    v10new=ast.literal_eval(literal_assignment(v10,"NEW_HASH"))
    need(v14old=="c2880b2649331c96e332d2efaa28f4a42da98f08ba1c8e1a4e9f2444085438e9"
         and v10new=="07fd72c87b6365fde3d62844689e0d2a781653625edc1ddf0ad7dc64e5ab30b5","old hashes")
    result={"check-v14-dual-timestamp.py":OLD_CHECK}
    for mapping in (pin_dict(v14,"HIST",{}),pin_dict(v14,"NEW",{"OLD_WORKFLOW":v14old}),
                    pin_dict(v10,"HISTORICAL",{}),pin_dict(v10,"V10",{"NEW_HASH":v10new})):
        for name,want in mapping.items():
            need(name not in result or result[name]==want,"historical pin conflict")
            result[name]=want
    return result


def historical(mode):
    need(mode in MODES,"historical mode")
    verify_bytes(raw(ACTIVE),raw(FROZEN),raw(DISABLED))
    files=historical_manifest()
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);folder=root/"verification/github-releases/upload-only-preview/native-ledger-pilot";folder.mkdir(parents=True)
        for name,want in files.items():(folder/name).write_bytes(pinned(name,want))
        active=root/".github/workflows/release-ledger-cas-pilot.yml";active.parent.mkdir(parents=True)
        active.write_bytes(raw(FROZEN))
        args=[sys.executable,"-I","-B"]
        if sys.flags.optimize:args.append("-O")
        args.append(str(folder/"check-v14-dual-timestamp.py"))
        if mode!="historical-v14":args.append("--"+mode)
        result=subprocess.run(args,cwd=root,capture_output=True,timeout=360)
        need(result.returncode==0 and not result.stderr,"historical V14 exact proof")
        return json.loads(result.stdout)


def load(name,file):
    spec=importlib.util.spec_from_file_location(name,HERE/file)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def current():
    active=raw(ACTIVE);frozen=raw(FROZEN);disabled=raw(DISABLED)
    verify_bytes(active,frozen,disabled)
    manifest=historical_manifest()
    for name,want in manifest.items():pinned(name,want)
    sys.path.insert(0,str(HERE))
    import check  # historical fixture environment, not actual no-site runtime
    from v15_shell_fixture import PortableV15Shell
    import writer_projection_v15 as projection
    import diagnostic_precheck_v14 as old
    import writer_precheck_v15 as new
    import writer_native_entry_v15 as native
    integration=load("registration_integration","check-v15-integration-preview.py")
    need(active==projection.render_workflow() and native.expected_pins(active)=={
        name:sha(raw(HERE/name)) for name in native.PINNED},"exact source projection")
    d=integration.verify(active)
    # Exact old live method is intentionally absent, not silently accepted.
    need(b"dual_diagnostic_b64" not in active and b"conditional_setup_b64" in active
         and b"dual_diagnostic_b64" in frozen and b"conditional_setup_b64" not in frozen,
         "explicit old route replaced")
    # Independent literal registration mutants fail at exact identity.
    mutants=0
    for a,f,w in (
        (frozen,frozen,disabled),(active,active,disabled),(active+b"\n",frozen,disabled),
        (active,frozen+b"\n",disabled),(active,frozen,disabled+b"\n"),
        (active.replace(b"contents: read",b"contents: write",1),frozen,disabled),
    ):
        try:verify_bytes(a,f,w)
        except ValueError:mutants+=1
        else:raise ValueError("registration mutation not rejected")
    # A fully valid canonical V14 grant for the same hypothetical source
    # identity (no live authority) must still be refused by both actual new
    # first inline gates. Not merely a wrong source/hash control.
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q,g,_=integration.setup(root);now=int(time.time())
        shell=PortableV15Shell(root/"portable-v15-registration-shell")
        s=dict(old.SCOPE,workflow_sha=g["setup"]["workflow_sha"],workflow_blob=NEW,issued_at=now-10,expires_at=now+300,
               allow_hidden_bypass_probe=True,owner_public_raw=old.OWNER_PUBLIC,
               ruleset_semantic_public_sha256=old.digest(old.semantic_public(old.OWNER_PUBLIC)),
               owner_history=old.OWNER_HISTORY,owner_history_sha256=old.digest(old.OWNER_HISTORY))
        o={k:s[k] for k in old.SHARED};o.update({k:True for k in old.FLAGS});o.update(checked_at=now-5,evidence_sha256="8"*64)
        s["operator_sha256"]=old.digest(o)
        old.validate(s,o,now)
        encoded=base64.b64encode(old.canonical({"kind":old.KIND,"setup":s,"operator":o})).decode("ascii")
        shells=0
        for phase in ("prepare","pilot"):
            g["setup"].update(issued_at=now-10,expires_at=now+300);g["operator"]["checked_at"]=now-5
            integration.t.reseal(g)
            e=integration.env(q,g,phase,now);e["LEDGER_CONDITIONAL_SETUP_B64"]=encoded
            f=root/(phase+"-output");f.write_bytes(b"");e.update(GITHUB_OUTPUT=str(f),RUNNER_TEMP=str(root))
            if phase=="prepare":
                e["LEDGER_DUAL_DIAGNOSTIC_B64"]=encoded
                need(old.decide(e,now)["kind"]==old.KIND,"nonvacuous old grant")
            shell.run_shell(d["jobs"][phase]["steps"][0]["run"],e,f,False)
            shells+=1
        # Actual new live-source equivalent path is positive only with exact
        # synthetic source/retained grant; native mode still not executed here.
        need(new.KIND!="ledger-expiring-diagnostic-v14","disjoint proof")
    return {"registration_exact":True,"current_sha256":NEW,"historical_sha256":OLD,
            "historical_source_files":len(manifest),"registration_mutants":mutants,
            "old_grant_actual_shell_rejections":shells,"old_live_input_removed":True,
            "new_manual_input":"conditional_setup_b64","actual_hosted":False,"write_authority":False}


if __name__=="__main__":
    args=sys.argv[1:]
    if args==["--current-v15"]:
        print(json.dumps(current(),sort_keys=True))
    elif len(args)==1 and args[0].startswith("--historical-"):
        print(json.dumps(historical(args[0][2:]),sort_keys=True))
    else:raise SystemExit(2)
