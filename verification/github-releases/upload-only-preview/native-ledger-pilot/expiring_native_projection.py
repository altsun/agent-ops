"""Native V10 candidate projection (outside registered workflows)."""
import hashlib
from pathlib import Path
import textwrap
import expiring_projection as prior

HERE=Path(__file__).resolve().parent
PROJECTION=HERE/"expiring-native.workflow.yml.disabled"

def need(ok,reason):
    if not ok:raise ValueError(reason)

def render():
    raw=prior.render()
    changed=raw
    changes=(
        (b"# V10 OFFLINE PREVIEW ONLY \xe2\x80\x94 never register this artifact as-is.",b"# V10 NATIVE SOURCE CANDIDATE ONLY. Not registered or approved to dispatch."),
        (b"# No persistent repository activation flag; real transport is not wired.",b"# No persistent activation flag. Exact reviewed registration required."),
        (b"Expiring synthetic release ledger CAS (preview only)",b"Expiring synthetic release ledger CAS (one pair)"),
        (b"(preview inert entry)",b"(exact native candidate entry)"),
        (b"expiring_entry.py ",b"expiring_native_entry.py "),
    )
    for old,new in changes:
        wanted=3 if old==b"expiring_entry.py " else 2 if old==b"(preview inert entry)" else 1
        need(changed.count(old)==wanted,"projection-anchor")
        changed=changed.replace(old,new)
    # Literal exact public scope source is inlined before emitting any receipt.
    scope=prior.canonical_source(HERE/"expiring_native_policy.py")
    anchor=b"          import os\n          import stat\n"
    need(changed.count(anchor)==2,"inline-policy-anchor")
    block=textwrap.indent(scope.decode("utf-8").rstrip("\n"),"          ").encode("utf-8")+b"\n\n"
    changed=changed.replace(anchor,block+anchor)
    for phase in ("prepare","pilot"):
        anchor=("              receipt=decide("+repr(phase)+",os.environ,time.time_ns()//1_000_000_000)\n").encode("utf-8")
        need(changed.count(anchor)==1,"inline-scope-anchor")
        guard=b'              scope_setup(json.loads(base64.b64decode(os.environ["LEDGER_PILOT_SETUP_B64"],validate=True))["setup"])\n'
        changed=changed.replace(anchor,anchor+guard)
    return changed
