"""Pure generation of inactive V15 pre-token gates and workflow bytes."""
import hashlib
from pathlib import Path
import textwrap

HERE=Path(__file__).resolve().parent
PRECHECK=HERE/"writer_precheck_v15.py"
RUNTIME_CHECK=HERE/"check_runtime_v15.py"
WORKFLOW=HERE/"conditional-writer-v15.workflow.yml.disabled"
PREFIX="verification/github-releases/upload-only-preview/native-ledger-pilot/"
INPUT="LEDGER_CONDITIONAL_SETUP_B64"
RECEIPT="LEDGER_CONDITIONAL_PREFLIGHT_B64"


def source(name):
    return (HERE/name).read_text(encoding="utf-8").replace("\r\n","\n")


def need(ok):
    if not ok:raise ValueError("v15-projection-anchor")


def render_precheck():
    # Generate literal pure stdlib source from exact V14 primitives and the
    # exact V15 core admission body, not an independently loosened copy.
    a=source("diagnostic_precheck_v14.py").split("def decode(encoded):",1)[0]
    need(a.count("def need(ok):")==1)
    a=a.replace("def need(ok):","def need(ok,reason=None):")
    core=source("writer_probe_v15.py")
    b=core[core.index("KIND = "):core.index("def legacy_setup(s):")]
    need("def validate(grant, now):" in b and "v14.SHARED" in b)
    b=b.replace("v14.SHARED","V14_SHARED").replace("v14.","")
    tail=r'''
def decode(encoded):
 need(type(encoded) is str and 0<len(encoded)<=32768)
 raw=base64.b64decode(encoded,validate=True);need(0<len(raw)<=16384)
 value=json.loads(raw,object_pairs_hook=unique)
 need(type(value) is dict and canonical(value)==raw)
 return value,raw

def decide(phase,env,now):
 job="prepare" if phase in ("prepare","receipt") else "pilot"
 need(phase in ("prepare","receipt","pilot"))
 expected={"GITHUB_ACTOR_ID":"23631165","GITHUB_ACTOR":"altsun","GITHUB_TRIGGERING_ACTOR":"altsun",
  "GITHUB_REPOSITORY":"altsun/agent-ops","GITHUB_REPOSITORY_ID":"1450053763",
  "GITHUB_REF":"refs/heads/main","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1",
  "GITHUB_JOB":job,"GITHUB_WORKFLOW_REF":WF,"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted",
  "GITHUB_SERVER_URL":"https://github.com","GITHUB_API_URL":"https://api.github.com",
  "GITHUB_GRAPHQL_URL":"https://api.github.com/graphql"}
 need(all(type(env.get(k)) is str and env[k]==v for k,v in expected.items()) and not env.get("SSLKEYLOGFILE")
      and not any(env.get(k) for k in ("RUNNER_DEBUG","ACTIONS_STEP_DEBUG","ACTIONS_RUNNER_DEBUG")))
 run=env.get("GITHUB_RUN_ID");need(type(run) is str and re.fullmatch(r"[1-9][0-9]{0,18}",run) is not None and positive(int(run)))
 value,raw=decode(env.get("LEDGER_CONDITIONAL_SETUP_B64"));s,o=validate(value,now)
 need(env.get("GITHUB_SHA")==env.get("GITHUB_WORKFLOW_SHA")==s["workflow_sha"])
 return {"kind":KIND,"envelope_sha256":hashlib.sha256(raw).hexdigest(),"run_id":int(run),
         "attempt":1,"job":job,"source":s["workflow_sha"],"checked_at":now,"expires_at":s["expires_at"]}

def retained(env,actual,s):
 raw=base64.b64decode(env["LEDGER_CONDITIONAL_PREFLIGHT_B64"],validate=True)
 need(0<len(raw)<=2048)
 receipt=json.loads(raw,object_pairs_hook=unique)
 need(type(receipt) is dict and canonical(receipt)==raw and set(receipt)==set(actual)
      and all(canonical(receipt[k])==canonical(actual[k]) for k in actual if k!="checked_at")
      and positive(receipt["checked_at"]) and s["issued_at"]<=receipt["checked_at"]<=actual["checked_at"]<s["expires_at"])
 return receipt
'''
    helpers="""
V14_SHARED=SHARED
enc=canonical
def oid(v):return hex_value(v,40)
def hex64(v):return hex_value(v,64)

"""
    return (a+helpers+b+tail.lstrip("\n")).encode("utf-8")


def render_runtime_check():
    # Exact stdlib runtime prefix of historical checker; only the unused
    # historical verifier imports PyYAML. Do not edit or repin legacy bytes.
    old=source("check.py")
    need(hashlib.sha256(old.encode("utf-8")).hexdigest()=="56cb7a7c488716ea8d3af9871b5e003905208102ff8471fdd981b7d09a27ae85")
    need(old.count("import yaml\n")==1 and old.count("def fixture():")==1)
    runtime=old.split("def fixture():",1)[0].replace("import yaml\n","")
    return runtime.rstrip("\n").encode("utf-8")+b"\n"

