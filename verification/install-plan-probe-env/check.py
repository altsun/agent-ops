"""Independent source-bound version-only probe environment oracle."""
import ast
import hashlib
import itertools
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import types
from collections.abc import Mapping
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/agentops/install_plan.py"
EXPECTED = "4a099e09956d6459e5f44400a714a6dd48f8599ede910779dbb75abf03e972c7"
BASE = "6bb49fee31767eb26fcf85399ed15b366570970feb403edbffa983ee7589c63d"
def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)
def sha(data):
    return hashlib.sha256(data).hexdigest()
raw = SOURCE.read_bytes().replace(b"\r\n", b"\n")
require(sha(raw) == EXPECTED, "candidate source identity")
tree = ast.parse(raw)
selected = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("probe", "_probe_environment")]
require(len(selected) == 2, "function scope")
def functions(platform, parent, runner, mutation=None):
    nodes = ast.parse(raw)
    defs = [n for n in nodes.body if isinstance(n, ast.FunctionDef) and n.name in ("probe", "_probe_environment")]
    helper = next(n for n in defs if n.name == "_probe_environment")
    if mutation == "forward-all":
        helper.body[-1] = ast.parse("return dict(source)").body[0]
    if mutation == "drop-path":
        helper.body[-1] = ast.parse("return {k:v for k,v in source.items() if k in ('SYSTEMROOT','WINDIR','PATHEXT') and windows}").body[0]
    ns = {"Mapping":Mapping,"Path":pathlib.Path,"os":types.SimpleNamespace(name=platform,environ=parent),
          "subprocess":types.SimpleNamespace(run=runner)}
    exec(compile(ast.fix_missing_locations(ast.Module(body=defs,type_ignores=[])), str(SOURCE),"exec"),ns)
    return ns
symbols=("PATH","SYSTEMROOT","WINDIR","PATHEXT","COMSPEC","PYTHONPATH","MANA_SYNTHETIC_SECRET","HTTP_PROXY","NODE_OPTIONS","HOME")
counts={"posix":0,"nt":0}; detected={"forward-all":0,"drop-path":0}
for platform,present in itertools.product(("posix","nt"),itertools.product((False,True),repeat=len(symbols))):
    parent = {k:"fixture-"+k for k,b in zip(symbols,present) if b}
    # Define oracle as removal of every non-permitted key from independent fixture schema.
    forbidden={"COMSPEC","PYTHONPATH","MANA_SYNTHETIC_SECRET","HTTP_PROXY","NODE_OPTIONS","HOME"}
    if platform=="posix":forbidden|={"SYSTEMROOT","WINDIR","PATHEXT"}
    expected={k:v for k,v in parent.items() if k not in forbidden}
    make=lambda variant: functions(platform,parent,None,variant)["_probe_environment"](parent,platform=="nt")
    require(make(None)==expected,"environment oracle mismatch")
    counts[platform]+=1
    for m in detected:
        if make(m)!=expected:detected[m]+=1
require(counts=={"posix":1024,"nt":1024} and all(detected.values()),"nonvacuity")

# The prior exact probe is reconstructed by reversing only changed source sites.
s=raw.decode();start=s.index("def _probe_environment(");end=s.index("    version = result.stdout.strip()",start)
oldtext='''def probe(executable: Path) -> dict[str, str]:
    result = subprocess.run([str(executable.resolve()), "--version"], check=True,
                            capture_output=True, text=True, timeout=10)
    # Version is not compatibility evidence. No config, credentials or transcripts read.
'''
baseline=(s[:start]+oldtext+s[end:]).replace("import json\nimport os\n","import json\n",1).replace("from collections.abc import Mapping\nfrom copy import deepcopy","from copy import deepcopy",1).encode()
require(sha(baseline)==BASE,"prior source identity")
oldprobe=next(n for n in ast.parse(baseline).body if isinstance(n,ast.FunctionDef) and n.name=="probe")
records=[]
with tempfile.TemporaryDirectory(prefix="probe-env-controlled-") as temp:
    root=pathlib.Path(temp);dummy=root/"codex.exe";dummy.touch()
    parent={key:os.environ[key] for key in ("SYSTEMROOT","WINDIR","PATH","PATHEXT") if key in os.environ and (os.name=="nt" or key=="PATH")}
    parent.update(MANA_SYNTHETIC_SECRET="fixture-only",PYTHONPATH=str(root/"dummy-user"),NODE_OPTIONS="fixture-only")
    real=subprocess.run
    def run(argv,**kwargs):
        require(argv==[str(dummy.resolve()),"--version"] and kwargs["check"] is True and kwargs["timeout"]==10,"version-only child argv")
        observed=real([sys.executable,"-I","-B","-c","import os,json;print(json.dumps(sorted(os.environ)))"],
                      env=kwargs.get("env"),cwd=root,capture_output=True,text=True,timeout=10,check=True)
        keys=json.loads(observed.stdout)
        records.append({"variant":variant,"marker_forwarded":"MANA_SYNTHETIC_SECRET" in keys,
                        "fixture_pythonpath_forwarded":"PYTHONPATH" in keys,"keys":keys})
        return subprocess.CompletedProcess(argv,0,"codex-cli fixture\n","")
    for variant in ("baseline","candidate"):
        with patch.dict(os.environ,parent,clear=True):
            if variant=="baseline":
                ns={"Path":pathlib.Path,"subprocess":types.SimpleNamespace(run=run)}
                exec(compile(ast.Module(body=[oldprobe],type_ignores=[]),str(SOURCE),"exec"),ns)
            else:ns=functions(os.name,parent,run)
            result=ns["probe"](dummy)
            require(result["version"]=="codex-cli fixture" and result["trust"]=="unknown","version result")
    require(records[0]["marker_forwarded"] and records[0]["fixture_pythonpath_forwarded"],"baseline witness")
    require(not records[1]["marker_forwarded"] and not records[1]["fixture_pythonpath_forwarded"],"candidate environment leakage")
    def never(*args,**kwargs):raise RuntimeError("unexpected launch")
    ns=functions(os.name,parent,never)
    for invalid in (root,root/"missing"):
        try:ns["probe"](invalid)
        except ValueError as e:require(str(e)=="installed_probe_executable_required","wrong invalid path reason")
        else:raise RuntimeError("invalid path admitted")
    # Preserve version-return rejection for long or non-codex output.
    for output in ("unrelated-cli 1.0","codex-cli "+"x"*129):
        ns=functions(os.name,parent,lambda argv,**kw:subprocess.CompletedProcess(argv,0,output,""))
        try:ns["probe"](dummy)
        except ValueError as e:require(str(e)=="unexpected_version_output","wrong version reason")
        else:raise RuntimeError("bad version admitted")
print(json.dumps({"worlds":counts,"detected_mutations":detected,"records":records,
                  "invalid_paths":2,"invalid_versions":2,"runtime":sys.version.split()[0],"platform":os.name,
                  "limits":"Actual environment witness uses only synthetic local Python child substituted for version query; no Codex launch, credentials, production, filesystem sandbox or arbitrary executable authenticity claim."},sort_keys=True))
