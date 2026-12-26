"""Bounded documentary oracle, exact CLI, and targeted fault controls."""

# Assertions are part of this standalone verification contract.
if not __debug__:
    raise SystemExit("Verification requires assertions; rerun without Python optimization.")
import base64
import hashlib
import itertools
import json
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = HERE / "model_dossier.py"
impl = runpy.run_path(str(CLI))
evaluate = impl["evaluate"]
encode = impl["encode"]
FORMAT = "agent-ops/lifecycle-model-fixture-v2"
AS_OF = "2026-12-21"
CHANNELS = ("api", "copilot", "local")
ROLES = ("primary", "independent")


def subject(channel, **changes):
    return dict({"provider": "fixture-labs", "model_id": "Lab/Model-r1:8b", "channel": channel,
                     "surface": "text", "region": "global"}, **changes)


def receipt(target, role, *, status="active", precision="exact", when=AS_OF,
            notice=None, replacement=None):
    # These are made-up source witnesses, never real provider claims.
    snap = f"synthetic receipt {role} {target!r} {status} {precision} {when} {notice} {replacement!r}".encode("ascii")
    return {"subject": target, "status": status, "precision": precision, "notice_date": notice,
                "effective_date": when if status != "shutdown" else None,
                "shutdown_date": when if status == "shutdown" else None, "replacement": replacement,
                "provenance": {"published": "2026-12-20", "observed": AS_OF, "role": role,
                                "source_url": f"https://{role}.example/note/{status}",
                                "lineage": f"issuer-{role}", "source_sha256": hashlib.sha256(snap).hexdigest(),
                                "snapshot_b64": base64.b64encode(snap).decode("ascii")}}


def dossier(target, rows):
    return {"format": FORMAT, "synthetic": True, "as_of": AS_OF, "subject": target, "receipts": list(rows)}


def outcome(report):
    return report["classification"], report["attention"], report["reason"]


def ordered(run, target, rows, expected):
    ans = run(dossier(target, rows))
    rev = run(dossier(target, tuple(reversed(rows))))
    assert outcome(ans) == expected, (outcome(ans), expected, rows)
    assert encode(ans) == encode(rev), (ans, rev)
    assert "snapshot_b64" not in encode(ans)
    return ans


UNKNOWN = ["unknown"]
scope_count = 0
scope_positive = 0
scope_negative = 0
for channel in CHANNELS:
    target = subject(channel)
    # Independent documentary labels, not flags derived from adapter equality.
    variants = (
        ("same", target, True),
        ("other channel", subject(CHANNELS[(CHANNELS.index(channel) + 1) % 3]), False),
        ("nearby provider", subject(channel, provider="other"), False),
        ("different literal case", subject(channel, model_id="lab/Model-r1:8b"), False),
        ("other surface", subject(channel, surface="image"), False),
        ("other region", subject(channel, region="eu"), False),
    )
    for (_a, first, yes), (_b, second, also) in itertools.product(variants, repeat=2):
        # Truth table: both same -> observe; one same -> review; neither -> review.
        expected = {
            (True, True): (["active"], "observe", "affirmative-active"),
            (True, False): (UNKNOWN, "review", "unconfirmed"),
            (False, True): (UNKNOWN, "review", "unconfirmed"),
            (False, False): (UNKNOWN, "review", "no-in-scope-evidence"),
        }[yes, also]
        ans = ordered(evaluate, target, [receipt(first, ROLES[0]), receipt(second, ROLES[1])], expected)
        assert len(ans["provenance"]) == int(yes) + int(also)
        scope_count += 2
        scope_positive += 2 * (yes and also)
        scope_negative += 2 * (not (yes and also))

