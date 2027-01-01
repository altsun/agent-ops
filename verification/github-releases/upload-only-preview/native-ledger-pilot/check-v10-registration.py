"""Current V10 registration verifier; offline only, no provider or real token."""
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
from pathlib import Path, PureWindowsPath
import shlex
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]

ACTIVE=ROOT/".github/workflows/release-ledger-cas-pilot.yml"
OLD_HASH="5eb5260467ada3d1d77f46dfce2ad06687442bd3d1f9b2247f18617919d6f16a"
NEW_HASH="07fd72c87b6365fde3d62844689e0d2a781653625edc1ddf0ad7dc64e5ab30b5"
HISTORICAL={
"check-registration.py":"9fe554ad574428799e9a04bde46b2aca57cc390c43f79c0b879af82fd9a6b09c",
"activation.workflow.yml.disabled":"42f15a223768f77c88c0cd1a9b8b4c43f39cf852260971f71127d658533c4aba",
"check-hosted.py":"0c73444cb4fdddcfe51840ae319a701989a29978eda565edaaf163b1d41197ff",
"check.py":"56cb7a7c488716ea8d3af9871b5e003905208102ff8471fdd981b7d09a27ae85",
"bridge.py":"99fe040769945e009d0056ac60f6aa85a05f3ddf51c4e8747887611e07cfe456",
"check-bridge.py":"e65e6a0d9ebbfdbebf1828db326fbe56953a5250ca719c775ffad2d63895a4bf",
"native_adapter.py":"3e3b4f0fc61610c02089a6c1e299459554b8b45b64393b70898bc65626488eae",
"check_native_fixture.py":"1fdfc68a2b850f731796ced0c56b0072c66dd053a6737f917bb643c99228b6d9",
"hosted_cli.py":"b1ecc4e74e1f9288cbf0062fef19c3b1e2c667898b20b937e65143ebac4e24ba"}
V10={
"V10-EXPIRING-AUTHORIZATION.md":"01df4b24753970e984bed7f39db46338f75220667ed3cd0f5443e514a46386ab",
"V10-INTEGRATION-PREVIEW.md":"bc2a7a7b03cd5c19c23b4fcb669e014ef44c0910efc1ef79bca7c0812d990a80",
"V10-NATIVE-SOURCE-CANDIDATE.md":"e7831112c1b6f59c8eecdd3f9c05aaeafcb3c1e9fd8bee3f67113ee5b1b7fcfc",
"check-expiring-integration.py":"4a708f970a1beaac0cd107afe507e67f36c92948557dc8a9345f4780b5c248cc",
"check-expiring-native.py":"054c9cbca32b76fd4b7f88f1351a1e58035054874ef22dfa1f7a46b6b82c82bb",
"check-expiring.py":"1fe02b014852c24bd462f9f7ccd8d04c62971e3c95f7ea4523a2b381bc5be89a",
"expiring-native.workflow.yml.disabled":NEW_HASH,
"expiring.workflow.yml.disabled":"0f5999ff87ea440ff13f49419ad4ca1606ae1fcf172f775c746c22523c7e4055",
"expiring_entry.py":"1825612c190b573667c45d73c48e9984f70706f1226626cf95e6088c8e9737d5",
"expiring_inert_read.py":"e413537e56a6a2671390e86933f54cdaa197dba4092a1ec8c58ec272b8f8b778",
"expiring_native_entry.py":"c177afdff59c69644c280d2c12f33fa0530061f07217a9ed0da19aa795da3bf8",
"expiring_native_policy.py":"ac214a2a8e3d14d082b9b45383c2b5a29eba15b4aa98487b60b5ad45311edcf7",
"expiring_native_projection.py":"a8779a443874d0766dce9fa01de4712dfcb9d01c398b9d568b240c01986cba6a",
"expiring_precheck.py":"e91e1d2fc3c21677998a503632b92e69265759866242b7156620bfb7d29a0642",
"expiring_preview.py":"d943803fc604f7a44c7554cb232f9a72fbf6b1e6c85cb242ebca37bb5e05f84f",
"expiring_projection.py":"7c889af08be215f21bebdcb942133498c898e48259ec401dcf8b027826b688d3"}

def need(ok,reason):
    if not ok:raise ValueError(reason)

def enc(value):return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")

