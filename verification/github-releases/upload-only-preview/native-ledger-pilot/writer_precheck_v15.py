"""Pure disjoint V14 dual-timestamp read-only diagnostic admission."""
import base64
from datetime import datetime, timedelta
import hashlib
import json
import re

KIND="ledger-expiring-diagnostic-v14"
REPO="altsun/agent-ops"
WF=REPO+"/.github/workflows/release-ledger-cas-pilot.yml@refs/heads/main"
SCOPE={
 "repository":REPO,"repository_id":1450053763,"owner_id":23631165,"environment_id":32837533338,
 "target_ref":"refs/heads/mana-release-ledger-cas-pilot-20261231-01",
 "environment":"release-ledger-cas-pilot-20261231-01",
 "genesis":"17acf2747bb0652b2b18133331c10fb1f1865a88","genesis_tree":"41749d540ac3c8de6baa1f31ebf75105fd83bc13",
 "genesis_blob":"8ae16f33a61c3ba8d9f97cc82ca1056f3a4645f9","rule_id":31013176,
 "rules_sha256":"c4cbfddb6177295acc86ef43d656b4189cd7521c6a9cd43049c2a6570ead358d",
 "ruleset_public_sha256":"dc6d1c03a3f938fa3387e520f7c2de78239b9323219bead8130e4a14b538dc58",
 "environment_sha256":"12fceaec2df6b511a478ac0e3f5431cce89a6a0f4713b83ec5237fec3f782dbe",
 "ruleset_created_at":"2027-01-01T09:51:55.327+07:00",
 "ruleset_updated_at":"2027-01-01T09:51:55.357+07:00",
 "environment_updated_at":"2027-01-01T02:47:56Z","environment_prevent_self_review":False,
 "workflow_ref":WF,
}
PUBLIC_FIELDS=frozenset({"id","name","source","source_type","target","enforcement","conditions","created_at","updated_at","types"})
FIELDS=("created_at","updated_at")
OWNER_PUBLIC={"id":31013176,"name":"Synthetic ledger CAS pilot 20261231-01",
 "source":REPO,"source_type":"Repository","target":"branch","enforcement":"active",
 "conditions":{"ref_name":{"include":[SCOPE["target_ref"]],"exclude":[]}},
 "created_at":SCOPE["ruleset_created_at"],"updated_at":SCOPE["ruleset_updated_at"],
 "types":["deletion","non_fast_forward","required_linear_history","required_signatures"]}
OWNER_HISTORY={"version_id":65466919,"actor_id":23631165,"updated_at":"2027-01-01T09:51:55.427+07:00"}
SHARED=frozenset({"repository_id","owner_id","environment_id","target_ref","workflow_sha","rules_sha256",
    "ruleset_public_sha256","ruleset_semantic_public_sha256","ruleset_created_at","ruleset_updated_at",
    "owner_history_sha256","environment_sha256","environment_updated_at","allow_hidden_bypass_probe"})
FLAGS=frozenset({"owner_no_bypass_confirmed","admin_bypass_disabled","source_reviewed",
    "read_only_scope_confirmed","no_competing_runs_confirmed","free_budget_confirmed"})
def need(ok,reason=None):
 if not ok:raise ValueError("dual-read-only-diagnostic-denied")
def canonical(value):return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False,ensure_ascii=True).encode("ascii")
def digest(value):return hashlib.sha256(canonical(value)).hexdigest()
def unique(pairs):
 out={}
 for k,v in pairs:
  need(k not in out);out[k]=v
 return out
def positive(v):return type(v) is int and 0<v<=2**63-1
def hex_value(v,n):return type(v) is str and re.fullmatch("[0-9a-f]{"+str(n)+"}",v) is not None and v!="0"*n
def instant(value):
 """Exact UTC ordinal seconds + nanoseconds, never floating point."""
 need(type(value) is str and 20<=len(value)<=35)
 m=re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2})",value)
 need(m is not None)
 civil=datetime(*(int(x) for x in m.groups()[:6]));zone=m.group(8)
 if zone!="Z":
  hour,minute=int(zone[1:3]),int(zone[4:6]);need(hour<=23 and minute<=59 and zone!="-00:00")
  delta=timedelta(hours=hour,minutes=minute)
  civil=civil-delta if zone[0]=="+" else civil+delta
 return [civil.toordinal()*86400+civil.hour*3600+civil.minute*60+civil.second,int((m.group(7) or "").ljust(9,"0"))]
