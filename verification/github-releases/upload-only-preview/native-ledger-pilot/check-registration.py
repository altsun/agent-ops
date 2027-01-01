"""Read-only verification of the proposed registered default-false file.
No hosted workflow execution or provider call.
"""
import importlib.util
import itertools
import os
import subprocess
import json
from pathlib import Path
import re
import sys
import yaml

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE))
from check import need
spec=importlib.util.spec_from_file_location("hosted_projection_checker",HERE/"check-hosted.py")
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
OLD=b"# FUTURE REGISTRATION ONLY. Offline activation candidate; do not install.\n"
NEW=b"# Synthetic-only workflow; disabled by default until separate owner enable/dispatch approval.\n"


def verify(raw,projection):
    need(projection.startswith(OLD) and raw==NEW+projection[len(OLD):],"registration-exact-projection")
    need(mod.verify_workflow(raw.decode("utf-8")),"workflow-scope")
    d=yaml.load(raw.decode("utf-8"),Loader=yaml.BaseLoader)
    need(set(d["on"])=={"workflow_dispatch"},"only-manual-dispatch")
    need(d["jobs"]["prepare"]["if"]==d["jobs"]["pilot"]["if"],"same-default-gate")
    return d


def gate_model(condition,row):
    # Tiny independent parser for literal conjunction only; not a claim of
    # complete GitHub expression semantics. Official Actions string equality
    # is case insensitive; this bounded model uses ASCII values only.
    # The shell guard and CLI separately enforce exact lowercase. CLI verifies exact
    # native environment identity and typed attempt.
    need(condition.startswith("${{ ") and condition.endswith(" }}"),"condition-shape")
    terms=condition[4:-3].split(" && ")
    result=True
    for term in terms:
        m=re.fullmatch(r"([a-zA-Z0-9_.]+) == (?:'([^']*)'|([0-9]+))",term)
        need(m is not None and m.group(1) in row,"only-exact-equalities")
        value=m.group(2) if m.group(2) is not None else int(m.group(3))
        actual=row[m.group(1)]
        result=result and (actual.lower()==value.lower() if type(actual) is type(value) is str else actual==value)
    return result


def main():
    path=ROOT/".github/workflows/release-ledger-cas-pilot.yml"
    raw=path.read_bytes();projection=(HERE/"activation.workflow.yml.disabled").read_bytes()
    d=verify(raw,projection);cond=d["jobs"]["pilot"]["if"]
    worlds=admit=fp=fn=0
    for enabled,repo,rid,event,ref,attempt in itertools.product(
        ("","false","true","TRUE"),("altsun/agent-ops","other/repo"),("1450053763","999"),
        ("workflow_dispatch","push"),("refs/heads/main","refs/tags/v0.1.0"),(1,2)):
        row={"vars.AGENT_OPS_LEDGER_PILOT_ENABLED":enabled,"github.repository":repo,"github.repository_id":rid,
             "github.event_name":event,"github.ref":ref,"github.run_attempt":attempt}
        expected=enabled in ("true","TRUE") and (repo,rid,event,ref,attempt)==("altsun/agent-ops","1450053763","workflow_dispatch","refs/heads/main",1)
        actual=gate_model(cond,row)
        worlds+=1;admit+=actual;fp+=actual and not expected;fn+=expected and not actual
    need((worlds,admit,fp,fn)==(128,2,0,0),"case-insensitive scheduling oracle")
    valid={"vars.AGENT_OPS_LEDGER_PILOT_ENABLED":"TRUE","github.repository":"altsun/agent-ops","github.repository_id":"1450053763",
           "github.event_name":"workflow_dispatch","github.ref":"refs/heads/main","github.run_attempt":1}
    need(gate_model(cond,valid),"uppercase literal schedules; exact CLI/guard still denies")
    # Actual first shell step on native Git Bash/WSL Bash, no token or provider.
    # Fresh environment with only the selected flag, explicit interpreter.
    bash=str(Path(os.environ.get("ProgramFiles",r"C:/Program Files"))/"Git/bin/bash.exe") if os.name=="nt" else "/bin/bash"
    shell_tests=0
    for job in ("prepare","pilot"):
        guard=d["jobs"][job]["steps"][0]["run"]
        for flag,expected in ((None,False),("",False),("false",False),("TRUE",False),("True",False),("true",True),("true ",False)):
            env={"SystemRoot":os.environ.get("SystemRoot","C:/Windows")} if os.name=="nt" else {}
            if flag is not None:env["AGENT_OPS_LEDGER_PILOT_ENABLED"]=flag
            code=subprocess.run([bash,"--noprofile","--norc","-c",guard],env=env,capture_output=True,timeout=5).returncode
            need((code==0)==expected,"actual exact lowercase first step");shell_tests+=1
    # Real regression mutation of the scheduling parser: Python's exact string
    # equality contradicts the literal uppercase native scheduling witness.
    source=Path(__file__).read_text()
    old="actual.lower()==value.lower()"
    need(source.count(old)==2,"case-fold mutation anchor")
    ns={"__name__":"inert_gate_mutant","__file__":str(Path(__file__))}
    exec(compile(source.replace(old,"actual==value",1),str(Path(__file__)),"exec"),ns)
    need(ns["gate_model"](cond,valid) is False,"prior false scheduling witness")
    edits=((b"  workflow_dispatch:",b"  push:"),(b"vars.AGENT_OPS_LEDGER_PILOT_ENABLED == 'true'",b"true"),
           (b"github.run_attempt == 1",b"true"),(b'[ "${AGENT_OPS_LEDGER_PILOT_ENABLED:-}" = "true" ]',b"true"),(b"contents: read",b"contents: write"),
           (b"environment: release-ledger-cas-pilot-20261231-01",b"environment: production"),
           (b"hosted_cli.py pilot",b"hosted_cli.py prepare"))
    for old,new in edits:
        need(old in raw,"registration mutant anchor")
        try:verify(raw.replace(old,new,1),projection)
        except ValueError:continue
        raise RuntimeError("registration mutant survived")
    print(json.dumps({"registration_exact":True,"literal_gate_worlds":worlds,"admitted":admit,"FP":fp,"FN":fn,
                      "registration_mutants":len(edits),"schedule_model_mutants":1,"actual_shell_controls":shell_tests,"hosted":False,"write_authority":False},sort_keys=True))


if __name__=="__main__":main()
