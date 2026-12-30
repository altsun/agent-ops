"""Inactive, offline-tested one-window release proposal.

No live entry point or trust adapter is configured. Never treat a protected
approval or repeated read as a GitHub release-object atomic lock.
"""

from __future__ import annotations

import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import fetch_ci_evidence
import release_package as package
import release_publication as publication
from release_http import PaginationError, checked_next, valid_ref_name

REPOSITORY = "altsun/agent-ops"
REPOSITORY_ID = 1450053763
RELEASE_PATH = ".github/workflows/release.yml"
ENVIRONMENT = "agent-ops-release"
MAX_ASSET_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_JSON = 64 * 1024
ASSET_HOSTS = {"objects.githubusercontent.com", "release-assets.githubusercontent.com"}


def need(condition: Any, reason: str = "maintenance_hold") -> None:
    publication.require(condition, reason)


def positive(value: Any) -> bool:
    return type(value) is int and 0 < value <= 2**53 - 1


def same_positive(actual: Any, expected: Any) -> bool:
    return positive(actual) and positive(expected) and actual == expected


def sha(value: Any) -> bool:
    return isinstance(value, str) and bool(publication.SHA256_RE.fullmatch(value))


def oid(value: Any) -> bool:
    return isinstance(value, str) and bool(publication.OID_RE.fullmatch(value)) and any(c != "0" for c in value)


def canonical(value: Any) -> bytes:
    return (publication.canonical_json(value) + "\n").encode("utf-8")


def parse_record(raw: bytes) -> Any:
    need(type(raw) is bytes and 0 < len(raw) <= MAX_JSON, "record_bound")
    try:
        value = json.loads(raw)
        need(canonical(value) == raw, "noncanonical_record")
        return value
    except (ValueError, UnicodeError) as error:
        raise publication.PublicationError("noncanonical_record") from error


def bounded_local(path: Path, size: int, digest: str) -> bytes:
    need(type(size) is int and 0 < size <= MAX_ASSET_BYTES, "asset_size_bound")
    need(path.is_file() and not path.is_symlink(), "asset_local_missing")
    need(path.resolve() == path and path.stat().st_size == size, "asset_local_identity")
    with path.open("rb") as stream:
        data = stream.read(size + 1)
    need(len(data) == size and publication.sha256_hex(data) == digest, "asset_local_digest")
    return data


def load_checked_plan(plan: dict[str, Any], asset_dir: Path) -> dict[str, bytes]:
    need(set(plan) == {"schema_version", "repository", "tag", "commit", "tag_object",
                       "name", "body", "assets"} and plan["schema_version"] == 1
         and type(plan["schema_version"]) is int, "plan_shape")
    need(plan["repository"] == REPOSITORY and oid(plan["commit"]) and oid(plan["tag_object"])
         and plan["commit"] != plan["tag_object"], "plan_identity")
    tag = plan["tag"]
    need(isinstance(tag, str) and bool(publication.TAG_RE.fullmatch(tag))
         and package.VERSION_RE.fullmatch(tag[1:]) and valid_ref_name(tag), "plan_tag")
    need(isinstance(plan["name"], str) and plan["name"] == "agent-ops " + tag
         and isinstance(plan["body"], str) and len(canonical(plan)) <= MAX_JSON, "plan_metadata")
    assets = publication._expected_assets(plan)
    archive = f"agent-ops-{tag[1:]}.tar.gz"
    need(set(assets) == {archive, f"agent-ops-{tag[1:]}.manifest.json", archive+".sha256"},
         "plan_asset_set")
    need(sum(a["size"] for a in assets.values()) <= MAX_TOTAL_BYTES, "asset_total_bound")
    root = asset_dir.resolve()
    return {name: bounded_local(root/name, row["size"], row["sha256"])
            for name, row in assets.items()}


def run_identity(run: Any, plan: dict[str, Any]) -> dict[str, int]:
    need(isinstance(run, dict) and positive(run.get("id")) and positive(run.get("workflow_id"))
         and run.get("name") == "release" and run.get("path") == RELEASE_PATH
         and type(run.get("run_attempt")) is int and run["run_attempt"] == 1
         and run.get("event") == "push" and run.get("status") == "in_progress"
         and run.get("head_branch") == plan["tag"] and run.get("head_sha") == plan["commit"]
         and same_positive(run.get("repository", {}).get("id"), REPOSITORY_ID)
         and same_positive(run.get("head_repository", {}).get("id"), REPOSITORY_ID), "release_run_identity")
    return {"run_id": run["id"], "workflow_id": run["workflow_id"], "attempt": 1}


