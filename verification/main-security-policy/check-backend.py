"""Actual subprocess mock executable and disposable Git, never Docker."""
import itertools
import inspect
from functools import wraps
from contextlib import contextmanager
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from unittest.mock import patch

import backend as b
import hosted as h
import wrapper as w

ROOT=Path(__file__).resolve().parent


def require(ok,msg):
    if not ok: raise RuntimeError(msg)


def environment():
    return {"GITHUB_REPOSITORY_ID":b.REPO_ID,"GITHUB_REPOSITORY_OWNER_ID":b.OWNER_ID,
      "GITHUB_REPOSITORY":"altsun/forklens","GITHUB_REPOSITORY_OWNER":"altsun",
      "GITHUB_EVENT_NAME":"push","GITHUB_REF":"refs/heads/main","SAST_DEFAULT_BRANCH":"main",
      "SAST_PRIVATE":"false","SAST_FORK":"false","SAST_ARCHIVED":"false","SAST_CREATED":"false",
      "SAST_DELETED":"false","SAST_FORCED":"false","SAST_BEFORE":b.PILOT_BASE,"SAST_AFTER":"b"*40,
      "GITHUB_SHA":"b"*40,"GITHUB_ACTIONS":"true","RUNNER_OS":"Linux",
      "RUNNER_ENVIRONMENT":"github-hosted","RUNNER_ARCH":"X64","GITHUB_RUN_ID":"12345","GITHUB_RUN_ATTEMPT":"1",
      "SAST_VISIBILITY":"public","SAST_ACTIVATION":b.ACTIVATION}


def oracle(project):
    dims=[("GITHUB_REPOSITORY_ID","999"),("GITHUB_REPOSITORY_OWNER_ID","999"),
          ("GITHUB_REPOSITORY","altsun/ForkLens"),("SAST_BEFORE","a"*40),
          ("SAST_VISIBILITY","private"),("SAST_ACTIVATION","unknown"),
          ("GITHUB_EVENT_NAME","pull_request"),("SAST_FORCED","true"),
          ("RUNNER_ENVIRONMENT","self-hosted"),("GITHUB_SHA","c"*40)]
    n=ok=fp=fn=0
    for flags in itertools.product((False,True),repeat=len(dims)):
        e=environment()
        for flag,(key,val) in zip(flags,dims):
            if not flag: e[key]=val
        expect=all(flags); got=project(e) is not None
        n+=1; ok+=got; fp+=got and not expect; fn+=expect and not got
        require(got==expect,"projection oracle")
    require((n,ok,fp,fn)==(1024,1,0,0),"projection nonvacuity")
    return {"worlds":n,"admitted":ok,"FP":fp,"FN":fn}


def controls():
    n=0
    for key,val in [("SAST_PRIVATE","False"),("GITHUB_RUN_ID","01"),("GITHUB_RUN_ATTEMPT","2"),
                    ("SAST_BEFORE","0"*40),("SAST_AFTER","0"*40),("GITHUB_ACTIONS","false"),
                    ("RUNNER_OS","Windows"),("RUNNER_ARCH","ARM64"),("GITHUB_REPOSITORY_ID",None)]:
        require(b.project(dict(environment(),**{key:val})) is None,"projection negative"); n+=1
    name="altsun-sast-12345-1-bbbbbbbbbbbb"
    cid="a"*64; root="/tmp/sast-stage-fixture"
    argv=["docker","create","--name",name,"--label","org.altsun.sast.run="+name,*w._argv(root)[3:]]
    require(b.allowed(argv),"create positive"); n+=1
    for bad in (["docker","image","rm",b.p.IMAGE],["docker","rm","--force",cid],
                ["docker","stop","--time","3","foreign"],
                ["docker","start","--attach","foreign"],
                ["docker","ps","--all","--no-trunc","--filter","name=^/foreign$","--format","{{.ID}}"],
                [v if v!="--network=none" else "--network=host" for v in argv],
                [v if v!="--pull=never" else "--pull=always" for v in argv],
                [v if not v.startswith("type=bind,src=") else "type=bind,src=/,dst=/src,readonly" for v in argv]):
        require(not b.allowed(bad),"command negative"); n+=1
    with tempfile.TemporaryDirectory() as folder:
        backend=mock(folder,"success")
        backend.deadline=b.time.monotonic()+30
        try: backend(argv,20,65536)
        except w.Unverified as exc: require(str(exc)=="backend_deadline","cleanup reserve")
        else: raise RuntimeError("cleanup reserve")
        require(not (Path(folder)/"state.json").exists(),"backend did not execute")
        n+=1
    with tempfile.TemporaryDirectory() as folder:
        backend=mock(folder,"success")
        r,c=b.fixture_run(b.project(environment()),"/tmp/sast-stage-fixture",w._argv("/tmp/sast-stage-fixture"),[],lambda:True,backend)
        require(r is None and c=="NOT_STARTED" and not (Path(folder)/"state.json").exists(),"fixture manifest")
        n+=1
    for mode in ("--preflight","--acquire","--run"):
        env={"SYSTEMROOT":os.environ["SYSTEMROOT"]} if os.name=="nt" else {}
        run=subprocess.run([sys.executable,"-B",str(ROOT/"backend.py"),mode],
                           env=env,capture_output=True,timeout=10)
        require(run.returncode==2 and not run.stderr and json.loads(run.stdout)["status"]=="HOLD","inactive CLI")
        n+=1
    return n


