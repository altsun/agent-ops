"""Pure disjoint V11 read-only diagnostic admission; inline exact source."""
import base64
import hashlib
import json
import re

KIND = "ledger-expiring-diagnostic-v11"
REPO = "altsun/agent-ops"
WF = REPO + "/.github/workflows/release-ledger-cas-pilot.yml@refs/heads/main"
SCOPE = {
    "repository": REPO, "repository_id": 1450053763, "owner_id": 23631165,
    "environment_id": 32837533338,
    "target_ref": "refs/heads/mana-release-ledger-cas-pilot-20261231-01",
    "environment": "release-ledger-cas-pilot-20261231-01",
    "genesis": "17acf2747bb0652b2b18133331c10fb1f1865a88",
    "genesis_tree": "41749d540ac3c8de6baa1f31ebf75105fd83bc13",
    "genesis_blob": "8ae16f33a61c3ba8d9f97cc82ca1056f3a4645f9",
    "rule_id": 31013176,
    "rules_sha256": "c4cbfddb6177295acc86ef43d656b4189cd7521c6a9cd43049c2a6570ead358d",
    "ruleset_public_sha256": "dc6d1c03a3f938fa3387e520f7c2de78239b9323219bead8130e4a14b538dc58",
    "environment_sha256": "12fceaec2df6b511a478ac0e3f5431cce89a6a0f4713b83ec5237fec3f782dbe",
    "ruleset_updated_at": "2027-01-01T09:51:55.357+07:00",
    "environment_updated_at": "2027-01-01T02:47:56Z",
    "environment_prevent_self_review": False,
    "workflow_ref": WF,
}
SHARED = frozenset({"repository_id", "owner_id", "environment_id",
                    "target_ref", "workflow_sha", "rules_sha256",
                    "ruleset_public_sha256", "environment_sha256",
                    "ruleset_updated_at", "environment_updated_at",
                    "allow_hidden_bypass_probe"})
FLAGS = frozenset({"owner_no_bypass_confirmed", "admin_bypass_disabled",
                   "source_reviewed", "read_only_scope_confirmed",
                   "no_competing_runs_confirmed", "free_budget_confirmed"})

def need(ok):
    if not ok:
        raise ValueError("read-only-diagnostic-denied")

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")

def unique(pairs):
    result={}
    for k,v in pairs:
        need(k not in result)
        result[k]=v
    return result

def positive(value):
    return type(value) is int and 0 < value <= 2**63-1

def hex_value(value,n):
    return type(value) is str and re.fullmatch("[0-9a-f]{"+str(n)+"}",value) is not None and value!="0"*n

def decode(encoded):
    need(type(encoded) is str and 0<len(encoded)<=32768)
    raw=base64.b64decode(encoded,validate=True)
    need(0<len(raw)<=16384)
    obj=json.loads(raw,object_pairs_hook=unique)
    need(type(obj) is dict and set(obj)=={"kind","setup","operator"} and obj["kind"]==KIND and canonical(obj)==raw)
    return obj,raw

def validate(s,o,now):
    need(type(s) is dict and type(o) is dict
         and set(s)==set(SCOPE)|{"workflow_sha","workflow_blob","issued_at","expires_at","operator_sha256","allow_hidden_bypass_probe"}
         and set(o)==SHARED|FLAGS|{"checked_at","evidence_sha256"}
         and all(type(s[k]) is type(w) and s[k]==w for k,w in SCOPE.items())
         and all(type(o[k]) is type(s[k]) and o[k]==s[k] for k in SHARED)
         and all(o[k] is True for k in FLAGS)
         and type(s["allow_hidden_bypass_probe"]) is bool
         and hex_value(s["workflow_sha"],40) and hex_value(s["workflow_blob"],64)
         and hex_value(s["operator_sha256"],64) and hex_value(o["evidence_sha256"],64)
         and hashlib.sha256(canonical(o)).hexdigest()==s["operator_sha256"]
         and all(positive(v) for v in (s["issued_at"],s["expires_at"],o["checked_at"],now))
         and 0<s["expires_at"]-s["issued_at"]<=900
         and s["issued_at"]<=o["checked_at"]<=now<s["expires_at"])

def decide(env,now):
    expected={"GITHUB_ACTOR_ID":"23631165","GITHUB_ACTOR":"altsun",
              "GITHUB_TRIGGERING_ACTOR":"altsun","GITHUB_REPOSITORY":REPO,
              "GITHUB_REPOSITORY_ID":"1450053763","GITHUB_REF":"refs/heads/main",
              "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ATTEMPT":"1",
              "GITHUB_JOB":"prepare","GITHUB_WORKFLOW_REF":WF,
              "GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted",
              "GITHUB_SERVER_URL":"https://github.com","GITHUB_API_URL":"https://api.github.com",
              "GITHUB_GRAPHQL_URL":"https://api.github.com/graphql"}
    need(all(type(env.get(k)) is str and env[k]==v for k,v in expected.items())
         and not env.get("SSLKEYLOGFILE"))
    run=env.get("GITHUB_RUN_ID")
    need(type(run) is str and re.fullmatch(r"[1-9][0-9]{0,18}",run) is not None and positive(int(run)))
    obj,raw=decode(env.get("LEDGER_DIAGNOSTIC_SETUP_B64"))
    s,o=obj["setup"],obj["operator"]
    validate(s,o,now)
    need(env.get("GITHUB_SHA")==env.get("GITHUB_WORKFLOW_SHA")==s["workflow_sha"])
    return {"kind":KIND,"envelope_sha256":hashlib.sha256(raw).hexdigest(),
            "run_id":int(run),"attempt":1,"job":"prepare","source":s["workflow_sha"],
            "checked_at":now,"expires_at":s["expires_at"]}
