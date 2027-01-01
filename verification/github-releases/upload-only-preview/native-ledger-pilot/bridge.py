"""Dormant same-repo authority/readback bridge for synthetic discovery only.
No real authority or job registration. CLI never obtains a token or contacts
GitHub. The native read and mutation transports are tested with inert clients.
"""
import base64
import concurrent.futures
import copy
from datetime import datetime, timedelta
import http.client
import json
import re
from pathlib import Path
import ssl
import sys
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check import REPO,REPO_ID,REF,ENV,WF,PILOT,MUTATION,enc,digest,sha,need,positive,oid,hex64
from native_adapter import ExactNativeHTTP,normalize,strict_json,explicit_tls

HOST="api.github.com"
PREFIX="/repos/"+REPO
READ_LIMIT=262144
READ_CALLS=32
DISCOVERY=False
PREPARE="prepare"
JOB="pilot"
ARTIFACT="ledger-cas-pilot-manifest.json"
SIGNATURE_QUERY="""query CommitSignature($oid: GitObjectID!) {
  repository(owner: "altsun", name: "agent-ops") {
    databaseId
    object(oid: $oid) {
      ... on Commit {
        oid signature { isValid state signer { databaseId } }
        author { user { databaseId } } committer { user { databaseId } }
      }
    }
  }
}"""
SETUP_KEYS={"repository","repository_id","owner_id","environment_id","target_ref","environment","workflow_sha",
            "workflow_blob","workflow_ref","genesis","genesis_tree","genesis_blob","rule_id","rules_sha256",
            "environment_sha256","operator_setup_sha256","issued_at","expires_at",
            "ruleset_public_sha256","ruleset_updated_at","environment_updated_at","allow_hidden_bypass_probe",
            "exact_two_synthetic_writes_accepted","signer_discovery_accepted","error_discovery_accepted","allow_owner_self_review"}
CONTEXT_KEYS={"repository","repository_id","workflow_sha","workflow_ref","sha","ref","event","run_id","attempt","job"}
GUARDS={"operator_no_bypass_confirmed","exact_registered_source_reviewed","native_job_token_scope_confirmed",
        "no_unexpected_triggers_confirmed","single_nonreentrant_job_confirmed","free_budget_confirmed",
        "operator_setup_digest_authenticated"}


def valid_provider_timestamp(value):
    """Bounded RFC3339 provider metadata, never normalize retained bytes.

    Require known offset, 1-9 fractional digits when present, actual civil
    calendar/clock, and representable UTC instant. Leap seconds and unknown
    -00:00 offset fail closed. Exact raw-digest/equality bindings elsewhere
    intentionally also reject equivalent but differently encoded instants.
    Protocol epoch/approval time checks remain separate.
    """
    if type(value) is not str or not 20<=len(value)<=35:return False
    m=re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2})",value)
    if m is None:return False
    zone=m.group(8)
    try:
        civil=datetime(*(int(x) for x in m.groups()[:6]))
        if zone=="Z":return True
        hours,minutes=int(zone[1:3]),int(zone[4:6])
        if hours>23 or minutes>59 or zone=="-00:00":return False
        # Validate only the UTC second range; fraction remains exact raw
        # text and never enters Python's microsecond-limited arithmetic.
        delta=timedelta(hours=hours,minutes=minutes)
        civil-delta if zone[0]=="+" else civil+delta
        return True
    except (ValueError,OverflowError):return False


def validate_setup(s):
    need(type(s) is dict and set(s)==SETUP_KEYS,"setup-shape")
    need(s["repository"]==REPO and type(s["repository_id"]) is int and s["repository_id"]==REPO_ID
         and s["target_ref"]==REF and s["environment"]==ENV and s["workflow_ref"]==f"{REPO}/{WF}@refs/heads/main"
         and all(positive(s[k]) for k in ("owner_id","environment_id","rule_id","issued_at","expires_at"))
         and 0<s["expires_at"]-s["issued_at"]<=900
         and all(oid(s[k]) for k in ("workflow_sha","genesis","genesis_tree","genesis_blob"))
         and all(hex64(s[k]) for k in ("workflow_blob","rules_sha256","environment_sha256","operator_setup_sha256","ruleset_public_sha256"))
         and all(valid_provider_timestamp(s[k]) for k in ("ruleset_updated_at","environment_updated_at"))
         and type(s["allow_hidden_bypass_probe"]) is bool
         and type(s["allow_owner_self_review"]) is bool
         and all(s[k] is True for k in ("exact_two_synthetic_writes_accepted","signer_discovery_accepted","error_discovery_accepted")),
         "setup-binding")


