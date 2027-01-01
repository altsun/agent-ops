"""Pure V10 pre-checkout gate (stdlib only; no token/provider access).
Future reviewed inline shell projection must embed these exact bytes.
The module is disconnected; no CLI or workflow registration.
"""
from datetime import datetime, timedelta
import base64
import hashlib
import json
import re

KIND="ledger-expiring-run-v10"
OWNER="23631165"
REPO="altsun/agent-ops"
ID="1450053763"
WF=REPO+"/.github/workflows/release-ledger-cas-pilot.yml@refs/heads/main"

def need(ok):
    if not ok:
        raise ValueError("pre-checkout-denied")

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")

def unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d)
        d[k]=v
    return d

def bounded(value):
    return type(value) is int and 0<value<=2**63-1

def timestamp(value):
    if type(value) is not str or not 20<=len(value)<=35:return False
    m=re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2})",value)
    if m is None:return False
    try:
        civil=datetime(*(int(x) for x in m.groups()[:6]))
        zone=m.group(8)
        if zone=="Z":return True
        h,mn=int(zone[1:3]),int(zone[4:6])
        if h>23 or mn>59 or zone=="-00:00":return False
        delta=timedelta(hours=h,minutes=mn)
        civil-delta if zone[0]=="+" else civil+delta
        return True
    except (ValueError,OverflowError):return False

def hex_value(value,n):
    return type(value) is str and re.fullmatch("[0-9a-f]{"+str(n)+"}",value) is not None and value!="0"*n

def typed_setup(s,o):
    shared={"repository_id","owner_id","environment_id","target_ref","workflow_sha",
            "rules_sha256","environment_sha256","ruleset_public_sha256","ruleset_updated_at",
            "environment_updated_at","allow_hidden_bypass_probe"}
    sk=shared|{"repository","environment","workflow_blob","workflow_ref","genesis","genesis_tree","genesis_blob","rule_id",
               "operator_setup_sha256","issued_at","expires_at","exact_two_synthetic_writes_accepted",
               "signer_discovery_accepted","error_discovery_accepted","allow_owner_self_review"}
    flags={"pre_bypass_actors_empty","admin_bypass_disabled","exact_setup_readback_confirmed","source_reviewed",
           "native_token_scope_confirmed","no_unexpected_triggers_confirmed","single_nonreentrant_job_confirmed","free_budget_confirmed"}
    need(set(s)==sk and set(o)==shared|flags|{"checked_at","evidence_sha256"}
         and all(type(o[k]) is type(s[k]) and o[k]==s[k] for k in shared)
         and all(o[k] is True for k in flags)
         and all(s[k] is True for k in ("exact_two_synthetic_writes_accepted","signer_discovery_accepted","error_discovery_accepted","allow_owner_self_review"))
         and type(s["allow_hidden_bypass_probe"]) is bool
         and all(bounded(s[k]) for k in ("environment_id","rule_id"))
         and all(hex_value(s[k],40) for k in ("workflow_sha","genesis","genesis_tree","genesis_blob"))
         and all(hex_value(s[k],64) for k in ("workflow_blob","rules_sha256","environment_sha256","ruleset_public_sha256","operator_setup_sha256"))
         and hex_value(o["evidence_sha256"],64)
         and all(timestamp(s[k]) for k in ("ruleset_updated_at","environment_updated_at")))


def decide(phase,env,now):
    """The actual first gate. Independent of ambient repository configuration."""
    need(phase in ("prepare","receipt","pilot"))
    job="pilot" if phase=="pilot" else "prepare"
    expected={"GITHUB_ACTOR_ID":OWNER,"GITHUB_ACTOR":"altsun","GITHUB_TRIGGERING_ACTOR":"altsun",
              "GITHUB_REPOSITORY":REPO,"GITHUB_REPOSITORY_ID":ID,"GITHUB_REF":"refs/heads/main",
              "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1","GITHUB_JOB":job,
              "GITHUB_WORKFLOW_REF":WF,"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted",
              "GITHUB_SERVER_URL":"https://github.com","GITHUB_API_URL":"https://api.github.com",
              "GITHUB_GRAPHQL_URL":"https://api.github.com/graphql"}
    need(all(type(env.get(k)) is str and env[k]==v for k,v in expected.items())
         and not env.get("SSLKEYLOGFILE"))
    run=env.get("GITHUB_RUN_ID")
    need(type(run) is str and re.fullmatch(r"[1-9][0-9]{0,18}",run) is not None and bounded(int(run)))
    encoded=env.get("LEDGER_PILOT_SETUP_B64")
    need(type(encoded) is str and 0<len(encoded)<=32768)
    raw=base64.b64decode(encoded,validate=True)
    need(0<len(raw)<=16384)
    obj=json.loads(raw,object_pairs_hook=unique)
    need(type(obj) is dict and set(obj)=={"kind","setup","operator"}
         and obj["kind"]==KIND and canonical(obj)==raw)
    s=obj["setup"];o=obj["operator"]
    need(type(s) is dict and type(o) is dict and type(s.get("owner_id")) is int
         and s["owner_id"]==int(OWNER)
         and type(s.get("repository_id")) is int and s["repository_id"]==int(ID)
         and s.get("repository")==REPO and s.get("workflow_ref")==WF
         and s.get("target_ref")=="refs/heads/mana-release-ledger-cas-pilot-20261231-01"
         and s.get("environment")=="release-ledger-cas-pilot-20261231-01")
    typed_setup(s,o)
    source=s.get("workflow_sha")
    need(type(source) is str and re.fullmatch(r"[0-9a-f]{40}",source) is not None
         and source!="0"*40 and env.get("GITHUB_SHA")==env.get("GITHUB_WORKFLOW_SHA")==source)
    issued=s.get("issued_at");expires=s.get("expires_at");checked=o.get("checked_at")
    need(all(bounded(x) for x in (issued,expires,checked,now))
         and 0<expires-issued<=900 and issued<=checked<=now<expires
         and hashlib.sha256(canonical(o)).hexdigest()==s.get("operator_setup_sha256"))
    return {"kind":KIND,"envelope_sha256":hashlib.sha256(raw).hexdigest(),"run_id":int(run),
            "attempt":1,"job":job,"source":source,"checked_at":now,"expires_at":expires}
