#!/usr/bin/env python3
"""Finite specification/oracle plus exact stdio integration and mutation controls."""

# Assertions are part of this standalone verification contract.
if not __debug__:
    raise SystemExit("Verification requires assertions; rerun without Python optimization.")
import base64
import hashlib
import itertools
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from datetime import date, timedelta

HERE = Path(__file__).resolve().parent
CLI = HERE / "lifecycle_guard.py"
SOURCE = CLI.read_text(encoding="utf-8")
check = runpy.run_path(str(CLI))["classify"]
ASOF = date(2026, 12, 20)
SCOPE = ["fixture-labs", "image-r1", "images-api", "global"]
LOCAL = ["fixture-labs", "image-r1", "images-api", "region-extra"]
AGES = (-1, 0, 1)
KINDS = ("active", "deprecated", "eol", "eos", "shutdown", "archived")

def enc(s):
    return json.dumps(s, separators=(",", ":"), sort_keys=True).encode("ascii")

def synthetic(kind, age, precision, role, suffix="a"):
    snapshot = f"synthetic independent receipt bytes for {kind} {age} {precision} {role} {suffix}".encode("ascii")
    return {
        "kind": kind,
        "scope": SCOPE,
        "precision": precision,
        "effective": None if precision == "ambiguous" else (ASOF+timedelta(days=age)).isoformat(),
        "published": "2026-12-18",
        "observed": ASOF.isoformat(),
        "source_url": f"https://{role}.example/note/{kind}-{suffix}",
        "source_sha256": hashlib.sha256(snapshot).hexdigest(),
        "snapshot_b64": base64.b64encode(snapshot).decode("ascii"),
        "lineage": f"origin-{role}",
        "role": role,
    }

def evidence(kind, age, precision, proof="both"):
    p, i = [synthetic(kind, age, precision, role) for role in ("primary", "independent")]
    return {
        "both": [p,i],
        "mirror": [p,dict(i,lineage=p["lineage"])],
        "exact-copy": [p,dict(i,source_sha256=p["source_sha256"],snapshot_b64=p["snapshot_b64"])],
        "one": [p],
        "independent-only": [i],
        "duplicate-primary": [p,p],
        "nearby": [p,dict(i,scope=LOCAL)],
        "foreign-only": [dict(p,scope=LOCAL),dict(i,scope=LOCAL)],
        "empty": [],
        "stale": [p,dict(i,published="2026-12-10",observed="2026-12-12")],
        "future-observed": [p,dict(i,observed="2026-12-21")],
        "wrong-digest": [p,dict(i,source_sha256="0"*64)],
    }[proof]

def dossier(receipts):
    return {"format": "agent-ops/lifecycle-fixture-v1", "synthetic": True,
            "scope": SCOPE, "as_of": ASOF.isoformat(), "receipts": receipts}

# Separately derived oracle: documentary review matrix. Columns are exact
# before, on, after cutoff; earliest; date cannot be pinned. Legend: active
# affirmative (A), dated effective state for review (R), future notice (F),
# earliest bound only (B), ambiguous (U), impossible active assertion (X).
MATRIX = {
    "active":    "AAXBU",
    "deprecated":"RRFBU",
    "eol":       "RRFBU",
    "eos":       "RRFBU",
    "shutdown":  "RRFBU",
    "archived":  "RRFBU",
}
ATTRIBUTION = {"mirror":"unconfirmed","exact-copy":"inconsistent-source",
               "one":"unconfirmed","independent-only":"unconfirmed",
               "duplicate-primary":"unconfirmed","nearby":"unconfirmed",
               "foreign-only":"no-in-scope-evidence","empty":"no-in-scope-evidence",
               "stale":"malformed-or-stale-evidence",
               "future-observed":"malformed-or-stale-evidence",
               "wrong-digest":"malformed-or-stale-evidence"}

def expected(kind, age, precision, proof):
    col = {"earliest":3, "ambiguous":4}.get(precision,age+1)
    cell = MATRIX[kind][col]
    when = (ASOF+timedelta(days=age)).isoformat()
    # Validity must be established before consulting attribution. A future
    # affirmative assertion is impossible even if the receipt is out of scope.
    if proof != "both":
        reason = "malformed-or-stale-evidence" if cell == "X" and proof != "empty" else ATTRIBUTION[proof]
        return ["unknown"],reason,"review",[],[]
    return {
        "A":(["active"],"affirmative-active","observe",[],[]),
        "R":([kind],"classified-for-review","review",[],[]),
        "F":(["unknown"],"future-only","review",[(kind,when)],[]),
        "B":(["unknown"],"earliest-not-confirmed","review",[],[(kind,when)]),
        "U":(["unknown"],"ambiguous-date","review",[],[]),
        "X":(["unknown"],"malformed-or-stale-evidence","review",[],[]),
    }[cell]