def prepared_material(plan, assets_dir, gate_result, ci_bytes, provenance_bytes, run):
    """Only after actual existing gate.run_gate success. No authorization."""
    loaded = load_checked_plan(plan, assets_dir)
    gate_plan=assets_dir.resolve()/"release-plan.json"
    need(isinstance(gate_result.get("release_plan"),str) and
         Path(gate_result["release_plan"]).resolve()==gate_plan and
         gate_plan.is_file() and not gate_plan.is_symlink() and gate_plan.stat().st_size<=MAX_JSON,
         "existing_gate_plan")
    with gate_plan.open("rb") as stream:
        gate_plan_raw=stream.read(MAX_JSON+1)
    need(0<len(gate_plan_raw)<=MAX_JSON and canonical(json.loads(gate_plan_raw))==canonical(plan),"existing_gate_plan_digest")
    version = plan["tag"][1:]
    metadata = {"repository": REPOSITORY, "version": version, "tag": plan["tag"],
                "commit": plan["commit"], "tag_object": plan["tag_object"]}
    need(gate_result.get("gate") == "accept" and all(gate_result.get(k) == v for k, v in metadata.items()),
         "existing_gate_identity")
    need(type(ci_bytes) is bytes and 0 < len(ci_bytes) <= MAX_JSON and
         type(provenance_bytes) is bytes and 0 < len(provenance_bytes) <= MAX_JSON, "evidence_bound")
    ci, provenance = json.loads(ci_bytes), json.loads(provenance_bytes)
    package.validate_ci_evidence(ci, metadata)
    package.validate_provenance_record(provenance, metadata)
    need(same_positive(ci["run_attempt"],1) and same_positive(gate_result.get("ci_run_id"),ci["run_id"])
         and same_positive(gate_result.get("ci_run_attempt"),ci["run_attempt"]), "ci_attempt_identity")
    need(gate_result.get("source_sha256") == provenance["source_sha256"] and
         gate_result.get("evidence_sha256") == provenance["evidence_sha256"], "provenance_identity")
    archive = f"agent-ops-{version}.tar.gz"
    sidecar = f"agent-ops-{version}.manifest.json"
    checksum = archive+".sha256"
    for name, field in ((archive, "archive_sha256"), (sidecar, "manifest_sha256"), (checksum, "checksum_sha256")):
        need(publication.sha256_hex(loaded[name]) == gate_result.get(field), "gate_asset_mismatch")
    manifest = json.loads(loaded[sidecar])
    need(all(manifest.get(k) == v for k, v in metadata.items()) and
         manifest.get("evidence", {}).get("provenance", {}).get("record_sha256") ==
         publication.sha256_hex(provenance_bytes), "manifest_provenance")
    need(same_positive(manifest.get("evidence", {}).get("ci", {}).get("run_id"),ci["run_id"]) and
         same_positive(manifest.get("evidence", {}).get("ci", {}).get("run_attempt"),1), "manifest_ci")
    current = run_identity(run, plan)
    need(current["run_id"] != ci["run_id"], "duplicate_run_identity")
    row = {"schema": 1, "kind": "prepared_observation_only", "publication_approved": False,
           "repository_id": REPOSITORY_ID, **metadata,
           "plan_sha": publication.sha256_hex(canonical(plan)),
           "assets": sorted(plan["assets"], key=lambda a: a["name"]),
           "ci_sha": publication.sha256_hex(ci_bytes), "ci_run_id": ci["run_id"], "ci_attempt": 1,
           "provenance_sha": publication.sha256_hex(provenance_bytes),
           "source_sha": provenance["source_sha256"], "evidence_sha": provenance["evidence_sha256"],
           "release_workflow": RELEASE_PATH, **current}
    return canonical(row)


