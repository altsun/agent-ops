"""Reproduce installed-regular-package collision with a synthetic local venv.
No pip, registry, network or actual installed Agent Ops account is used.
"""
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import venv

ROOT = pathlib.Path(__file__).resolve().parents[2]
RUNNER = pathlib.Path("verification/codex-plugin-otel/check_native_role_execution.py")
ROLE = RUNNER.with_name("check_native_role_path.py")
MAPPING = RUNNER.with_name("check_native_mapping.py")
PACKAGE = pathlib.Path("src/agentops")
EXPECTED = "f1d785712aa019d1d22d234b158ae76a729f10ecc3496104bddaa40726658fc0"
PRIOR = "b9073b390cb438de0f37162c0e64926c167d3ad79456477a135ef74e83815fee"
def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def lf(path):
    return path.read_bytes().replace(b"\r\n",b"\n")
candidate = lf(ROOT / RUNNER)
require(sha(candidate)==EXPECTED, "runner source identity")
line = b'        shutil.copyfile(ROOT / "src/agentops/__init__.py", src / "__init__.py")\n'
require(candidate.count(line)==1, "unique mutation target")
mutant=candidate.replace(line,b"",1)
require(sha(mutant)==PRIOR,"prior runner bytes")
env = {k:os.environ[k] for k in ("SYSTEMROOT","WINDIR") if os.name=="nt" and k in os.environ}
def call(python, args, cwd, extra=None):
    return subprocess.run([str(python),"-B",*args],cwd=cwd,env={**env,**(extra or {})},capture_output=True,
                          text=True,encoding="utf-8",timeout=90,check=False)
with tempfile.TemporaryDirectory(prefix="native-role-installed-collision-") as tmp:
    folder=pathlib.Path(tmp); repo=folder/"repo"
    for rel in (RUNNER,ROLE,MAPPING,PACKAGE/"__init__.py",PACKAGE/"otlp_preview.py"):
        dest=repo/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(lf(ROOT/rel))
    virt=folder/"venv";venv.EnvBuilder(with_pip=False).create(virt)
    py=virt/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    require(py.is_file(),"venv runtime absent")
    site=call(py,["-I","-c","import sysconfig;print(sysconfig.get_path('purelib'))"],repo)
    require(site.returncode==0,"venv site lookup")
    purelib=pathlib.Path(site.stdout.strip()).resolve(strict=True)
    require(purelib.is_relative_to(virt.resolve()),"site not contained in disposable venv")
    (purelib/"agentops-synthetic.pth").write_text(str(repo/"src")+"\n",encoding="utf-8")
    namespace=folder/"namespace"/"src"/"agentops";namespace.mkdir(parents=True)
    shutil.copyfile(repo/PACKAGE/"otlp_preview.py",namespace/"otlp_preview.py")
    outcomes=[]
    for regular in (False,True):
        if regular:shutil.copyfile(repo/PACKAGE/"__init__.py",namespace/"__init__.py")
        result=call(py,["-c","import agentops.otlp_preview as m; print(m.__file__)"],repo,
                    {"PYTHONPATH":str(namespace.parent)})
        require(result.returncode==0,"import resolution control")
        actual=pathlib.Path(result.stdout.strip()).resolve(strict=True)
        expected=(namespace/"otlp_preview.py" if regular else repo/PACKAGE/"otlp_preview.py").resolve(strict=True)
        require(actual==expected,"regular-package precedence oracle mismatch")
        outcomes.append({"fixture_package_init":regular,"resolved":"fixture" if regular else "installed"})
    controls=[]
    for variant,raw in (("prior-v2",mutant),("candidate",candidate)):
        (repo/RUNNER).write_bytes(raw)
        result=call(py,["-I",str(repo/RUNNER)],repo)
        if variant=="prior-v2":
            require(result.returncode!=0 and "guard mutant did not false-PASS" in result.stderr,"prior CI failure not reproduced")
            status="expected-ci-failure"
        else:
            require(result.returncode==0 and "ROLE_EXECUTION_PASS 7 modes: 2 accepted, 5 rejected" in result.stdout
                    and "MAPPING_EXECUTION_PASS 3 modes" in result.stdout
                    and "ROLE_GUARD_MUTANT_REJECTED 2 optimized modes" in result.stdout and not result.stderr.strip(),
                    "candidate full role fixture failed")
            status="pass"
        controls.append({"variant":variant,"status":status})
print(json.dumps({"platform":os.name,"runtime":sys.version.split()[0],"actual_import_controls":outcomes,
                  "actual_runner_controls":controls,"limits":"Disposable no-pip venv and local .pth only; emulates regular editable package precedence, not package publishing or complete security clearance."},sort_keys=True))
