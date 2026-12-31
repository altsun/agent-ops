"""Independent bounded oracle of the actual full archive guard."""
import datetime as dt
import hashlib
import importlib.util
import io
import itertools
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import types
import zipfile
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
spec=importlib.util.spec_from_file_location("guard",HERE/"npm-identity-guard.py")
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
NOW=dt.datetime(2026,12,31,tzinfo=dt.timezone.utc)


def need(ok,msg):
    if not ok:raise RuntimeError(msg)


def archive(records,names=None):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for i,r in enumerate(records):
            z.writestr(names[i] if names else f"{i}.json",json.dumps(r).encode() if type(r) is dict else r)
    out.seek(0);return out


def record(entries,aid="CVE-2026-1234"):
    return {"id":aid,"modified":"2026-01-01T00:00:00Z","affected":entries}


def entry(eco,name,purl=None):
    p={"ecosystem":eco,"name":name}
    if purl is not None:p["purl"]=purl
    return {"package":p}


# Literal labels independent of implementation; affected-entry order and
# duplicated statuses compose by HOLD precedence, delegate counts retained.
CASES=[
 (entry("npm","alpha"),("D","X")),
 (entry("npm","beta"),("X","D")),
 (entry("npm","other"),("X","X")),
 (entry("npm","Alpha","pkg:npm/Alpha"),("H","X")),
 (entry("npm","Legacy","pkg:npm/Legacy"),("X","X")),
 (entry("npm","Legacy"),("H","H")),
 (entry("npm","bad name"),("H","H")),
 (entry("npm","alpha","pkg:npm/beta"),("H","H")),
 (entry("Hex","foo","pkg:hex/foo"),("X","X")),
 (entry("Hex","foo"),("H","H")),
 ({},("H","H")),
]


def oracle(fn):
    n=fp=fnc=positive=0
    for left,right in itertools.product(CASES,repeat=2):
        expected=[];delegates=[]
        for i in range(2):
            pair=[left[1][i],right[1][i]]
            expected.append("H" if "H" in pair else "D" if "D" in pair else "X")
            delegates.append(pair.count("D"))
        out=fn(archive([record([left[0],right[0]])]),{"root":{"alpha"},"uploader":{"beta"}},NOW)
        got=[]
        for i,scope in enumerate(("root","uploader")):
            c=out["counts"][scope]
            actual="H" if c["hold_records"] else "D" if c["delegate_records"] else "X"
            got.append(actual)
            need(c["delegate_entries"]==delegates[i],"delegation count")
            fp+=actual!="H" and expected[i]=="H";fnc+=actual=="H" and expected[i]!="H"
        need(got==expected,"literal oracle")
        n+=1;positive+=not "H" in expected
    need(n==121 and positive>0 and positive<n and fp==fnc==0,"nonvacuity")
    return {"worlds":n,"complete_witnesses":positive,"FP":fp,"FN":fnc}


def controls(fn):
    a=record([entry("npm","alpha")]); n=0
    bad=[
      ([a,a],None),
      ([dict(a,modified="2027-01-01T00:00:00Z")],None),
      ([dict(a,modified="invalid")],None),
      ([dict(a,withdrawn="2027-01-01T00:00:00Z"),record([entry("npm","other")],"CVE-2026-1235")],None),
      ([dict(a,affected=[])],None),
      ([a],["../x.json"]),
      ([a],["x.txt"]),
      ([b'{"id":"CVE-2026-1234","id":"CVE-2026-1235"}'],None),
    ]
    for recs,names in bad:
        try:fn(archive(recs,names),{"root":{"alpha"}},NOW)
        except ValueError:n+=1
        else:raise RuntimeError("invalid archive admitted")
    withdrawn=dict(a,withdrawn="2026-02-01T00:00:00Z")
    x=fn(archive([withdrawn,record([entry("npm","other")],"CVE-2026-1235")]),{"root":{"alpha"}},NOW)
    need(x["withdrawn"]==1 and x["counts"]["root"]["disjoint_records"]==1,"withdrawn exact")
    n+=1
    x=fn(archive([record([entry("npm","alpha"),{}])]),{"root":{"alpha"}},NOW)
    need(x["counts"]["root"]["delegate_entries"]==1 and x["hold_rows"]["count"]==1,"mixed hold preserve delegate")
    n+=1
    rows=[record([{}],f"CVE-2026-{1000+i}") for i in range(129)]
    x=fn(archive(rows),{"root":{"alpha"}},NOW)
    need(x["hold_rows"]["count"]==129 and x["hold_rows"]["truncated"] and len(x["hold_rows"]["rows"])==128,"bounded row")
    n+=1
    return n


