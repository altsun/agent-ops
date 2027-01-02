"""GitHub read-only cleanup evidence, never an authorization or deletion path.

GH CLI is an authenticated transport chosen by the operator. No supplied JSON
can authorize cleanup. The caller must separately establish the governing
post-merge CI policy, local ownership and complete writer exclusion.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from urllib.parse import quote, urlencode

from bounded_remote import MAX_PAGE_BYTES, ReadHold, bounded_capture, explicit_pages

REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
MAX_PAGES = 20
MAX_GETS = 128
MAX_OBSERVATION_BYTES = 16 * 1024 * 1024
MAX_WORKFLOWS = 8
MAX_REQUIRED_JOBS = 32


class Unknown(RuntimeError):
    pass


def require(condition, reason):
    if not condition:
        raise Unknown(reason)


def object_(value):
    require(isinstance(value, dict), "MALFORMED_RESPONSE")
    return value


def repo_name(value):
    return (isinstance(value, str) and bool(REPO.fullmatch(value))
            and all(part not in (".", "..") for part in value.split("/")))


def branch_name(value):
    # Conservative Git ref grammar; unknown or malformed API identities HOLD.
    return (isinstance(value, str) and bool(value)
            and not value.startswith("/") and not value.endswith("/")
            and not value.endswith(".") and ".." not in value and "@{" not in value
            and not any(c.isspace() or ord(c) < 32 or ord(c) == 127
                        or c in "~^:?*[\\" for c in value)
            and all(part and not part.startswith(".") and not part.endswith(".lock")
                    for part in value.split("/")))


def sha(value):
    require(isinstance(value, str) and SHA.fullmatch(value), "INVALID_SHA")
    return value


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise Unknown("DUPLICATE_JSON_KEY")
            result[key] = value
        return result

    def constant(_value):
        raise Unknown("INVALID_JSON_CONSTANT")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


class GhReadOnly:
    """Bounded explicit GETs; no URL following, write, or authority."""

    def __init__(self, reader=bounded_capture):
        self.reader = reader
        self.calls = 0
        self.captured = 0

    def _get(self, path, limit, *, include=False):
        require(path.startswith("repos/") and "://" not in path, "INVALID_ENDPOINT")
        require(self.calls < MAX_GETS, "GITHUB_REQUEST_LIMIT")
        limit = min(limit, MAX_OBSERVATION_BYTES - self.captured)
        require(limit > 0, "GITHUB_BYTE_LIMIT")
        self.calls += 1
        command = ["gh", "api", "--hostname", "github.com", "--method", "GET",
                   "-H", "Cache-Control: no-cache", "-H",
                   "X-GitHub-Api-Version: 2022-11-28"]
        if include:
            command.append("--include")
        command.append(path)
        raw = self.reader(command, limit)
        require(type(raw) is bytes and len(raw) <= limit, "GITHUB_BYTE_LIMIT")
        self.captured += len(raw)
        return raw

    def get(self, path, *, paginated=False):
        try:
            if paginated:
                return explicit_pages(
                    path, lambda endpoint, limit: self._get(endpoint, limit, include=True),
                    strict_json,
                )
            return strict_json(self._get(path, MAX_PAGE_BYTES).decode("utf-8"))
        except ReadHold as error:
            raise Unknown(str(error)) from None


def pages(client, path, *, collection=None):
    raw = client.get(path, paginated=True)
    require(isinstance(raw, list) and 1 <= len(raw) <= MAX_PAGES, "PAGINATION_UNKNOWN")
    rows = []
    totals = set()
    for page in raw:
        if collection is not None:
            page = object_(page)
            total = page.get("total_count")
            require(type(total) is int and total >= 0, "PAGINATION_TOTAL_UNKNOWN")
            totals.add(total)
            page = page.get(collection)
        require(isinstance(page, list) and len(page) <= 100, "MALFORMED_PAGE")
        rows.extend(page)
    ids = [object_(row).get("id") for row in rows]
    require(all(type(i) is int and i > 0 for i in ids)
            and len(ids) == len(set(ids)), "PAGINATION_DUPLICATE_OR_UNKNOWN_ID")
    if collection is not None:
        require(totals == {len(rows)}, "PAGINATION_TOTAL_MISMATCH")
    # Explicit observed Link traversal terminates on no next. Exactly full final pages are ambiguous
    # in a concurrent changing collection; conservatively reject.
    last = raw[-1] if collection is None else raw[-1][collection]
    require(len(last) < 100, "PAGINATION_BOUNDARY_UNKNOWN")
    return rows


def same_positive_id(value, expected):
    return type(value) is int and value > 0 and type(expected) is int and value == expected


def pr_identity(data, repository, repository_id, pr, target, candidate):
    data = object_(data)
    base, head = object_(data.get("base")), object_(data.get("head"))
    require(same_positive_id(data.get("number"), pr) and type(data.get("id")) is int
            and data["id"] > 0 and data.get("merged") is True
            and data.get("state") == "closed" and isinstance(data.get("merged_at"), str)
            and bool(data["merged_at"]),
            "PR_NOT_VERIFIED_MERGED")
    require(object_(base.get("repo")).get("full_name") == repository
            and object_(head.get("repo")).get("full_name") == repository
            and same_positive_id(object_(base.get("repo")).get("id"), repository_id)
            and same_positive_id(object_(head.get("repo")).get("id"), repository_id)
            and base.get("ref") == target and head.get("ref") == candidate,
            "PR_IDENTITY_MISMATCH")
    return (sha(head.get("sha")), sha(data.get("merge_commit_sha")), data["merged_at"], data["id"])


def branch_identity(client, prefix, name):
    data = object_(client.get(f"{prefix}/branches/{quote(name, safe='')}"))
    require(data.get("name") == name and type(data.get("protected")) is bool,
            "BRANCH_IDENTITY_UNKNOWN")
    return sha(object_(data.get("commit")).get("sha")), data["protected"]


def open_prs(client, prefix, repository, repository_id, candidate):
    rows = pages(client, prefix + "/pulls?state=open&per_page=100")
    identity = []
    for row in rows:
        require(row.get("state") == "open" and type(row.get("number")) is int
                and row["number"] > 0,
                "OPEN_PR_IDENTITY_UNKNOWN")
        sides = []
        for side in ("head", "base"):
            obj = object_(row.get(side))
            ref = obj.get("ref")
            side_repo = object_(obj.get("repo"))
            name = side_repo.get("full_name")
            side_id = side_repo.get("id")
            require(branch_name(ref) and repo_name(name)
                    and type(side_id) is int and side_id > 0,
                    "OPEN_PR_IDENTITY_UNKNOWN")
            same_id = side_id == repository_id
            same_name = name.casefold() == repository.casefold()
            require(same_id == same_name, "OPEN_PR_REPOSITORY_CONFLICT")
            sides.append((side_id, name.casefold(), ref, sha(obj.get("sha"))))
            require(not (same_id and ref == candidate), "OPEN_PR_DEPENDENCY")
        identity.append((row["id"], row["number"], tuple(sides)))
    require(len({item[1] for item in identity}) == len(identity), "OPEN_PR_NUMBER_COLLISION")
    return sorted(identity)


def post_merge_ci(client, prefix, repository, repository_id, target, integration, requirements):
    # This list is *declared*, not proof it covers all governing CI. No empty
    # list/N/A exemption can establish passing post-merge CI here.
    require(isinstance(requirements, dict) and bool(requirements), "CI_POLICY_MISSING")
    require(len(requirements) <= MAX_WORKFLOWS, "CI_POLICY_LIMIT")
    results = []
    for workflow_id, job_names in sorted(requirements.items()):
        require(type(workflow_id) is int and workflow_id > 0
                and isinstance(job_names, tuple) and bool(job_names)
                and all(isinstance(n, str) and n for n in job_names)
                and len(job_names) == len(set(job_names)), "CI_POLICY_MALFORMED")
        require(len(job_names) <= MAX_REQUIRED_JOBS, "CI_POLICY_LIMIT")
        query = urlencode({"head_sha": integration, "event": "push", "per_page": 100})
        runs = pages(client, f"{prefix}/actions/workflows/{workflow_id}/runs?{query}",
                     collection="workflow_runs")
        matched = []
        for run in runs:
            require(same_positive_id(run.get("workflow_id"), workflow_id)
                    and run.get("event") == "push"
                    and run.get("head_sha") == integration
                    and object_(run.get("repository")).get("full_name") == repository
                    and same_positive_id(object_(run.get("repository")).get("id"), repository_id),
                    "CI_RUN_IDENTITY_MISMATCH")
            require(branch_name(run.get("head_branch")),
                    "CI_RUN_BRANCH_UNKNOWN")
            if run["head_branch"] == target:
                matched.append(run)
        # Do not choose a favorable run from multiple conflicting executions.
        require(len(matched) == 1, "CI_RUN_MISSING_OR_AMBIGUOUS")
        run = matched[0]
        require(run.get("status") == "completed" and run.get("conclusion") == "success",
                "CI_RUN_NOT_SUCCESS")
        attempt = run.get("run_attempt")
        require(type(attempt) is int and attempt > 0, "CI_ATTEMPT_UNKNOWN")
        jobs = pages(client, f"{prefix}/actions/runs/{run['id']}/attempts/{attempt}/jobs?per_page=100",
                     collection="jobs")
        job_ids = []
        for name in job_names:
            found = [job for job in jobs if job.get("name") == name]
            require(len(found) == 1, "CI_JOB_MISSING_OR_AMBIGUOUS")
            job = found[0]
            require(job.get("head_sha") == integration
                    and same_positive_id(job.get("run_id"), run["id"])
                    and same_positive_id(job.get("run_attempt"), attempt), "CI_JOB_IDENTITY_MISMATCH")
            require(job.get("status") == "completed" and job.get("conclusion") == "success",
                    "CI_JOB_NOT_SUCCESS")
            job_ids.append((name, job["id"]))
        results.append((workflow_id, run["id"], attempt, tuple(job_ids)))
    run_ids = [item[1] for item in results]
    all_job_ids = [job_id for item in results for _, job_id in item[3]]
    require(len(run_ids) == len(set(run_ids))
            and len(all_job_ids) == len(set(all_job_ids)), "CI_IDENTITY_COLLISION")
    return results


def collect(client, repository, pr, target, candidate, requirements):
    receipt = {"repository": repository, "pr": pr, "target": target, "candidate": candidate,
               "decision": "HOLD", "apply_authorized": False, "remote_observed": False,
               "reason": "UNOBSERVED", "observations": {}}
    try:
        require(repo_name(repository) and type(pr) is int and pr > 0
                and branch_name(target) and branch_name(candidate) and target != candidate,
                "INVALID_REQUEST")
        prefix = "repos/" + repository
        meta = object_(client.get(prefix))
        require(type(meta.get("id")) is int and meta["id"] > 0
                and meta.get("full_name") == repository and meta.get("archived") is False
                and meta.get("disabled") is False and meta.get("default_branch") == target,
                "REPOSITORY_SCOPE_UNKNOWN")
        endpoint = f"{prefix}/pulls/{pr}"
        original = pr_identity(client.get(endpoint), repository, meta["id"], pr, target, candidate)
        head, integration, merged_at, pr_id = original
        target_tip, target_protected = branch_identity(client, prefix, target)
        candidate_tip, protected = branch_identity(client, prefix, candidate)
        receipt["observations"].update(merged_head=head, integration=integration,
                                       target_tip=target_tip, candidate_tip=candidate_tip,
                                       repository_id=meta["id"], pr_id=pr_id)
        require(candidate_tip == head, "CANDIDATE_TIP_CHANGED")
        require(not protected, "CANDIDATE_PROTECTED")
        rules = client.get(f"{prefix}/rules/branches/{quote(candidate, safe='')}")
        require(isinstance(rules, list) and not rules, "CANDIDATE_RULES_OR_UNKNOWN")
        deps = open_prs(client, prefix, repository, meta["id"], candidate)
        ci = post_merge_ci(client, prefix, repository, meta["id"], target, integration, requirements)
        # Reobserve all decision-bearing remote identities. This is drift
        # detection, not atomic remote writer exclusion.
        require(pr_identity(client.get(endpoint), repository, meta["id"], pr, target, candidate)
                == (head, integration, merged_at, pr_id), "PR_CHANGED")
        current_meta = object_(client.get(prefix))
        require(same_positive_id(current_meta.get("id"), meta["id"])
                and current_meta.get("archived") is False
                and current_meta.get("disabled") is False
                and all(current_meta.get(key) == meta.get(key) for key in
                        ("full_name", "default_branch")),
                "REPOSITORY_SCOPE_CHANGED")
        require(branch_identity(client, prefix, target) == (target_tip, target_protected)
                and branch_identity(client, prefix, candidate) == (candidate_tip, protected),
                "BRANCH_CHANGED")
        require(client.get(f"{prefix}/rules/branches/{quote(candidate, safe='')}") == [],
                "CANDIDATE_RULES_CHANGED")
        require(open_prs(client, prefix, repository, meta["id"], candidate) == deps, "DEPENDENCIES_CHANGED")
        require(post_merge_ci(client, prefix, repository, meta["id"], target, integration, requirements)
                == ci, "CI_CHANGED")
        receipt["observations"].update(open_pr_count=len(deps), declared_ci_runs=ci)
        receipt.update(remote_observed=True, reason="LOCAL_AUTHORITY_AND_POLICY_UNVERIFIED")
    except Unknown as error:
        receipt["reason"] = str(error)
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired):
        receipt["reason"] = "GITHUB_OBSERVATION_FAILED"
    return receipt


def parse_requirements(raw=None, jobs=None):
    requirements = {}
    if raw is not None:
        for k, v in object_(strict_json(raw)).items():
            require(k.isdecimal() and str(int(k)) == k and isinstance(v, list),
                    "CI_POLICY_MALFORMED")
            requirements[int(k)] = tuple(v)
    else:
        require(isinstance(jobs, list) and bool(jobs), "CI_POLICY_MISSING")
        for entry in jobs:
            key, sep, name = entry.partition(":")
            require(sep and key.isdecimal() and str(int(key)) == key and name,
                    "CI_POLICY_MALFORMED")
            workflow = int(key)
            requirements[workflow] = requirements.get(workflow, ()) + (name,)
    return requirements


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--candidate", required=True)
    ci = parser.add_mutually_exclusive_group(required=True)
    ci.add_argument("--ci-json",
                    help='Declared workflow ID to required job names, e.g. {"123":["test"]}')
    ci.add_argument("--ci-job", action="append",
                    help="Repeatable WORKFLOW_ID:JOB_NAME (shell-safe alternative to JSON)")
    args = parser.parse_args()
    try:
        requirements = parse_requirements(args.ci_json, args.ci_job)
        result = collect(GhReadOnly(), args.repository, args.pr, args.target,
                         args.candidate, requirements)
    except (Unknown, ValueError, TypeError):
        result = {"repository": args.repository, "pr": args.pr, "target": args.target,
                  "candidate": args.candidate, "decision": "HOLD",
                  "apply_authorized": False, "remote_observed": False,
                  "reason": "CI_POLICY_MALFORMED", "observations": {}}
    print(json.dumps(result, sort_keys=True))
    # Deliberately nonzero even if remote observations pass: no apply authority.
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
