"""Read exact parent Git function and show synthetic sentinel passed to old launcher."""
import ast,hashlib,os,pathlib,subprocess
from types import SimpleNamespace
ROOT=pathlib.Path(__file__).resolve().parents[2]
BASE="77a844aa781191318927de31d14c84c9b3940acd"
FILE="scripts/build_deepseek_review_benchmark.py"
raw=subprocess.check_output(["git","-C",str(ROOT),"show",f"{BASE}:{FILE}"])
if hashlib.sha256(raw).hexdigest()!="d13952d7c25f7dc45d9461ef6b4c301cf99371718080cdedcd9b3b66cbff16d1":
 raise SystemExit("parent source mismatch")
nodes=[n for n in ast.parse(raw).body if isinstance(n,ast.FunctionDef) and n.name=="git"]
if len(nodes)!=1:raise SystemExit("parent function missing")
calls=[]
def capture(argv,env,cap):
 calls.append((argv,env,cap));return b"synthetic"
scope={'os':SimpleNamespace(environ={'PATH':'synthetic-path','MANA_SYNTHETIC_SECRET':'synthetic-only','GIT_CONFIG_GLOBAL':'synthetic-config'},devnull=os.devnull),'bounded_command':capture,'MAX_GIT_METADATA_BYTES':32768}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'<exact pinned parent>', 'exec'),scope)
scope['git']('synthetic-repo','rev-parse','HEAD')
if len(calls)!=1 or calls[0][0][0]!='git' or calls[0][1].get('MANA_SYNTHETIC_SECRET')!='synthetic-only':
 raise SystemExit('baseline witness changed')
print('EXPECTED BASELINE FAILURE: ambient synthetic sentinel inherited; unqualified git executable')