def ordinary_controls(fn):
    cases=[
      ("@scope/pkg","pkg:npm/%40scope/pkg","D"),
      ("@scope/pkg","pkg:npm/@scope/pkg","D"),
      ("@scope/pkg","pkg:npm/%40scope%2Fpkg","D"),
      ("@scope/pkg","pkg:npm/%40scope%2fpkg","D"),
      ("@scope/pkg","pkg:npm/%2540scope/pkg","H"),
      ("@scope/pkg","pkg:npm/%40scope/pkg?x=y","H"),
      ("@scope/pkg","pkg:npm/%40scope/pkg#frag","H"),
      ("@scope/pkg","pkg:npm/%40scope%ZZpkg","H"),
      ("@scope/pkg","pkg:npm/%40scope/other","H"),
      ("@scope/pkg","pkg:npm/%40scope/%ff","H"),
      ("-legacy","pkg:npm/-legacy","X"),
      ("@_scope/pkg","pkg:npm/%40_scope/pkg","X"),
      ("@scope/-pkg","pkg:npm/%40scope/-pkg","X"),
      ("@scope/..","pkg:npm/%40scope/..","H"),
      ("@./pkg","pkg:npm/%40./pkg","H"),
      ("-legacy",None,"H"),
      ("@.scope/Pkg","pkg:npm/%40.scope/Pkg","H"),
    ]
    for name,purl,want in cases:
        out=fn(archive([record([entry("npm",name,purl)])]),{"root":{"@scope/pkg"}},NOW)
        c=out["counts"]["root"];got="H" if c["hold_records"] else "D" if c["delegate_records"] else "X"
        need(got==want,"ordinary identity oracle")
    return len(cases)


# All fixture Git calls, including the guard's actual Git subprocesses, use
# an isolated process environment. Never alter user config or real push hooks.
def fixture_environment(root):
    home=root/"home";hooks=root/"hooks";templates=root/"templates";scratch=root/"tmp"
    for directory in (home,hooks,templates,scratch):directory.mkdir()
    config=home/"gitconfig";config.write_text("",encoding="utf-8")
    env={k:v for k,v in os.environ.items() if k.upper() in
         {"PATH","SYSTEMROOT","WINDIR","COMSPEC","PATHEXT"}}
    env.update(HOME=str(home),USERPROFILE=str(home),XDG_CONFIG_HOME=str(home),
               TMP=str(scratch),TEMP=str(scratch),TMPDIR=str(scratch),
               GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=str(config),
               GIT_CONFIG_SYSTEM=str(config),GIT_TEMPLATE_DIR=str(templates),
               GIT_CONFIG_COUNT="1",GIT_CONFIG_KEY_0="core.hooksPath",GIT_CONFIG_VALUE_0=str(hooks),
               GIT_TERMINAL_PROMPT="0",LC_ALL="C")
    return env


def isolated(env):
    return patch.dict(os.environ,env,clear=True)


def git_controls(mod,context=isolated):
    with tempfile.TemporaryDirectory(prefix="synthetic-identity-") as tmp:
        root=Path(tmp);repo=root/"repo";repo.mkdir();env=fixture_environment(root)
        with context(env):
            return git_binding_controls(mod,repo,env)


def git_binding_controls(mod,repo,env):
    need(dict(os.environ)==env,"fixture binding environment")
    original=subprocess.check_output
    def run(*args):
        observed=[]
        def checked(command,**kwargs):
            need(command[0]=="git" and dict(os.environ)==env and "env" not in kwargs,
                 "fixture guard subprocess environment")
            observed.append(command)
            return original(command,**kwargs)
        with patch.object(subprocess,"check_output",side_effect=checked):
            result=mod.run(*args)
        need(len(observed)==4,"fixture actual Git subprocess count")
        return result
    def git(*args):
        return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL,timeout=10)
    git("init","-q")
    raw=json.dumps({"lockfileVersion":3,"packages":{"":{},"node_modules/alpha":{
      "version":"1.0.0","resolved":"https://registry.npmjs.org/alpha/-/alpha-1.0.0.tgz"}}}).encode()
    (repo/"package-lock.json").write_bytes(raw)
    git("add","package-lock.json")
    git("-c","user.name=Synthetic","-c","user.email=synthetic@example.invalid","-c","commit.gpgsign=false","commit","-qm","fixture")
    head=git("rev-parse","HEAD").decode().strip()
    locksha=hashlib.sha256(raw).hexdigest()
    z=archive([record([entry("npm","alpha"),{}])]).getvalue()
    path=repo/"synthetic.zip";path.write_bytes(z);zsha=hashlib.sha256(z).hexdigest()
    # Worktree lock deliberately changed; committed exact blob is used.
    (repo/"package-lock.json").write_bytes(b"dirty")
    result=run(repo,head,path,zsha,{"root":locksha},NOW)
    need(result["status"]=="IDENTITY_HOLD" and result["counts"]["root"]["delegate_entries"]==1
         and result["lock_sha256"]=={"root":locksha} and result["archive_sha256"]==zsha
         and result["coverage_verified"] is False and result["gate_authority"] is False,"actual lock receipt")
    for args in [(head,path,"f"*64,{"root":locksha}),(head,path,zsha,{"root":"f"*64}),
                 ("f"*40,path,zsha,{"root":locksha})]:
        try:run(repo,*args,NOW)
        except ValueError:pass
        else:raise RuntimeError("invalid binding admitted")
    return 4