meta_count = 0
agree_count = 0
conflict_count = 0
invalid_count = 0
for channel in CHANNELS:
    target = subject(channel)
    # Documentary classes: late notice is impossible for our publication date,
    # and four literal replacement scopes are distinct (including no candidate).
    notices = ((None, True), ("2026-12-20", True), ("2026-12-18", True), ("2026-12-22", False))
    replacements = (None, subject(channel, model_id="Lab/Model-r2:8b"),
                    subject("api", surface="beta"), subject("local", region="us"))
    # Literal boundary oracle; schedules/earliest/ambiguous are not passed.
    lifecycle = (("exact", "2026-12-19", (["shutdown"], "review", "classified-for-review"), 1),
                 ("exact", "2026-12-21", (["shutdown"], "review", "classified-for-review"), 1),
                 ("exact", "2026-12-22", (UNKNOWN, "review", "future-only"), 1),
                 ("earliest", "2026-12-20", (UNKNOWN, "review", "earliest-not-confirmed"), 1),
                 ("ambiguous", None, (UNKNOWN, "review", "ambiguous-date"), 0))
    metadata = list(itertools.product(notices, replacements))
    for (precision, when, expected, count), (i, ((a, okay), x)), (j, ((b, valid), y)) in itertools.product(
        lifecycle, enumerate(metadata), enumerate(metadata),
    ):
        rows = [receipt(target, role, status="shutdown", precision=precision, when=when,
                        notice=n, replacement=v) for role, n, v in zip(ROLES, (a, b), (x, y))]
        if not (okay and valid):
            want, size = (UNKNOWN, "review", "malformed-or-stale-evidence"), 0
            invalid_count += 2
        elif i != j:
            want, size = (UNKNOWN, "review", "conflicting-milestone-metadata"), 0
            conflict_count += 2
        else:
            want, size = expected, count
            agree_count += 2
        ans = ordered(evaluate, target, rows, want)
        assert len(ans["milestones"]) == size
        if size:
            assert ans["milestones"][0] == {
                "status": "shutdown", "precision": precision,
                "notice_date": a, "effective_date": None, "shutdown_date": when,
                "replacement": x,
            }
        meta_count += 2

assert (scope_count, scope_positive, scope_negative) == (216, 6, 210)
assert (meta_count, agree_count, conflict_count, invalid_count) == (7680, 360, 3960, 3360)

target = subject("api")
other = subject("copilot")
positive = dossier(target, [receipt(target, r) for r in ROLES])
negative = dossier(target, [receipt(target, ROLES[0]), receipt(other, ROLES[1])])
m1 = receipt(target, ROLES[0], status="shutdown", when="2026-12-22")
m2 = receipt(target, ROLES[1], status="shutdown", when="2026-12-22",
             replacement=subject("local", model_id="Lab/Model-r2"))
conflict = dossier(target, [m1, m2])
mirror = dossier(target, [positive["receipts"][0], dict(positive["receipts"][1],
                 provenance=dict(positive["receipts"][1]["provenance"], lineage="issuer-primary"))])
controls = [
    ("explicit active", positive, (["active"], "observe", "affirmative-active")),
    ("cross-channel mismatch", negative, (UNKNOWN, "review", "unconfirmed")),
    ("mirror", mirror, (UNKNOWN, "review", "unconfirmed")),
    ("replacement evidence conflict", conflict, (UNKNOWN, "review", "conflicting-milestone-metadata")),
    ("no evidence", dossier(target, []), (UNKNOWN, "review", "no-in-scope-evidence")),
    ("unknown claim", dossier(target, [dict(positive["receipts"][0], status="unknown")]),
     (UNKNOWN, "review", "malformed-or-stale-evidence")),
    ("pricing field", dict(positive, pricing={"currency":"USD","input_units":"0.0200"}),
     (UNKNOWN, "review", "malformed-or-stale-evidence")),
    ("legacy alias", dict(positive, subject=dict(target, aliases=["default"])),
     (UNKNOWN, "review", "malformed-or-stale-evidence")),
    ("self replacement", dossier(target, [dict(m1, replacement=target)]),
     (UNKNOWN, "review", "malformed-or-stale-evidence")),
    ("shutdown in wrong field", dossier(target, [dict(m1, effective_date="2026-12-22", shutdown_date=None)]),
     (UNKNOWN, "review", "malformed-or-stale-evidence")),
    ("real input", dict(positive, synthetic=False), (UNKNOWN, "review", "malformed-or-stale-evidence")),
    ("only lowercase ID differs", dossier(target, [receipt(subject("api", model_id="lab/Model-r1:8b"), r) for r in ROLES]),
     (UNKNOWN, "review", "no-in-scope-evidence")),
]
for label, record, expected in controls:
    assert outcome(evaluate(record)) == expected, label