class MaintenanceClient(publication.GitHubReleaseClient):
    """Fixed staged client; inherits existing bounded JSON and no redirects."""

    def __init__(self, repository, token, api_url="https://api.github.com"):
        need(repository==REPOSITORY and api_url=="https://api.github.com","maintenance_repository")
        super().__init__(repository,token,api_url)

    @staticmethod
    def _read_suffix_allowed(suffix):
        # Includes fixed tag reader inherited from ordinary publication driver.
        if isinstance(suffix,str) and suffix.startswith("/git/ref/tags/"):
            tag=suffix.removeprefix("/git/ref/tags/")
            return bool(publication.TAG_RE.fullmatch(tag) and package.VERSION_RE.fullmatch(tag[1:])
                        and valid_ref_name(tag))
        patterns=(
            r"/actions/runs/[1-9][0-9]{0,15}(?:/approvals|/attempts/1/jobs\?per_page=100)?",
            r"/actions/runs\?head_sha=[0-9a-f]{40}(?:[0-9a-f]{24})?&event=push&per_page=100&page=1",
            r"/git/(?:tags|commits)/[0-9a-f]{40}(?:[0-9a-f]{24})?",
            r"/releases\?per_page=100&page=(?:[1-9]|10)",
            r"/releases/[1-9][0-9]{0,15}(?:/assets\?per_page=100)?",
        )
        return isinstance(suffix,str) and any(re.fullmatch(p,suffix) for p in patterns)

    def _request(self, method, url, **kwargs):
        need(method == "GET", "live_maintenance_authority_unconfigured")
        need(kwargs.get("data") is None and kwargs.get("json_body") is None,
             "maintenance_read_body")
        prefix="https://api.github.com/repos/"+REPOSITORY
        need(isinstance(url,str) and url.startswith(prefix) and
             self._read_suffix_allowed(url[len(prefix):]),"maintenance_read_scope")
        return super()._request(method, url, **kwargs)

    def read(self, suffix, *, link=False):
        need(self._read_suffix_allowed(suffix),"maintenance_read_scope")
        return self._request("GET", self.api_url + f"/repos/{REPOSITORY}" + suffix,
                             expected_status=(200,), include_link=link)

    def observe_run(self, run_id):
        need(positive(run_id), "run_id")
        return self.read(f"/actions/runs/{run_id}")

    def require_signed_tag(self, plan):
        need(isinstance(plan.get("tag"),str) and publication.TAG_RE.fullmatch(plan["tag"]) and
             valid_ref_name(plan["tag"]) and oid(plan.get("tag_object")) and oid(plan.get("commit")),
             "tag_observation_scope")
        self.require_tag(plan)
        tag = self.read(f"/git/tags/{plan['tag_object']}")
        need(tag.get("sha") == plan["tag_object"] and tag.get("tag") == plan["tag"] and
             tag.get("object", {}).get("type") == "commit" and
             tag["object"].get("sha") == plan["commit"] and
             tag.get("verification", {}).get("verified") is True, "signed_tag_observation")
        commit = self.read(f"/git/commits/{plan['commit']}")
        need(commit.get("sha") == plan["commit"] and
             commit.get("verification", {}).get("verified") is True, "signed_commit_observation")

    def require_current_ci(self, plan, expected):
        query=urllib.parse.urlencode({"head_sha":plan["commit"],"event":"push","per_page":100,"page":1})
        envelope,link=self.read("/actions/runs?"+query,link=True)
        need(link is None and isinstance(envelope.get("workflow_runs"),list) and
             type(envelope.get("total_count")) is int and
             envelope["total_count"]==len(envelope["workflow_runs"])<100,"current_ci_census")
        selected=fetch_ci_evidence.select_ci_evidence(envelope["workflow_runs"],REPOSITORY,
                                                     plan["tag"],plan["commit"])
        need(canonical(selected)==canonical(expected) and same_positive(selected["run_attempt"],1),"current_ci_changed")

    def exact_approval(self, plan, row, receipt_sha):
        run_id = row["run_id"]
        def run_check():
            need(run_identity(self.observe_run(run_id), plan) ==
                 {"run_id": run_id, "workflow_id": row["workflow_id"], "attempt": 1}, "approval_run_drift")
        def jobs_check():
            result, link = self.read(f"/actions/runs/{run_id}/attempts/1/jobs?per_page=100", link=True)
            need(link is None and same_positive(result.get("total_count"),2) and
                 isinstance(result.get("jobs"), list) and len(result["jobs"]) == 2, "approval_jobs")
            p = [j for j in result["jobs"] if j.get("name") == "prepare"]
            w = [j for j in result["jobs"] if j.get("name") == "publish"]
            need(len(p) == len(w) == 1 and positive(p[0].get("id")) and p[0]["id"] != row["job_id"]
                 and same_positive(w[0].get("id"),row["job_id"]) and all(same_positive(j.get("run_id"),run_id)
                 and same_positive(j.get("run_attempt"),1) and j.get("head_sha") == plan["commit"] for j in p+w)
                 and p[0].get("status") == "completed" and p[0].get("conclusion") == "success"
                 and w[0].get("status") == "in_progress" and w[0].get("conclusion") is None, "approval_jobs")
        def history_check():
            result, link = self.read(f"/actions/runs/{run_id}/approvals", link=True)
            need(link is None and isinstance(result, list) and len(result) == 1, "approval_history")
            a = result[0]
            need(same_positive(a.get("user", {}).get("id"),row["owner_id"]) and a.get("state") == "approved"
                 and a.get("comment") == "agentops-release-window-v1 sha256:" + receipt_sha
                 and isinstance(a.get("environments"), list) and len(a["environments"]) == 1
                 and same_positive(a["environments"][0].get("id"),row["environment_id"])
                 and a["environments"][0].get("name") == ENVIRONMENT, "approval_identity")
        run_check(); jobs_check(); history_check(); history_check(); jobs_check(); run_check()
        return True

    def strict_census(self, tag):
        matches, ids, previous_last = [], set(), None
        for page in range(1, 11):
            suffix=f"/releases?per_page=100&page={page}"
            values, link = self.read(suffix, link=True)
            need(isinstance(values, list) and len(values)<=100, "release_census")
            for row in values:
                name=row.get("tag_name") if isinstance(row, dict) else None
                need(isinstance(row, dict) and positive(row.get("id")) and row["id"] not in ids
                     and valid_ref_name(name) and not any(c.isspace() or unicodedata.category(c) in
                         {"Cc","Cf","Cs"} for c in name)
                     and type(row.get("draft")) is bool, "release_census_row")
                ids.add(row["id"])
                if name == tag:
                    matches.append(row)
            current=self.api_url+f"/repos/{REPOSITORY}"+suffix
            try:
                more=checked_next(link,current,page)
            except PaginationError as error:
                raise publication.PublicationError("release_census_link") from error
            # Reuse strict existing next validator; also bind all recognized
            # relations and stable last page, never follow header URLs.
            if link is not None:
                need(isinstance(link,str) and len(link)<=4096,"release_census_link")
                for part in link.split(","):
                    match=re.fullmatch(r' *<([^<> ,\s]+)> *; *rel="(first|prev|next|last)" *',part)
                    need(match is not None,"release_census_link")
                    url,rel=match.groups()
                    target=re.fullmatch(r"https://api\.github\.com/(?:repos/altsun/agent-ops|repositories/1450053763)/releases\?(?:per_page=100&page=([1-9][0-9]*)|page=([1-9][0-9]*)&per_page=100)",url)
                    need(target is not None,"release_census_link")
                    number=int(target.group(1) or target.group(2))
                    need(number<=10 and (rel!="first" or number==1) and
                         (rel!="prev" or page>1 and number==page-1) and
                         (rel!="next" or number==page+1), "release_census_link")
                    if rel=="last":
                        need(previous_last is None or previous_last==number,"release_census_link")
                        previous_last=number
            need(not (page==1 and link is not None and not more and previous_last!=1) and
                 not ((page>1 or more) and not values) and
                 (previous_last is None or (page<previous_last if more else page==previous_last)) and
                 (more or len(values)<100), "release_census_terminal")
            if not more:
                need(len(matches)<=1,"duplicate_release")
                return matches[0] if matches else None
        raise publication.PublicationError("release_census_limit")

    def _open_binary(self, request):
        need(isinstance(request,urllib.request.Request) and request.get_method() == "GET",
             "live_maintenance_authority_unconfigured")
        need(request.data is None,"maintenance_read_body")
        url=request.full_url
        parsed=urllib.parse.urlsplit(url)
        api_asset=bool(re.fullmatch(r"https://api\.github\.com/repos/altsun/agent-ops/releases/assets/[1-9][0-9]{0,15}",url))
        redirect_asset=(parsed.scheme=="https" and parsed.netloc in ASSET_HOSTS and not parsed.fragment and
                        parsed.path.startswith("/") and ".." not in parsed.path and
                        not any(ord(c)<33 or ord(c)==127 for c in url))
        need(api_asset or redirect_asset,"maintenance_binary_read_scope")
        headers={name.lower():value for name,value in request.header_items()}
        need((api_asset and headers.get("authorization")=="Bearer "+self.token or
              redirect_asset and "authorization" not in headers) and "cookie" not in headers,
             "maintenance_binary_read_identity")
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),publication._RejectRedirects())
        try:
            return opener.open(request, timeout=60)
        except urllib.error.HTTPError as error:
            return error
        except (urllib.error.URLError,OSError) as error:
            raise publication.PublicationError("asset_download_unavailable") from error

    def download_exact(self, asset_id, size, digest):
        need(positive(asset_id) and type(size) is int and 0<size<=MAX_ASSET_BYTES and sha(digest),
             "download_identity")
        url=f"{self.api_url}/repos/{REPOSITORY}/releases/assets/{asset_id}"
        headers={"Accept":"application/octet-stream","Accept-Encoding":"identity",
                 "Authorization":f"Bearer {self.token}","X-GitHub-Api-Version":"2022-11-28"}
        with self._open_binary(urllib.request.Request(url,headers=headers,method="GET")) as first:
            need(first.geturl()==url,"download_response_url")
            if first.status==200:
                return self._read_binary(first,size,digest)
            need(first.status==302,"download_status")
            locations=first.headers.get_all("Location",[])
            need(len(locations)==1,"download_redirect")
            target=locations[0]
        parsed=urllib.parse.urlsplit(target)
        need(parsed.scheme=="https" and parsed.netloc in ASSET_HOSTS and not parsed.fragment and
             parsed.path.startswith("/") and ".." not in parsed.path and
             not any(ord(c)<33 or ord(c)==127 for c in target),"download_redirect")
        # Never forward authorization or other API identity to signed asset host.
        with self._open_binary(urllib.request.Request(target,headers={"Accept":"application/octet-stream",
             "Accept-Encoding":"identity"},method="GET")) as response:
            need(response.status==200 and response.geturl()==target,"download_redirect_response")
            return self._read_binary(response,size,digest)

    @staticmethod
    def _read_binary(response,size,digest):
        need(response.headers.get("Content-Encoding","identity")=="identity" and
             response.headers.get("Content-Type","").split(";")[0].strip() in
             {"application/octet-stream","binary/octet-stream"},"download_content_type")
        data=response.read(size+1)
        need(len(data)==size and publication.sha256_hex(data)==digest,"download_digest")
        return True

    def observe_exact(self, plan):
        census=self.strict_census(plan["tag"])
        if census is None:
            return None
        release_id=census["id"]
        remote=self.read(f"/releases/{release_id}")
        listing,link=self.read(f"/releases/{release_id}/assets?per_page=100",link=True)
        need(link is None and isinstance(listing,list) and len(listing)<100,"asset_census_incomplete")
        keys=("id","tag_name","target_commitish","name","body","draft","prerelease","immutable","upload_url")
        need(canonical({k:remote.get(k) for k in keys})==canonical({k:census.get(k) for k in keys}) and same_positive(remote.get("id"),release_id),
             "release_census_disagreement")
        def assets_identity(rows):
            need(isinstance(rows,list),"asset_census")
            fields=("id","name","size","digest","state")
            need(all(isinstance(a,dict) and positive(a.get("id")) and positive(a.get("size")) for a in rows) and
                 len({a["id"] for a in rows})==len(rows),"asset_census_identity")
            return sorted([tuple(a.get(k) for k in fields) for a in rows])
        need(assets_identity(listing)==assets_identity(remote.get("assets"))==
             assets_identity(census.get("assets")),"asset_census_disagreement")
        decision=publication.plan_publication(remote,plan)
        need(decision["action"]!="reject",decision["reason"] if decision["action"]=="reject" else "state")
        for asset in listing:
            spec=publication._expected_assets(plan)[asset["name"]]
            self.download_exact(asset["id"],spec["size"],spec["sha256"])
        return remote

    # Live class cannot write. Synthetic subclasses explicitly invoke checked
    # existing driver methods with fake transport. Future wiring requires
    # a separate reviewed real authority bridge; no environment flag unlocks it.
    def create_draft(self, expected):
        raise publication.PublicationError("live_maintenance_authority_unconfigured")

    def publish_release(self, release_id):
        raise publication.PublicationError("live_maintenance_authority_unconfigured")

    def upload_asset(self, upload_url, name, data):
        raise publication.PublicationError("live_maintenance_authority_unconfigured")

    def upload_once(self, remote, name, data, spec):
        raise publication.PublicationError("live_maintenance_authority_unconfigured")

    def _checked_upload(self, remote, name, data, spec):
        need(type(data) is bytes and len(data)==spec["size"] and
             publication.sha256_hex(data)==spec["sha256"],"upload_local_digest")
        release_id=remote["id"]
        base=publication._validate_upload_url(remote.get("upload_url"),self.api_url,REPOSITORY,release_id)
        url=base.split("{",1)[0]+"?name="+urllib.parse.quote(name,safe="")
        value=self._request("POST",url,expected_status=(201,),data=data,content_type="application/octet-stream")
        need(positive(value.get("id")) and value.get("name")==name and value.get("state")=="uploaded" and
             same_positive(value.get("size"),spec["size"]) and value.get("digest")=="sha256:"+spec["sha256"],"upload_ack")
        return value["id"]