def outcome(report):
    return tuple(report[key] for key in
                 ("classification","reason","attention","scheduled","earliest_bounds"))

single = 0
for kind, age, prec, proof in itertools.product(KINDS, AGES, ("exact","earliest","ambiguous"), ("both",*ATTRIBUTION)):
    receipts = evidence(kind,age,prec,proof)
    good = expected(kind,age,prec,proof)
    first, second = (check(dossier(r)) for r in (receipts, list(reversed(receipts))))
    assert outcome(first) == good, (kind, age, prec, proof, outcome(first), good)
    assert enc(first) == enc(second), (kind, age, prec, proof)
    single += 2

a = evidence("active",0,"exact")
p = evidence("active",-1,"exact")
s = evidence("shutdown",0,"exact")
f = evidence("shutdown",1,"exact")
f = [dict(x,source_url=x["source_url"]+"-future") for x in f]
d = evidence("deprecated",0,"exact")
e = evidence("eos",-1,"exact")
archive = evidence("archived",0,"exact")
combined_cases = (
    (a+f, (["active"],"classified-for-review","review",[("shutdown","2026-12-21")],[])),
    (a+s, (["unknown"],"active-terminal-conflict","review",[],[])),
    (p+s, (["shutdown"],"classified-for-review","review",[],[])),
    (a+d, (["active","deprecated"],"classified-for-review","review",[],[])),
    (e+archive, (["archived","eos"],"classified-for-review","review",[],[])),
    (s+f, (["unknown"],"conflicting-claims","review",[],[])),
)
combo = 0
for receipts, want in combined_cases:
    canonical = None
    for perm in itertools.permutations(receipts):
        got = check(dossier(list(perm)))
        assert outcome(got) == want, (outcome(got),want)
        if canonical is None:
            canonical = enc(got)
        assert enc(got) == canonical
        combo += 1

# Boundary: code executes in an isolated process; filesystem writes, network,
# DB connection, subprocess launches and rename/delete attempts are denied with
# an audit hook. An attempted action is a failure (not a negative pass).
AUDIT = """
import os, runpy, sys
def guard(event, args):
    if event == "open":
        flags = args[2]
        if isinstance(flags, int) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
            raise PermissionError("lifecycle verifier forbids writes")
    if event.startswith(("socket.", "sqlite3.", "subprocess.", "os.spawn", "os.exec", "os.rename",
                         "os.remove", "os.chmod", "os.link", "os.symlink", "os.mkdir", "os.rmdir",
                         "os.truncate", "os.system")):
        raise PermissionError("lifecycle verifier forbids " + event)
sys.addaudithook(guard)
if len(sys.argv) > 2:
    if sys.argv[2] == "write":
        open("retired-historical-price.json", "wb")
    if sys.argv[2] == "network":
        import socket
        socket.socket()
    raise AssertionError("fault did not reach audit hook")
runpy.run_path(sys.argv[1], run_name="__main__")
"""
def exec_cli(data, cwd, *target):
    return subprocess.run([sys.executable,"-I","-B","-c",AUDIT,str(CLI),*target],input=data,
                          cwd=cwd, capture_output=True, timeout=8, check=False)

active_fixture = (HERE/"fixtures/active.json").read_bytes()
earliest_fixture = (HERE/"fixtures/earliest-shutdown.json").read_bytes()
valid = [(active_fixture,0,"affirmative-active"),(earliest_fixture,2,"earliest-not-confirmed"),
         (enc(dossier(a+f)),2,"classified-for-review"),(enc(dossier(a+s)),2,"active-terminal-conflict"),
         (enc(dossier(a[::-1])),0,"affirmative-active")]
url_bad = ("https://user:secret@primary.example/note/a", "https://primary.example/note/a?token=secret",
           "https://primary.example/note/a#secret", "https://primary.example:443/note/a",
           "https://primary.example/note/a secret", "https://primary.example/signed-token-123",
           "https://provider.invalid/note/legit")
