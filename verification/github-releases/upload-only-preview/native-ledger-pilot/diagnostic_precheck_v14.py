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
def need(ok):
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
def decode(encoded):
 need(type(encoded) is str and 0<len(encoded)<=32768)
 raw=base64.b64decode(encoded,validate=True);need(0<len(raw)<=16384)
 obj=json.loads(raw,object_pairs_hook=unique)
 need(type(obj) is dict and set(obj)=={"kind","setup","operator"} and obj["kind"]==KIND and canonical(obj)==raw)
 return obj,raw
def validate(s,o,now):
 need(type(s) is dict and type(o) is dict
  and set(s)==set(SCOPE)|{"workflow_sha","workflow_blob","issued_at","expires_at","operator_sha256",
                    "allow_hidden_bypass_probe","owner_public_raw","ruleset_semantic_public_sha256","owner_history","owner_history_sha256"}
  and set(o)==SHARED|FLAGS|{"checked_at","evidence_sha256"}
  and all(type(s[k]) is type(w) and s[k]==w for k,w in SCOPE.items())
  and all(type(o[k]) is type(s[k]) and o[k]==s[k] for k in SHARED)
  and all(o[k] is True for k in FLAGS)
  and type(s["allow_hidden_bypass_probe"]) is bool
  and hex_value(s["workflow_sha"],40) and hex_value(s["workflow_blob"],64)
  and hex_value(s["operator_sha256"],64) and hex_value(o["evidence_sha256"],64)
  and digest(o)==s["operator_sha256"]
  and all(positive(v) for v in (s["issued_at"],s["expires_at"],o["checked_at"],now))
  and 0<s["expires_at"]-s["issued_at"]<=900 and s["issued_at"]<=o["checked_at"]<=now<s["expires_at"])
 owner=s["owner_public_raw"];hist=s["owner_history"]
 # Canonical equality enforces exact deep types as well as value: bool/int
 # or extra nested fields cannot compare equal under Python's == alone.
 need(type(owner) is dict and canonical(owner)==canonical(OWNER_PUBLIC)
      and digest(owner)==s["ruleset_public_sha256"]
      and digest(semantic_public(owner))==s["ruleset_semantic_public_sha256"]
      and type(hist) is dict and canonical(hist)==canonical(OWNER_HISTORY)
      and digest(hist)==s["owner_history_sha256"])
def decide(env,now):
 expected={"GITHUB_ACTOR_ID":"23631165","GITHUB_ACTOR":"altsun","GITHUB_TRIGGERING_ACTOR":"altsun",
 "GITHUB_REPOSITORY":REPO,"GITHUB_REPOSITORY_ID":"1450053763","GITHUB_REF":"refs/heads/main",
 "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1","GITHUB_JOB":"prepare","GITHUB_WORKFLOW_REF":WF,
 "GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_SERVER_URL":"https://github.com",
 "GITHUB_API_URL":"https://api.github.com","GITHUB_GRAPHQL_URL":"https://api.github.com/graphql"}
 need(all(type(env.get(k)) is str and env[k]==v for k,v in expected.items()) and not env.get("SSLKEYLOGFILE"))
 run=env.get("GITHUB_RUN_ID");need(type(run) is str and re.fullmatch(r"[1-9][0-9]{0,18}",run) is not None and positive(int(run)))
 obj,raw=decode(env.get("LEDGER_DUAL_DIAGNOSTIC_B64"));s,o=obj["setup"],obj["operator"];validate(s,o,now)
 need(env.get("GITHUB_SHA")==env.get("GITHUB_WORKFLOW_SHA")==s["workflow_sha"])
 return {"kind":KIND,"envelope_sha256":hashlib.sha256(raw).hexdigest(),"run_id":int(run),"attempt":1,
         "job":"prepare","source":s["workflow_sha"],"checked_at":now,"expires_at":s["expires_at"]}
