"""Content-bound synthetic post-merge CI evidence; never cleanup authority.

Expected context is an explicit test authority, not authenticated live ownership.
Sources and API pages are inert supplied fixture observations. No GH CLI,
network, arbitrary-repository runner, or apply entrypoint.
"""
from __future__ import annotations

import hashlib
import json
import re
from copy import deepcopy
from dataclasses import dataclass
from urllib.parse import urlencode

import yaml
from remote_snapshot import Unknown, post_merge_ci, strict_json
from yaml.tokens import AliasToken, AnchorToken, TagToken

MAX_BYTES = 262144
MAX_PROFILE = 16384
MAX_COLLECTION = 4 * 1024 * 1024
MAX_WORKFLOWS = 8
MAX_JOBS = 32
PATH = re.compile(r"\.github/workflows/[A-Za-z0-9][A-Za-z0-9_.-]{0,80}\.ya?ml\Z")
OID = re.compile(r"[0-9a-f]{40}\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")
JOB_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,80}\Z")
MATRIX = re.compile(r"^(.*?)\$\{\{ matrix\.([A-Za-z_][A-Za-z0-9_]*) \}\}(.*?)$")
PR_ONLY = "github.event_name == 'pull_request'"
PR_SAME_REPO = (
    "github.event_name == 'pull_request' && github.repository == '{repository}'"
    " && github.event.pull_request.head.repo.full_name == github.repository"
)


def require(value, reason):
    if not value:
        raise Unknown(reason)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def blob_oid(raw):
    # Git object identity, not a security signature or claimed provider receipt.
    return hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw,
                        usedforsecurity=False).hexdigest()


def matches(regex, value):
    return type(value) is str and regex.fullmatch(value) is not None


def positive(value):
    return type(value) is int and value > 0


def record(value, keys, reason):
    require(type(value) is dict and set(value) == set(keys), reason)
    return value


def strings(values, *, empty=False):
    return (type(values) is list and (empty or bool(values)) and len(values) <= MAX_JOBS
            and all(type(v) is str and 0 < len(v) <= 160 and v.isprintable() for v in values)
            and len(set(values)) == len(values))


class UniqueLoader(yaml.SafeLoader):
    """Reject duplicate keys and unsupported YAML alias/tag semantics."""

    # YAML 1.2-style booleans: the Actions key "on" is not a bool.
    # Keep numeric/null scalar types so malformed matrix/job identities HOLD.
    yaml_implicit_resolvers = {
        key: [(tag, pattern) for tag, pattern in values
              if tag != "tag:yaml.org,2002:bool"]
        for key, values in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }

    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            require(type(key) is str and key not in result, "WORKFLOW_DUPLICATE_KEY")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


UniqueLoader.add_implicit_resolver("tag:yaml.org,2002:bool",
                                   re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
                                   list("tTfF"))


def read_workflow(raw):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES, "WORKFLOW_SIZE")
    text = raw.decode("utf-8", errors="strict")
    require(not any(isinstance(t, (AliasToken, AnchorToken, TagToken)) for t in yaml.scan(text)),
            "WORKFLOW_ALIAS_OR_TAG")
    result = yaml.load(text, Loader=UniqueLoader)
    require(type(result) is dict, "WORKFLOW_MALFORMED")
    return result


def job_names(job_id, job):
    require(matches(JOB_ID, job_id) and type(job) is dict, "WORKFLOW_JOB_UNKNOWN")
    require(not set(job) & {"uses", "needs", "continue-on-error"}, "JOB_SEMANTICS_UNSUPPORTED")
    name = job.get("name", job_id)
    require(type(name) is str and len(name) <= 160 and name.isprintable(), "JOB_NAME_UNKNOWN")
    if "strategy" not in job:
        require("${{" not in name, "DYNAMIC_JOB_NAME")
        return [name]
    strategy = record(job["strategy"], {"matrix"}, "MATRIX_UNSUPPORTED")
    matrix = record(strategy["matrix"], {"include"}, "MATRIX_UNSUPPORTED")
    include = matrix["include"]
    expression = MATRIX.fullmatch(name)
    require(type(include) is list and 0 < len(include) <= MAX_JOBS and expression is not None,
            "MATRIX_UNSUPPORTED")
    before, key, after = expression.groups()
    require("${{" not in before and "${{" not in after, "DYNAMIC_JOB_NAME")
    names = []
    for leg in include:
        require(type(leg) is dict and key in leg
                and all(matches(JOB_ID, k) and type(v) is str and 0 < len(v) <= 160
                        and v.isprintable() and "${{" not in v for k, v in leg.items()),
                "MATRIX_LEG_UNKNOWN")
        names.append(before + leg[key] + after)
    require(strings(names), "MATRIX_DUPLICATE_OR_UNKNOWN")
    return names