def execute_window(plan, asset_dir, prepared_raw, authorization_raw, gate_result, ci_bytes,
                   provenance_bytes, client, trust):
    """Synthetic-only composition. No configured live trust or CLI writer."""
    writes=[]
    phase="authorization"
    try:
        need(client.repository==REPOSITORY,"repository_identity")
        plan=json.loads(canonical(plan))
        prepared=parse_record(prepared_raw)
        row=parse_record(authorization_raw)
        need(isinstance(prepared,dict) and positive(prepared.get("run_id")),"prepare_identity")
        expected=prepared_material(plan,asset_dir,gate_result,ci_bytes,provenance_bytes,
                                   client.observe_run(prepared["run_id"]))
        need(expected==prepared_raw,"prepared_digest")
        assets=publication._expected_assets(plan)
        loaded=load_checked_plan(plan,asset_dir)
        operations=["create_draft",*["upload:"+name for name in sorted(assets)],"publish"]
        fields={"schema","risk","owner_id","environment_id","writer_id","repository_id","repository",
                "prepared_sha","plan_sha","tag","commit","tag_object","workflow_id","run_id","attempt",
                "job_id","issued","expires","nonce","operations"}
        need(isinstance(row,dict) and set(row)==fields and row["schema"]==1 and type(row["schema"]) is int and
             row["risk"]=="owner-window-not-exclusive-lock" and same_positive(row["repository_id"],REPOSITORY_ID) and
             row["repository"]==REPOSITORY and row["prepared_sha"]==publication.sha256_hex(prepared_raw) and
             row["plan_sha"]==prepared["plan_sha"] and all(row[k]==plan[k] for k in ("tag","commit","tag_object")) and
             all(row[k]==prepared[k] for k in ("workflow_id","run_id","attempt")) and
             positive(row["workflow_id"]) and positive(row["run_id"]) and type(row["attempt"]) is int and row["attempt"]==1 and
             all(same_positive(row[k],trust[k]) for k in ("owner_id","environment_id","writer_id","job_id")) and
             positive(row["issued"]) and positive(row["expires"]) and
             0<row["expires"]-row["issued"]<=15*60 and sha(row["nonce"]) and
             row["operations"]==operations,"owner_receipt_identity")
        receipt_sha=publication.sha256_hex(authorization_raw)
        scope=publication.sha256_hex(canonical([REPOSITORY_ID,plan["tag"]]))
        last_now=None
        def timecheck():
            nonlocal last_now
            now=trust["now"]()
            need(positive(now) and row["issued"]<=now<row["expires"] and
                 (last_now is None or now>=last_now),"window_expired_or_clock_regressed")
            last_now=now
        def fresh():
            timecheck()
            observed=trust["observe_authority"]()
            need(all(same_positive(observed.get(k),row[k]) for k in ("owner_id","environment_id","writer_id","job_id",
                 "repository_id","workflow_id","run_id","attempt")) and
                 all(observed.get(k)==row[k] for k in ("tag","commit","tag_object","prepared_sha")) and
                 observed.get("protected_environment") is True and observed.get("protections_fresh") is True and
                 observed.get("immutable_releases") is True and observed.get("draft_visibility") is True and
                 observed.get("writer_inventory_complete") is True and
                 type(observed.get("observable_writer_count")) is int and observed["observable_writer_count"]==1 and
                 observed.get("owner_window_current") is True and observed.get("clock_trusted") is True,"fresh_authority")
            client.require_signed_tag(plan)
            client.require_current_ci(plan,json.loads(ci_bytes))
            need(client.exact_approval(plan,row,receipt_sha) is True,"approval_identity")
            timecheck()
        fresh()
        phase="initial"
        remote=client.observe_exact(plan)
        if remote is not None:
            decision=publication.plan_publication(remote,plan)
            need(decision["action"]=="noop" and remote.get("immutable") is True,"initial_partial_or_conflict")
            fresh()
            again=client.observe_exact(plan)
            need(canonical(again)==canonical(remote),"idempotent_state_changed")
            fresh()
            return {"result":"already-published-verified","writes":writes,"hard_exclusive":False}
        phase="reserve"
        claim=trust["reserve"](scope,receipt_sha,row["expires"])
        need(isinstance(claim,dict) and claim.get("scope")==scope and claim.get("receipt_sha")==receipt_sha and
             same_positive(claim.get("expires"),row["expires"]) and claim.get("state")=="reserved" and sha(claim.get("claim_id")),
             "one_shot_reservation")
        claim=dict(claim)
        def current():
            fresh()
            need(canonical(trust["read_claim"](scope))==canonical(claim),"one_shot_claim_changed")
            timecheck()
        phase="create"
        current()
        need(client.observe_exact(plan) is None,"release_appeared")
        current()
        writes.append("create_draft")
        created=client.create_draft(plan)
        release_id=created.get("id")
        need(positive(release_id) and publication.plan_publication(created,plan)["action"]=="resume"
             and created.get("assets")==[],"create_ack")
        prior={}
        def check_draft():
            current()
            value=client.observe_exact(plan)
            need(isinstance(value,dict) and same_positive(value.get("id"),release_id) and value.get("draft") is True and
                 value.get("immutable") is False and publication.plan_publication(value,plan)["action"]=="resume" and
                 {a["name"]:a["id"] for a in value["assets"]}==prior,"draft_changed")
            return value
        for name in sorted(assets):
            phase="upload"
            draft=check_draft()
            current()
            writes.append("upload:"+name)
            prior[name]=client.upload_once(draft,name,loaded[name],assets[name])
            check_draft() # exact newly acknowledged asset ID + downloaded bytes
        phase="publish"
        check_draft()
        need(set(prior)==set(assets),"incomplete_assets")
        current()
        writes.append("publish")
        client.publish_release(release_id)
        phase="final"
        for _ in range(2):
            current()
            final=client.observe_exact(plan)
            need(isinstance(final,dict) and same_positive(final.get("id"),release_id) and final.get("immutable") is True and
                 publication.plan_publication(final,plan)["action"]=="noop" and
                 {a["name"]:a["id"] for a in final["assets"]}==prior,"final_state")
        current()
        return {"result":"published-verified","writes":writes,"hard_exclusive":False}
    except (ValueError,TypeError,KeyError,AttributeError,OSError):
        return {"result":"hold","phase":phase,"writes":writes,"hard_exclusive":False}


if __name__=="__main__":
    # No live trust configuration: ordinary CLI always fails closed.
    raise SystemExit("HOLD: maintenance-window live authority not configured")