def mock(folder,mode):
    path=Path(folder)/"state.json"
    env={"MOCK_STATE":str(path),"MOCK_MODE":mode,"PYTHONDONTWRITEBYTECODE":"1"}
    if os.name=="nt":
        env["SYSTEMROOT"]=os.environ["SYSTEMROOT"]
    return b.Backend((sys.executable,"-B",str(ROOT/"mock-docker.py")),env,test_timeout=1.0)


def state(folder):
    return json.loads((Path(folder)/"state.json").read_text(encoding="utf-8"))


def actual_process():
    raw=b.project(environment()); root="/tmp/sast-stage-fixture"; argv=w._argv(root)
    cases=[("success",True,"COMPLETE",False,True),
           ("fixture-badreceipt",False,"COMPLETE",False,True),
           ("fixture-partial",False,"COMPLETE",False,True),
           ("fixture-foreign",False,"UNVERIFIED",False,False),
           ("fixture-timeout",False,"COMPLETE",True,True),
           ("fixture-ambiguous",False,"UNVERIFIED",False,False),
           ("fixture-rmfail",False,"UNVERIFIED",False,True),
           ("image",False,"NOT_STARTED",False,False)]
    old=os.environ.get("SYNTHETIC_UNWANTED")
    os.environ["SYNTHETIC_UNWANTED"]="dummy-not-forwarded"
    try:
        return process_cases(cases,raw,root,argv)
    finally:
        if old is None: os.environ.pop("SYNTHETIC_UNWANTED",None)
        else: os.environ["SYNTHETIC_UNWANTED"]=old


def process_cases(cases,raw,root,argv):
    for mode,valid,cleanup,stop,rm in cases:
        with tempfile.TemporaryDirectory() as folder:
            backend=mock(folder,mode)
            manifest=[{"path":"src/fixture.mjs","size":len(h.FIXTURE),"sha256":hashlib.sha256(h.FIXTURE).hexdigest()}]
            fixture,c=b.fixture_run(raw,root,argv,manifest,lambda:True,backend)
            require((fixture is not None,c)==(valid,cleanup),"actual process "+mode)
            s=state(folder); trace=s["trace"]
            require((any(x[0]=="stop" for x in trace),any(x[0]=="rm" for x in trace))==(stop,rm),"exact cleanup "+mode)
            if mode=="fixture-foreign":
                require(list(s["containers"])==["a"*64],"foreign retained")
            if fixture:
                require(h.fixture_complete(*fixture),"actual fixture shape")
    return len(cases)


# Fixture-only environment: no real host hooks, templates, config or Git
# overrides enter fixture setup or the production wrapper's Git reads.
def fixture_environment(root):
    home=root/"home"; hooks=root/"hooks"; templates=root/"templates"; scratch=root/"tmp"
    for directory in (home,hooks,templates,scratch):
        directory.mkdir()
    config=home/"gitconfig"; config.write_text("",encoding="utf-8")
    env={k:v for k,v in os.environ.items() if k.upper() in
         {"PATH","SYSTEMROOT","WINDIR","COMSPEC","PATHEXT"}}
    env.update(HOME=str(home),USERPROFILE=str(home),XDG_CONFIG_HOME=str(home),
               TMP=str(scratch),TEMP=str(scratch),TMPDIR=str(scratch),
               GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=str(config),
               GIT_CONFIG_SYSTEM=str(config),GIT_TEMPLATE_DIR=str(templates),
               GIT_CONFIG_COUNT="1",GIT_CONFIG_KEY_0="core.hooksPath",GIT_CONFIG_VALUE_0=str(hooks),
               GIT_TERMINAL_PROMPT="0",LC_ALL="C")
    return env