def isolation_controls(make_env=fixture_environment,context=isolated):
    # An entirely synthetic competing config/template/hook environment. The
    # negative witness executes only a fixture hook with a literal exit code.
    with tempfile.TemporaryDirectory(prefix="synthetic-git-isolation-") as tmp:
        root=Path(tmp);host=root/"host";host.mkdir();poison=fixture_environment(host)
        hook=host/"hooks"/"pre-commit";hook.write_bytes(b"#!/bin/sh\nprintf 'synthetic-hook-refusal\\n' >&2\nexit 73\n");hook.chmod(0o700)
        # The template has a separate inert rejecting post-checkout hook.
        template_hooks=host/"templates"/"hooks";template_hooks.mkdir()
        injected=template_hooks/"post-checkout";injected.write_bytes(b"#!/bin/sh\nexit 74\n");injected.chmod(0o700)
        # Simulate inherited global config, not a real machine configuration.
        (host/"home"/"gitconfig").write_text(
            f'[core]\n hooksPath = "{(host/"hooks").as_posix()}"\n'
            f'[init]\n templateDir = "{(host/"templates").as_posix()}"\n',encoding="utf-8")
        for key in ("GIT_CONFIG_COUNT","GIT_CONFIG_KEY_0","GIT_CONFIG_VALUE_0","GIT_TEMPLATE_DIR"):
            poison.pop(key)
        with isolated(poison):
            repo=host/"repo";repo.mkdir()
            subprocess.check_output(["git","-C",str(repo),"init","-q"],stderr=subprocess.DEVNULL,timeout=10)
            bad=subprocess.run(["git","-C",str(repo),"-c","user.name=Synthetic","-c","user.email=synthetic@example.invalid",
                 "-c","commit.gpgsign=false","commit","--allow-empty","-qm","reject"],capture_output=True,timeout=10)
            unborn=subprocess.run(["git","-C",str(repo),"rev-parse","--verify","HEAD"],capture_output=True,timeout=10)
            need(bad.returncode==1 and bad.stderr.strip()==b"synthetic-hook-refusal" and unborn.returncode!=0
                 and (repo/".git"/"hooks"/"post-checkout").is_file(),"synthetic hook negative witness")
            clean=root/"clean";clean.mkdir();env=make_env(clean)
            # Variables are inert and entirely synthetic; no real config is read.
            os.environ.update(GIT_DIR=str(host/"repo"/".git"),GIT_WORK_TREE=str(host/"repo"),
                              GIT_CONFIG_PARAMETERS="'core.bare'='true'",SYNTHETIC_UNRELATED="1")
            with context(env):
                need(dict(os.environ)==env and not any(k in os.environ for k in
                     ("GIT_DIR","GIT_WORK_TREE","GIT_CONFIG_PARAMETERS","SYNTHETIC_UNRELATED")),"fixture environment isolation")
                need(os.environ.get("GIT_CONFIG_NOSYSTEM")=="1" and os.environ.get("GIT_CONFIG_GLOBAL")==str(clean/"home"/"gitconfig")
                     and os.environ.get("GIT_CONFIG_SYSTEM")==str(clean/"home"/"gitconfig")
                     and os.environ.get("GIT_TEMPLATE_DIR")==str(clean/"templates")
                     and os.environ.get("GIT_CONFIG_COUNT")=="1"
                     and os.environ.get("GIT_CONFIG_KEY_0")=="core.hooksPath"
                     and os.environ.get("GIT_CONFIG_VALUE_0")==str(clean/"hooks"),"fixture explicit config isolation")
                repo=clean/"repo";repo.mkdir()
                need(git_controls_setup_probe(repo,clean),"fixture clean hook witness")
            # Exercise the actual guard wrapper under the same synthetic poison.
            need(git_controls(g)==4,"fixture isolated binding witness")
            try:git_controls(g,context=lambda env:patch.dict(os.environ,{},clear=False))
            except RuntimeError as exc:need(str(exc)=="fixture binding environment","unrelated binding mutation failure")
            else:raise RuntimeError("surviving fixture binding context mutant")
        return 5


