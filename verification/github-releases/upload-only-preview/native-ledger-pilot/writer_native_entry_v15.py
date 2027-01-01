"""Unregistered V15 native binder; exact registered source and fresh grant required."""
import hashlib
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
# Exact stdlib-only runtime prefix, loaded by fixed path in a fresh no-site
# CLI process. Preserve historical check.py and reject unexpected alias.
def bind_runtime():
    here=Path(__file__).resolve().parent
    old=here/"check.py";runtime=here/"check_runtime_v15.py"
    def canonical(path):
        if not path.is_file() or path.is_symlink():raise ValueError("runtime-path")
        data=path.read_bytes().replace(b"\r\n",b"\n")
        if b"\r" in data:raise ValueError("runtime-source")
        return data
    original=canonical(old)
    if hashlib.sha256(original).hexdigest()!="56cb7a7c488716ea8d3af9871b5e003905208102ff8471fdd981b7d09a27ae85":
        raise ValueError("runtime-original")
    if original.count(b"import yaml\n")!=1 or original.count(b"def fixture():")!=1:
        raise ValueError("runtime-anchor")
    expected=original.split(b"def fixture():",1)[0].replace(b"import yaml\n",b"").rstrip(b"\n")+b"\n"
    if canonical(runtime)!=expected:raise ValueError("runtime-projection")
    existing=sys.modules.get("check")
    if existing is not None:
        # Imported test-only call paths may already hold the exact historical
        # module. The actual registered CLI must always be fresh.
        if __name__=="__main__" or Path(getattr(existing,"__file__","")).resolve() not in (old.resolve(),runtime.resolve()):
            raise ValueError("runtime-alias")
        return
    if "check" in sys.modules or "check_runtime_v15" in sys.modules:
        raise ValueError("runtime-alias")
    spec=importlib.util.spec_from_file_location("check",runtime)
    if spec is None or spec.loader is None:raise ValueError("runtime-loader")
    module=importlib.util.module_from_spec(spec)
    sys.modules["check"]=module
    spec.loader.exec_module(module)
    if Path(module.__file__).resolve()!=runtime.resolve():raise ValueError("runtime-binding")


try:
    bind_runtime()
except Exception:
    if __name__=="__main__":
        print('{"actual_writer_token_scope":"UNKNOWN","result":"HOLD","write_authority":false}')
        sys.exit(2)
    raise ImportError("v15-runtime-import-denied") from None
import bridge as b
import hosted_cli as h
import writer_precheck_v15 as pre
import writer_probe_entry_v15 as entry
import writer_probe_v15 as probe
from check import need,positive

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
PFX="verification/github-releases/upload-only-preview/native-ledger-pilot/"
PINNED=("writer_precheck_v15.py","writer_probe_entry_v15.py","writer_native_entry_v15.py",
        "writer_probe_v15.py","diagnostic_precheck_v14.py","ruleset_dual_v14.py","ruleset_semantic.py",
        "ruleset_diagnostic.py","bridge.py","hosted_cli.py","expiring_preview.py","expiring_precheck.py",
        "native_adapter.py","check.py","check_runtime_v15.py")
ACTIVE=".github/workflows/release-ledger-cas-pilot.yml"
INACTIVE=PFX+"conditional-writer-v15.workflow.yml.disabled"
HOLD={"actual_writer_token_scope":"UNKNOWN","result":"HOLD","write_authority":False}


class NativeReadOnly(b.ReadOnlyHTTP):
    """Original fixed native read routes plus exact current main ref."""
    def get(self,key,value=None):
        if key=="main_ref":
            need(value is None,"fixed-main-read")
            return self._read("GET",b.PREFIX+"/git/ref/heads/main",None)
        return super().get(key,value)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def expected_pins(raw):
    # The only accepted workflow is the exact owner-bound projected bytes.
    # Both source-check blocks must contain identical full fixed pin sets.
    need(type(raw) is bytes and len(raw)<=131072,"v15-workflow-shape")
    text=raw.decode("utf-8")
    blocks=re.findall(r"(?m)^          sha256sum --check --status <<'PINNED_SOURCE'\n(.*?)^          PINNED_SOURCE$",text,re.S|re.M)
    need(len(blocks)==2 and blocks[0]==blocks[1],"v15-source-pin-blocks")
    pins={}
    for line in blocks[0].splitlines():
        m=re.fullmatch(r"          ([0-9a-f]{64})  "+re.escape(PFX)+r"([a-z0-9_.-]+)",line)
        need(m is not None and m.group(2) in PINNED and m.group(2) not in pins,"v15-source-pin-line")
        pins[m.group(2)]=m.group(1)
    need(set(pins)==set(PINNED),"v15-source-pin-closure")
    return pins


