"""Inactive phase integration; no native default, no token read or discovery."""
import hashlib
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import hosted_cli as h
import writer_precheck_v15 as pre
import writer_probe_v15 as probe
from check import need,sha

HERE=Path(__file__).resolve().parent
PREDICTED_WORKFLOW=HERE/"conditional-writer-v15.workflow.yml.disabled"
HOLD={"actual_writer_token_scope":"UNKNOWN","result":"HOLD","write_authority":False}


def invoke(phase,env,reader_factory,transport_factory,clock,*,workflow_bytes,checkout_sha):
    """Explicit inert injection only. Future native binding separately reviewed."""
    try:
        # Never copy/access the entire ambient environment or any token.
        temporal=h.InvocationClock(clock)
        now=temporal.tick(); actual=pre.decide(phase,env,now)
        grant,_=pre.decode(env["LEDGER_CONDITIONAL_SETUP_B64"])
        s,_=probe.validate(grant,now);temporal.arm(s)
        pre.retained(env,actual,s)
        need(type(workflow_bytes) is bytes and workflow_bytes==PREDICTED_WORKFLOW.read_bytes()
             and hashlib.sha256(workflow_bytes).hexdigest()==s["workflow_blob"]
             and checkout_sha==s["workflow_sha"],"v15-exact-source")
        root=h.safe_root(env)
        context={"repository":s["repository"],"repository_id":s["repository_id"],
                 "workflow_sha":s["workflow_sha"],"workflow_ref":s["workflow_ref"],
                 "sha":checkout_sha,"ref":"refs/heads/main","event":"workflow_dispatch",
                 "run_id":actual["run_id"],"attempt":1,"job":actual["job"]}
        temporal.tick()
        if phase=="prepare":
            raw=probe.prepare(grant,context,reader_factory,temporal.tick)
            with h.direct_manifest(root).open("xb") as f:f.write(raw)
            return {"result":"PREPARED_READ_ONLY","write_authority":False,
                    "actual_writer_token_scope":"UNKNOWN","manifest_sha256":sha(raw)}
        artifact_id,artifact_sha=h.artifact_values(env)
        if phase=="receipt":
            raw=h.raw_manifest(root)
            comment=probe.approval_comment(raw,artifact_id,artifact_sha,context["run_id"])
            # Exact bytes produced by this source and this run, not arbitrary
            # manifest data. Full typed gate repeats after environment wait.
            manifest=pre.json.loads(raw,object_pairs_hook=pre.unique)
            need(pre.canonical(manifest)==raw and manifest["schema"]==pre.KIND
                 and manifest["grant_sha256"]==pre.digest(grant)
                 and type(manifest["run_id"]) is int and manifest["run_id"]==context["run_id"]
                 and type(manifest["attempt"]) is int and manifest["attempt"]==1
                 and set(manifest)=={"schema","grant_sha256","run_id","attempt","prepare_id","pilot_name","prepared_at","protection","comparison"}
                 and pre.positive(manifest["prepare_id"]) and pre.positive(manifest["prepared_at"])
                 and manifest["pilot_name"]=="pilot" and s["issued_at"]<=manifest["prepared_at"]<=now<s["expires_at"],"v15-receipt-binding")
            temporal.tick()
            return {"result":"OWNER_REVIEW_REQUIRED","write_authority":False,
                    "actual_writer_token_scope":"UNKNOWN","manifest_sha256":sha(raw),
                    "artifact_id":artifact_id,"approval_comment":comment}
        raw=h.raw_manifest(root,True)
        # Bind the actual single pilot job ID from the existing verified
        # admission before constructing the local consume marker.
        def one_use(claim):
            return h.LocalOneUse(root,context["run_id"],claim["pilot_job_id"])(claim)
        return probe.probe(grant,context,raw,artifact_id,artifact_sha,reader_factory,
                           transport_factory,one_use,temporal.tick)
    except Exception:
        return dict(HOLD)


if __name__=="__main__":
    # Not registered or capable of real native transport even if copied.
    # No token lookup, no argument enables a provider, no environment read.
    print('{"actual_writer_token_scope":"UNKNOWN","result":"HOLD","write_authority":false}')
    sys.exit(2)