def sha(raw):return hashlib.sha256(raw).hexdigest()

def canonical_source(path):
    raw=path.read_bytes().replace(b"\r\n",b"\n")
    need(b"\r" not in raw,"canonical LF source")
    return raw

def pinned(name,want,source=HERE):
    raw=canonical_source(source/name)
    need(sha(raw)==want,"historical/source drift: "+name)
    return raw

def load(name,file):
    spec=importlib.util.spec_from_file_location(name,HERE/file)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def minimal_env():
    e={"LC_ALL":"C","LANG":"C"}
    if os.name=="nt":
        for k in ("SystemRoot","ProgramFiles"):
            need(k in os.environ,"missing Windows system metadata")
            e[k]=os.environ[k]
    return e

def checked_command(argv,env):
    p=subprocess.run(argv,env=env,timeout=15,capture_output=True)
    need(p.returncode==0,"trusted command failed")
    return p.stdout.decode("utf-8","strict").strip()

def bash_identity(version,witness,windows,expected_paths):
    """Version label is not installation identity; bind actual runtime too."""
    rows=version.splitlines()
    need(bool(rows),"Bash version missing")
    banner=re.fullmatch(r"GNU bash, version ([0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,4}\([1-9][0-9]{0,3}\)-release) \(([a-z0-9_]+(?:-[a-z0-9_]+){2,3})\)",rows[0],flags=re.ASCII)
    need(banner is not None and len(witness)==(9 if windows else 5),"Bash version format")
    need(tuple(witness[:2])==banner.groups(),"Bash builtin version/machine mismatch")
    machine,ostype,system=witness[1:4]
    if windows:
        # Compile-time target labels vary; actual MSYS/MinGW runtime and
        # mapped binaries from the selected Git installation are independent
        # requirements. A Cygwin target label is not a Cygwin runtime grant.
        need(re.fullmatch(r"(?:x86_64|aarch64)-[a-z0-9_]+-(?:msys|cygwin|mingw32)",machine,flags=re.ASCII) is not None
             and ostype in ("msys","cygwin","mingw32","mingw64"),"Windows Bash target")
        need(re.fullmatch(r"(?:MSYS|MINGW64|UCRT64|CLANGARM64)_NT-[0-9]+\.[0-9]+(?:-[0-9]+)?",system,flags=re.ASCII) is not None,"Git MSYS runtime identity")
        mapped=tuple(PureWindowsPath(x) for x in witness[4:])
        expected=tuple(PureWindowsPath(x) for x in expected_paths)
        need(len(expected)==5 and all(x.is_absolute() and ".." not in x.parts for x in mapped)
             and mapped[0] in (expected[0],expected[1]) and mapped[1:]==expected[1:],"Git runtime path mapping")
    else:
        need(re.fullmatch(r"(?:x86_64|aarch64)-[a-z0-9_]+-linux-(?:gnu|musl)",machine,flags=re.ASCII) is not None
             and ostype in ("linux-gnu","linux-musl") and system=="Linux","OS Bash runtime identity")
        need(tuple(witness[4:])==tuple(expected_paths),"OS Bash path mapping")

