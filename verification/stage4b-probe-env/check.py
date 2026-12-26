"""Bounded environment isolation witness and actual main-wrapper synthetic control."""
import itertools
import json
import os
import runpy
import stat
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "scripts/stage4b_load_probe.py"
ALLOW = {"PATH","LANG","LC_ALL","LC_CTYPE","TZ"}
DENY = {"HOME","TMPDIR","XDG_CONFIG_HOME","DATABASE_URL","PGHOST",
        "PYTEST_ADDOPTS","PYTHONPATH","SYNTHETIC_UNRELATED"}
HEAD = "d"*40

def require(condition,reason):
    if not condition: raise ValueError(reason)

class Tracked(Mapping):
    def __init__(self,values):
        self.values=values
        self.reads=set()
    def __getitem__(self,key):
        self.reads.add(key)
        require(key in ALLOW,"non-allowlisted read")
        return self.values[key]
    def __iter__(self):
        raise ValueError("source iteration forbidden")
    def __len__(self):
        return len(self.values)

def oracle(values,repo,out,temp,events,samples):
    home=str(out/"probe-home")
    temp=str(temp)
    wanted={"PATH":values.get("PATH",os.defpath),
            "HOME":home,"XDG_CONFIG_HOME":home+"/config","XDG_DATA_HOME":home+"/data",
            "XDG_CACHE_HOME":home+"/cache","XDG_STATE_HOME":home+"/state",
            "TMPDIR":temp,"TMP":temp,"TEMP":temp,
            "AGENTOPS_STAGE4B_LOAD_EVENTS":str(events),
            "STAGE4B_PROBE_OUTPUT":str(out),"STAGE4B_PROBE_SAMPLES":str(samples),
            "PYTHONPATH":str(repo/"tests")+":"+str(repo/"src"),"PYTEST_DISABLE_PLUGIN_AUTOLOAD":"1"}
    wanted.update({key:values[key] for key in ("LANG","LC_ALL","LC_CTYPE","TZ") if key in values})
    return wanted

def compare(actual,wanted):
    require(set(actual)==set(wanted),"key set")
    require(actual==wanted,"value projection")