def git_controls_setup_probe(repo,clean):
    def git(*args):
        return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL,timeout=10)
    git("init","-q")
    hooks=git("config","--get","core.hooksPath").decode().strip()
    git("-c","user.name=Synthetic","-c","user.email=synthetic@example.invalid","-c","commit.gpgsign=false",
        "commit","--allow-empty","-qm","fixture")
    return Path(hooks)==clean/"hooks" and not (repo/".git"/"hooks"/"post-checkout").exists()


def isolation_mutations():
    # Controls are checked before starting any Git under a bad candidate env.
    def omit_clear(env):return patch.dict(os.environ,env,clear=False)
    def omit(key):
        def make(root):
            env=fixture_environment(root);env.pop(key);return env
        return make
    n=0
    for make,context,want in [(fixture_environment,omit_clear,"fixture environment isolation"),
          (omit("GIT_CONFIG_GLOBAL"),isolated,"fixture explicit config isolation"),
          (omit("GIT_TEMPLATE_DIR"),isolated,"fixture explicit config isolation"),
          (omit("GIT_CONFIG_VALUE_0"),isolated,"fixture explicit config isolation"),
          (omit("GIT_CONFIG_NOSYSTEM"),isolated,"fixture explicit config isolation")]:
        try:isolation_controls(make,context)
        except RuntimeError as exc:need(str(exc)==want,"unrelated fixture mutation failure");n+=1
        else:raise RuntimeError("surviving fixture isolation mutant")
    return n+1


def mutations():
    src=(HERE/"npm-identity-guard.py").read_text(encoding="utf-8")
    pairs=[('aid not in ids and timestamp(record.get("modified"),now)','timestamp(record.get("modified"),now)'),
      ('timestamp(record.get("modified"),now)','True'),
      ('timestamp(record["withdrawn"],now)','True'),
      ('all(x not in ("",".","..") for x in name.rstrip("/").split("/"))','True'),
      ('name.endswith(".json")','True'),
      ('state=ad.HOLD if ad.HOLD in statuses else ad.DELEGATE if ad.DELEGATE in statuses else ad.DISJOINT',
       'state=ad.DELEGATE if ad.DELEGATE in statuses else ad.DISJOINT'),
      ('counts[scope]["delegate_entries"]+=delegate','counts[scope]["delegate_entries"]+=0'),
      ('len(rows)<MAX_ROWS','True'),('ordinary_name(decoded) and decoded==name','ordinary_name(decoded)'),('decoded=unquote(raw,encoding="utf-8",errors="strict")','decoded=unquote(unquote(raw),encoding="utf-8",errors="strict")'),('elif not ad.valid_name(name):','elif False:'),
      ('ad.sha(raw)==expected','True'),
      ('file_digest(fd)==expected','True')]
    n=0
    for old,new in pairs:
        need(src.count(old)==(2 if old=="file_digest(fd)==expected" else 1),"unique mutation")
        mod=types.ModuleType("mutant");mod.__file__=str(HERE/"npm-identity-guard.py")
        exec(compile(src.replace(old,new),"mutant","exec"),mod.__dict__)
        try:oracle(mod.evaluate);controls(mod.evaluate);ordinary_controls(mod.evaluate);git_controls(mod)
        except RuntimeError as exc:
            need(str(exc) in ("literal oracle","delegation count","invalid archive admitted","mixed hold preserve delegate","bounded row","ordinary identity oracle","invalid binding admitted"),"unrelated failure")
            n+=1
        else:raise RuntimeError("surviving mutant "+old)
    return n


if __name__=="__main__":
    out=oracle(g.evaluate);out.update(controls=controls(g.evaluate),ordinary_controls=ordinary_controls(g.evaluate),git_controls=git_controls(g),mutants=mutations(),isolation_controls=isolation_controls(),isolation_mutants=isolation_mutations(),actual_scanner="NOT RUN")
    print(json.dumps(out,sort_keys=True))