def local_source():
    # Fixed local read-only commands; no credential or repository fetch.
    # Never transfer the injected job token or arbitrary GIT_* values to
    # a subprocess. This is a local metadata-only child, not a Git auth path.
    child_env={k:os.environ[k] for k in ("PATH","SystemRoot","WINDIR","PATHEXT","COMSPEC") if k in os.environ}
    executable=Path("/usr/bin/git") if os.name!="nt" else Path(shutil.which("git") or "")
    need(executable.is_absolute() and executable.is_file(),"v15-local-git-program")
    def git(*args):
        result=subprocess.run([str(executable),"-C",str(ROOT),*args],env=child_env,
                              capture_output=True,timeout=10,check=False)
        need(result.returncode==0,"v15-local-git")
        return result.stdout
    need(Path(git("rev-parse","--show-toplevel").decode("utf-8").strip()).resolve(strict=True)
         == ROOT.resolve(strict=True),"v15-local-git-root")
    def read(relative):
        path=ROOT/relative
        need(path.is_file() and not path.is_symlink()
             and path.resolve(strict=True).is_relative_to(ROOT.resolve(strict=True)),"v15-source-file")
        return path.read_bytes()
    head=git("rev-parse","HEAD").decode("ascii").strip()
    clean=git("status","--porcelain","--untracked-files=all")==b""
    return {"checkout_sha":head,"clean":clean,"active":read(ACTIVE),"inactive":read(INACTIVE),
            "pins":{name:digest(read(PFX+name)) for name in PINNED}}


def verify_source(evidence,s):
    need(type(evidence) is dict and set(evidence)=={"checkout_sha","clean","active","inactive","pins"}
         and evidence["clean"] is True and evidence["checkout_sha"]==s["workflow_sha"]
         and type(evidence["active"]) is bytes and type(evidence["inactive"]) is bytes
         and evidence["active"]==evidence["inactive"]
         and digest(evidence["active"])==s["workflow_blob"],"v15-registered-source")
    pins=expected_pins(evidence["active"])
    need(type(evidence["pins"]) is dict and pre.canonical(evidence["pins"])==pre.canonical(pins),"v15-source-pins")
    return evidence["active"],evidence["checkout_sha"]


def execute(phase,env,*,source_probe=None,read_connection=None,write_connection=None,clock=None):
    """Explicit synthetic test seams; default fixed official adapters only
    after actual local registered-source verification and owner-bound gate.
    No env-selected destination, token discovery, or retry.
    """
    clock=(lambda:time.time_ns()//1_000_000_000) if clock is None else clock
    temporal=h.InvocationClock(clock)
    try:
        need(__name__=="__main__" or (read_connection is not None and write_connection is not None),
             "v15-explicit-injected-test-seams")
        now=temporal.tick();actual=pre.decide(phase,env,now)
        grant,_=pre.decode(env["LEDGER_CONDITIONAL_SETUP_B64"])
        s,_=probe.validate(grant,now);temporal.arm(s)
        pre.retained(env,actual,s);temporal.tick()
        raw,checkout=verify_source((local_source if source_probe is None else source_probe)(),s)
        temporal.tick()
        legacy=probe.legacy_setup(s)
        token=None
        def read_factory(setup,context):
            nonlocal token
            temporal.tick()
            need(token is None and phase in ("prepare","pilot")
                 and pre.canonical(setup)==pre.canonical(legacy)
                 and context["run_id"]==actual["run_id"]
                 and context["job"]==actual["job"],"v15-token-binding")
            # One explicit lazy lookup of the job-injected token, never
            # printed, persisted, discovered or copied through whole env.
            token=env["GITHUB_TOKEN"]
            return NativeReadOnly(token,setup,context["run_id"],connection_factory=read_connection)
        def transport_factory(setup,admission):
            temporal.tick()
            need(token is not None and phase=="pilot" and actual["job"]=="pilot"
                 and pre.canonical(setup)==pre.canonical(legacy)
                 and type(admission["run_id"]) is int and admission["run_id"]==actual["run_id"]
                 and positive(admission["pilot_job_id"]) and admission["discovery_only"] is True,
                 "v15-writer-binding")
            # All exact owner environment/artifact/approval/temporal checks
            # are performed by probe.admit before this factory is invoked.
            # Construction performs no network. Original fixed pair sends
            # only after canonical typed one-use claim echo.
            return b.DiscoveryNativeHTTP(token,setup,admission,connection_factory=write_connection)
        return entry.invoke(phase,env,read_factory,transport_factory,temporal.tick,
                            workflow_bytes=raw,checkout_sha=checkout)
    except Exception:
        return dict(HOLD)


def main(argv=None,*,env=None,source_probe=None,read_connection=None,write_connection=None,clock=None,emit=print):
    args=list(sys.argv[1:] if argv is None else argv)
    if len(args)!=2 or args[0]!="--registered-synthetic-only" or args[1] not in ("prepare","receipt","pilot"):
        result=dict(HOLD)
    else:
        result=execute(args[1],os.environ if env is None else env,source_probe=source_probe,
                       read_connection=read_connection,write_connection=write_connection,clock=clock)
    emit(pre.canonical(result).decode("ascii"))
    return 0 if result["result"] in {"PREPARED_READ_ONLY","OWNER_REVIEW_REQUIRED","DISCOVERY_WITNESS_PREVIEW"} else 2


if __name__=="__main__":
    sys.exit(main())