def verify_context(s,c,job):
    need(type(c) is dict and set(c)==CONTEXT_KEYS and c["repository"]==REPO
         and type(c["repository_id"]) is int and c["repository_id"]==REPO_ID
         and c["workflow_sha"]==c["sha"]==s["workflow_sha"] and c["workflow_ref"]==s["workflow_ref"]
         and c["ref"]=="refs/heads/main" and c["event"]=="workflow_dispatch"
         and positive(c["run_id"]) and type(c["attempt"]) is int and c["attempt"]==1 and c["job"]==job,
         "job-context")


class ReadOnlyHTTP:
    """Bounded canonical REST GET + one fixed GraphQL query. No token lookup,
    URLs, redirects, retries, arbitrary query, release or real data paths."""
    def __init__(self,token,setup,run_id,connection_factory=None,monotonic=None):
        validate_setup(setup);need(positive(run_id),"read-run")
        need(type(token) is str and 0<len(token)<=4096 and all(33<=ord(c)<=126 for c in token),"token-shape")
        self._tls=explicit_tls()
        self.s=copy.deepcopy(setup);self.run_id=run_id;self._token=token;self.calls=0
        self._factory=http.client.HTTPSConnection if connection_factory is None else connection_factory
        self._clock=time.monotonic if monotonic is None else monotonic
    def get(self,key,value=None):
        runner=f"{PREFIX}/actions/runs/{self.run_id}"
        fixed={"repo":PREFIX,"run":runner+"/attempts/1","jobs":runner+"/attempts/1/jobs?per_page=10&page=1",
               "approvals":runner+"/approvals","environment":f"{PREFIX}/environments/{ENV}",
               "environment_branches":f"{PREFIX}/environments/{ENV}/deployment-branch-policies?per_page=10&page=1",
               "rules":f"{PREFIX}/rules/branches/{REF.removeprefix('refs/heads/')}?per_page=20&page=1",
               "ruleset":f"{PREFIX}/rulesets/{self.s['rule_id']}",
               "ref":f"{PREFIX}/git/ref/heads/{REF.removeprefix('refs/heads/')}",
               "workflow_source":f"{PREFIX}/contents/{WF}?ref={self.s['workflow_sha']}",
               "target_runs":f"{PREFIX}/actions/runs?branch={REF.removeprefix('refs/heads/')}&per_page=10&page=1"}
        if key in fixed:
            need(value is None,"fixed-read-value");return self._read("GET",fixed[key],None)
        if key=="artifact":
            need(positive(value),"artifact-id");return self._read("GET",f"{PREFIX}/actions/artifacts/{value}",None)
        if key in ("commit","tree","blob"):
            need(oid(value),"git-object-id")
            kind={"commit":"commits","tree":"trees","blob":"blobs"}[key]
            suffix="?recursive=1" if key=="tree" else ""
            return self._read("GET",f"{PREFIX}/git/{kind}/{value}{suffix}",None)
        if key=="signature":
            need(oid(value),"signature-id")
            return self._read("POST","/graphql",enc({"query":SIGNATURE_QUERY,"variables":{"oid":value}}))
        raise ValueError("unknown-read")
    def _read(self,method,path,body):
        need(self.calls<READ_CALLS,"read-cap");self.calls+=1
        conn=None;deadline=self._clock()+12
        try:
            conn=self._factory(HOST,443,timeout=12,context=self._tls)
            conn.request(method,path,body=body,headers={"Authorization":"Bearer "+self._token,
                "Accept":"application/vnd.github+json","Content-Type":"application/json",
                "X-GitHub-Api-Version":"2026-03-10","User-Agent":"agent-ops-synthetic-ledger-pilot-read"})
            res=conn.getresponse()
            need(type(res.status) is int and res.status==200 and res.getheader("Retry-After") is None
                 and res.getheader("Link") is None,"read-status-or-pagination")
            rate=res.getheader("X-RateLimit-Remaining")
            need(type(rate) is str and rate.isascii() and rate.isdigit() and len(rate)<=10 and int(rate)>=50,"read-rate")
            size=res.getheader("Content-Length")
            need(size is None or (type(size) is str and size.isascii() and size.isdigit() and len(size)<=10 and int(size)<=READ_LIMIT),"read-size")
            data=bytearray()
            while True:
                remaining=deadline-self._clock();need(remaining>0,"read-deadline")
                if conn.sock is not None:conn.sock.settimeout(min(12,remaining))
                part=res.read1(min(8192,READ_LIMIT+1-len(data)))
                need(type(part) is bytes,"read-shape")
                if not part:break
                data.extend(part);need(len(data)<=READ_LIMIT,"read-size")
            need(self._clock()<deadline and (size is None or len(data)==int(size)),"read-truncated")
            return strict_json(bytes(data))
        except (ValueError,TypeError,KeyError,OSError,http.client.HTTPException,ssl.SSLError,UnicodeError,RecursionError):
            raise ValueError("provider-read-unverified") from None
        finally:
            if conn is not None:conn.close()