def main():
    require(os.name=="posix","POSIX harness only")
    scope=runpy.run_path(str(APP),run_name="<run_path>")
    build=scope["build_probe_env"]
    repo=Path("/synthetic/repo")
    out=Path("/synthetic/out")
    temp=Path("/tmp/ao4b-synthetic")
    keys=sorted(ALLOW|DENY)
    count=0
    for bits in itertools.product((False,True),repeat=len(keys)):
        values={key:"synthetic-"+key for key,bit in zip(keys,bits) if bit}
        for events,samples in itertools.product((10001,100000),(2,50)):
            source=Tracked(values)
            actual=build(source,repo,out,temp,events,samples)
            wanted=oracle(values,repo,out,temp,events,samples)
            compare(actual,wanted)
            require(source.reads<=ALLOW,"read scope")
            count+=1
    require(count==32768,"non-vacuity")
    values={key:"synthetic-"+key for key in keys}
    wanted=oracle(values,repo,out,temp,10001,2)
    controls=[({**wanted,"SYNTHETIC_UNRELATED":"fixture"},"key set"),
              ({**wanted,"HOME":"fixture"},"value projection"),
              ({**wanted,"PYTHONPATH":"fixture"},"value projection"),
              ({**wanted,"AGENTOPS_STAGE4B_LOAD_EVENTS":"100000"},"value projection"),
              ({k:v for k,v in wanted.items() if k!="PATH"},"key set")]
    for mutant,reason in controls:
        try: compare(mutant,wanted)
        except ValueError as ex: require(str(ex)==reason,"wrong control")
        else: raise ValueError("negative control passed")
    # Previously allowed an arbitrary unrelated marker. This witness is synthetic.
    legacy={k:v for k,v in values.items() if not k.startswith("PG") and k not in
            ("DATABASE_URL","PYTEST_ADDOPTS","PYTHONPATH")}
    require("SYNTHETIC_UNRELATED" in legacy and "SYNTHETIC_UNRELATED" not in wanted,"baseline witness")
    # Actual Python child consumes only a synthetic environment; outputs names only.
    with tempfile.TemporaryDirectory() as temporary:
        r=Path(temporary)/"repo";r.mkdir()
        o=Path(temporary)/"out";o.mkdir()
        (o/"probe-home").mkdir(); t=Path(temporary)/"private-tmp"; t.mkdir(mode=0o700)
        synthetic={"PATH":os.defpath,"SYNTHETIC_UNRELATED":"fixture-not-a-secret"}
        env=build(Tracked(synthetic),r,o,t,10001,2)
        got=subprocess.run([sys.executable,"-I","-c",
             "import json,os; print(json.dumps(sorted(os.environ)))"],
             env=env,cwd=r,check=True,capture_output=True,text=True,timeout=10)
        observed=set(json.loads(got.stdout))
        # Python may establish its own LC_CTYPE if absent.
        require(observed-set(env)<={"LC_CTYPE"} and set(env)<=observed,"child scope")
        require("SYNTHETIC_UNRELATED" not in observed,"unrelated child key")
    # Exercise actual main with a consistent and a contradictory synthetic receipt.
    for aggregate_ok in (True, False):
        with tempfile.TemporaryDirectory() as temporary:
            r=Path(temporary)/"repo";r.mkdir()
            o=Path(temporary)/("output-"+("x"*80))
            seen=[]
            temp_paths=[]
            values={"PATH":os.defpath,"SYNTHETIC_UNRELATED":"fixture"}
            def fake_process(command,**kw):
                child_temp=Path(kw["env"]["TMPDIR"])
                compare(kw["env"],oracle(values,r,o,child_temp,10001,2))
                require(kw["cwd"]==r and not kw.get("shell",False),"child invocation")
                require((o/"probe-home").is_dir() and child_temp.is_dir(),"isolated dirs")
                require(child_temp.parent==Path("/tmp") and child_temp.name.startswith("ao4b-") and
                        len(os.fsencode(child_temp)) <= 32 and o not in child_temp.parents and
                        stat.S_IMODE(child_temp.stat().st_mode)==0o700,"private short child temp")
                temp_paths.append(child_temp)
                failures = "0" if aggregate_ok else "1"
                (o/"junit.xml").write_text(f"<testsuite tests='1' failures='{failures}' errors='0' skipped='0'><testcase name='test_stage4b_probe' time='0'/></testsuite>")
                (o/"metrics.json").write_text('{"complete":true}')
                seen.append(True)
                return SimpleNamespace(stdout=iter(["synthetic\n"]),wait=lambda:0)
            fn=scope["main"]; g=fn.__globals__
            with patch.dict(g,{"preflight":lambda repo,expected:HEAD,
                                "os":SimpleNamespace(environ=Tracked(values),defpath=os.defpath,
                                    pathsep=os.pathsep,cpu_count=lambda:1, open=os.open, fdopen=os.fdopen,
                                    fstat=os.fstat, O_RDONLY=os.O_RDONLY,
                                    O_NOFOLLOW=os.O_NOFOLLOW, O_NONBLOCK=os.O_NONBLOCK),
                                "subprocess":SimpleNamespace(Popen=fake_process,PIPE=-1,STDOUT=-2)}):
                with patch.object(sys,"argv",["probe","--repo",str(r),"--expected-head",HEAD,
                                           "--output",str(o),"--events","10001","--samples","2","--probe-only"]):
                    code=fn()
            require(code==(0 if aggregate_ok else 1) and seen==[True],"main wrapper result")
            require(len(temp_paths)==1 and not temp_paths[0].exists(),"child temporary cleanup")
            receipt=json.loads((o/"run.json").read_text())
            require(receipt["verified"] is aggregate_ok and receipt["junit_error"]==(None if aggregate_ok else "junit_aggregate"),
                    "main result receipt")
            expected_cases=[{"name":"test_stage4b_probe","result":"passed","seconds":"0"}] if aggregate_ok else []
            require(receipt["cases"]==expected_cases,"main case identity")
    print("PASS",count,"bounded cases, 5 negative controls, synthetic child and main wrapper positive/negative")

if __name__=="__main__": main()
