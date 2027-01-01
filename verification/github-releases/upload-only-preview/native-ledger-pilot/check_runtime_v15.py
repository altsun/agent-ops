"""Inactive same-repo synthetic pilot request and result projection.
No HTTP client, token, actual GitHub mutation, setup, or release code.
"""
import base64
import copy
import hashlib
import itertools
import json
from pathlib import Path
import re
import threading
import concurrent.futures

REPO="altsun/agent-ops"
REPO_ID=1450053763 # public repo metadata from exact current PR #232
REF="refs/heads/mana-release-ledger-cas-pilot-20261231-01"
ENV="release-ledger-cas-pilot-20261231-01"
PILOT="ledger-cas-pilot-20261231-01"
WF=".github/workflows/release-ledger-cas-pilot.yml"
MAX_BODY=512
MAX_CALLS=2
AUTHORITY=False
OID=re.compile(r"[0-9a-f]{40}")
HEX=re.compile(r"[0-9a-f]{64}")
FIELDS={"repository","repository_id","target_ref","environment","environment_id",
        "workflow_sha","workflow_ref","run_id","attempt","owner_id","writer_id",
        "genesis","genesis_tree","rules_sha256","issued_at","expires_at"}
GUARDS=("authoritative_owner_and_environment","exact_approval_history","exact_workflow_and_job",
        "verified_genesis_signature","complete_genesis_tree","verified_runtime_writer_identity",
        "no_bypass_force_delete","exact_branch_rules","no_extra_triggers",
        "one_nonreentrant_attempt","native_token_scope_and_residual_accepted","no_cost_rate_budget")
MUTATION="""mutation LedgerPilot($input: CreateCommitOnBranchInput!) {
  createCommitOnBranch(input: $input) {
    commit { oid }
    ref { name prefix }
  }
}"""


