"""V10 offline-only expiring authorization prototype. No real transport defaults."""
import base64
import hashlib
import json
import re
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bridge as b
import hosted_cli as h
import expiring_precheck as pre
from check import enc,digest,sha,need,positive
from native_adapter import strict_json

OWNER=23631165
REPO="altsun/agent-ops"
RAP="1450053763"
KIND="ledger-expiring-run-v10"
INPUT="LEDGER_PILOT_SETUP_B64"
RECEIPT="LEDGER_PILOT_PREFLIGHT_B64"
# This module has no production CLI or default real reader/transport. The
# historical flag-based entry is not called, modified, or activated.

def decode(value):
    need(type(value) is str and 0<len(value)<=32768,"envelope-cap")
    raw=base64.b64decode(value,validate=True)
    need(0<len(raw)<=16384,"envelope-bytes")
    d=strict_json(raw)
    need(type(d) is dict and raw==enc(d)
         and set(d)=={"kind","setup","operator"} and d["kind"]==KIND,"envelope-version")
    return d,raw

def narrow_context(env,s,phase):
    job="prepare" if phase in ("prepare","receipt") else "pilot"
    need(phase in ("prepare","receipt","pilot") and s["owner_id"]==OWNER
         and env.get("GITHUB_ACTOR_ID")==str(OWNER)
         and env.get("GITHUB_ACTOR")=="altsun"
         and env.get("GITHUB_TRIGGERING_ACTOR")=="altsun"
         and env.get("GITHUB_ACTIONS")=="true"
         and env.get("RUNNER_ENVIRONMENT")=="github-hosted"
         and env.get("GITHUB_SERVER_URL")=="https://github.com"
         and env.get("GITHUB_API_URL")=="https://api.github.com"
         and env.get("GITHUB_GRAPHQL_URL")=="https://api.github.com/graphql"
         and not env.get("SSLKEYLOGFILE"),"owner-hosted-context")
    c={"repository":env["GITHUB_REPOSITORY"],
       "repository_id":h.parse_id(env["GITHUB_REPOSITORY_ID"]),
       "workflow_sha":env["GITHUB_WORKFLOW_SHA"],"workflow_ref":env["GITHUB_WORKFLOW_REF"],
       "sha":env["GITHUB_SHA"],"ref":env["GITHUB_REF"],"event":env["GITHUB_EVENT_NAME"],
       "run_id":h.parse_id(env["GITHUB_RUN_ID"]),
       "attempt":h.parse_id(env["GITHUB_RUN_ATTEMPT"]),"job":env["GITHUB_JOB"]}
    b.verify_context(s,c,job)
    return c

def preflight(phase,env,now):
    """Pure exact pre-token/checkout authorization decision; does not read token."""
    first=pre.decide(phase,env,now)
    d,raw=decode(env[INPUT])
    legacy=base64.b64encode(enc({"setup":d["setup"],"operator":d["operator"]})).decode("ascii")
    s,o=h.setup_from_input(legacy,now)
    c=narrow_context(env,s,phase)
    actual={"kind":KIND,"envelope_sha256":sha(raw),"run_id":c["run_id"],
                 "attempt":1,"job":c["job"],"source":s["workflow_sha"],"checked_at":now,
                 "expires_at":s["expires_at"]}
    need(actual==first,"preflight-agreement")
    return s,o,c,actual

def retained_preflight(env,actual,s):
    raw=base64.b64decode(env[RECEIPT],validate=True)
    need(0<len(raw)<=2048,"preflight-receipt-cap")
    r=strict_json(raw)
    need(type(r) is dict and raw==enc(r) and set(r)==set(actual)
         and all(type(r[k]) is type(actual[k]) and r[k]==actual[k]
                 for k in actual if k!="checked_at")
         and positive(r["checked_at"]) and s["issued_at"]<=r["checked_at"]<=actual["checked_at"]<s["expires_at"],
         "preflight-receipt-binding")