def bash_identity_controls():
    root="C:/Program Files/Git/usr/bin/"
    paths=(root+"bash.exe",root+"bash.exe",root+"msys-2.0.dll",root+"uname.exe",root+"cygpath.exe")
    wrapper=("C:/Program Files/Git/bin/bash.exe",*paths[1:])
    # One actual native local banner, two explicitly synthetic alternative
    # GNU Windows build target labels; hosted banner not printed.
    old="GNU bash, version 5.2.26(1)-release (x86_64-pc-msys)"
    v="GNU bash, version 5.3.20(1)-release (x86_64-pc-cygwin)"
    mingw="GNU bash, version 5.3.20(1)-release (x86_64-w64-mingw32)"
    a=("5.2.26(1)-release","x86_64-pc-msys","msys","MINGW64_NT-10.0-26300",*paths)
    b=("5.3.20(1)-release","x86_64-pc-cygwin","cygwin","MSYS_NT-10.0-26100",*paths)
    c=("5.3.20(1)-release","x86_64-w64-mingw32","mingw32","MINGW64_NT-10.0-26100",*paths)
    linux="GNU bash, version 5.1.16(1)-release (x86_64-pc-linux-gnu)"
    l=("5.1.16(1)-release","x86_64-pc-linux-gnu","linux-gnu","Linux","/usr/bin/bash")
    controls=0
    for banner,witness,windows,expected in ((old,a,True,paths),(v,b,True,paths),(mingw,c,True,wrapper),(mingw,(*c[:4],*wrapper),True,wrapper),(linux,l,False,("/usr/bin/bash",))):
        bash_identity(banner,witness,windows,expected);controls+=1
    need("msys" not in v.lower() and "msys" not in mingw.lower(),"old banner false rejection witnesses")
    for banner,witness,windows,expected in (
        ("BusyBox ash, version 5.3.20",b,True,paths),
        ("GNU bash, version 5.3.20",b,True,paths),
        ("GNU bash, version 5.03.20(1)-release (x86_64-pc-cygwin)",b,True,paths),
        (v,("5.3.19(1)-release",*b[1:]),True,paths),
        (v,(b[0],"x86_64-pc-msys",*b[2:]),True,paths),
        (v,(*b[:3],"CYGWIN_NT-10.0-26100",*paths),True,paths),
        (v,(*b[:3],"Linux",*paths),True,paths),
        (v,(*b[:4],"C:/cygwin64/bin/bash.exe",*paths[1:]),True,paths),
        (v,(*b[:4],"C:/Program Files/Git/bin/other.exe",*paths[1:]),True,wrapper),
        (v,(*b[:4],*paths[:2],"C:/other/msys-2.0.dll",*paths[3:]),True,paths),
        (v,(*b[:4],*paths[:3]),True,paths),
        (v,(*b[:2],"linux-gnu",*b[3:]),True,paths),
        (linux,l,True,paths),
        (linux,(*l[:4],"/tmp/bash"),False,("/usr/bin/bash",)),
        (old,a,False,("/usr/bin/bash",))):
        try:bash_identity(banner,witness,windows,expected)
        except ValueError:controls+=1;continue
        raise RuntimeError("invalid Bash identity escaped")
    source=Path(__file__).read_text(encoding="utf-8")
    variants=(
        ('need(tuple(witness[:2])==banner.groups(),"Bash builtin version/machine mismatch")','pass',
         (v,("5.3.19(1)-release",*b[1:]),True,paths)),
        ('need(re.fullmatch(r"(?:MSYS|MINGW64|UCRT64|CLANGARM64)_NT-[0-9]+\\.[0-9]+(?:-[0-9]+)?",system,flags=re.ASCII) is not None,"Git MSYS runtime identity")','pass',
         (v,(*b[:3],"CYGWIN_NT-10.0-26100",*paths),True,paths)),
        ('and mapped[0] in (expected[0],expected[1]) and mapped[1:]==expected[1:],"Git runtime path mapping")','and True,"Git runtime path mapping")',
         (v,(*b[:4],"C:/cygwin64/bin/bash.exe",*paths[1:]),True,paths)))
    mutants=0
    for before,after,args in variants:
        need(source.count(before)==2 if before.startswith("need(tuple") or before.startswith("and mapped") else source.count(before)==1,"identity mutant anchor")
        ns={"__name__":"inert_identity_mutant","__file__":str(Path(__file__))}
        exec(compile(source.replace(before,after,1),str(Path(__file__)),"exec"),ns)
        ns["bash_identity"](*args);mutants+=1
    return controls,mutants

