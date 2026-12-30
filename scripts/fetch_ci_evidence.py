"""Fetch and normalize the exact tag-CI evidence required by the release gate.

Only a completed successful `checks` workflow run for the exact repository,
tag-push event, tag name and full commit is accepted. Missing, pending, failed,
mismatched or malformed evidence never falls back to a branch run.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from release_http import PaginationError, checked_next, valid_ref_name

EXPECTED_WORKFLOW = "checks"
EXPECTED_WORKFLOW_PATH = ".github/workflows/ci.yml"
ACTIVE_STATUSES = {"queued", "in_progress", "waiting", "pending", "requested"}
COMMIT_RE_LENGTHS = {40, 64}
REPOSITORY_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class CiEvidenceError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def require(condition: Any, code: str) -> None:
    if not condition:
        raise CiEvidenceError(code)


def validate_repository_value(value: Any) -> str:
    require(isinstance(value, str) and REPOSITORY_RE.fullmatch(value), "invalid_repository")
    owner, repository = value.split("/", 1)
    require(owner not in {".", ".."} and repository not in {".", ".."}, "invalid_repository")
    return value


def validate_commit_value(value: Any) -> str:
    require(
        isinstance(value, str)
        and len(value) in COMMIT_RE_LENGTHS
        and all(ch in "0123456789abcdef" for ch in value),
        "invalid_commit",
    )
    return value


def _api_url(value: str) -> str:
    parsed = urllib.parse.urlparse(value)
    host = parsed.hostname or ""
    loopback = host in LOOPBACK_HOSTS
    require(
        value.rstrip("/") == "https://api.github.com"
        or (parsed.scheme == "http" and loopback and parsed.path in ("", "/")),
        "invalid_api_url",
    )
    require(
        bool(parsed.netloc)
        and not parsed.username
        and not parsed.password
        and not parsed.query
        and not parsed.fragment
        and not any(ord(ch) < 0x20 or ch == " " for ch in value),
        "invalid_api_url",
    )
    return value.rstrip("/")


def select_ci_evidence(runs: Any, repository: str, tag: str, commit: str) -> dict[str, Any]:
    require(isinstance(runs, list), "ci_invalid_response")
    validate_repository_value(repository)
    validate_commit_value(commit)
    require(isinstance(tag, str) and tag.startswith("v"), "invalid_tag")
    matches: list[dict[str, Any]] = []
    identities: set[tuple[int, int]] = set()
    repository_id: int | None = 1450053763 if repository == "altsun/agent-ops" else None
    for run in runs:
        require(isinstance(run, dict), "ci_invalid_response")
        # Validate every row before classifying it as unrelated. An unknown
        # later row can otherwise conceal a newer exact pending/failed run.
        name, path = run.get("name"), run.get("path")
        require(isinstance(name, str) and bool(name.strip()) and name.isprintable(),
                "ci_invalid_workflow_name")
        require(isinstance(path, str), "ci_invalid_workflow_path")
        workflow_path, sep, ref = path.partition("@")
        require(re.fullmatch(r"\.github/workflows/[^/@\s]+\.ya?ml", workflow_path)
                and (not sep or valid_ref_name(ref)), "ci_invalid_workflow_path")
        require(valid_ref_name(run.get("head_branch")), "ci_invalid_head_branch")
        require(run.get("event") == "push" and run.get("head_sha") == commit,
                "ci_query_mismatch")
        for field in ("repository", "head_repository"):
            identity = run.get(field)
            require(isinstance(identity, dict) and identity.get("full_name") == repository,
                    "ci_repository_mismatch")
            candidate_id = identity.get("id")
            require(type(candidate_id) is int and candidate_id > 0, "ci_invalid_repository_id")
            if repository_id is None:
                repository_id = candidate_id
            require(candidate_id == repository_id, "ci_repository_mismatch")
        require(type(run.get("id")) is int and run["id"] > 0, "ci_invalid_run_id")
        require(type(run.get("run_attempt")) is int and run["run_attempt"] > 0,
                "ci_invalid_run_attempt")
        run_identity = (run["id"], run["run_attempt"])
        require(run_identity not in identities, "ci_duplicate_run_attempt")
        identities.add(run_identity)
        if (
            name == EXPECTED_WORKFLOW
            and path in (
                EXPECTED_WORKFLOW_PATH,
                EXPECTED_WORKFLOW_PATH + "@" + tag,
                EXPECTED_WORKFLOW_PATH + "@refs/tags/" + tag,
            )
            and run["head_branch"] == tag
        ):
            matches.append(run)
    require(bool(matches), "ci_missing")
    matches.sort(
        key=lambda run: (
            run.get("id") if type(run.get("id")) is int else -1,
            run.get("run_attempt") if type(run.get("run_attempt")) is int else -1,
        )
    )
    run = matches[-1]
    require(type(run.get("id")) is int and run["id"] > 0, "ci_invalid_run_id")
    require(type(run.get("run_attempt")) is int and run["run_attempt"] > 0, "ci_invalid_run_attempt")
    require(isinstance(run.get("html_url"), str) and bool(run["html_url"]), "ci_invalid_url")
    status = run.get("status")
    require(isinstance(status, str), "ci_invalid_status")
    if status in ACTIVE_STATUSES:
        raise CiEvidenceError("ci_pending")
    require(status == "completed", "ci_invalid_status")
    conclusion = run.get("conclusion")
    require(isinstance(conclusion, str) and bool(conclusion), "ci_invalid_conclusion")
    if conclusion != "success":
        raise CiEvidenceError("ci_not_success:" + conclusion)
    expected_url = f"https://github.com/{repository}/actions/runs/{run['id']}"
    require(run["html_url"] == expected_url, "ci_invalid_url")
    return {
        "repository": repository,
        "workflow": EXPECTED_WORKFLOW,
        "workflow_path": EXPECTED_WORKFLOW_PATH,
        "event": "push",
        "head_sha": commit,
        "head_branch": tag,
        "run_id": run["id"],
        "run_attempt": run["run_attempt"],
        "status": "completed",
        "conclusion": "success",
        "html_url": run["html_url"],
    }


class GitHubRunsClient:
    def __init__(self, api_url: str, token: str) -> None:
        self.api_url = _api_url(api_url)
        require(bool(token), "ci_token_missing")
        if urllib.parse.urlparse(self.api_url).hostname in LOOPBACK_HOSTS:
            require(token == "synthetic", "ci_loopback_requires_synthetic_token")
        self.token = token

    def list_runs(self, repository: str, commit: str) -> list[dict[str, Any]]:
        validate_repository_value(repository)
        validate_commit_value(commit)
        runs: list[dict[str, Any]] = []
        seen: set[int] = set()
        total: int | None = None
        for page in range(1, 11):
            query = urllib.parse.urlencode(
                {"head_sha": commit, "event": "push", "per_page": 100, "page": page}
            )
            url = f"{self.api_url}/repos/{repository}/actions/runs?{query}"
            request = urllib.request.Request(
                url,
                headers={
                    "Accept": "application/vnd.github+json",
                    "Authorization": f"Bearer {self.token}",
                    "X-GitHub-Api-Version": "2022-11-28",
                    "User-Agent": "agent-ops-release-gate",
                },
            )
            opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({}), _RejectRedirects()
            )
            try:
                with opener.open(request, timeout=30) as response:
                    require(response.status == 200, "ci_api_error")
                    links = response.headers.get_all("Link", [])
                    require(len(links) <= 1, "ci_invalid_pagination_link")
                    link = links[0] if links else None
                    raw = response.read(10 * 1024 * 1024 + 1)
                    require(len(raw) <= 10 * 1024 * 1024, "ci_response_too_large")
                    payload = json.loads(raw.decode("utf-8"))
            except urllib.error.HTTPError as error:
                raise CiEvidenceError(f"ci_api_http_{error.code}") from error
            except (
                urllib.error.URLError,
                OSError,
                UnicodeDecodeError,
                json.JSONDecodeError,
            ) as error:
                raise CiEvidenceError("ci_api_unavailable") from error
            require(isinstance(payload, dict), "ci_invalid_response")
            batch = payload.get("workflow_runs")
            require(isinstance(batch, list), "ci_invalid_response")
            require(len(batch) <= 100, "ci_invalid_response")
            count = payload.get("total_count")
            require(type(count) is int and 0 <= count <= 1000, "ci_invalid_pagination_total")
            if total is None:
                total = count
            require(count == total, "ci_pagination_total_mismatch")
            for row in batch:
                require(isinstance(row, dict) and type(row.get("id")) is int and row["id"] > 0,
                        "ci_invalid_run_id")
                require(row["id"] not in seen, "ci_duplicate_run_id")
                seen.add(row["id"])
            runs.extend(batch)
            require(len(runs) <= total, "ci_pagination_total_mismatch")
            try:
                more = checked_next(link, url, page)
            except PaginationError as error:
                raise CiEvidenceError("ci_invalid_pagination_link") from error
            if not more:
                require(len(runs) == total, "ci_pagination_total_mismatch")
                return runs
            require(bool(batch) and len(runs) < total, "ci_pagination_total_mismatch")
        raise CiEvidenceError("ci_pagination_limit")


class _RejectRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def write_evidence(path: Path, evidence: dict[str, Any]) -> None:
    data = (json.dumps(evidence, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with temp.open("wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def fetch_ci_evidence(
    *,
    repository: str,
    tag: str,
    commit: str,
    token: str,
    api_url: str = "https://api.github.com",
    timeout_seconds: float = 900.0,
    poll_seconds: float = 15.0,
) -> dict[str, Any]:
    require(timeout_seconds >= 0, "invalid_timeout")
    require(poll_seconds >= 0, "invalid_poll")
    validate_repository_value(repository)
    validate_commit_value(commit)
    require(isinstance(tag, str) and tag.startswith("v"), "invalid_tag")
    client = GitHubRunsClient(api_url, token)
    deadline = time.monotonic() + timeout_seconds
    while True:
        runs = client.list_runs(repository, commit)
        try:
            return select_ci_evidence(runs, repository, tag, commit)
        except CiEvidenceError as error:
            if error.code not in {"ci_pending", "ci_missing"}:
                raise
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CiEvidenceError("ci_timeout") from error
            time.sleep(min(poll_seconds, remaining))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timeout-seconds", type=float, default=900.0)
    parser.add_argument("--poll-seconds", type=float, default=15.0)
    parser.add_argument("--api-url", default=None)
    args = parser.parse_args(argv)
    try:
        api_url = args.api_url or os.environ.get("GITHUB_API_URL", "https://api.github.com")
        evidence = fetch_ci_evidence(
            repository=args.repository,
            tag=args.tag,
            commit=args.commit,
            token=os.environ.get("GITHUB_TOKEN", ""),
            api_url=api_url,
            timeout_seconds=args.timeout_seconds,
            poll_seconds=args.poll_seconds,
        )
        write_evidence(args.output, evidence)
    except CiEvidenceError as error:
        print(f"Rejected: {error.code}", file=sys.stderr)
        return 1
    print(json.dumps({"ci": "accepted", "run_id": evidence["run_id"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