source = CLI.read_text()
mutations = (
    ("cross-channel inheritance", "subject_key == key", "subject_key[:2] == key[:2]", controls[1]),
    ("provenance mirror", 'projected = dict(provenance, scope=TARGET', 'provenance=dict(provenance,lineage="candidate-"+provenance["role"])\n    projected = dict(provenance, scope=TARGET', controls[2]),
    ("replacement without corroboration", 'if any(len(variants) != 1 for variants in details.values()):',
     'if False:', controls[3]),
    ("allow pricing baggage", 'dossier.keys() == FIELDS', 'dossier.keys() >= FIELDS', controls[6]),
)
for label, old, new, (_name, record, expected) in mutations:
    assert source.count(old) == 1
    local = {"__file__": str(CLI), "__name__": "mutation"}
    exec(compile(source.replace(old, new), str(CLI), "exec"), local)  # noqa: S102 - fixed, local source mutations only
    observed = local["evaluate"](record)
    assert outcome(observed) != expected, label

# In the actual entrypoint, fail before any attempted mutation of price history
# or network activity. Use literal price bytes as an independent read-back oracle.
FENCE = """
import os, runpy, sys
def guard(event, args):
    if event == 'open' and isinstance(args[2], int):
        if args[2] & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
            raise PermissionError("read-only contract: write")
    if event.startswith(("socket.","subprocess.","sqlite3.","os.exec","os.spawn",
                         "os.remove","os.rename","os.mkdir","os.rmdir","os.chmod",
                         "os.link","os.symlink","os.truncate","os.system")):
        raise PermissionError("read-only contract: " + event)
sys.addaudithook(guard)
if len(sys.argv) > 2:
    if sys.argv[2] == 'write':
        open('historical-pricing.json','wb')
    if sys.argv[2] == 'network':
        import socket
        socket.socket()
    raise AssertionError('fault control did not reach I/O guard')
runpy.run_path(sys.argv[1],run_name='__main__')
"""
price = b'{"channel":"api","retired_rate":"0.0200","case":"synthetic"}\n'
cli_count = 0
with tempfile.TemporaryDirectory(prefix="lifecycle-v2-") as tmp:
    hist = Path(tmp) / "historical-pricing.json"
    hist.write_bytes(price)
    cli = [sys.executable, "-I", "-B", "-c", FENCE, str(CLI)]
    for name, record, expected in controls:
        r = subprocess.run(cli,cwd=tmp,input=encode(record).encode("ascii"),
                           capture_output=True,timeout=8,check=False)
        assert not r.stderr and r.returncode == (0 if expected[1]=="observe" else 2), (name,r)
        assert outcome(json.loads(r.stdout)) == expected
        assert b"retired_rate" not in r.stdout and b"snapshot_b64" not in r.stdout
        assert hist.read_bytes() == price and sorted(x.name for x in hist.parent.iterdir()) == [hist.name]
        cli_count += 1
    for fault in ("write","network"):
        r = subprocess.run(cli+[fault],cwd=tmp,input=encode(positive).encode("ascii"),
                           capture_output=True,timeout=8,check=False)
        assert r.returncode == 1 and b"PermissionError: read-only contract" in r.stderr
        assert hist.read_bytes() == price

print(f"PASS {scope_count} scope/order checks ({scope_positive} observe/{scope_negative} review); "
      f"{meta_count} milestone/order checks ({agree_count} agree/{conflict_count} contradict/"
      f"{invalid_count} malformed); {len(controls)} direct controls; {cli_count} stdio controls; "
      f"{len(mutations)}/{len(mutations)} semantic mutants and 2/2 prohibited-I/O controls")