def strict_blob(d,expected):
    need(type(d) is dict and d.get("sha")==expected and d.get("encoding")=="base64"
         and type(d.get("content")) is str and positive(d.get("size")) and d["size"]<=READ_LIMIT,"blob-shape")
    # GitHub may line-wrap base64; permit exactly line separators, no other whitespace.
    raw=base64.b64decode(d["content"].replace("\r","").replace("\n",""),validate=True)
    need(len(raw)==d["size"],"blob-size");return raw


def signature(reader,commit):
    q=reader.get("signature",commit)
    need(type(q) is dict and not q.get("errors"),"signature-query")
    repo=q["data"]["repository"];obj=repo["object"];sig=obj["signature"]
    need(type(repo["databaseId"]) is int and repo["databaseId"]==REPO_ID and obj["oid"]==commit,"signature-binding")
    # Signer may be null even if state VALID; preserve unknown and HOLD overall.
    signer=sig.get("signer") if type(sig) is dict else None
    sid=signer.get("databaseId") if type(signer) is dict else None
    def actor(k):
        u=(obj.get(k) or {}).get("user");v=u.get("databaseId") if type(u) is dict else None
        return v if positive(v) else None
    return {"valid":type(sig) is dict and sig.get("isValid") is True and sig.get("state")=="VALID",
            "signer_id":sid if positive(sid) else None,"author_id":actor("author"),"committer_id":actor("committer")}


def tree(reader,sha_value,expected):
    t=reader.get("tree",sha_value)
    need(type(t) is dict and t.get("sha")==sha_value and t.get("truncated") is False and type(t.get("tree")) is list,"tree-identity")
    rows=t["tree"];need(len(rows)==len({r.get("path") for r in rows}) and len(rows)<=4,"tree-bound")
    files={};dirs=[]
    for r in rows:
        if r.get("type")=="tree":
            need(r.get("path")=="pilot" and r.get("mode")=="040000" and oid(r.get("sha")),"tree-dir");dirs.append(r["path"])
        else:
            need(r.get("type")=="blob" and r.get("mode")=="100644" and oid(r.get("sha")),"tree-file")
            files[r["path"]]=r["sha"]
    need(set(files)==set(expected) and dirs==["pilot"],"tree-paths")
    return files


def current_ref(reader):
    r=reader.get("ref");obj=r["object"]
    need(r.get("ref")==REF and obj.get("type")=="commit" and oid(obj.get("sha")),"ref-identity")
    return obj["sha"]


def read_rules(reader,s):
    # GitHub documents bypass_actors may be withheld unless the caller has
    # ruleset write access. Never turn a missing field into observed [].
    rules=reader.get("rules")
    required={"deletion","non_fast_forward","required_linear_history","required_signatures"}
    need(type(rules) is list and len(rules)==4 and {r.get("type") for r in rules}==required
         and all(r.get("ruleset_id")==s["rule_id"] and r.get("ruleset_source")==REPO
                 and r.get("ruleset_source_type")=="Repository" and r.get("parameters") in (None,{}) for r in rules),"active-rules")
    rule=reader.get("ruleset");rr=rule.get("rules")
    need(rule.get("id")==s["rule_id"] and rule.get("source")==REPO and rule.get("source_type")=="Repository"
         and rule.get("target")=="branch" and rule.get("enforcement")=="active"
         and rule.get("conditions")=={"ref_name":{"include":[REF],"exclude":[]}}
         and type(rr) is list and len(rr)==4 and {r.get("type") for r in rr}==required
         and all(r.get("parameters") in (None,{}) for r in rr)
         and type(rule.get("name")) is str and 0<len(rule["name"])<=80
         and valid_provider_timestamp(rule.get("created_at")) and valid_provider_timestamp(rule.get("updated_at"))
         and rule["updated_at"]==s["ruleset_updated_at"],"ruleset-observable")
    public={k:rule[k] for k in ("id","name","source","source_type","target","enforcement","conditions","created_at","updated_at")}
    public["types"]=sorted(required)
    need(digest(public)==s["ruleset_public_sha256"],"ruleset-public-drift")
    expected={"ruleset_id":rule["id"],"ref":REF,"types":sorted(required),"bypass":[]}
    need(digest(expected)==s["rules_sha256"],"rules-owner-expected")
    if "bypass_actors" in rule:
        need(rule["bypass_actors"]==[],"ruleset-bypass-present")
        visibility="job-observed-empty"
    else:
        need(s["allow_hidden_bypass_probe"] is True,"ruleset-bypass-hidden")
        visibility="owner-attested-not-job-visible"
    return {"ruleset_public_sha256":digest(public),"ruleset_updated_at":rule["updated_at"],
            "bypass_visibility":visibility}