class PortableShell:
    """Actual selected Git Bash or OS Bash; exact current Python executable.
    Test-only process shim, no installation/PATH mutation outside child.
    """
    def __init__(self,root):
        self.root=root;self.env=minimal_env()
        root.mkdir()
        if os.name=="nt":
            path=shutil.which("git")
            need(path is not None,"Git executable unavailable")
            git=Path(path).resolve(strict=True)
            need(git.name.lower()=="git.exe" and git.parent.name.lower() in ("cmd","bin"),"unrecognized Git installation")
            install=git.parent.parent
            bash=(install/"bin"/"bash.exe").resolve(strict=True)
            need(bash.is_file() and bash.is_relative_to(install),"Git Bash outside selected installation")
            self.env["PATH"]=os.pathsep.join((str(install/"bin"),str(Path(self.env["SystemRoot"])/"System32")))
            need(".windows." in checked_command([str(git),"--version"],self.env),"not Git for Windows")
            exec_path=Path(checked_command([str(git),"--exec-path"],self.env)).resolve(strict=True)
            need(exec_path.is_relative_to(install),"Git core outside selected installation")
            # Historical verifier uses the standard ProgramFiles location;
            # refuse an unverified alternate rather than guessing a path.
            historical=(Path(self.env["ProgramFiles"])/"Git/bin/bash.exe").resolve(strict=True)
            need(historical==bash,"historical Bash differs from selected Git")
        else:
            path=shutil.which("bash")
            need(path is not None,"OS Bash unavailable")
            bash=Path(path).resolve(strict=True)
            need(bash==Path("/bin/bash").resolve(strict=True),"unexpected OS Bash")
            self.env["PATH"]="/usr/local/bin:/usr/bin:/bin"
        self.bash=str(bash)
        version=checked_command([self.bash,"--version"],self.env)
        if os.name=="nt":
            names=("bash.exe","msys-2.0.dll","uname.exe","cygpath.exe")
            runtime=tuple((install/"usr/bin"/name).resolve(strict=True) for name in names)
            need(all(path.is_file() and path.is_relative_to(install) for path in runtime),"Git runtime files outside selected installation")
            command='printf "%s\\n" "$BASH_VERSION" "$MACHTYPE" "$OSTYPE"; /usr/bin/uname -s; /usr/bin/cygpath -am "$BASH"; /usr/bin/cygpath -am /usr/bin/bash.exe; /usr/bin/cygpath -am /usr/bin/msys-2.0.dll; /usr/bin/cygpath -am /usr/bin/uname.exe; /usr/bin/cygpath -am /usr/bin/cygpath.exe'
            expected=(str(bash),*map(str,runtime))
        else:
            command='printf "%s\\n" "$BASH_VERSION" "$MACHTYPE" "$OSTYPE"; /usr/bin/uname -s; /usr/bin/readlink -f "$BASH"'
            expected=(str(bash),)
        witness=checked_command([self.bash,"--noprofile","--norc","-c",command],self.env).splitlines()
        bash_identity(version,witness,os.name=="nt",expected)
        py=Path(sys.executable).resolve(strict=True)
        need(py.is_file() and "\n" not in py.as_posix() and "\r" not in py.as_posix(),"Python identity")
        # Shell command name is intentionally python3 in the reviewed workflow.
        # The shim uses exactly the running interpreter, not a user alias/PATH.
        self.shim=root/"python3"
        self.shim.write_bytes(("#!/bin/sh\nexec "+shlex.quote(py.as_posix())+' "$@"\n').encode("utf-8"))
        self.shim.chmod(0o700)
        self.env["PATH"]=str(root)+os.pathsep+self.env["PATH"]
        witness='python3 -I -B -c "import sys,json; print(json.dumps([sys.executable, list(sys.version_info[:3]), sys.flags.isolated, sys.dont_write_bytecode]))"'
        out=checked_command([self.bash,"--noprofile","--norc","-c",witness],self.env)
        row=json.loads(out)
        need(Path(row[0]).resolve(strict=True)==py and row[1]==list(sys.version_info[:3]) and row[2:]==[1,True],"Python3 shim did not use exact running interpreter")
    def child_env(self,e):
        fields={"LEDGER_PILOT_SETUP_B64","LEDGER_PILOT_PREFLIGHT_B64","GITHUB_ACTOR_ID","GITHUB_ACTOR",
                "GITHUB_TRIGGERING_ACTOR","GITHUB_REPOSITORY","GITHUB_REPOSITORY_ID","GITHUB_REF","GITHUB_EVENT_NAME",
                "GITHUB_RUN_ATTEMPT","GITHUB_JOB","GITHUB_WORKFLOW_REF","GITHUB_ACTIONS","RUNNER_ENVIRONMENT",
                "GITHUB_SERVER_URL","GITHUB_API_URL","GITHUB_GRAPHQL_URL","GITHUB_RUN_ID","GITHUB_SHA","GITHUB_WORKFLOW_SHA",
                "RUNNER_TEMP","GITHUB_OUTPUT","ARTIFACT_ID","ARTIFACT_DIGEST","SSLKEYLOGFILE"}
        need(set(e)<=fields|{"GITHUB_TOKEN"},"unexpected synthetic shell env key")
        env=dict(self.env)
        env.update({k:str(value) for k,value in e.items() if k in fields})
        need("GITHUB_TOKEN" not in env,"no shell token")
        return env
    def run_shell(self,script,e,target,expected):
        # Exactly the generated source bytes, executed as a shell file,
        # as Actions does; no long command-line truncation or inline edits.
        env=self.child_env(e)
        before=target.read_bytes() if target.exists() and target.is_file() else None
        with tempfile.TemporaryDirectory() as temp:
            f=Path(temp)/"step.sh";data=script.encode("utf-8");f.write_bytes(data)
            need(f.read_bytes()==data,"exact script")
            run=subprocess.run([self.bash,"--noprofile","--norc",f.as_posix()],env=env,timeout=15,capture_output=True)
        if not expected:
            need(run.returncode==2 and (not target.is_file() or target.read_bytes()==before),"denied shell")
            return None
        need(run.returncode==0 and before==b"","actual shell exit="+str(run.returncode))
        raw=target.read_bytes();need(raw.startswith(b"receipt_b64=") and raw.count(b"\n")==1,"single canonical output")
        val=raw[len(b"receipt_b64="):-1].decode("ascii");d=json.loads(base64.b64decode(val,validate=True))
        need(base64.b64decode(val)==enc(d),"canonical receipt")
        return val,d

