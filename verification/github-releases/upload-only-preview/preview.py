"""Disconnected upload-only release preview. No API, token, or publisher calls."""
import hashlib
import json
import re
from pathlib import Path
import sys

# Reuse the exact existing release metadata/asset decision only, not its executor.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from release_publication import plan_publication, PublicationError  # noqa: E402

REPO = "altsun/agent-ops"
ENVIRONMENT = "release-assets"
OID = re.compile(r"[0-9a-f]{40}")
HEX = re.compile(r"[0-9a-f]{64}")
TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")
GUARDS = frozenset((
    "exact_ci", "signed_tag_provenance_tsa", "artifact_manifest_verified",
    "approval_verified", "environment_verified", "permission_no_extra_cost_verified",
    "residual_risk_accepted", "no_observed_conflicting_writer",
    "complete_fresh_readback", "artifact_run_attempt_verified",
))

def need(ok, reason):
    if not ok:
        raise ValueError(reason)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def unique(items):
    out = {}
    for k, v in items:
        need(k not in out, "duplicate-plan-field")
        out[k] = v
    return out

def invalid_constant(_):
    raise ValueError("invalid-plan-constant")

def integer(value):
    return type(value) is int and 0 < value <= 2**63-1

def hold(reason):
    return {"action": "HOLD", "reason": reason, "upload": None, "publish": False, "write_authority": False}

def validate_plan(plan_raw, assets):
    need(type(plan_raw) is bytes and 0 < len(plan_raw) <= 65536, "plan-bytes")
    plan = json.loads(plan_raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid_constant)
    need(type(plan) is dict and set(plan) == {"schema_version", "repository", "tag", "commit", "tag_object", "name", "body", "assets"}
         and type(plan["schema_version"]) is int and plan["schema_version"] == 1 and plan["repository"] == REPO
         and type(plan["tag"]) is str and TAG.fullmatch(plan["tag"])
         and all(type(plan[k]) is str and OID.fullmatch(plan[k]) and plan[k] != "0"*40 for k in ("commit","tag_object"))
         and type(plan["name"]) is str and 0 < len(plan["name"]) <= 256
         and type(plan["body"]) is str and 0 < len(plan["body"]) <= 32000, "plan-identity")
    version = plan["tag"][1:]
    archive = "agent-ops-"+version+".tar.gz"
    expected = {archive, "agent-ops-"+version+".manifest.json", archive+".sha256"}
    need(type(assets) is dict and set(assets) == expected, "local-asset-set")
    need(type(plan["assets"]) is list and len(plan["assets"]) == 3, "plan-asset-set")
    names=set();total=0
    for row in plan["assets"]:
        need(type(row) is dict and set(row) == {"name","size","sha256"} and type(row["name"]) is str
             and row["name"] in expected and row["name"] not in names
             and integer(row["size"]) and row["size"] <= 64*1024*1024
             and type(row["sha256"]) is str and HEX.fullmatch(row["sha256"]), "plan-asset-row")
        name=row["name"];raw=assets[name];names.add(name)
        need(type(raw) is bytes and len(raw)==row["size"] and sha(raw)==row["sha256"], "local-asset-bytes")
        total+=len(raw)
    need(names==expected and total<=64*1024*1024,"asset-cap")
    return plan

