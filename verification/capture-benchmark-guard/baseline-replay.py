"""Replay exact old benchmark under normal and optimized syntax with synthetic stubs."""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import types
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = "db1bcba1cf0794a03d5490b7b473c0b172ee2550"
FILE = "scripts/benchmark_capture.py"
raw = subprocess.check_output(["git", "-C", str(ROOT), "show", f"{BASE}:{FILE}"])
if hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() != "fc8cac78c74443d5e10949c50464219f01e9a0bb":
    raise SystemExit("baseline Git blob mismatch")
fixture = json.loads((ROOT / "tests" / "fixtures" / "event.json").read_bytes())


class Outbox:
    def __init__(self, root): pass
    def initialize(self): pass
    def status(self): return {"counts": {"pending": pending}}


modules = {name: types.ModuleType(name) for name in ("agentops", "agentops.settings", "agentops.storage")}
modules["agentops"].__path__ = []
modules["agentops.settings"].Settings = lambda **kw: kw
modules["agentops.settings"].save_settings = lambda *args: None
modules["agentops.storage"].Outbox = Outbox
results = []
for case in ("valid", "non_synthetic", "nonzero", "stdout", "stderr", "pending"):
    for opt in (0, 1):
        f = json.loads(json.dumps(fixture))
        f["synthetic"] = case != "non_synthetic"
        pending = 29 if case == "pending" else 30
        calls = []

        def fake_run(command, **kw):
            calls.append(kw["env"])
            return types.SimpleNamespace(returncode=1 if case == "nonzero" else 0,
                                         stdout=b"bad" if case == "stdout" else b"",
                                         stderr=b"bad" if case == "stderr" else b"")

        with tempfile.TemporaryDirectory() as td:
            destination = pathlib.Path(td) / "tests" / "fixtures"
            destination.mkdir(parents=True)
            (destination / "event.json").write_text(json.dumps(f))
            old = os.getcwd()
            os.chdir(td)
            try:
                with patch.dict(sys.modules, modules), patch.dict(
                        os.environ, {"MANA_SYNTHETIC_SECRET": "synthetic-only"}, clear=True), \
                        patch.object(subprocess, "run", fake_run), contextlib.redirect_stdout(io.StringIO()) as stdout:
                    try:
                        exec(compile(raw, "<exact pinned baseline>", "exec", optimize=opt), {})
                    except AssertionError:
                        status = "FAIL"
                    else:
                        status = "RECEIPT" if stdout.getvalue() else "NO_RECEIPT"
            finally:
                os.chdir(old)
        results.append((case, opt, status, len(calls),
                        any("MANA_SYNTHETIC_SECRET" in env for env in calls)))
if any(status != "RECEIPT" or calls != 30 or not leak
       for case, opt, status, calls, leak in results if opt == 1):
    raise SystemExit("old false-receipt witness did not reproduce")
if any(status != ("RECEIPT" if case == "valid" else "FAIL")
       for case, opt, status, _, _ in results if opt == 0):
    raise SystemExit("old normal controls changed")
print(json.dumps(results))