def verify_fixture_environment(root,env):
    # Literal path/key oracle, independent of environment construction.
    required={"HOME":str(root/"home"),"USERPROFILE":str(root/"home"),
              "XDG_CONFIG_HOME":str(root/"home"),"TMP":str(root/"tmp"),
              "TEMP":str(root/"tmp"),"TMPDIR":str(root/"tmp"),
              "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":str(root/"home/gitconfig"),
              "GIT_CONFIG_SYSTEM":str(root/"home/gitconfig"),"GIT_TEMPLATE_DIR":str(root/"templates"),
              "GIT_CONFIG_COUNT":"1","GIT_CONFIG_KEY_0":"core.hooksPath",
              "GIT_CONFIG_VALUE_0":str(root/"hooks"),"GIT_TERMINAL_PROMPT":"0","LC_ALL":"C"}
    allowed={"PATH","SYSTEMROOT","WINDIR","COMSPEC","PATHEXT"}
    require(all(env.get(k)==v for k,v in required.items()),"fixture explicit config isolation")
    require(all(k in required or k.upper() in allowed for k in env)
            and dict(os.environ)==env,"fixture environment isolation")


@contextmanager
def isolated_git(root):
    env=fixture_environment(root)
    with patch.dict(os.environ,env,clear=True):
        verify_fixture_environment(root,env)
        yield env


def record_git(command,kwargs,env,seen):
    if command[0]=="git":
        require(dict(os.environ)==env and kwargs.get("env") in (None,env),
                "fixture child environment")
        role="wrapper" if "--no-replace-objects" in command else "setup"
        seen[role]+=1


def isolated_fixture_git(fn):
    @wraps(fn)
    def wrapped():
        with tempfile.TemporaryDirectory(prefix="synthetic-sast-git-env-") as folder:
            with isolated_git(Path(folder)) as env:
                seen={"setup":0,"wrapper":0}
                original=subprocess.Popen
                def checked(command,*args,**kwargs):
                    record_git(command,kwargs,env,seen)
                    return original(command,*args,**kwargs)
                with patch.object(subprocess,"Popen",side_effect=checked):
                    result=fn()
                require(seen["setup"]>0 and seen["wrapper"]>0,"fixture Git nonvacuity")
                return result
    return wrapped


def git(repo,*args):
    r=subprocess.run(["git","-C",str(repo),*args],capture_output=True,timeout=15)
    require(r.returncode==0,"synthetic git")
    return r.stdout.decode().strip()


def commit(repo,msg):
    git(repo,"-c","user.name=Synthetic","-c","user.email=synthetic@example.invalid",
        "-c","commit.gpgsign=false","commit","-qm",msg)
    return git(repo,"rev-parse","HEAD")


@isolated_fixture_git
def pipeline_controls():
    n=0
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder); repo=root/"repo"; repo.mkdir(); (repo/"src").mkdir()
        git(repo,"init","-q"); src=repo/"src/a.mjs"; src.write_bytes(b"const a=1;\n")
        git(repo,"add","."); before=commit(repo,"before")
        src.write_bytes(b"const a=2;\n"); git(repo,"add","."); head=commit(repo,"after")
        src.write_bytes(b"dirty synthetic\n")
        d=json.loads(b.project(environment()))
        d.update(before=before,after=head,sha=head)
        raw=json.dumps(d).encode()
        require(b.precheck(raw,repo),"actual Git precheck")
        require(not b.precheck(b"{}",repo),"invalid Git precheck")
        stage,manifest=h.synthetic_stage(raw,repo,root)
        with stage as place:
            require((Path(place)/"source/src/a.mjs").read_bytes()==b"const a=2;\n","actual committed stage")
        n+=3
        if os.name=="posix":
            for mode,expected in [("success","SYNTHETIC_COMPLETE"),("fixture-badreceipt","HOLD"),
                                  ("source-badreceipt","HOLD"),("source-timeout","HOLD")]:
                local=root/mode; local.mkdir(); backend=mock(local,mode)
                got=b.pipeline(raw,repo,local,backend)
                require(got["status"]==expected and got["actual_scan"] is False,"pipeline "+mode)
                s=state(local); created=[x[2] for x in s["trace"] if x[0]=="create"]
                require(len(created)==(1 if mode=="fixture-badreceipt" else 2) and created[0].endswith("-fixture"),
                        "fixture before source")
                require(not s["containers"],"pipeline exact cleanup")
                if mode=="success":
                    require(got["head"]==head and got["source_bytes"]==len(b"const a=2;\n")
                            and got["rules_sha256"]==b.p.RULES_SHA256 and got["fixture_cleanup"]=="COMPLETE"
                            and got["fixture_controls"]=={"browser-raw-html":1,"browser-dynamic-code":1}
                            and len(got["source_manifest_sha256"])==64,"exact aggregate binding")
                n+=1
        else:
            local=root/"win"; local.mkdir()
            got=b.pipeline(raw,repo,local,mock(local,"success"))
            require(got["status"]=="HOLD" and not (local/"state.json").exists(),"Windows no backend")
            n+=1
    return n