def historical_bytes():
    raw=pinned("activation.workflow.yml.disabled",HISTORICAL["activation.workflow.yml.disabled"])
    old=b"# FUTURE REGISTRATION ONLY. Offline activation candidate; do not install.\n"
    new=b"# Synthetic-only workflow; disabled by default until separate owner enable/dispatch approval.\n"
    need(raw.startswith(old),"historical projection header")
    snapshot=new+raw[len(old):]
    need(sha(snapshot)==OLD_HASH,"literal historical active hash")
    return snapshot

def historical_check(shell,root):
    # A disposable exact historical filesystem, never the current active
    # registration. Original checker and imports byte-identical at literal pins.
    folder=root/"verification/github-releases/upload-only-preview/native-ledger-pilot"
    folder.mkdir(parents=True)
    for name,want in HISTORICAL.items():(folder/name).write_bytes(pinned(name,want))
    active=root/".github/workflows/release-ledger-cas-pilot.yml";active.parent.mkdir(parents=True)
    active.write_bytes(historical_bytes())
    args=[sys.executable,"-I","-B"]
    if sys.flags.optimize:args.append("-O")
    run=subprocess.run(args+[str(folder/"check-registration.py")],env=shell.env,timeout=90,capture_output=True)
    need(run.returncode==0 and not run.stderr,"historical replay failed")
    j=json.loads(run.stdout)
    need(j=={"registration_exact":True,"literal_gate_worlds":128,"admitted":2,"FP":0,"FN":0,
             "registration_mutants":7,"schedule_model_mutants":1,"actual_shell_controls":14,
             "hosted":False,"write_authority":False},"historical receipt")
    return j

def verify_active(raw,native,projection):
    need(sha(raw)==NEW_HASH and raw==projection.render() and raw==pinned("expiring-native.workflow.yml.disabled",NEW_HASH),"current exact registration bytes")
    d=native.verify_projection(raw)
    need(set(d["on"])=={"workflow_dispatch"} and "vars." not in raw.decode("utf-8")
         and b"AGENT_OPS_LEDGER_PILOT_ENABLED" not in raw,"no persistent activation")
    return d

def checked_result(fn):
    stdout=io.StringIO()
    with contextlib.redirect_stdout(stdout):fn()
    j=json.loads(stdout.getvalue())
    need(j.get("actual_hosted") is False and j.get("write_authority") is False,"offline receipt")
    return j