def exact_live_fence(reader,s,c):
    """Separate fixed read-only observation; cancelled/moved run is not active."""
    r=reader.get("run")
    need(r.get("id")==c["run_id"] and r.get("run_attempt")==1
         and r.get("event")=="workflow_dispatch" and r.get("head_sha")==s["workflow_sha"]
         and r.get("status")=="in_progress" and r.get("conclusion") is None
         and r.get("actor",{}).get("id")==OWNER
         and r.get("triggering_actor",{}).get("id")==OWNER,"native-run-fence")
    ref=reader.get("main_ref")
    need(ref.get("ref")=="refs/heads/main" and ref.get("object",{}).get("type")=="commit"
         and ref["object"].get("sha")==s["workflow_sha"],"native-main-fence")

def run(phase,env,reader_factory,transport_factory,clock):
    """Offline candidate only: caller must inject inert transports and clock.
    No invocation of old flag-based run(), no default provider or live CLI.
    """
    temporal=h.InvocationClock(clock)
    try:
        now=temporal.tick()
        s,o,c,actual=preflight(phase,env,now)
        temporal.arm(s)
        retained_preflight(env,actual,s)
        temporal.tick()
        root=h.safe_root(env)
        if phase=="receipt":
            raw=h.raw_manifest(root);artifact_id,artifact_sha=h.artifact_values(env)
            need(sha(raw)==artifact_sha,"receipt-artifact")
            manifest=strict_json(raw)
            need(manifest.get("setup")==s and manifest.get("run_id")==c["run_id"] and manifest.get("attempt")==1,"receipt-manifest")
            temporal.tick()
            return {"result":"OWNER_REVIEW_REQUIRED","write_authority":False,
                    "manifest_sha256":sha(raw),"artifact_id":artifact_id,"artifact_sha256":artifact_sha,
                    "approval_comment":"ledger-cas-pilot-grant:"+b.approval_digest(raw,artifact_id,artifact_sha,c["run_id"])}
        token=env["GITHUB_TOKEN"]
        reader=reader_factory(token,s,c);exact_live_fence(reader,s,c)
        observed=temporal.tick()
        if phase=="prepare":
            raw=b.prepare_manifest(reader,s,c,observed)
            exact_live_fence(reader,s,c);temporal.tick()
            with h.direct_manifest(root).open("xb") as f:f.write(raw)
            return {"result":"PREPARED_READ_ONLY","write_authority":False,"manifest_sha256":sha(raw)}
        raw=h.raw_manifest(root,True);artifact_id,artifact_sha=h.artifact_values(env)
        operator={"operator_no_bypass_confirmed":o["admin_bypass_disabled"] and o["pre_bypass_actors_empty"] and o["exact_setup_readback_confirmed"],
                  "exact_registered_source_reviewed":o["source_reviewed"],
                  "native_job_token_scope_confirmed":o["native_token_scope_confirmed"],
                  "no_unexpected_triggers_confirmed":o["no_unexpected_triggers_confirmed"],
                  "single_nonreentrant_job_confirmed":o["single_nonreentrant_job_confirmed"],
                  "free_budget_confirmed":o["free_budget_confirmed"],
                  "operator_setup_digest_authenticated":digest(o)==s["operator_setup_sha256"]}
        admission=b.admit(reader,s,c,raw,artifact_id,artifact_sha,operator,temporal.tick(),started_at=now,finish_clock=temporal.tick)
        exact_live_fence(reader,s,c)
        need(b.current_ref(reader)==s["genesis"],"prewrite-genesis")
        temporal.tick()
        transport=transport_factory(token,s,admission)
        gate=h.LocalOneUse(root,c["run_id"],admission["pilot_job_id"])
        result=b.execute_discovery(reader,s,admission,transport,gate,lambda e,raw:{},temporal.tick)
        return {**result,"pair_executor_invoked":True,"write_authority":False}
    except (ValueError,KeyError,TypeError,OSError,RecursionError,UnicodeError):
        return h.held()