def read_environment(reader,s):
    e=reader.get("environment")
    if "can_admins_bypass" in e:
        need(e["can_admins_bypass"] is False,"environment-admin-bypass")
        visibility="job-observed-disabled"
    else:
        need(s["allow_hidden_bypass_probe"] is True,"environment-admin-bypass-hidden")
        visibility="owner-attested-not-job-visible"
    need(valid_provider_timestamp(e.get("updated_at")) and e["updated_at"]==s["environment_updated_at"],"environment-timestamp")
    need(e.get("id")==s["environment_id"] and e.get("name")==ENV
         and e.get("deployment_branch_policy")=={"protected_branches":False,"custom_branch_policies":True},"environment-policy")
    pr=e.get("protection_rules")
    need(type(pr) is list and len(pr)==2 and {x.get("type") for x in pr}=={"required_reviewers","branch_policy"},"environment-rules")
    rr=next(x for x in pr if x["type"]=="required_reviewers")
    reviewers=rr.get("reviewers")
    # Exact configured mode. Same-owner self-review is only an explicit
    # synthetic-scope owner choice, not independent two-person approval.
    need(type(rr.get("prevent_self_review")) is bool and rr["prevent_self_review"] is (not s["allow_owner_self_review"]) and type(reviewers) is list and len(reviewers)==1
         and reviewers[0].get("type")=="User" and reviewers[0]["reviewer"].get("id")==s["owner_id"],"owner-reviewer")
    policies=reader.get("environment_branches")
    need(policies.get("total_count")==1 and len(policies.get("branch_policies",[]))==1
         and policies["branch_policies"][0].get("name")=="main" and policies["branch_policies"][0].get("type")=="branch","environment-branch")
    proof={"id":e["id"],"name":ENV,"owner":s["owner_id"],"prevent_self_review":not s["allow_owner_self_review"],"source_branch":"main"}
    # Admin-bypass UI setting not documented in GET response; separately
    # authenticated exact operator attestation and fresh readback mandatory.
    need(digest(proof)==s["environment_sha256"],"environment-drift")
    return {"environment_sha256":digest(proof),"environment_updated_at":e["updated_at"],"admin_bypass_visibility":visibility}


def run_jobs(reader,s,c,phase):
    r=reader.get("run")
    need(r.get("id")==c["run_id"] and r.get("run_attempt")==1 and r.get("event")=="workflow_dispatch"
         and r.get("head_sha")==s["workflow_sha"] and r.get("head_branch")=="main"
         and r.get("path")==WF and r.get("repository",{}).get("id")==REPO_ID
         and r.get("head_repository",{}).get("id")==REPO_ID
         and positive(r.get("actor",{}).get("id")) and (r["actor"]["id"]!=s["owner_id"] or s["allow_owner_self_review"] is True),"run-identity")
    rj=reader.get("jobs");jobs=rj.get("jobs")
    need(type(jobs) is list and 1<=len(jobs)<=2 and rj.get("total_count")==len(jobs)
         and len({j.get("name") for j in jobs})==len(jobs)
         and all(j.get("name") in (PREPARE,JOB) and positive(j.get("id")) and j.get("run_id")==c["run_id"]
                 and j.get("head_sha")==s["workflow_sha"] for j in jobs),"jobs-bound")
    by={j["name"]:j for j in jobs};prep=by[PREPARE]
    if phase=="prepare":
        need(prep.get("status")=="in_progress" and (JOB not in by or by[JOB].get("status") in ("queued","waiting","pending")),"prepare-job")
        return {"prepare_id":prep["id"],"pilot_id":None}
    need(set(by)=={PREPARE,JOB} and prep.get("status")=="completed" and prep.get("conclusion")=="success"
         and by[JOB].get("status")=="in_progress" and prep["id"]!=by[JOB]["id"],"pilot-job")
    return {"prepare_id":prep["id"],"pilot_id":by[JOB]["id"]}


