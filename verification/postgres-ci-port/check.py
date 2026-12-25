"""Exact CI-diff oracle and real shell checks for dynamic PostgreSQL port binding."""
import copy
import hashlib
import itertools
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

import yaml

ROOT=pathlib.Path(__file__).resolve().parents[2]
BASE="3a26a29ac3bde09f2fa537417e0499c691eb30a1"
IMAGE="postgres:17.12-bookworm@sha256:b05ed042e6779f57c6a9b67eb475035c254a7ac8b6dfb1280491aa5bd83da3b8"
CONTEXT="${{ job.services.postgres.ports['5432'] }}"
LINE="DATABASE_URL=postgresql://agentops:local-test-only@127.0.0.1:"
TAIL="/agentops_test\n"
def need(x,m):
    if not x:raise AssertionError(m)
class Loader(yaml.BaseLoader):
    def construct_mapping(self,node,deep=False):
        out={}
        for k,v in self.construct_pairs(node,deep=deep):
            need(isinstance(k,str) and k not in out,"duplicate YAML key");out[k]=v
        return out
def parse(b):return yaml.load(b,Loader=Loader)
def g(path):return subprocess.check_output(["git","-C",str(ROOT),"show",f"{BASE}:{path}"])
old_raw=g(".github/workflows/ci.yml")
old=parse(old_raw);actual_raw=(ROOT/".github/workflows/ci.yml").read_bytes()
actual=parse(actual_raw)
need((ROOT/"deploy/compose.yaml").read_bytes()==g("deploy/compose.yaml"),"local compose changed")
need((ROOT/"verification/postgres-image-pin/index.json").read_bytes()==g("verification/postgres-image-pin/index.json"),"OCI index changed")
job=old["jobs"]["api-database"]
need(job["services"]["postgres"]["ports"]==["55432:5432"] and job["services"]["postgres"]["image"]==IMAGE
     and job["env"]["DATABASE_URL"]==LINE.removeprefix("DATABASE_URL=")+"55432"+TAIL.strip(),"unexpected base")
expected=copy.deepcopy(old);j=expected["jobs"]["api-database"]
j["services"]["postgres"]["ports"]=["5432/tcp"];del j["env"]["DATABASE_URL"]
bash_expected="""if [[ ! "${POSTGRES_HOST_PORT:-}" =~ ^[1-9][0-9]{0,4}$ ]] ||
   (( POSTGRES_HOST_PORT > 65535 )); then
  printf '%s\\n' 'Invalid PostgreSQL service port' >&2
  exit 1
fi
printf 'DATABASE_URL=postgresql://agentops:local-test-only@127.0.0.1:%s/agentops_test\\n' "$POSTGRES_HOST_PORT" >> "$GITHUB_ENV"
"""
step={"name":"Bind the assigned PostgreSQL test port","shell":"bash","env":{"POSTGRES_HOST_PORT":CONTEXT},"run":bash_expected}
j["steps"].insert(2,step)
def validate(candidate):
    return candidate==expected
need(validate(actual),"workflow semantic delta differs")
# Independent conjunction over structural state variations.
def structural_worlds():
    for flags in itertools.product((False,True),repeat=5):
        mapping,old_url_absent,binding,first,rest=flags
        candidate=copy.deepcopy(actual);k=candidate["jobs"]["api-database"]
        if not mapping:k["services"]["postgres"]["ports"]=["55432:5432"]
        if not old_url_absent:k["env"]["DATABASE_URL"]=LINE+"55432"+TAIL.strip()
        if not binding:k["steps"][2]["env"]["POSTGRES_HOST_PORT"]=CONTEXT.replace("5432","5433")
        if not first:k["steps"].append(k["steps"].pop(2))
        if not rest:k["services"]["postgres"]["image"]="postgres:17.4"
        need(validate(candidate)==all(flags),"structural oracle discrepancy")
    return 32
def shell_cases(body,bash):
    # Real Bash block from actual workflow. A synthetic GITHUB_ENV file only.
    values=[None,"","0","00","01","1","9","10","5432","55432","65534","65535","65536","99999","100000",
            "-1","+1","1+1","1.0","01e2","1 "," 1","1\nX=1","１２","x","0x10","1;2","\t1"]
    accepted=refused=0
    with tempfile.TemporaryDirectory() as td:
        folder=pathlib.Path(td);file=folder/"environment.env"
        env={k:os.environ[k] for k in ("SYSTEMROOT","WINDIR","COMSPEC") if k in os.environ}
        env["HOME"]=td;env["GITHUB_ENV"]=file.as_posix()
        for value,existing in itertools.product(values,(False,True)):
            prior=b"MANA_EXISTING=1\n" if existing else b""
            file.write_bytes(prior)
            current=dict(env)
            if value is not None:current["POSTGRES_HOST_PORT"]=value
            result=subprocess.run([bash,"--noprofile","--norc","-e","-o","pipefail","-c",body],
                                  env=current,cwd=folder,capture_output=True,timeout=10)
            # Independent decimal oracle; reject leading zeros or Unicode digits.
            ok=(isinstance(value,str) and bool(value) and all(c in "0123456789" for c in value)
                and value[0]!="0" and len(value)<=5 and 1<=int(value)<=65535)
            expected=prior+((LINE+value+TAIL).encode() if ok else b"")
            need((result.returncode==0)==ok and file.read_bytes()==expected and not result.stdout,
                 "shell receipt mismatch")
            accepted+=int(ok);refused+=int(not ok)
    need(accepted and refused,"nonvacuity")
    return {"accepted":accepted,"refused":refused}
def mutants(bash):
    body=actual["jobs"]["api-database"]["steps"][2]["run"]
    changes=[('[[ ! "${POSTGRES_HOST_PORT:-}" =~ ^[1-9][0-9]{0,4}$ ]]','false'),
             ('(( POSTGRES_HOST_PORT > 65535 ))','false'),
             ('"$POSTGRES_HOST_PORT" >> "$GITHUB_ENV"','"55432" >> "$GITHUB_ENV"'),
             ('>> "$GITHUB_ENV"','> "$GITHUB_ENV"')]
    for a,b in changes:
        need(body.count(a)==1,"mutation anchor")
        try:shell_cases(body.replace(a,b),bash)
        except AssertionError:continue
        raise AssertionError("shell mutant survived")
    return len(changes)
if __name__=="__main__":
    bash=sys.argv[1] if len(sys.argv)>1 else "/bin/bash"
    print(json.dumps({"structural_worlds":structural_worlds(),"actual_shell":shell_cases(step["run"],bash),
                      "mutants_rejected":mutants(bash),"base_workflow_sha256":hashlib.sha256(old_raw).hexdigest(),
                      "current_workflow_sha256":hashlib.sha256(actual_raw).hexdigest()},sort_keys=True))