def classify_workflow(raw, repository, target):
    """Conservative supported subset, not a generic Actions interpreter."""
    workflow = read_workflow(raw)
    triggers = workflow.get("on")
    require(type(triggers) is dict and bool(triggers), "WORKFLOW_EVENT_UNKNOWN")
    if "push" in triggers:
        push = triggers["push"]
        require(type(push) is dict and set(push) <= {"branches", "tags"}
                and push.get("branches") == [target]
                and ("tags" not in push or strings(push["tags"])), "PUSH_REF_UNPROVEN")
        kind = "REQUIRED_PUSH"
    else:
        require(set(triggers) == {"pull_request"}, "WORKFLOW_APPLICABILITY_UNKNOWN")
        kind = "EXCLUDED_PR_ONLY"
    jobs = workflow.get("jobs")
    require(type(jobs) is dict and 0 < len(jobs) <= MAX_JOBS, "JOB_INVENTORY_UNKNOWN")
    required, excluded = [], []
    for job_id, job in jobs.items():
        names = job_names(job_id, job)
        if kind == "EXCLUDED_PR_ONLY":
            reason = "WORKFLOW_PR_ONLY"
        elif "if" not in job:
            reason = None
        else:
            require(job["if"] in (PR_ONLY, PR_SAME_REPO.format(repository=repository)),
                    "JOB_APPLICABILITY_UNKNOWN")
            reason = "JOB_PR_ONLY"
        if reason:
            excluded.extend({"name": name, "reason": reason} for name in names)
        else:
            required.extend(names)
    all_names = required + [job["name"] for job in excluded]
    require(strings(all_names) and (kind != "REQUIRED_PUSH" or required),
            "JOB_INVENTORY_COLLISION_OR_EMPTY")
    return (kind, sorted(required), sorted(excluded, key=lambda item: item["name"]))


@dataclass(frozen=True)
class Expected:
    """Explicit synthetic expected context. No live owner authority."""
    repository: str
    repository_id: int
    target: str
    integration: str
    policy_revision: str
    policy_sha256: str
    policy_blob_sha: str
    policy_raw: bytes
    profile_sha256: str
    inventory: tuple


@dataclass(frozen=True)
class Source:
    repository: str
    repository_id: int
    integration: str
    path: str
    mode: str
    blob_sha: str
    raw: bytes