@isolated_fixture_git
def language_controls():
    n=0
    for names in (("a.js","other.py","other.ts"),("other.py",),("other.ts",),("a.js","other.tsx")):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); repo=root/"repo"; repo.mkdir(); (repo/"src").mkdir()
            git(repo,"init","-q"); (repo/"README.md").write_text("synthetic")
            git(repo,"add","."); before=commit(repo,"before")
            for name in names: (repo/"src"/name).write_bytes(b"synthetic\n")
            git(repo,"add","."); head=commit(repo,"after")
            d=json.loads(b.project(environment())); d.update(before=before,after=head,sha=head)
            raw=json.dumps(d).encode()
            require(not b.precheck(raw,repo),"pilot precheck language")
            result=b.pipeline(raw,repo,root,mock(root,"success"))
            require(result["status"]=="HOLD" and result["reason"]=="pilot_language"
                    and not (root/"state.json").exists(),"pilot pipeline language")
            n+=1
    return n


def isolation_controls():
    # All poisoning and any intentionally rejecting hook are disposable inert
    # fixtures. The unwrapped historical path must fail for the exact hook.
    with tempfile.TemporaryDirectory(prefix="synthetic-sast-git-host-") as folder:
        root=Path(folder); host=root/"host"; host.mkdir()
        for name in ("home","hooks","templates","tmp"):
            (host/name).mkdir()
        # Build the hostile fixture independently of the helper under test.
        config=host/"home/gitconfig"
        poison={k:v for k,v in os.environ.items() if k.upper() in
                {"PATH","SYSTEMROOT","WINDIR","COMSPEC","PATHEXT"}}
        poison.update(HOME=str(host/"home"),USERPROFILE=str(host/"home"),
                      XDG_CONFIG_HOME=str(host/"home"),TMP=str(host/"tmp"),
                      TEMP=str(host/"tmp"),TMPDIR=str(host/"tmp"),
                      GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=str(config),
                      GIT_CONFIG_SYSTEM=str(config),GIT_TERMINAL_PROMPT="0",LC_ALL="C")
        hook=host/"hooks/pre-commit"
        hook.write_bytes(b"#!/bin/sh\nprintf 'synthetic-hook-refusal\\n' >&2\nexit 73\n")
        hook.chmod(0o700)
        template_hooks=host/"templates/hooks"; template_hooks.mkdir()
        injected=template_hooks/"post-checkout"; injected.write_bytes(b"#!/bin/sh\nexit 74\n"); injected.chmod(0o700)
        (host/"home/gitconfig").write_text(
            f'[core]\n hooksPath = "{(host/"hooks").as_posix()}"\n'
            f'[init]\n templateDir = "{(host/"templates").as_posix()}"\n',encoding="utf-8")
        with patch.dict(os.environ,poison,clear=True):
            # Reproduce actual old pipeline path, not a substituted process.
            seen=[]; original=subprocess.run
            def observe(command,**kwargs):
                result=original(command,**kwargs)
                if command[0]=="git" and "commit" in command:
                    seen.append((result.returncode,result.stderr))
                return result
            with patch.object(subprocess,"run",side_effect=observe):
                try: pipeline_controls.__wrapped__()
                except RuntimeError as exc:
                    require(str(exc)=="synthetic git" and seen==[(1,b"synthetic-hook-refusal\n")],
                            "synthetic hook negative witness")
                else: raise RuntimeError("historical fixture admitted rejecting hook")
            # Template and hook positive/negative witness under entirely fake
            # inherited repo, config and unrelated variables, restored after.
            repo=host/"repo"; repo.mkdir()
            git(repo,"init","-q")
            require((repo/".git/hooks/post-checkout").is_file(),"synthetic template witness")
            os.environ.update(GIT_DIR=str(repo/".git"),GIT_WORK_TREE=str(repo),
                              GIT_CONFIG_PARAMETERS="'core.bare'='true'",SYNTHETIC_UNRELATED="1")
            outer=dict(os.environ)
            clean=root/"clean"; clean.mkdir()
            with isolated_git(clean) as env:
                new=clean/"repo"; new.mkdir()
                git(new,"init","-q")
                require(Path(git(new,"config","--get","core.hooksPath"))==clean/"hooks",
                        "synthetic clean hooks witness")
                require(not (new/".git/hooks/post-checkout").exists(),"synthetic clean template witness")
                (new/"x").write_text("synthetic",encoding="utf-8")
                git(new,"add","."); require(len(commit(new,"clean"))==40,"synthetic clean commit")
                try: record_git(["git","--no-replace-objects","-C",str(new),"rev-parse","HEAD"],
                                {"env":poison},env,{"setup":0,"wrapper":0})
                except RuntimeError as exc:
                    require(str(exc)=="fixture child environment","child override reason")
                else: raise RuntimeError("fixture child override admitted")
            require(dict(os.environ)==outer,"fixture environment restoration")
            require(pipeline_controls()==(7 if os.name=="posix" else 4),"isolated pipeline witness")
            require(language_controls()==4,"isolated language witness")
            require(dict(os.environ)==outer,"fixture environment restoration")
    return 7