def preview_next(plan_raw, assets, approval, observed):
    """Returns a decision preview, never upload/publish authority.

    Approval and observations are synthetic trust inputs. A future hosted
    caller must establish them independently, not construct them from a PR.
    """
    try:
        plan=validate_plan(plan_raw,assets)
        keys={"repository","tag","commit","tag_object","draft_id","plan_sha256",
              "run_id","run_attempt","artifact_id","artifact_sha256","environment"}
        need(type(approval) is dict and set(approval)==keys,"approval-shape")
        need(all(approval[k]==plan[k] for k in ("repository","tag","commit","tag_object"))
             and approval["plan_sha256"]==sha(plan_raw) and approval["environment"]==ENVIRONMENT
             and all(integer(approval[k]) for k in ("draft_id","run_id","run_attempt","artifact_id"))
             and approval["run_attempt"] == 1
             and type(approval["artifact_sha256"]) is str and HEX.fullmatch(approval["artifact_sha256"]),
             "approval-binding")
        need(type(observed) is dict and set(observed)==keys|{"guards","draft","prior_uncertain"},"observation-shape")
        need(all(type(observed[k]) is type(approval[k]) and observed[k]==approval[k] for k in keys),
             "observation-binding")
        guards=observed["guards"]
        need(type(guards) is dict and set(guards)==GUARDS and all(guards[k] is True for k in GUARDS),"guard-unverified")
        # Never retry the same run after error or ambiguous network result.
        need(observed["prior_uncertain"] is False,"prior-write-uncertain")
        draft=observed["draft"]
        need(type(draft) is dict and integer(draft.get("id")) and draft["id"]==approval["draft_id"]
             and draft.get("draft") is True and draft.get("immutable") is False,"not-exact-mutable-draft")
        # Unmodified existing pure planner: exact tag/commit echo/body/name,
        # uploaded-state digest/size and no extra/clobbered assets required.
        decision=plan_publication(draft,plan)
        need(decision["action"]=="resume", "canonical-"+decision.get("reason","not-resumable"))
        missing=decision["upload"]
        if not missing:
            return {"action":"COMPLETE_PREVIEW","reason":"exact-draft-assets","upload":None,
                    "publish":False,"write_authority":False}
        return {"action":"UPLOAD_ONE_PREVIEW","reason":"exact-missing-asset","upload":missing[0],
                "publish":False,"write_authority":False}
    except (ValueError,TypeError,KeyError,UnicodeError,RecursionError,PublicationError) as exc:
        # Fixed reason strings only; parser errors may contain untrusted text.
        reason=str(exc)
        allowed = {
            "plan-bytes", "duplicate-plan-field", "invalid-plan-constant", "plan-identity",
            "local-asset-set", "plan-asset-set", "plan-asset-row", "local-asset-bytes", "asset-cap",
            "approval-shape", "approval-binding", "observation-shape", "observation-binding",
            "guard-unverified", "prior-write-uncertain", "not-exact-mutable-draft",
            "canonical-tag_mismatch", "canonical-target_mismatch", "canonical-name_mismatch",
            "canonical-body_mismatch", "canonical-prerelease_mismatch",
            "canonical-invalid_remote_release", "canonical-unexpected_asset", "canonical-asset_mismatch",
            "canonical-published_asset_missing", "canonical-not-resumable",
        }
        if reason not in allowed:
            reason="invalid-input"
        return hold(reason)

def reconcile(plan_raw, assets, approval, before, after, outcome):
    """Observe one inert attempt; never return another upload instruction."""
    first=preview_next(plan_raw,assets,approval,before)
    if first["action"]!="UPLOAD_ONE_PREVIEW":
        return hold("before-not-uploadable")
    # Even if asset now appears, ambiguous network result may have side
    # effects; no further same-run write. Fresh approval is a separate run.
    if outcome!="success":
        return hold("attempt-uncertain-or-failed")
    current=preview_next(plan_raw,assets,approval,after)
    if current["action"]=="HOLD":
        return hold("readback-hold")
    old={row["name"]:row for row in before["draft"]["assets"]}
    new={row["name"]:row for row in after["draft"]["assets"]}
    # Stable exact old asset metadata and exactly one added asset name.
    if set(new)-set(old)!={first["upload"]} or any(new.get(k)!=v for k,v in old.items()):
        return hold("readback-delta")
    return {"action":"EXACT_READBACK_PREVIEW","reason":"one-exact-asset-observed",
            "upload":None,"publish":False,"write_authority":False}
