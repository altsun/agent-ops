"""Reproduce the old blocking collector from its exact Git blob, without provider calls."""
import ast
import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path
from threading import Event, Timer

ROOT = Path(__file__).resolve().parents[2]
BASE = "db1bcba1cf0794a03d5490b7b473c0b172ee2550"
BLOB = "b7f0f64ec16dab70429523659a1b40c8d7844a93"
FILE = "scripts/build_deepseek_review_benchmark.py"
sys.path.insert(0, str(ROOT / "scripts"))
from deepseek_review_pilot import PilotError, require

raw = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{BASE}:{FILE}"])
if hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != BLOB:
    raise SystemExit("baseline blob mismatch")
nodes = [node for node in ast.parse(raw).body if isinstance(node, ast.FunctionDef)
         and node.name == "bounded_command"]
if len(nodes) != 1:
    raise SystemExit("baseline function missing")
scope = dict(subprocess=subprocess, Event=Event, Timer=Timer, PilotError=PilotError, require=require)
exec(compile(ast.Module(body=nodes, type_ignores=[]), "<pinned baseline>", "exec"), scope)
env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH") if k in os.environ}
program = ("import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
           "'import time; time.sleep(1.5)'], stdout=sys.stdout, stderr=subprocess.DEVNULL)")
started = time.monotonic()
try:
    scope["bounded_command"]([sys.executable, "-c", program], env, 8, timeout=0.2)
except subprocess.TimeoutExpired:
    elapsed = time.monotonic() - started
    if elapsed < 1.0:
        raise SystemExit("baseline deadline defect not reproduced")
    print(f"EXPECTED BASELINE FAILURE: timeout observed only after {elapsed:.3f}s (0.2s budget)")
else:
    raise SystemExit("baseline unexpectedly accepted")