def validate(raw, expected, sources):
    require(type(expected) is Expected and type(raw) is bytes and 0 < len(raw) <= MAX_PROFILE
            and matches(HASH, expected.profile_sha256)
            and digest(raw) == expected.profile_sha256, "PROFILE_DIGEST_UNKNOWN")
    profile = record(strict_json(raw.decode("ascii")),
                     {"version", "mode", "repository", "repository_id", "target",
                      "integration", "policy_revision", "policy_sha256", "workflows"},
                     "PROFILE_SHAPE")
    require(canonical(profile) == raw and type(profile["version"]) is int
            and profile["version"] == 1 and profile["mode"] == "SYNTHETIC_ONLY",
            "PROFILE_VERSION_OR_ENCODING")
    require(type(expected.repository) is str
            and re.fullmatch(r"synthetic/[A-Za-z0-9][A-Za-z0-9_.-]{0,60}", expected.repository)
            and profile["repository"] == expected.repository
            and positive(profile["repository_id"]) and positive(expected.repository_id)
            and profile["repository_id"] == expected.repository_id
            and expected.target == "main" and profile["target"] == expected.target,
            "PROFILE_REPOSITORY_OR_REF")
    require(matches(OID, expected.integration) and profile["integration"] == expected.integration,
            "PROFILE_INTEGRATION")
    require(matches(OID, expected.policy_revision) and matches(HASH, expected.policy_sha256)
            and profile["policy_revision"] == expected.policy_revision
            and profile["policy_sha256"] == expected.policy_sha256, "PROFILE_POLICY_DRIFT")
    require(type(expected.policy_raw) is bytes and 0 < len(expected.policy_raw) <= MAX_PROFILE
            and matches(OID, expected.policy_blob_sha)
            and blob_oid(expected.policy_raw) == expected.policy_blob_sha
            and digest(expected.policy_raw) == expected.policy_sha256, "POLICY_SOURCE_DRIFT")
    policy = record(strict_json(expected.policy_raw.decode("ascii")),
                    {"version", "mode", "repository", "repository_id", "target", "workflows"},
                    "POLICY_SHAPE")
    require(canonical(policy) == expected.policy_raw and type(policy["version"]) is int
            and policy["version"] == 1 and policy["mode"] == "SYNTHETIC_ONLY"
            and policy["repository"] == expected.repository and positive(policy["repository_id"])
            and policy["repository_id"] == expected.repository_id
            and policy["target"] == expected.target, "POLICY_SCOPE_DRIFT")
    workflows = profile["workflows"]
    require(type(workflows) is list and 0 < len(workflows) <= MAX_WORKFLOWS
            and type(sources) is tuple and len(sources) == len(workflows),
            "WORKFLOW_INVENTORY_UNKNOWN")
    require(all(type(s) is Source for s in sources), "SOURCE_OBSERVATION_UNKNOWN")
    by_path = {s.path: s for s in sources}
    require(len(by_path) == len(sources), "SOURCE_DUPLICATE")
    inventory = []
    for item in workflows:
        record(item, {"id", "path", "blob_sha", "sha256", "kind", "required", "excluded"},
               "WORKFLOW_PROFILE_SHAPE")
        require(positive(item["id"]) and matches(PATH, item["path"])
                and matches(OID, item["blob_sha"]) and matches(HASH, item["sha256"]),
                "WORKFLOW_IDENTITY_UNKNOWN")
        inventory.append((item["id"], item["path"]))
        source = by_path.get(item["path"])
        require(type(source) is Source and source.repository == expected.repository
                and positive(source.repository_id)
                and source.repository_id == expected.repository_id
                and source.integration == expected.integration
                and source.mode == "100644",
                "SOURCE_INTEGRATION_UNKNOWN")
        require(type(source.raw) is bytes and 0 < len(source.raw) <= MAX_BYTES
                and source.blob_sha == item["blob_sha"] and blob_oid(source.raw) == item["blob_sha"]
                and digest(source.raw) == item["sha256"], "SOURCE_CONTENT_DRIFT")
        projection = classify_workflow(source.raw, expected.repository, expected.target)
        require((item["kind"], item["required"], item["excluded"]) == projection,
                "JOB_APPLICABILITY_DRIFT")
    require(type(expected.inventory) is tuple
            and all(type(entry) is tuple and len(entry) == 2
                    and positive(entry[0]) and matches(PATH, entry[1])
                    for entry in expected.inventory), "WORKFLOW_EXPECTED_INVENTORY_UNKNOWN")
    require(len({i for i, _ in inventory}) == len(inventory)
            and len({p for _, p in inventory}) == len(inventory)
            and tuple(sorted(inventory)) == expected.inventory
            and set(by_path) == {p for _, p in inventory}
            and any(item["kind"] == "REQUIRED_PUSH" for item in workflows),
            "WORKFLOW_INVENTORY_DRIFT")
    require(canonical(policy["workflows"]) == canonical(workflows), "POLICY_WORKFLOW_DRIFT")
    return profile