def shared_snapshot(reader,s,c,phase):
    repo=reader.get("repo")
    need(repo.get("id")==REPO_ID and repo.get("full_name")==REPO and repo.get("private") is False
         and repo.get("archived") is False and repo.get("fork") is False and repo.get("owner",{}).get("id")==s["owner_id"],"repo-identity")
    jobs=run_jobs(reader,s,c,phase)
    protection={"rules":read_rules(reader,s),"environment":read_environment(reader,s)}
    need(current_ref(reader)==s["genesis"],"genesis-head")
    genesis=reader.get("commit",s["genesis"])
    need(genesis.get("sha")==s["genesis"] and genesis.get("tree",{}).get("sha")==s["genesis_tree"]
         and genesis.get("parents")==[],"genesis-identity")
    gs=signature(reader,s["genesis"]);ws=signature(reader,s["workflow_sha"])
    need(gs["valid"] is True and positive(gs["signer_id"]) and ws["valid"] is True and positive(ws["signer_id"]),"signed-source-genesis")
    files=tree(reader,s["genesis_tree"],{"pilot/genesis.json"})
    need(files["pilot/genesis.json"]==s["genesis_blob"],"genesis-blob")
    raw=strict_blob(reader.get("blob",s["genesis_blob"]),s["genesis_blob"])
    need(raw==enc({"pilot":PILOT,"genesis":True}),"genesis-marker")
    wf=reader.get("workflow_source")
    # contents API gives blob SHA; require exact signed source commit and
    # independently designated reviewed workflow byte SHA-256.
    need(type(wf) is dict and wf.get("path")==WF and oid(wf.get("sha")),"workflow-path")
    need(sha(strict_blob(wf,wf["sha"]))==s["workflow_blob"],"workflow-source")
    return {**jobs,"protection":protection}


def prepare_manifest(reader,s,c,now):
    validate_setup(s);verify_context(s,c,PREPARE)
    need(positive(now) and s["issued_at"]<=now<s["expires_at"],"prepare-time")
    jobs=shared_snapshot(reader,s,c,"prepare")
    # No future waiting job ID or artifact digest in its own bytes.
    return enc({"schema":1,"setup":s,"run_id":c["run_id"],"attempt":1,"prepare_id":jobs["prepare_id"],
                "pilot_name":JOB,"prepared_at":now,"protection":jobs["protection"]})


def approval_digest(raw,artifact_id,digest_value,run_id):
    return digest({"manifest_sha256":sha(raw),"artifact_id":artifact_id,"artifact_sha256":digest_value,
                   "run_id":run_id,"attempt":1,"pilot_name":JOB})


def verify_approval(reviews,s,approval):
    need(type(reviews) is list and len(reviews)==1,"approval-history")
    r=reviews[0];envs=r.get("environments")
    need(r.get("state")=="approved" and r.get("comment")=="ledger-cas-pilot-grant:"+approval
         and positive(r.get("user",{}).get("id")) and r["user"]["id"]==s["owner_id"]
         and type(envs) is list and len(envs)==1 and positive(envs[0].get("id"))
         and envs[0]["id"]==s["environment_id"] and envs[0].get("name")==ENV,"owner-approval")


def admit(reader,s,c,raw,artifact_id,artifact_sha,operator,now,started_at=None,finish_clock=None):
    validate_setup(s);verify_context(s,c,JOB)
    need(type(raw) is bytes and 0<len(raw)<=8192 and sha(raw)==artifact_sha and positive(artifact_id),"artifact-bytes")
    m=strict_json(raw);need(raw==enc(m) and set(m)=={"schema","setup","run_id","attempt","prepare_id","pilot_name","prepared_at","protection"}
         and type(m["schema"]) is int and m["schema"]==1 and m["setup"]==s and m["run_id"]==c["run_id"]
         and type(m["attempt"]) is int and m["attempt"]==1 and m["pilot_name"]==JOB
         and positive(m["prepare_id"]) and positive(m["prepared_at"]) and positive(now)
         and s["issued_at"]<=m["prepared_at"]<=now<s["expires_at"],"manifest-binding")
    started_at=now if started_at is None else started_at
    need(positive(started_at) and m["prepared_at"]<=started_at<=now,"invocation-time")
    need(type(operator) is dict and set(operator)==GUARDS and all(operator[k] is True for k in GUARDS),"operator-unverified")
    a=reader.get("artifact",artifact_id)
    need(a.get("id")==artifact_id and a.get("name")==ARTIFACT and a.get("expired") is False
         and a.get("digest")=="sha256:"+artifact_sha and a.get("size_in_bytes")==len(raw)
         and a.get("workflow_run",{}).get("id")==c["run_id"] and a["workflow_run"].get("head_sha")==s["workflow_sha"]
         and a["workflow_run"].get("repository_id")==REPO_ID and a["workflow_run"].get("head_repository_id")==REPO_ID,"artifact-observation")
    jobs=shared_snapshot(reader,s,c,"pilot")
    need(jobs["prepare_id"]==m["prepare_id"] and jobs["protection"]==m["protection"],"prepare-id-or-protection-drift")
    approval=approval_digest(raw,artifact_id,artifact_sha,c["run_id"])
    verify_approval(reader.get("approvals"),s,approval)
    admitted_at=now if finish_clock is None else finish_clock()
    need(positive(admitted_at) and now<=admitted_at<s["expires_at"],"admission-finish")
    # Synthetic discovery only: no pre-known signer/error condition.
    exact={"grant_sha256":approval,"setup_sha256":digest(s),"run_id":c["run_id"],"attempt":1,"pilot_job_id":jobs["pilot_id"],
            "artifact_id":artifact_id,"manifest_sha256":sha(raw),"issued_at":s["issued_at"],
            "prepared_at":m["prepared_at"],"invocation_started_at":started_at,"admitted_at":admitted_at,"expires_at":s["expires_at"],
            "genesis":s["genesis"],"target_ref":REF,"discovery_only":True,"protection":jobs["protection"]}
    # Approval comment cannot bind a future observation time; authenticated
    # admission readback binds it separately and is consumed with both requests.
    return {**exact,"admission_sha256":digest(exact)}