def render_workflow():
    raw=source("expiring-native.workflow.yml.disabled")
    new=render_precheck().decode("utf-8").rstrip("\n")
    marker="          python3 -I -B - <<'PY'\n"
    end="          import os\n          import stat\n"
    need(raw.count(marker)==2 and raw.count(end)==2)
    pieces=raw.split(marker)
    for i in (1,2):
        suffix=pieces[i].split(end,1)[1]
        pieces[i]=textwrap.indent(new,"          ")+"\n\n"+end+suffix
    raw=marker.join(pieces)
    legacy='              scope_setup(json.loads(base64.b64decode(os.environ["LEDGER_PILOT_SETUP_B64"],validate=True))["setup"])\n'
    need(raw.count(legacy)==2);raw=raw.replace(legacy,"")
    for old,new in (
        ("# V10 NATIVE SOURCE CANDIDATE ONLY. Not registered or approved to dispatch.",
         "# V15 INACTIVE NATIVE SOURCE PREVIEW ONLY. Not registered; no launch."),
        ("Expiring synthetic release ledger CAS (one pair)","Conditional synthetic release ledger CAS (inactive preview)"),
        ("Exact canonical V10 public owner setup envelope","Exact canonical V15 conditional synthetic owner envelope"),
        ("setup_b64:","conditional_setup_b64:"),("inputs.setup_b64","inputs.conditional_setup_b64"),
        ("LEDGER_PILOT_SETUP_B64","LEDGER_CONDITIONAL_SETUP_B64"),
        ("LEDGER_PILOT_PREFLIGHT_B64","LEDGER_CONDITIONAL_PREFLIGHT_B64"),
        ("expiring_native_entry.py","writer_native_entry_v15.py --registered-synthetic-only"),
        ("(exact native candidate entry)","(inactive V15 native candidate entry)"),
    ):
        need(old in raw);raw=raw.replace(old,new)
    # Verify checked-out reviewed source before any explicit token mapping,
    # using exact pinned file hashes. The raw workflow hash is bound by the
    # canonical owner envelope and equality to this inactive projection.
    files=("writer_precheck_v15.py","writer_probe_entry_v15.py","writer_native_entry_v15.py","writer_probe_v15.py",
           "diagnostic_precheck_v14.py","ruleset_dual_v14.py","ruleset_semantic.py","ruleset_diagnostic.py",
           "bridge.py","hosted_cli.py","expiring_preview.py","expiring_precheck.py","native_adapter.py","check.py","check_runtime_v15.py")
    hashes=[]
    for file in files:
        content=(render_precheck() if file=="writer_precheck_v15.py" else render_runtime_check()
                 if file=="check_runtime_v15.py" else source(file).encode("utf-8"))
        hashes.append("          "+hashlib.sha256(content).hexdigest()+"  "+PREFIX+file+"\n")
    block='''      - name: Verify exact checked-out source before explicit token handoff
        shell: bash
        env:
          LEDGER_CONDITIONAL_SETUP_B64: ${{ inputs.conditional_setup_b64 }}
          LEDGER_CONDITIONAL_PREFLIGHT_B64: ${{ steps.admission.outputs.receipt_b64 }}
        run: |
          set -euo pipefail
          test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
          test "$(git status --porcelain)" = ""
          sha256sum --check --status <<'PINNED_SOURCE'
'''+''.join(hashes)+'''          PINNED_SOURCE
          python3 -I -B - <<'SOURCE_GATE'
          import hashlib, os, sys, time
          from pathlib import Path
          root=Path.cwd()
          source=root/"verification/github-releases/upload-only-preview/native-ledger-pilot"
          sys.path.insert(0,str(source))
          import writer_precheck_v15 as pre
          try:
              now=time.time_ns()//1_000_000_000
              actual=pre.decide(os.environ["GITHUB_JOB"],os.environ,now)
              grant,_=pre.decode(os.environ["LEDGER_CONDITIONAL_SETUP_B64"])
              pre.retained(os.environ,actual,grant["setup"])
              raw=(root/".github/workflows/release-ledger-cas-pilot.yml").read_bytes()
              pre.need(raw==(source/"conditional-writer-v15.workflow.yml.disabled").read_bytes())
              pre.need(hashlib.sha256(raw).hexdigest()==grant["setup"]["workflow_blob"])
          except Exception:
              raise SystemExit(2) from None
          SOURCE_GATE
'''
    anchor="          persist-credentials: false\n"
    need(raw.count(anchor)==2);raw=raw.replace(anchor,anchor+block)
    return raw.replace("python3 -I -B ","python3 -I -B -S ").encode("utf-8")


if __name__=="__main__":
    PRECHECK.write_bytes(render_precheck())
    RUNTIME_CHECK.write_bytes(render_runtime_check())
    WORKFLOW.write_bytes(render_workflow())