def enc(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")
def digest(d):return hashlib.sha256(enc(d)).hexdigest()
def sha(b):return hashlib.sha256(b).hexdigest()
def positive(v):return type(v) is int and 0<v<=2**63-1
def need(ok,reason):
    if not ok:raise ValueError(reason)
def oid(v):return type(v) is str and OID.fullmatch(v) is not None and v!="0"*40
def hex64(v):return type(v) is str and HEX.fullmatch(v) is not None and v!="0"*64


def prepare(grant, context):
    """Only exact inert request envelopes. Owner/environment verification is
    an independently trusted synthetic input; no live authority is granted."""
    need(type(grant) is dict and set(grant)==FIELDS,"grant-shape")
    need(grant["repository"]==REPO and type(grant["repository_id"]) is int and grant["repository_id"]==REPO_ID
         and grant["target_ref"]==REF and grant["environment"]==ENV
         and grant["workflow_ref"]==f"{REPO}/{WF}@refs/heads/main"
         and all(positive(grant[k]) for k in ("environment_id","run_id","owner_id","writer_id","issued_at","expires_at"))
         and type(grant["attempt"]) is int and grant["attempt"]==1
         and all(oid(grant[k]) for k in ("workflow_sha","genesis","genesis_tree"))
         and hex64(grant["rules_sha256"]) and 0<grant["expires_at"]-grant["issued_at"]<=900,"grant-binding")
    need(type(context) is dict and set(context)==FIELDS|{"guards","reviews","now","rate_remaining","event","job","dispatch_ref","genesis_head","genesis_tree_only","request_budget"},"context-shape")
    need(all(type(context[k]) is type(grant[k]) and context[k]==grant[k] for k in FIELDS)
         and context["event"]=="workflow_dispatch" and context["job"]=="pilot"
         and context["dispatch_ref"]=="refs/heads/main" and context["genesis_head"]==grant["genesis"]
         and context["genesis_tree_only"] is True and type(context["request_budget"]) is int and context["request_budget"]==MAX_CALLS,
         "context-binding")
    need(type(context["guards"]) is dict and set(context["guards"])==set(GUARDS)
         and all(context["guards"][g] is True for g in GUARDS),"unverified-precondition")
    expect={"state":"approved","user_id":grant["owner_id"],"environment_id":grant["environment_id"],
            "comment":"ledger-cas-pilot-grant:"+digest(grant)}
    need(type(context["reviews"]) is list and context["reviews"]==[expect]
         and positive(context["reviews"][0]["user_id"]) and positive(context["reviews"][0]["environment_id"]),"review-binding")
    need(positive(context["now"]) and grant["issued_at"]<=context["now"]<grant["expires_at"]
         and positive(context["rate_remaining"]) and context["rate_remaining"]>=50,"time-rate")
    out=[]
    for label in ("a","b"):
        raw=enc({"pilot":PILOT,"child":label,"grant_sha256":digest(grant)})
        need(len(raw)<=MAX_BODY,"body-cap")
        name=f"pilot/child-{label}.json"
        request={"query":MUTATION,"variables":{"input":{
            "branch":{"repositoryNameWithOwner":REPO,"refName":REF},
            "expectedHeadOid":grant["genesis"],
            "message":{"headline":"synthetic ledger CAS child "+label},
            "fileChanges":{"additions":[{"path":name,"contents":base64.b64encode(raw).decode("ascii")}]}
        }}}
        out.append({"label":label,"request":request,"request_sha256":digest(request),"path":name,"sha256":sha(raw)})
    return out


def classify(grant, context, envelopes, observations, final):
    """Synthetic normalized observations only. Expected-head rejection is
    not an invented native error enum; unknown actual cause stays HOLD."""
    try:
        need(envelopes==prepare(grant,context),"envelope-drift")
        need(type(observations) is list and len(observations)==2,"pair-count")
        need(all(type(r) is dict and set(r)=={"label","request_sha256","outcome","oid","ref","explicit_expected_head_rejection","observed_at"} for r in observations),"pair-shape")
        by={r["label"]:r for r in observations}
        need(set(by)=={"a","b"} and all(by[e["label"]]["request_sha256"]==e["request_sha256"] for e in envelopes),"pair-identity")
        need(all(positive(r["observed_at"]) and context["now"]<=r["observed_at"]<grant["expires_at"] for r in observations),"pair-time")
        wins=[r for r in observations if r["outcome"]=="success"]
        losses=[r for r in observations if r["outcome"]=="expected-head-rejection"]
        need(len(wins)==len(losses)==1,"pair-outcome")
        w,l=wins[0],losses[0]
        need(oid(w["oid"]) and w["oid"]!=grant["genesis"] and w["ref"]==REF and w["explicit_expected_head_rejection"] is False
             and l["oid"] is None and l["ref"] is None and l["explicit_expected_head_rejection"] is True,"pair-cause")
        winner=next(e for e in envelopes if e["label"]==w["label"])
        need(type(final) is dict and set(final)=={"repo_id","ref","head","parents","signature_verified","signer_id","complete","added","modified","deleted","observed_at","same_rules_sha256","no_unexpected_trigger"},"final-shape")
        need(type(final["repo_id"]) is int and final["repo_id"]==REPO_ID and final["ref"]==REF and final["head"]==w["oid"]
             and final["parents"]==[grant["genesis"]] and final["signature_verified"] is True
             and positive(final["signer_id"]) and final["signer_id"]==grant["writer_id"]
             and final["complete"] is True and final["added"]=={winner["path"]:winner["sha256"]}
             and final["modified"]==final["deleted"]==[] and final["same_rules_sha256"]==grant["rules_sha256"]
             and final["no_unexpected_trigger"] is True and positive(final["observed_at"])
             and max(r["observed_at"] for r in observations)<=final["observed_at"]<grant["expires_at"],"final-binding")
        return {"result":"PASS_PREVIEW","write_authority":False,"hosted":False,"winner":w["label"]}
    except (ValueError,TypeError,KeyError,StopIteration,RecursionError):
        return {"result":"HOLD","write_authority":False,"hosted":False,"winner":None}