def valid_protection(protection,expected,require_hidden=False):
    if type(protection) is not dict or set(protection)!={"rules","environment"}:
        return False
    rules,env=protection["rules"],protection["environment"]
    if type(rules) is not dict or type(env) is not dict:
        return False
    if set(rules)!={"ruleset_public_sha256","ruleset_updated_at","bypass_visibility"} or set(env)!={"environment_sha256","environment_updated_at","admin_bypass_visibility"}:
        return False
    if not (hex64(rules["ruleset_public_sha256"]) and valid_provider_timestamp(rules["ruleset_updated_at"])
        and hex64(env["environment_sha256"]) and valid_provider_timestamp(env["environment_updated_at"])):
        return False
    if not (all(rules[k]==expected[k] for k in ("ruleset_public_sha256","ruleset_updated_at"))
            and all(env[k]==expected[k] for k in ("environment_sha256","environment_updated_at"))):
        return False
    hidden="owner-attested-not-job-visible"
    if (rules["bypass_visibility"] not in ("job-observed-empty",hidden)
        or env["admin_bypass_visibility"] not in ("job-observed-disabled",hidden)):
        return False
    observed_hidden=hidden in (rules["bypass_visibility"],env["admin_bypass_visibility"])
    return observed_hidden if require_hidden else (not observed_hidden or expected["allow_hidden_bypass_probe"] is True)


def envelopes(s,admission):
    validate_setup(s)
    need(type(admission) is dict and set(admission)=={"grant_sha256","setup_sha256","run_id","attempt","pilot_job_id",
         "artifact_id","manifest_sha256","issued_at","prepared_at","invocation_started_at","admitted_at","expires_at","genesis","target_ref","discovery_only","protection","admission_sha256"}
         and admission["target_ref"]==REF and admission["genesis"]==s["genesis"] and admission["setup_sha256"]==digest(s)
         and admission["expires_at"]==s["expires_at"] and admission["issued_at"]==s["issued_at"]
         and all(positive(admission[k]) for k in ("issued_at","prepared_at","invocation_started_at","admitted_at","expires_at"))
         and admission["issued_at"]<=admission["prepared_at"]<=admission["invocation_started_at"]<=admission["admitted_at"]<admission["expires_at"]
         and admission["admission_sha256"]==digest({k:v for k,v in admission.items() if k!="admission_sha256"})
         and type(admission["attempt"]) is int and admission["attempt"]==1
         and all(positive(admission[k]) for k in ("run_id","pilot_job_id","artifact_id"))
         and hex64(admission["manifest_sha256"])
         and admission["discovery_only"] is True and hex64(admission["grant_sha256"]),"discovery-admission")
    need(valid_protection(admission["protection"],s),"discovery-protection")
    out=[]
    for label in ("a","b"):
        raw=enc({"pilot":PILOT,"child":label,"grant_sha256":admission["grant_sha256"],"admission_sha256":admission["admission_sha256"]})
        path=f"pilot/child-{label}.json"
        req={"query":MUTATION,"variables":{"input":{"branch":{"repositoryNameWithOwner":REPO,"refName":REF},
             "expectedHeadOid":s["genesis"],"message":{"headline":"synthetic ledger CAS child "+label},
             "fileChanges":{"additions":[{"path":path,"contents":base64.b64encode(raw).decode("ascii")}]}}}}
        out.append({"label":label,"request":req,"request_sha256":digest(req),"path":path,"sha256":sha(raw)})
    return out


class DiscoveryNativeHTTP(ExactNativeHTTP):
    """Same fixed mutation capability, discovery-specific exact admission.
    No token read; called only by future activated verified job bridge."""
    def __init__(self,token,s,admission,connection_factory=None,monotonic=None):
        need(type(token) is str and 0<len(token)<=4096 and all(33<=ord(c)<=126 for c in token),"token-shape")
        self._tls=explicit_tls()
        self._token=token;self._allowed={e["label"]:e for e in envelopes(s,admission)}
        self._used=set();self._lock=threading.Lock()
        self._factory=http.client.HTTPSConnection if connection_factory is None else connection_factory
        self._clock=time.monotonic if monotonic is None else monotonic