def isolation_mutants():
    # Only mutate actual environment construction/context/child guards. All
    # malformed candidate environments are rejected before a Git invocation.
    global fixture_environment,isolated_git,record_git
    original=(fixture_environment,isolated_git,record_git)
    changes=[
        (0,'GIT_CONFIG_GLOBAL=str(config),','',"fixture explicit config isolation"),
        (0,'GIT_CONFIG_SYSTEM=str(config),','',"fixture explicit config isolation"),
        (0,'GIT_TEMPLATE_DIR=str(templates),','',"fixture explicit config isolation"),
        (0,'GIT_CONFIG_NOSYSTEM="1",','',"fixture explicit config isolation"),
        (0,'GIT_CONFIG_VALUE_0=str(hooks),','',"fixture explicit config isolation"),
        (0,'HOME=str(home),','',"fixture explicit config isolation"),
        (0,'USERPROFILE=str(home),','',"fixture explicit config isolation"),
        (0,'XDG_CONFIG_HOME=str(home),','',"fixture explicit config isolation"),
        (1,'clear=True','clear=False',"fixture environment isolation"),
        (2,'and kwargs.get("env") in (None,env)','',"fixture child override admitted"),
    ]
    killed=0
    try:
        for index,old,new,reason in changes:
            source=inspect.getsource(original[index])
            # HOME anchor must not match XDG_CONFIG_HOME or USERPROFILE.
            if old=='HOME=str(home),':
                old='env.update(HOME=str(home),'; new='env.update('
            require(source.count(old)==1,"isolation mutation anchor drift")
            scope=dict(globals())
            # Functions need the current module globals, not a copied stale
            # environment; compile actual mutated function into that scope.
            target=original[index].__name__
            exec(compile(source.replace(old,new,1),"<isolation-mutant>","exec"),scope)
            mutated=scope[target]
            if index==0: fixture_environment=mutated
            if index==1: isolated_git=mutated
            if index==2: record_git=mutated
            try: isolation_controls()
            except RuntimeError as exc:
                require(str(exc)==reason,"unrelated isolation mutation failure"); killed+=1
            else: raise RuntimeError("surviving isolation mutant")
            fixture_environment,isolated_git,record_git=original
    finally:
        fixture_environment,isolated_git,record_git=original
    return killed


def restoration_control():
    # Explicit fault injection: fixture succeeded, source cleanup UNVERIFIED,
    # source stage restoration then raises. Never reuse fixture cleanup.
    names=("synthetic_stage","sealed_linux_stage","coordinate","owned")
    originals={k:getattr(b.h,k) for k in names}
    fixture_original=b.fixture_stage; run_original=b.fixture_run
    @contextmanager
    def work(name): yield name
    @contextmanager
    def seal(obj,manifest):
        yield []
        if obj=="source": raise w.Unverified("seal_restore")
    class Local:
        def __init__(self,name): self.name=name
        def __enter__(self): return self.name
        def __exit__(self,*args): return False
        def __eq__(self,other): return self.name==other
    try:
        b.h.synthetic_stage=lambda *args:(Local("source"),[{"path":"src/a.js"}])
        b.fixture_stage=lambda *args:(Local("fixture"),[])
        b.h.sealed_linux_stage=seal
        b.fixture_run=lambda *args:((b"fixture",0,b""),"COMPLETE")
        b.h.coordinate=lambda *args:b.h.report("HOLD","source","UNVERIFIED")
        result=b.pipeline(b.project(environment()),None,None,None)
        require(result["status"]=="HOLD" and result["cleanup"]=="UNVERIFIED","source restoration cleanup")
    finally:
        for k,v in originals.items(): setattr(b.h,k,v)
        b.fixture_stage=fixture_original; b.fixture_run=run_original
    return 1


