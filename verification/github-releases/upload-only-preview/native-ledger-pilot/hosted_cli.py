"""Offline-prepared dormant hosted synthetic pilot CLI.
Only a separately approved registered source and exact owner activation can
run it. Default is HOLD; tests pass synthetic env and inert connections.
No release/tag/branch creation, deployment, credentials discovery or logging.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import sys
import time
import threading

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bridge as b
from check import REPO,REPO_ID,REF,ENV,WF,enc,digest,sha,need,positive,hex64
from native_adapter import strict_json

ENABLE="AGENT_OPS_LEDGER_PILOT_ENABLED"
SETUP_VAR="LEDGER_PILOT_SETUP_B64"
MANIFEST="ledger-cas-pilot-manifest.json"
OPERATOR_FIELDS={"repository_id","owner_id","environment_id","target_ref","workflow_sha",
                 "rules_sha256","environment_sha256","ruleset_public_sha256","ruleset_updated_at","environment_updated_at",
                 "allow_hidden_bypass_probe","pre_bypass_actors_empty","checked_at","evidence_sha256",
                 "admin_bypass_disabled","exact_setup_readback_confirmed","source_reviewed",
                 "native_token_scope_confirmed","no_unexpected_triggers_confirmed",
                 "single_nonreentrant_job_confirmed","free_budget_confirmed"}


def setup_from_input(encoded,now):
    need(type(encoded) is str and 0<len(encoded)<=32768,"setup-input-cap")
    raw=base64.b64decode(encoded,validate=True)
    need(0<len(raw)<=16384,"setup-bytes-cap")
    d=strict_json(raw)
    need(type(d) is dict and set(d)=={"setup","operator"} and raw==enc(d),"setup-canonical")
    s,o=d["setup"],d["operator"];b.validate_setup(s)
    need(type(o) is dict and set(o)==OPERATOR_FIELDS,"operator-shape")
    need(all(type(o[k]) is type(s[k]) and o[k]==s[k] for k in ("repository_id","owner_id","environment_id","target_ref","workflow_sha","rules_sha256","environment_sha256","ruleset_public_sha256","ruleset_updated_at","environment_updated_at","allow_hidden_bypass_probe"))
         and positive(o["checked_at"]) and positive(now) and s["issued_at"]<=o["checked_at"]<=now<s["expires_at"]
         and hex64(o["evidence_sha256"]) and digest(o)==s["operator_setup_sha256"],"operator-binding")
    need(all(o[k] is True for k in ("admin_bypass_disabled","pre_bypass_actors_empty","exact_setup_readback_confirmed","source_reviewed",
        "native_token_scope_confirmed","no_unexpected_triggers_confirmed","single_nonreentrant_job_confirmed","free_budget_confirmed")),"operator-unverified")
    # Actual independent operator settings witness is approved by the owner
    # digest comment; no claim of automatic verification of undocumented
    # environment admin-bypass field. Receipt must independently exist.
    return s,o


def parse_id(value):
    need(type(value) is str and value.isascii() and value.isdigit() and 0<len(value)<=19,"numeric-context")
    i=int(value);need(positive(i) and str(i)==value,"numeric-context");return i


def hosted_context(env,s,job):
    need(env.get(ENABLE)=="true" and not env.get("SSLKEYLOGFILE") and env.get("GITHUB_ACTIONS")=="true"
         and env.get("RUNNER_ENVIRONMENT")=="github-hosted"
         and env.get("GITHUB_SERVER_URL")=="https://github.com"
         and env.get("GITHUB_API_URL")=="https://api.github.com"
         and env.get("GITHUB_GRAPHQL_URL")=="https://api.github.com/graphql","hosted-context")
    c={"repository":env["GITHUB_REPOSITORY"],"repository_id":parse_id(env["GITHUB_REPOSITORY_ID"]),
       "workflow_sha":env["GITHUB_WORKFLOW_SHA"],"workflow_ref":env["GITHUB_WORKFLOW_REF"],
       "sha":env["GITHUB_SHA"],"ref":env["GITHUB_REF"],"event":env["GITHUB_EVENT_NAME"],
       "run_id":parse_id(env["GITHUB_RUN_ID"]),"attempt":parse_id(env["GITHUB_RUN_ATTEMPT"]),
       "job":env["GITHUB_JOB"]}
    b.verify_context(s,c,job)
    actor=parse_id(env["GITHUB_ACTOR_ID"])
    return c,actor


def actor_readback(reader,s,c,actor):
    r=reader.get("run")
    need(r.get("id")==c["run_id"] and r.get("run_attempt")==1 and r.get("actor",{}).get("id")==actor
         and (r.get("triggering_actor") is None or r["triggering_actor"].get("id")==actor)
         and (actor!=s["owner_id"] or s["allow_owner_self_review"] is True),"actual-actor")


def real_reader(token,s,c):
    return b.ReadOnlyHTTP(token,s,c["run_id"])


def real_transport(token,s,admission):
    return b.DiscoveryNativeHTTP(token,s,admission)


def held():
    return {"result":"HOLD","write_authority":False}


def safe_root(env):
    root=Path(env["RUNNER_TEMP"]).resolve(strict=True)
    need(root.is_dir(),"runner-temp")
    return root


def direct_manifest(root,downloaded=False):
    p=root/"ledger-cas-pilot-manifest"/MANIFEST if downloaded else root/MANIFEST
    need(p.resolve().is_relative_to(root) and p.parent.resolve().is_relative_to(root) and not p.is_symlink(),"manifest-path")
    return p


def raw_manifest(root,downloaded=False):
    p=direct_manifest(root,downloaded)
    need(p.is_file() and 0<p.stat().st_size<=8192,"manifest-file")
    raw=p.read_bytes();need(0<len(raw)<=8192,"manifest-bytes");return raw


def artifact_values(env):
    i=parse_id(env["ARTIFACT_ID"]);h=env["ARTIFACT_DIGEST"]
    need(hex64(h),"artifact-digest");return i,h


class LocalOneUse:
    """Same-runner O_EXCL marker only; GitHub attempt1 + single exact job
    observation + genesis and explicit one-pilot owner scope also required.
    Not durable across runner replacement, no claim of global CAS.
    """
    def __init__(self,root,run_id,job_id):
        need(positive(run_id) and positive(job_id),"claim-id")
        self.file=root/f"ledger-cas-pilot-consumed-{run_id}-{job_id}.json"
    def __call__(self,claim):
        try:
            with self.file.open("xb") as f:
                f.write(enc({"claim_sha256":digest(claim)}))
                f.flush();os.fsync(f.fileno())
            return {**claim,"newly_consumed":True}
        except (FileExistsError,OSError,ValueError):
            return {**claim,"newly_consumed":False}


class InvocationClock:
    """One sticky invocation clock from initial setup observation across
    readback, admission, claim and both concurrent mutations. Never reset.
    """
    def __init__(self,clock):
        self.clock=clock;self.last=None;self.issued=None;self.expiry=None
        self.failed=False;self.lock=threading.Lock()
    def tick(self):
        with self.lock:
            try:
                now=self.clock()
                need(not self.failed and positive(now)
                     and (self.last is None or self.last<=now)
                     and (self.issued is None or self.issued<=now<self.expiry),"invocation-clock")
                self.last=now;return now
            except (ValueError,TypeError,KeyError,OSError,StopIteration):
                self.failed=True;raise ValueError("invocation-clock") from None
    def arm(self,s):
        need(self.last is not None and s["issued_at"]<=self.last<s["expires_at"],"invocation-window")
        self.issued=s["issued_at"];self.expiry=s["expires_at"]


def run(phase,env,reader_factory=real_reader,transport_factory=real_transport,clock=None):
    """No token read if not enabled; no external token lookup or actual action
    unless the separately registered reviewed source receives exact setup.
    """
    if env.get(ENABLE)!="true":return held()
    clock=(lambda:time.time_ns()//1_000_000_000) if clock is None else clock
    temporal=InvocationClock(clock)
    try:
        now=temporal.tick();s,o=setup_from_input(env[SETUP_VAR],now);temporal.arm(s)
        c,actor=hosted_context(env,s,"prepare" if phase in ("prepare","receipt") else "pilot")
        root=safe_root(env)
        if phase=="receipt":
            raw=raw_manifest(root);artifact_id,artifact_sha=artifact_values(env)
            need(sha(raw)==artifact_sha,"receipt-artifact")
            manifest=strict_json(raw)
            need(manifest.get("setup")==s and manifest.get("run_id")==c["run_id"] and manifest.get("attempt")==1,"receipt-manifest")
            temporal.tick()
            # Digest only, no arbitrary approval text. No token read.
            return {"result":"OWNER_REVIEW_REQUIRED","write_authority":False,"manifest_sha256":sha(raw),
                    "artifact_id":artifact_id,"artifact_sha256":artifact_sha,
                    "approval_comment":"ledger-cas-pilot-grant:"+b.approval_digest(raw,artifact_id,artifact_sha,c["run_id"])}
        need(phase in ("prepare","pilot"),"phase")
        # This is the one permitted ephemeral hosted job token, passed only
        # to the fixed read/GraphQL transports. Never print or persist it.
        token=env["GITHUB_TOKEN"]
        reader=reader_factory(token,s,c);actor_readback(reader,s,c,actor)
        observed=temporal.tick()
        if phase=="prepare":
            raw=b.prepare_manifest(reader,s,c,observed)
            temporal.tick()
            p=direct_manifest(root)
            with p.open("xb") as f:f.write(raw)
            return {"result":"PREPARED_READ_ONLY","write_authority":False,"manifest_sha256":sha(raw)}
        raw=raw_manifest(root,True);artifact_id,artifact_sha=artifact_values(env)
        # Exact typed operator attestation is bound by manifest and actual
        # owner digest approval in admit. No fabricated provider setting.
        operator={"operator_no_bypass_confirmed":o["admin_bypass_disabled"] and o["pre_bypass_actors_empty"] and o["exact_setup_readback_confirmed"],
                  "exact_registered_source_reviewed":o["source_reviewed"],
                  "native_job_token_scope_confirmed":o["native_token_scope_confirmed"],
                  "no_unexpected_triggers_confirmed":o["no_unexpected_triggers_confirmed"],
                  "single_nonreentrant_job_confirmed":o["single_nonreentrant_job_confirmed"],
                  "free_budget_confirmed":o["free_budget_confirmed"],
                  "operator_setup_digest_authenticated":digest(o)==s["operator_setup_sha256"]}
        admission=b.admit(reader,s,c,raw,artifact_id,artifact_sha,operator,temporal.tick(),started_at=now,finish_clock=temporal.tick)
        # Fresh actor/run and genesis immediately before native pair.
        actor_readback(reader,s,c,actor)
        need(b.current_ref(reader)==s["genesis"],"prewrite-genesis")
        temporal.tick()
        transport=transport_factory(token,s,admission)
        gate=LocalOneUse(root,c["run_id"],admission["pilot_job_id"])
        # Official docs do not expose a guaranteed conflict error schema.
        # Actual signed winner and sanitized error observation can be learned,
        # but unknown native causal proof remains HOLD, never fabricated.
        result=b.execute_discovery(reader,s,admission,transport,gate,lambda e,raw:{},temporal.tick)
        return {**result,"pair_executor_invoked":True,"write_authority":False}
    except (ValueError,KeyError,TypeError,OSError,RecursionError,UnicodeError):
        return held()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("prepare","receipt","pilot"))
    args=parser.parse_args()
    result=run(args.phase,os.environ)
    print(json.dumps(result,sort_keys=True))
    return 0 if result["result"] in ("PREPARED_READ_ONLY","OWNER_REVIEW_REQUIRED","DISCOVERY_WITNESS_PREVIEW") else 2


if __name__=="__main__":sys.exit(main())