def main():
    for name,want in {**V10,**HISTORICAL}.items():pinned(name,want)
    identity_controls,identity_mutants=bash_identity_controls()
    # Verify every exact source byte before importing any candidate module.
    sys.path.insert(0,str(HERE))
    projection=load("registered_native_projection","expiring_native_projection.py")
    native=load("registered_native_checker","check-expiring-native.py")
    integrated=load("registered_integration_checker","check-expiring-integration.py")
    pure=load("registered_pure_checker","check-expiring.py")
    raw=canonical_source(ACTIVE);d=verify_active(raw,native,projection)
    # Separate structural proof in the exact reviewed native/integration
    # checkers, plus these exact active registration substitution witnesses.
    mutants=0
    for other in (historical_bytes(),raw.replace(b"  workflow_dispatch:",b"  push:",1),
                  raw.replace(b"github.actor_id == '23631165'",b"true",1),
                  raw.replace(b"now<expires",b"now<=expires",1),
                  raw.replace(b"environment: release-ledger-cas-pilot-20261231-01",b"environment: production",1),
                  raw.replace(b"expiring_native_entry.py pilot",b"hosted_cli.py pilot",1),
                  raw.replace(b"github.run_attempt == 1",b"vars.AGENT_OPS_LEDGER_PILOT_ENABLED == 'true'",1)):
        need(other!=raw,"active mutation anchor")
        try:verify_active(other,native,projection)
        except ValueError:mutants+=1;continue
        raise RuntimeError("registration mutant survived")
    need(sha(historical_bytes())!=sha(raw) and d["jobs"]["pilot"]["environment"]=="release-ledger-cas-pilot-20261231-01","distinct historical scope")
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        # Actual source-pin omission witness: a corrupted inert file must be
        # rejected before ever becoming an imported source module.
        sample=root/"literal.txt";sample.write_bytes(b"reviewed literal\n")
        want=sha(b"reviewed literal\n");need(pinned("literal.txt",want,root)==b"reviewed literal\n","source pin positive")
        sample.write_bytes(b"different literal\n")
        try:pinned("literal.txt",want,root)
        except ValueError:pass
        else:raise RuntimeError("source pin drift escaped")
        source=Path(__file__).read_text(encoding="utf-8")
        anchor='need(sha(raw)==want,"historical/source drift: "+name)'
        need(source.count(anchor)==2,"pin omission anchor")
        ns={"__name__":"literal_pin_mutant","__file__":str(Path(__file__))}
        exec(compile(source.replace(anchor,"pass",1),str(Path(__file__)),"exec"),ns)
        need(ns["pinned"]("literal.txt",want,root)==b"different literal\n","actual pin omission witness")
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);shell=PortableShell(root/"trusted-shell")
        portable_env_controls=0
        e=shell.child_env({"GITHUB_ACTOR_ID":"23631165","GITHUB_TOKEN":"synthetic-not-exposed"})
        need("GITHUB_TOKEN" not in e and e["PATH"]==shell.env["PATH"],"synthetic token omitted")
        portable_env_controls+=1
        for key in ("PATH","BASH_ENV","ENV"):
            try:shell.child_env({key:"synthetic-forbidden"})
            except ValueError:portable_env_controls+=1;continue
            raise RuntimeError("unexpected shell environment survived")
        old=historical_check(shell,root/"historical-exact")
        # Only replace the prior test harness OS-shell adapter; the earlier
        # source/checker bytes, gate source, expected output and literal
        # controls are pinned and unchanged. Execute actual script files,
        # not a synthetic shell evaluator or a weakened verification.
        integrated.run_shell=shell.run_shell
        native.run_native_shell=shell.run_shell
        a=checked_result(pure.checks);i=checked_result(integrated.checks);n=checked_result(native.checks)
        need((a["worlds"],a["admitted"],a["FP"],a["FN"],a["actual_controls"],a["actual_gate_mutants"])==(1792,3,0,0,42,9),"pure proof")
        need((i["schedule_worlds"],i["scheduled"],i["FP"],i["FN"],i["actual_shell_controls"],i["actual_inert_cli_controls"],i["mutants"])==(96,2,0,0,30,4,14),"portable integrated proof")
        need((n["actual_controls"],n["inline_shell_controls"],n["source_mutants"],n["literal_native_pair"],n["max_inert_read_calls"])==(76,9,6,2,32),"portable native proof")
    print(json.dumps({"registration_exact":True,"historical_sha256":OLD_HASH,"current_sha256":NEW_HASH,
        "registration_mutants":mutants,"source_pin_controls":2,"source_pin_mutants":1,"historical":old,"pure":a,"integrated":i,"native":n,
        "bash_identity_controls":identity_controls,"bash_identity_mutants":identity_mutants,"portable_actual_shell":True,"portable_env_controls":portable_env_controls,"actual_hosted":False,"write_authority":False},sort_keys=True))

if __name__=="__main__":main()
