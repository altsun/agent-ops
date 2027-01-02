#!/usr/bin/env python3
"""Read-only GitHub metadata collector for the merge gate.

Only repository metadata, workflow job metadata, changed file bytes and
structured reviewer attestations are read.  No pull-request code, artifact or
workflow output is executed by this module.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping
from typing import Any

POLICY_BEGIN = "<!-- agent-ops-review-verdict:v1:begin -->"
POLICY_END = "<!-- agent-ops-review-verdict:v1:end -->"


class EvidenceUnavailable(RuntimeError):
    """Evidence could not be observed yet; this is a HOLD, not PASS."""


class EvidenceInvalid(RuntimeError):
    """Observed evidence is malformed, ambiguous or bound to another object."""


def strict_json(text: str) -> Any:
    """Decode JSON while rejecting duplicate keys and non-finite numbers."""

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def constant(_value: str) -> Any:
        raise ValueError("non-finite JSON number")

    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


class GitHubClient:
    def __init__(
        self,
        token: str,
        api_url: str = "https://api.github.com",
        *,
        attempts: int = 3,
        timeout: int = 30,
    ) -> None:
        if not token or any(ch.isspace() for ch in token):
            raise ValueError("GitHub token is missing or malformed")
        if attempts < 1 or attempts > 3:
            raise ValueError("attempt budget must be between 1 and 3")
        self.token = token
        self.api_url = api_url.rstrip("/")
        self.attempts = attempts
        self.timeout = timeout
        self.last_headers: dict[str, str] = {}

    def _url(self, path: str, params: Mapping[str, Any] | None = None) -> str:
        url = path if path.startswith("http://") or path.startswith("https://") else self.api_url + path
        if params:
            query = urllib.parse.urlencode(params)
            url += ("&" if "?" in url else "?") + query
        return url

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        body: Mapping[str, Any] | None = None,
        raw: bool = False,
        allow_not_found: bool = False,
    ) -> bytes | None:
        url = self._url(path, params)
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {
            "Accept": "application/vnd.github.raw" if raw else "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agent-ops-merge-gate/1",
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        last_error: Exception | None = None
        for attempt in range(self.attempts):
            request = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    payload = response.read()
                    self.last_headers = {key.lower(): value for key, value in response.headers.items()}
                    if raw:
                        return payload
                    return payload
            except urllib.error.HTTPError as error:
                payload = error.read(65536)
                status = error.code
                if status == 404 and allow_not_found:
                    return None
                retry_after = error.headers.get("Retry-After")
                limited = status in (403, 429) and (
                    error.headers.get("X-RateLimit-Remaining") == "0" or status == 429
                )
                transient = status in (429, 500, 502, 503, 504)
                if limited and status == 403:
                    raise EvidenceUnavailable("GitHub rate limit or quota exhausted") from error
                if transient and attempt + 1 < self.attempts:
                    delay = 1.0 + attempt
                    if retry_after and retry_after.isdigit() and int(retry_after) <= 5:
                        delay = float(retry_after)
                    time.sleep(delay)
                    last_error = error
                    continue
                message = ""
                try:
                    parsed = strict_json(payload.decode("utf-8"))
                    if isinstance(parsed, dict) and isinstance(parsed.get("message"), str):
                        message = parsed["message"][:300]
                except (UnicodeDecodeError, ValueError):
                    pass
                if status == 404:
                    raise EvidenceUnavailable("GitHub object not found") from error
                raise EvidenceUnavailable(
                    f"GitHub API request failed ({status}): {message or 'unavailable'}"
                ) from error
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                last_error = error
                if attempt + 1 < self.attempts:
                    time.sleep(1.0 + attempt)
                    continue
        raise EvidenceUnavailable("GitHub API is unavailable") from last_error

    def get_json(
        self,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        allow_not_found: bool = False,
    ) -> Any:
        payload = self._request("GET", path, params=params, allow_not_found=allow_not_found)
        if payload is None:
            return None
        try:
            return strict_json(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            raise EvidenceInvalid("GitHub returned malformed JSON") from error

    def get_pages(
        self,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        max_pages: int = 20,
    ) -> list[Any]:
        result: list[Any] = []
        url = self._url(path, params)
        for _ in range(max_pages):
            payload = self._request("GET", url)
            assert payload is not None
            try:
                parsed = strict_json(payload.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as error:
                raise EvidenceInvalid("GitHub returned malformed paginated JSON") from error
            if not isinstance(parsed, list):
                raise EvidenceInvalid("GitHub paginated response is not a list")
            result.extend(parsed)
            next_url = self._next_link(payload)
            if not next_url:
                return result
            url = next_url
        raise EvidenceInvalid("GitHub pagination bound exceeded")

    def get_object_items(
        self,
        path: str,
        key: str,
        *,
        params: Mapping[str, Any] | None = None,
        max_pages: int = 10,
    ) -> list[Any]:
        result: list[Any] = []
        url = self._url(path, params)
        for _ in range(max_pages):
            payload = self._request("GET", url)
            assert payload is not None
            try:
                parsed = strict_json(payload.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as error:
                raise EvidenceInvalid("GitHub returned malformed paginated object JSON") from error
            if not isinstance(parsed, Mapping):
                raise EvidenceInvalid("GitHub paginated object response is not an object")
            items = parsed.get(key)
            if not isinstance(items, list):
                raise EvidenceInvalid("GitHub paginated object has no list at the expected key")
            result.extend(items)
            next_url = self._next_link(payload)
            if not next_url:
                return result
            url = next_url
        raise EvidenceInvalid("GitHub object pagination bound exceeded")

    def _next_link(self, payload: bytes) -> str | None:
        link = self.last_headers.get("link")
        if not link:
            return None
        match = re.search(r'<([^>]+)>;\s*rel="next"', link)
        return match.group(1) if match else None

    def post_json(self, path: str, body: Mapping[str, Any]) -> Any:
        payload = self._request("POST", path, body=body)
        if payload is None:
            raise EvidenceUnavailable("GitHub POST returned no body")
        try:
            return strict_json(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            raise EvidenceInvalid("GitHub POST returned malformed JSON") from error

    def get_raw(self, repository: str, path: str, ref: str) -> bytes | None:
        quoted_path = urllib.parse.quote(path, safe="/")
        quoted_ref = urllib.parse.quote(ref, safe="")
        return self._request(
            "GET",
            f"/repos/{repository}/contents/{quoted_path}?ref={quoted_ref}",
            raw=True,
            allow_not_found=True,
        )

    def get_content_json(self, repository: str, path: str, ref: str) -> Any:
        raw = self.get_raw(repository, path, ref)
        if raw is None:
            return None
        try:
            return strict_json(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as error:
            raise EvidenceInvalid("GitHub file content is not strict UTF-8 JSON") from error


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require_mapping(value: Any, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise EvidenceInvalid(f"{name} is not an object")
    return value


def _normalize_run(run: Mapping[str, Any], target_pr: int, repository: str) -> dict[str, Any] | None:
    if run.get("repository") is None or not isinstance(run.get("repository"), Mapping):
        return None
    if run["repository"].get("full_name") != repository:
        return None
    if run.get("event") != "pull_request":
        return None
    head_sha = run.get("head_sha")
    if not isinstance(head_sha, str) or len(head_sha) != 40:
        return None
    associated = run.get("pull_requests")
    if isinstance(associated, list):
        numbers = [item.get("number") for item in associated if isinstance(item, Mapping)]
        if numbers and target_pr not in numbers:
            return None
    return {
        "id": run.get("id"),
        "run_attempt": run.get("run_attempt"),
        "run_number": run.get("run_number"),
        "created_at": run.get("created_at"),
        "head_sha": head_sha,
        "event": run.get("event"),
        "status": run.get("status"),
        "conclusion": run.get("conclusion"),
        "repository": repository,
        "pull_request_number": target_pr,
        "workflow_id": run.get("workflow_id"),
        "path": run.get("path"),
    }


def _jobs_for_attempt(
    client: GitHubClient, repository: str, run_id: int, attempt: int
) -> list[dict[str, Any]]:
    jobs = client.get_object_items(
        f"/repos/{repository}/actions/runs/{run_id}/attempts/{attempt}/jobs",
        "jobs",
        params={"per_page": 100},
        max_pages=10,
    )
    normalized: list[dict[str, Any]] = []
    for job in jobs:
        if not isinstance(job, Mapping):
            raise EvidenceInvalid("workflow job is not an object")
        normalized.append(
            {
                "id": job.get("id"),
                "name": job.get("name"),
                "head_sha": job.get("head_sha"),
                "run_id": job.get("run_id"),
                "run_attempt": job.get("run_attempt"),
                "status": job.get("status"),
                "conclusion": job.get("conclusion"),
                "html_url": job.get("html_url"),
            }
        )
    return normalized


def _workflow_runs(
    client: GitHubClient,
    repository: str,
    workflow_id: int,
    sha: str,
    pr: int,
) -> list[Any]:
    try:
        return client.get_object_items(
            f"/repos/{repository}/actions/workflows/{workflow_id}/runs",
            "workflow_runs",
            params={"head_sha": sha, "event": "pull_request", "per_page": 100},
            max_pages=5,
        )
    except EvidenceUnavailable as error:
        if "not found" in str(error):
            return []
        raise


def _run_associated_with_pr(
    client: GitHubClient,
    repository: str,
    run: Mapping[str, Any],
    pr: int,
    cache: dict[str, set[int]],
) -> bool:
    associated = run.get("pull_requests")
    if isinstance(associated, list) and associated:
        return any(
            isinstance(item, Mapping) and item.get("number") == pr for item in associated
        )
    head_repo = run.get("head_repository")
    head_branch = run.get("head_branch")
    head_sha = run.get("head_sha")
    if (
        not isinstance(head_repo, Mapping)
        or not isinstance(head_repo.get("full_name"), str)
        or not isinstance(head_branch, str)
        or not isinstance(head_sha, str)
    ):
        return False
    head_owner = head_repo["full_name"].split("/", 1)[0]
    cache_key = f"{head_repo['full_name']}:{head_branch}:{head_sha}"
    if cache_key not in cache:
        pulls = client.get_json(
            f"/repos/{repository}/pulls",
            params={"head": f"{head_owner}:{head_branch}", "state": "open", "per_page": 100},
            allow_not_found=True,
        )
        cache[cache_key] = {
            item.get("number")
            for item in (pulls if isinstance(pulls, list) else [])
            if isinstance(item, Mapping)
            and type(item.get("number")) is int
            and isinstance(item.get("head"), Mapping)
            and item["head"].get("sha") == head_sha
        }
    return pr in cache[cache_key]


def _review_records(
    client: GitHubClient,
    repository: str,
    pr: int,
    head_sha: str,
    allowed_associations: set[str],
) -> list[dict[str, Any]]:
    comments = client.get_pages(
        f"/repos/{repository}/issues/{pr}/comments",
        params={"per_page": 100},
        max_pages=5,
    )
    records: list[dict[str, Any]] = []
    for comment in comments:
        if not isinstance(comment, Mapping):
            raise EvidenceInvalid("PR comment is not an object")
        body = comment.get("body")
        if not isinstance(body, str):
            continue
        if comment.get("author_association") not in allowed_associations:
            # Untrusted commenters cannot suppress a merge by quoting or
            # malformedly copying the structured attestation marker.
            continue
        if POLICY_BEGIN not in body and POLICY_END not in body:
            continue
        blocks = re.findall(
            re.escape(POLICY_BEGIN) + r"(.*?)" + re.escape(POLICY_END),
            body,
            flags=re.DOTALL,
        )
        if (
            body.count(POLICY_BEGIN) != len(blocks)
            or body.count(POLICY_END) != len(blocks)
        ):
            records.append(
                {
                    "repository": repository,
                    "pr": pr,
                    "head_sha": head_sha,
                    "schema_version": 0,
                    "reviewer": "<malformed-attestation>",
                }
            )
            continue
        user = comment.get("user") if isinstance(comment.get("user"), Mapping) else {}
        for block in blocks:
            try:
                attestation = strict_json(block.strip())
            except ValueError:
                records.append(
                    {
                        "repository": repository,
                        "pr": pr,
                        "head_sha": head_sha,
                        "schema_version": 0,
                        "reviewer": "<malformed-attestation>",
                    }
                )
                continue
            if not isinstance(attestation, Mapping):
                records.append(
                    {
                        "repository": repository,
                        "pr": pr,
                        "head_sha": head_sha,
                        "schema_version": 0,
                        "reviewer": "<malformed-attestation>",
                    }
                )
                continue
            record = dict(attestation)
            record["comment_id"] = comment.get("id")
            record["comment_author_login"] = user.get("login")
            record["author_association"] = comment.get("author_association")
            if record.get("reviewer_login") != user.get("login"):
                record["schema_version"] = 0
                record["reviewer"] = "<reviewer-login-mismatch>"
            records.append(record)
    return records


def _follow_up_evidence(
    client: GitHubClient,
    repository: str,
    reviews: list[dict[str, Any]],
    policy: Mapping[str, Any] | None,
) -> list[dict[str, Any]]:
    """Read the follow-up issues/PRs referenced by review findings."""
    if not isinstance(policy, Mapping):
        return []
    config = policy.get("findings_policy")
    if not isinstance(config, Mapping):
        return []
    trusted = config.get("trusted_repository")
    maximum = config.get("max_follow_up_evidence", 128)
    if not isinstance(trusted, str) or type(maximum) is not int or not 1 <= maximum <= 256:
        raise EvidenceInvalid("findings policy follow-up bounds are invalid")
    allowed_repositories = {repository, trusted}
    references: dict[tuple[str, int], Any] = {}
    for record in reviews:
        findings = record.get("findings")
        if not isinstance(findings, list):
            continue
        for finding in findings:
            if not isinstance(finding, Mapping):
                continue
            follow_ups = finding.get("follow_ups")
            if not isinstance(follow_ups, list):
                continue
            for reference in follow_ups:
                if not isinstance(reference, Mapping):
                    continue
                target_repository = reference.get("repository")
                number = reference.get("number")
                if (
                    not isinstance(target_repository, str)
                    or type(number) is not int
                    or number < 1
                    or target_repository not in allowed_repositories
                ):
                    continue
                key = (target_repository, number)
                if key in references and references[key] != reference.get("kind"):
                    raise EvidenceInvalid("follow-up reference is declared with conflicting kinds")
                references[key] = reference.get("kind")
                if len(references) > maximum:
                    raise EvidenceInvalid("follow-up references exceed the policy bound")
    result: list[dict[str, Any]] = []
    for (target_repository, number), _declared_kind in references.items():
        data = client.get_json(
            f"/repos/{target_repository}/issues/{number}",
            allow_not_found=True,
        )
        if data is None:
            # The evaluator records absent evidence as a hold, never as a pass.
            continue
        if not isinstance(data, Mapping):
            raise EvidenceInvalid("follow-up object is not an object")
        pull = data.get("pull_request")
        is_pr = isinstance(pull, Mapping)
        merged_at = pull.get("merged_at") if isinstance(pull, Mapping) else None
        labels_raw = data.get("labels")
        labels: list[Any] | None = None
        if isinstance(labels_raw, list):
            labels = [
                label.get("name")
                for label in labels_raw
                if isinstance(label, Mapping) and isinstance(label.get("name"), str)
            ]
        result.append(
            {
                "repository": target_repository,
                "number": number,
                "kind": "pr" if is_pr else "issue",
                "state": data.get("state"),
                "state_reason": data.get("state_reason"),
                "merged": is_pr and isinstance(merged_at, str) and bool(merged_at),
                "labels": labels,
                "title": data.get("title"),
                "body": data.get("body"),
                "author_association": data.get("author_association"),
                "url": data.get("html_url"),
            }
        )
    return result


def collect_evidence(
    client: GitHubClient,
    repository: str,
    pr: int,
    profile: Mapping[str, Any],
    *,
    expected_head_sha: str | None = None,
    policy: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Return normalized evidence, context and the PR object."""
    pr_data = _require_mapping(
        client.get_json(f"/repos/{repository}/pulls/{pr}"),
        "pull request",
    )
    if pr_data.get("number") != pr:
        raise EvidenceInvalid("pull request number does not match")
    if pr_data.get("state") != "open":
        raise EvidenceUnavailable("pull request is not open")
    base = _require_mapping(pr_data.get("base"), "pull request base")
    head = _require_mapping(pr_data.get("head"), "pull request head")
    base_repo = _require_mapping(base.get("repo"), "base repository")
    if base_repo.get("full_name") != repository:
        raise EvidenceInvalid("pull request base repository does not match")
    head_sha = head.get("sha")
    base_sha = base.get("sha")
    author = pr_data.get("user") if isinstance(pr_data.get("user"), Mapping) else {}
    if not isinstance(head_sha, str) or len(head_sha) != 40 or not isinstance(base_sha, str):
        raise EvidenceInvalid("pull request revisions are malformed")
    if expected_head_sha is not None and expected_head_sha != head_sha:
        raise EvidenceUnavailable(
            "pull request HEAD advanced beyond the event revision"
        )
    context = {
        "repository": repository,
        "pr": pr,
        "head_sha": head_sha,
        "base_sha": base_sha,
        "event": "pull_request",
        "draft": pr_data.get("draft") is True,
        "author_login": author.get("login"),
    }
    if profile.get("base_branch") != base.get("ref"):
        raise EvidenceInvalid("profile base branch does not match the pull request base")
    local_path = (profile.get("local_profile") or {}).get("path")
    if not isinstance(local_path, str):
        raise EvidenceInvalid("profile local_profile path is invalid")
    local = client.get_content_json(repository, local_path, base_sha)
    if local is None:
        raise EvidenceUnavailable("consumer local profile is absent at the base revision")
    if not isinstance(local, Mapping):
        raise EvidenceInvalid("consumer local profile is not an object")
    try:
        from decision import apply_local_profile

        merged_profile = apply_local_profile(profile, local)
    except ValueError as error:
        raise EvidenceInvalid(str(error)) from error

    head_repo = head.get("repo") if isinstance(head.get("repo"), Mapping) else {}
    head_repo_full = (
        head_repo.get("full_name")
        if isinstance(head_repo.get("full_name"), str)
        else repository
    )
    pr_cache: dict[str, set[int]] = {}
    workflows: list[dict[str, Any]] = []
    for requirement in merged_profile.get("required_workflows", []):
        if not isinstance(requirement, Mapping):
            raise EvidenceInvalid("required workflow requirement is malformed")
        workflow_id = requirement.get("workflow_id")
        path = requirement.get("path")
        if type(workflow_id) is not int or not isinstance(path, str):
            raise EvidenceInvalid("required workflow identity is malformed")
        file_bytes = client.get_raw(head_repo_full, path, head_sha)
        runs_raw = _workflow_runs(client, repository, workflow_id, head_sha, pr)
        runs: list[dict[str, Any]] = []
        for run in runs_raw:
            if not isinstance(run, Mapping):
                raise EvidenceInvalid("workflow run is not an object")
            if run.get("workflow_id") != workflow_id:
                continue
            if run.get("path") != path:
                continue
            if not _run_associated_with_pr(client, repository, run, pr, pr_cache):
                continue
            normalized = _normalize_run(run, pr, repository)
            if normalized is None:
                continue
            attempt = normalized.get("run_attempt")
            run_id = normalized.get("id")
            if type(attempt) is not int or type(run_id) is not int:
                raise EvidenceInvalid("workflow run identity is malformed")
            normalized["jobs"] = _jobs_for_attempt(client, repository, run_id, attempt)
            runs.append(normalized)
        workflows.append(
            {
                "workflow_id": workflow_id,
                "path": path,
                "file_sha256": _sha256(file_bytes) if file_bytes is not None else None,
                "runs": runs,
            }
        )
    review_config = merged_profile.get("required_review")
    allowed_associations: set[str] = set()
    if isinstance(review_config, Mapping) and isinstance(
        review_config.get("allowed_associations"), list
    ):
        allowed_associations = {
            item for item in review_config["allowed_associations"] if isinstance(item, str)
        }
    reviews = _review_records(
        client, repository, pr, head_sha, allowed_associations
    )
    advisory: list[dict[str, Any]] = []
    for item in merged_profile.get("advisory_workflows", []):
        if not isinstance(item, Mapping):
            continue
        workflow_id = item.get("workflow_id")
        if type(workflow_id) is not int:
            continue
        try:
            runs_raw = _workflow_runs(client, repository, workflow_id, head_sha, pr)
        except EvidenceUnavailable:
            continue
        associated = [
            run for run in runs_raw
            if isinstance(run, Mapping)
            and run.get("workflow_id") == workflow_id
            and _run_associated_with_pr(client, repository, run, pr, pr_cache)
        ]
        associated.sort(key=lambda run: (str(run.get("created_at", "")), int(run.get("run_attempt", 0))))
        latest = associated[-1] if associated else None
        advisory.append(
            {
                "workflow_id": workflow_id,
                "name": item.get("name"),
                "path": item.get("path"),
                "run_id": latest.get("id") if isinstance(latest, Mapping) else None,
                "status": latest.get("status") if isinstance(latest, Mapping) else "MISSING",
                "conclusion": latest.get("conclusion") if isinstance(latest, Mapping) else None,
                "mandatory": False,
            }
        )
    follow_ups = _follow_up_evidence(client, repository, reviews, policy)
    evidence = {
        "repository": repository,
        "pr": pr,
        "head_sha": head_sha,
        "workflows": workflows,
        "reviews": reviews,
        "advisory": advisory,
        "follow_ups": follow_ups,
    }
    return evidence, context, dict(merged_profile)