def templates(caller,central):
    common=("altsun/forklens","1513733717","23631165","1540c3d301f877e0c0350b695c43910042d6faa3","contents: read")
    require(all(x in caller and x in central for x in common),"template identity")
    require(caller.startswith("# INACTIVE") and central.startswith("# INACTIVE")
            and "push:" in caller and "branches: [main]" in caller and "workflow_call:" in central
            and "REVIEWED_CENTRAL_COMMIT_REQUIRED" in caller and central.count("REVIEWED_CENTRAL_COMMIT_REQUIRED")==2
            and central.count("persist-credentials: false")==2
            and all(x not in (caller+central) for x in ("workflow_dispatch:","schedule:","secrets:","contents: write"))
            and central.index("--preflight")<central.index("--acquire")<central.index("--run"),"template scope")
    return 2


def template_controls():
    caller=(ROOT/"forklens-caller.yml.inactive").read_text(encoding="utf-8")
    central=(ROOT/"central-pilot.yml.inactive").read_text(encoding="utf-8")
    n=templates(caller,central)
    for x,y in ((caller.replace("contents: read","contents: write"),central),
                (caller,central.replace("1513733717","999")),
                (caller,central.replace("--preflight","--skip"))):
        try: templates(x,y)
        except (RuntimeError,ValueError): n+=1
        else: raise RuntimeError("template mutation survived")
    return n


def mutants():
    global b
    original=b; src=(ROOT/"backend.py").read_text(encoding="utf-8")
    pairs=[
        ('value("GITHUB_REPOSITORY_ID")!=REPO_ID','False'),
        ('value("GITHUB_REPOSITORY_OWNER_ID")!=OWNER_ID','False'),
        ('value("SAST_BEFORE")!=PILOT_BASE','False'),
        ('value("SAST_ACTIVATION")!=ACTIVATION','False'),
        ('value("RUNNER_ARCH")!="X64"','False'),
        ('manifest!=expected or ',''),

        ('w.canonical_mount(root) and argv[6:]==w._argv(root)[3:]','True'),
        ('remaining-=60','remaining-=0'),
        ('cid is not None and h.clean(backend,cid,name)','cid is None or h.clean(backend,cid,name)'),
        ('not h.fixture_complete(out,rc,err)','False'),
        ('and js_only(selected)',''),
        ('if not js_only(manifest):','if False:'),
        ('"UNVERIFIED" if source_attempted else cleanup','cleanup'),
    ]
    killed=0
    try:
        for old,new in pairs:
            require(src.count(old)==1,"unique mutation")
            b=types.ModuleType("backend_mutant")
            exec(compile(src.replace(old,new),"<mutant>","exec"),b.__dict__)
            try:
                if old.startswith(("cid is not None","not h.fixture_complete")):
                    actual_process()
                elif old in ('and js_only(selected)','if not js_only(manifest):'):
                    language_controls()
                elif old=='"UNVERIFIED" if source_attempted else cleanup':
                    restoration_control()
                else:
                    oracle(b.project); controls()
            except RuntimeError as exc:
                require(str(exc).startswith(("projection oracle","command negative","cleanup reserve","actual process ","projection negative","fixture manifest","pilot precheck language","pilot pipeline language","source restoration cleanup")),"unrelated mutation failure")
                killed+=1
            else: raise RuntimeError("surviving mutation "+old)
    finally: b=original
    return killed


if __name__=="__main__":
    out=oracle(b.project)
    out.update(controls=controls(),actual_process=actual_process(),pipeline=pipeline_controls(),
               mutants=mutants(),template_controls=template_controls(),language_controls=language_controls(),
               restoration_controls=restoration_control(),isolation_controls=isolation_controls(),
               isolation_mutants=isolation_mutants(),actual_docker="NOT RUN")
    print(json.dumps(out,sort_keys=True))