def final_observation(reader,s,envelope,win_oid,expected_protection):
    protection={"rules":read_rules(reader,s),"environment":read_environment(reader,s)}
    need(protection==expected_protection,"post-protection-drift")
    need(current_ref(reader)==win_oid,"winner-ref")
    c=reader.get("commit",win_oid)
    need(c.get("sha")==win_oid and [p.get("sha") for p in c.get("parents",[])]==[s["genesis"]],"winner-parent")
    t=c["tree"]["sha"];need(oid(t),"winner-tree")
    files=tree(reader,t,{"pilot/genesis.json",envelope["path"]})
    need(files["pilot/genesis.json"]==s["genesis_blob"],"prior-marker-drift")
    b=files[envelope["path"]]
    need(sha(strict_blob(reader.get("blob",b),b))==envelope["sha256"],"winner-bytes")
    sig=signature(reader,win_oid)
    runs=reader.get("target_runs")
    need(runs.get("total_count")==0 and runs.get("workflow_runs")==[] and current_ref(reader)==win_oid,"post-ref-or-trigger")
    return {"head":win_oid,"parent":s["genesis"],"added_sha256":envelope["sha256"],"signature":sig,"protection":protection}


def safe_error(response,expected_head=None):
    # A fixed digest and bounded public ASCII machine category only, never
    # raw provider message/body. No guessed stale-head code.
    try:
        raw=response["body"];d=strict_json(raw);errors=d.get("errors")
        if type(errors) is not list or len(errors)!=1:return None
        kind=errors[0].get("type")
        kind=kind if type(kind) is str and 0<len(kind)<=64 and kind.isascii() and all(c.isupper() or c.isdigit() or c=="_" for c in kind) else None
        message=errors[0].get("message")
        # Fixed booleans only, not raw message or a guessed native rejection
        # enum. These support later independent diagnosis, never admission.
        bounded=message if type(message) is str and len(message)<=512 else ""
        lo=bounded.lower()
        return {"response_sha256":sha(raw),"category":kind,
                "mutation_path":errors[0].get("path")==["createCommitOnBranch"],
                "expected_head_mentioned":oid(expected_head) and type(expected_head) is str and expected_head in bounded,
                "expected_head_phrase":any(x in lo for x in ("expectedhead", "expected head", "expected branch", "head mismatch"))}
    except (KeyError,ValueError,TypeError,RecursionError):return None


class DiscoveryTimeFence:
    """Sticky monotonic fence shared by both concurrent dispatch threads.
    An already in-flight authorized mutation cannot be recalled. After a
    known invalid tick no new check admits. No retry or extra dispatch.
    """
    def __init__(self,admission,clock):
        self.floor=admission["admitted_at"];self.expiry=admission["expires_at"]
        self.last=self.floor;self.clock=clock;self.failed=False;self.lock=threading.Lock()

    def tick(self):
        with self.lock:
            try:
                now=self.clock()
                need(not self.failed and positive(now) and self.floor<=self.last<=now<self.expiry,"temporal-fence")
                self.last=now;return now
            except (ValueError,TypeError,KeyError,OSError,StopIteration):
                self.failed=True
                raise ValueError("temporal-fence") from None


def post_owner_request(s,admission,final,observed_at):
    """Bounded handoff for separate authenticated post-owner UI/readback.
    Not a permission or independent assertion of hidden settings.
    """
    row={"repository_id":REPO_ID,"setup_sha256":admission["setup_sha256"],"owner_id":s["owner_id"],"run_id":admission["run_id"],"pilot_job_id":admission["pilot_job_id"],
         "target_ref":REF,"winner":final["head"],"rule_id":s["rule_id"],"environment_id":s["environment_id"],
         "ruleset_public_sha256":s["ruleset_public_sha256"],"ruleset_updated_at":s["ruleset_updated_at"],
         "environment_sha256":s["environment_sha256"],"environment_updated_at":s["environment_updated_at"],
         "grant_sha256":admission["grant_sha256"],"admission_sha256":admission["admission_sha256"],
         "observed_at":observed_at,"protection":final["protection"]}
    return {**row,"request_sha256":digest(row)}