def semantic_public(raw):
 need(type(raw) is dict and set(raw)==PUBLIC_FIELDS)
 p=dict(raw)
 for k in FIELDS:p[k]=instant(raw[k])
 return {"kind":"ruleset-public-instants-v14","public":p}

V14_SHARED=SHARED
enc=canonical
def oid(v):return hex_value(v,40)
def hex64(v):return hex_value(v,64)

KIND = "ledger-conditional-synthetic-cas-v15"
OBSERVATION = {
    "run_id": 53115402724,
    "source": "f2bdf1d7433d11572a61dfb32f70684d835f1b1a",
    "receipt_sha256": "d72b1f0df7a7d963cd9ccc7c3dfa3880f091a39bca0760b7853367e5e6c50c61",
    "write_authority": False,
}
DECLARED = {"contents": "write", "actions": "read"}
EXTRA = {
    "workflow_sha", "workflow_blob", "issued_at", "expires_at", "operator_sha256",
    "allow_hidden_bypass_probe", "owner_public_raw", "ruleset_semantic_public_sha256",
    "owner_history", "owner_history_sha256", "prior_read_only_observation",
    "declared_writer_permissions", "actual_writer_token_scope", "max_pair_requests",
    "max_artifact_bytes", "conditional_synthetic_only", "allow_owner_self_review",
}
FLAGS = frozenset({
    "owner_no_bypass_confirmed", "admin_bypass_disabled", "source_reviewed",
    "no_competing_runs_confirmed", "free_budget_confirmed", "conditional_pair_accepted",
    "signer_discovery_accepted", "error_discovery_accepted", "repo_wide_ceiling_accepted",
    "no_unexpected_triggers_confirmed", "single_nonreentrant_job_confirmed",
})
SHARED = V14_SHARED | {
    "prior_read_only_observation", "declared_writer_permissions", "actual_writer_token_scope",
    "max_pair_requests", "max_artifact_bytes", "conditional_synthetic_only", "allow_owner_self_review",
}
HOLD = {"result": "HOLD", "write_authority": False, "actual_writer_token_scope": "UNKNOWN"}


def same(a, b):
    return enc(a) == enc(b)


def validate(grant, now):
    need(type(grant) is dict and set(grant) == {"kind", "setup", "operator"}
         and grant["kind"] == KIND, "v15-version")
    s, o = grant["setup"], grant["operator"]
    need(type(s) is dict and set(s) == set(SCOPE) | EXTRA
         and type(o) is dict and set(o) == SHARED | FLAGS | {"checked_at", "evidence_sha256"},
         "v15-shape")
    need(all(same(s[k], val) for k, val in SCOPE.items())
         and all(same(o[k], s[k]) for k in SHARED)
         and all(o[k] is True for k in FLAGS), "v15-scope")
    need(same(s["prior_read_only_observation"], OBSERVATION)
         and same(s["declared_writer_permissions"], DECLARED)
         and s["actual_writer_token_scope"] == "UNKNOWN"
         and type(s["max_pair_requests"]) is int and s["max_pair_requests"] == 2
         and type(s["max_artifact_bytes"]) is int and s["max_artifact_bytes"] == 8192
         and s["conditional_synthetic_only"] is True and s["allow_owner_self_review"] is True
         and type(s["allow_hidden_bypass_probe"]) is bool, "v15-conditional")
    need(oid(s["workflow_sha"]) and hex64(s["workflow_blob"]) and hex64(o["evidence_sha256"])
         and hex64(s["operator_sha256"]) and digest(o) == s["operator_sha256"]
         and all(positive(x) for x in (s["issued_at"], s["expires_at"], o["checked_at"], now))
         and s["issued_at"] <= o["checked_at"] <= now < s["expires_at"]
         and 0 < s["expires_at"] - s["issued_at"] <= 900, "v15-time-binding")
    need(same(s["owner_public_raw"], OWNER_PUBLIC)
         and digest(s["owner_public_raw"]) == s["ruleset_public_sha256"]
         and digest(semantic_public(s["owner_public_raw"])) == s["ruleset_semantic_public_sha256"]
         and same(s["owner_history"], OWNER_HISTORY)
         and digest(s["owner_history"]) == s["owner_history_sha256"], "v15-owner-binding")
    return s, o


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