class InertClient:
    """Actual existing collector projection using only bounded in-memory pages."""

    def __init__(self, data, profile):
        require(type(data) is dict and 0 < len(data) <= 3 * MAX_WORKFLOWS,
                "COLLECTION_INVENTORY_UNKNOWN")
        require(len(canonical(data)) <= MAX_COLLECTION, "COLLECTION_BYTE_LIMIT")
        self.data = data
        self.profile = profile
        self.calls = []
        self.run_bindings = {}
        self.excluded = {}
        self.all_job_ids = []
        self.prefix = "repos/" + profile["repository"]

    def rows(self, pages, name):
        require(type(pages) is list and 0 < len(pages) <= 20, "PAGE_SHAPE")
        all_rows = []
        for page in pages:
            require(type(page) is dict and type(page.get(name)) is list
                    and len(page[name]) <= 100, "PAGE_SHAPE")
            all_rows.extend(page[name])
        require(len(all_rows) <= 100 * 20 and all(type(row) is dict for row in all_rows),
                "PAGE_SHAPE")
        return all_rows

    def get(self, path, *, paginated=False):
        require(path in self.data and path not in self.calls, "COLLECTION_MISSING_OR_REPEATED")
        self.calls.append(path)
        value = deepcopy(self.data[path])
        for item in self.profile["workflows"]:
            workflow_path = f'{self.prefix}/actions/workflows/{item["id"]}'
            if path == workflow_path:
                require(not paginated and type(value) is dict and positive(value.get("id"))
                        and value["id"] == item["id"] and value.get("path") == item["path"]
                        and value.get("state") == "active", "WORKFLOW_METADATA_DRIFT")
                return value
            query = urlencode({"head_sha": self.profile["integration"],
                               "event": "push", "per_page": 100})
            if path == workflow_path + "/runs?" + query:
                require(paginated and item["kind"] == "REQUIRED_PUSH", "WORKFLOW_EVENT_SCOPE")
                for run in self.rows(value, "workflow_runs"):
                    require(run.get("path") == item["path"]
                            and run.get("head_branch") == self.profile["target"]
                            and positive(run.get("id")) and positive(run.get("run_attempt")),
                            "RUN_PATH_OR_REF_DRIFT")
                    binding = (run["id"], run["run_attempt"])
                    require(binding not in self.run_bindings, "RUN_BINDING_COLLISION")
                    self.run_bindings[binding] = item
                return value
        for (run_id, attempt), item in self.run_bindings.items():
            endpoint = f"{self.prefix}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100"
            if path != endpoint:
                continue
            require(paginated, "JOB_COLLECTION_SCOPE")
            jobs = self.rows(value, "jobs")
            required = set(item["required"])
            allowed_excluded = {job["name"] for job in item["excluded"]}
            observed = set()
            omitted = []
            for job in jobs:
                name = job.get("name")
                require(type(name) is str and name not in observed
                        and name in required | allowed_excluded, "JOB_INVENTORY_DRIFT")
                observed.add(name)
                require(positive(job.get("id")) and positive(job.get("run_id"))
                        and job["run_id"] == run_id and positive(job.get("run_attempt"))
                        and job["run_attempt"] == attempt
                        and job.get("head_sha") == self.profile["integration"],
                        "JOB_INTEGRATION_OR_ATTEMPT_DRIFT")
                self.all_job_ids.append(job["id"])
                if name in allowed_excluded:
                    require(job.get("status") == "completed" and job.get("conclusion") == "skipped",
                            "EXCLUDED_JOB_UNEXPECTED")
                    omitted.append((name, job["id"]))
            require(required <= observed, "REQUIRED_JOB_MISSING")
            self.excluded[item["id"]] = tuple(sorted(omitted))
            return value
        raise Unknown("COLLECTION_SCOPE_UNKNOWN")


def project(profile, data):
    client = InertClient(data, profile)
    requirements = {}
    for item in profile["workflows"]:
        client.get(f'{client.prefix}/actions/workflows/{item["id"]}')
        if item["kind"] == "REQUIRED_PUSH":
            requirements[item["id"]] = tuple(item["required"])
    bindings = post_merge_ci(client, client.prefix, profile["repository"], profile["repository_id"],
                             profile["target"], profile["integration"], requirements)
    require(len(client.all_job_ids) == len(set(client.all_job_ids)), "GLOBAL_JOB_ID_COLLISION")
    require(set(client.calls) == set(client.data), "COLLECTION_EXTRA_EVIDENCE")
    return (tuple(bindings), tuple(sorted(client.excluded.items())))


def verify(raw, expected, sources, first, second):
    receipt = {"decision": "HOLD", "apply_authorized": False,
               "live_authority": False, "evidence_matched": False, "reason": "UNOBSERVED"}
    try:
        profile = validate(raw, expected, sources)
        first_result = project(profile, first)
        second_result = project(profile, second)
        require(first_result == second_result, "POSTMERGE_EVIDENCE_CHANGED")
        receipt.update(evidence_matched=True, reason="SYNTHETIC_MATCH_ONLY",
                       profile_sha256=expected.profile_sha256, bindings=first_result)
    except Unknown as error:
        receipt["reason"] = str(error)
    except (ValueError, TypeError, OSError, KeyError, AttributeError,
            RecursionError, yaml.YAMLError):
        receipt["reason"] = "POSTMERGE_OBSERVATION_MALFORMED"
    return receipt