def verify_post_owner_observation(request,attestation,independently_authenticated):
    """Offline receipt shape only. Actual operator must separately verify
    owner principal and UI/admin readback; never grants native write authority.
    """
    try:
        need(independently_authenticated is True and type(request) is dict
             and request["request_sha256"]==digest({k:v for k,v in request.items() if k!="request_sha256"}),"post-owner-auth")
        fields=("request_sha256","repository_id","setup_sha256","owner_id","run_id","pilot_job_id","target_ref","winner","rule_id","environment_id",
                "ruleset_public_sha256","ruleset_updated_at","environment_sha256","environment_updated_at")
        need(set(request)==set(fields)|{"grant_sha256","admission_sha256","observed_at","protection"}
             and type(request["repository_id"]) is int and request["repository_id"]==REPO_ID and request["target_ref"]==REF
             and oid(request["winner"]) and all(positive(request[k]) for k in ("owner_id","run_id","pilot_job_id","rule_id","environment_id","observed_at"))
             and all(hex64(request[k]) for k in ("setup_sha256","grant_sha256","admission_sha256","ruleset_public_sha256","environment_sha256"))
             and valid_provider_timestamp(request["ruleset_updated_at"]) and valid_provider_timestamp(request["environment_updated_at"])
             and valid_protection(request["protection"],request,require_hidden=True),"post-owner-request-scope")
        need(type(attestation) is dict and set(attestation)==set(fields)|{"checked_at","evidence_sha256","bypass_actors","admin_bypass_disabled"}
             and all(type(attestation[k]) is type(request[k]) and attestation[k]==request[k] for k in fields)
             and attestation["bypass_actors"]==[] and attestation["admin_bypass_disabled"] is True
             and positive(attestation["checked_at"]) and request["observed_at"]<=attestation["checked_at"]
             and hex64(attestation["evidence_sha256"]),"post-owner-binding")
        return {"result":"POST_OWNER_OBSERVATION_PREVIEW","write_authority":False}
    except (ValueError,TypeError,KeyError,RecursionError):
        return {"result":"HOLD","write_authority":False}


def execute_discovery(reader,s,admission,transport,one_use,verified_rejection,clock):
    """Exactly one owner-approved synthetic pair, no prior signer assertion.
    Observation of actual signer/error can be preserved, never authorizes release."""
    hold={"result":"HOLD","write_authority":False,"signer":None,"error":None}
    try:
        s,admission=copy.deepcopy((s,admission))
        reqs=envelopes(s,admission)
        fence=DiscoveryTimeFence(admission,clock)
        fence.tick() # reject expired/regressed admission before claim or transport
        claim={**admission,"request_sha256":[e["request_sha256"] for e in reqs]}
        got=one_use(claim)
        need(type(got) is dict and got=={**claim,"newly_consumed":True} and got["newly_consumed"] is True,"one-use")
        fence.tick()
        barrier=threading.Barrier(2)
        def one(e):
            barrier.wait(timeout=3)
            before=fence.tick()
            response=transport.post_exact(e)
            after=fence.tick()
            observed=normalize(e,response,lambda:after,verified_rejection)
            need(positive(observed["observed_at"]) and before<=observed["observed_at"]==after,"mutation-time-binding")
            return observed,safe_error(response,s["genesis"])
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fs=[pool.submit(one,e) for e in reqs];obs=[f.result(timeout=17) for f in fs]
        wins=[r for r,error in obs if r["outcome"]=="success"]
        if len(wins)!=1:return hold
        w=wins[0];win=next(e for e in reqs if e["label"]==w["label"])
        read_before=fence.tick()
        need(max(r["observed_at"] for r,e in obs)<=read_before,"readback-pre-time")
        final=final_observation(reader,s,win,w["oid"],admission["protection"]);sig=final["signature"]
        after=fence.tick();need(read_before<=after and max(r["observed_at"] for r,e in obs)<=after,"post-time")
        other=next((r,e) for r,e in obs if r["label"]!=w["label"])
        # No pre-known signer: outcome is discovery, not an authorization
        # proof. Unknown/unsigned, generic error, or missing actor stays HOLD.
        exact=other[0]["outcome"]=="expected-head-rejection" and sig["valid"] is True and all(positive(sig[k]) for k in ("signer_id","author_id","committer_id"))
        hidden=(final["protection"]["rules"]["bypass_visibility"]!="job-observed-empty"
                or final["protection"]["environment"]["admin_bypass_visibility"]!="job-observed-disabled")
        # Hidden settings require independent authenticated post-owner readback;
        # never certify full native CAS or live ledger from this probe alone.
        return {"result":"DISCOVERY_WITNESS_PREVIEW" if exact and not hidden else "DISCOVERY_HOLD",
                "write_authority":False,"signer":sig,"error":other[1],"winner":final,
                "post_owner_attestation_required":hidden,
                "post_owner_request":post_owner_request(s,admission,final,after) if hidden else None}
    except (ValueError,TypeError,KeyError,OSError,RecursionError,StopIteration,threading.BrokenBarrierError,concurrent.futures.TimeoutError):
        return hold


if __name__=="__main__":
    print("HOLD: native operator setup and source activation not independently established")
    sys.exit(2)