invalid = [
    (enc(dossier([dict(a[0],source_url=url), a[1]])),2,"malformed-or-stale-evidence")
    for url in url_bad
] + [
    (enc(dossier(evidence("active",0,"exact",proof))),2,reason)
    for proof,reason in ATTRIBUTION.items()
] + [
    (b'{"scope":[],"scope":[]}',2,"malformed-or-stale-evidence"),
    (b'{"duplicate":{"x":1,"x":2}}',2,"malformed-or-stale-evidence"),
    (b'{"as_of":NaN}',2,"malformed-or-stale-evidence"),
    (b"\xff",2,"malformed-or-stale-evidence"),
    (b" "*262145,2,"malformed-or-stale-evidence"),
    (b"["*4000+b"]"*4000,2,"malformed-or-stale-evidence"),
    (enc(dict(dossier(a),as_of="20261220")),2,"malformed-or-stale-evidence"),
    (enc(dict(dossier(a),as_of="2026-02-29")),2,"malformed-or-stale-evidence"),
    (enc(dict(dossier(a),synthetic=False)),2,"malformed-or-stale-evidence"),
    (enc(dossier(a*17)),2,"malformed-or-stale-evidence"),
    (enc(dossier([dict(a[0],snapshot_b64=a[0]["snapshot_b64"]+"\n"),a[1]])),2,"malformed-or-stale-evidence"),
]
history = b'{"model":"retired-model","historical_price":"0.0200"}\x00'
with tempfile.TemporaryDirectory(prefix="lifecycle-guard-p0-") as cwd:
    sentinel = Path(cwd)/"retired-historical-price.json"
    sentinel.write_bytes(history)
    for data,code,reason in valid+invalid:
        r = exec_cli(data,cwd)
        assert r.returncode == code and not r.stderr,(code,r)
        assert b"secret" not in r.stdout and b"snapshot_b64" not in r.stdout
        got = json.loads(r.stdout)
        assert got["reason"] == reason,(reason,r.stdout)
        assert got["schema"] == "agent-ops/lifecycle-report-v1"
        if reason in {"affirmative-active","earliest-not-confirmed"}:
            records = json.loads(data)["receipts"]
            want = [dict((k,v) for k,v in x.items() if k!="snapshot_b64") for x in records]
            assert got["provenance"] == sorted(want,key=lambda x:json.dumps(x,sort_keys=True))
            assert got["scope"] == SCOPE and got["as_of"]=="2026-12-20"
        assert sentinel.read_bytes() == history and sorted(os.listdir(cwd)) == [sentinel.name]
    for blocked in ("write","network"):
        r = exec_cli(active_fixture,cwd,blocked)
        assert r.returncode == 1 and b"PermissionError: lifecycle verifier forbids " in r.stderr
        assert sentinel.read_bytes() == history

mutations = (
    ("digest", "hashlib.sha256(raw).hexdigest() == digest", "bool(digest)", dossier(evidence("active",0,"exact","wrong-digest")), "malformed-or-stale-evidence"),
    ("lineage mirror", "line in independent - primary", "line in independent", dossier(evidence("active",0,"exact","mirror")), "unconfirmed"),
    ("scope", "if provided_scope != target:", "if False:", dossier(evidence("active",0,"exact","foreign-only")), "no-in-scope-evidence"),
    ("earliest as exact", 'elif precision == "earliest":', 'elif False:', dossier(evidence("shutdown",0,"earliest")), "earliest-not-confirmed"),
    ("apply future early", "elif when > as_of:", "elif False:", dossier(f), "future-only"),
    ("bad boundary", "elif when > as_of:", "elif when >= as_of:", dossier(s), "classified-for-review"),
    ("chronological conflict", 'if "active" in effective and any(', 'if False and any(', dossier(a+s), "active-terminal-conflict"),
    ("missing freshness", "MAX_AGE_DAYS = 7", "MAX_AGE_DAYS = 365", dossier(evidence("shutdown",0,"exact","stale")), "malformed-or-stale-evidence"),
    ("invalid URL", "and not uri.query and not uri.fragment", "and True", dossier([dict(a[0],source_url=a[0]["source_url"]+"?token=secret"),a[1]]), "malformed-or-stale-evidence"),
)
for label, old, new, data, expected_reason in mutations:
    assert SOURCE.count(old)==1, label
    assert check(data)["reason"]==expected_reason, label
    mutant = {"__name__": "mutant"}
    exec(compile(SOURCE.replace(old,new), "<mutant>", "exec"), mutant)
    assert mutant["classify"](data)["reason"]!=expected_reason, label
print(f"PASS: {single} bounded oracle/report checks; {combo} mixed dossier checks; "
      f"{len(valid)+len(invalid)} guarded CLI/history checks; "
      f"{len(mutations)}/{len(mutations)} classifier mutants and 2/2 I/O fault controls rejected.")
