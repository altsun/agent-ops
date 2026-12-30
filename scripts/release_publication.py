"""Idempotent GitHub Release publication from a verified release plan.

The planner and executor never overwrite, replace or delete release assets.
An absent release is created as a draft, missing expected assets are uploaded
without clobbering, the draft is published only after exact digest verification,
and an already-published exact release is a no-op. Any mismatch fails closed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from release_http import PaginationError, checked_next, valid_ref_name

ASSET_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
OID_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z")
TAG_RE = re.compile(r"v[0-9A-Za-z._-]+\Z")
REPOSITORY_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


class PublicationError(ValueError):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def require(condition: Any, reason: str) -> None:
    if not condition:
        raise PublicationError(reason)


def validate_repository_value(value: Any) -> str:
    require(isinstance(value, str) and REPOSITORY_RE.fullmatch(value), "invalid_repository")
    owner, repository = value.split("/", 1)
    require(owner not in {".", ".."} and repository not in {".", ".."}, "invalid_repository")
    return value


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _digest(value: Any) -> str | None:
    if isinstance(value, str) and value.startswith("sha256:") and SHA256_RE.fullmatch(value[7:]):
        return value[7:]
    return None


def _reject(reason: str) -> dict[str, Any]:
    return {"action": "reject", "reason": reason, "upload": [], "publish": False}


def _expected_assets(expected: dict[str, Any]) -> dict[str, dict[str, Any]]:
    require(isinstance(expected, dict), "invalid_expected_plan")
    assets = expected.get("assets")
    require(isinstance(assets, list) and bool(assets), "invalid_expected_assets")
    result: dict[str, dict[str, Any]] = {}
    for item in assets:
        require(isinstance(item, dict), "invalid_expected_assets")
        name = item.get("name")
        digest = item.get("sha256")
        size = item.get("size")
        require(isinstance(name, str) and ASSET_NAME_RE.fullmatch(name), "invalid_asset_name")
        require(name not in result, "duplicate_asset_name")
        require(isinstance(digest, str) and SHA256_RE.fullmatch(digest), "invalid_asset_digest")
        require(type(size) is int and size >= 0, "invalid_asset_size")
        result[name] = {"sha256": digest, "size": size}
    return result


def _remote_assets(remote: dict[str, Any]) -> dict[str, dict[str, Any]]:
    assets = remote.get("assets")
    require(isinstance(assets, list), "invalid_remote_release")
    result: dict[str, dict[str, Any]] = {}
    for asset in assets:
        require(isinstance(asset, dict), "invalid_remote_release")
        name = asset.get("name")
        require(isinstance(name, str) and ASSET_NAME_RE.fullmatch(name), "invalid_remote_release")
        require(name not in result, "invalid_remote_release")
        result[name] = asset
    return result


def plan_publication(remote: dict[str, Any] | None, expected: dict[str, Any]) -> dict[str, Any]:
    expected_assets = _expected_assets(expected)
    require(isinstance(expected.get("tag"), str) and expected["tag"], "invalid_expected_plan")
    require(isinstance(expected.get("commit"), str) and expected["commit"], "invalid_expected_plan")
    require(isinstance(expected.get("name"), str), "invalid_expected_plan")
    require(isinstance(expected.get("body"), str), "invalid_expected_plan")
    if remote is None:
        return {
            "action": "create",
            "upload": sorted(expected_assets),
            "publish": True,
        }
    require(isinstance(remote, dict), "invalid_remote_release")
    if remote.get("tag_name") != expected["tag"]:
        return _reject("tag_mismatch")
    if remote.get("target_commitish") != expected["commit"]:
        return _reject("target_mismatch")
    if remote.get("name") != expected["name"]:
        return _reject("name_mismatch")
    if remote.get("body") != expected["body"]:
        return _reject("body_mismatch")
    if remote.get("prerelease") is not False:
        return _reject("prerelease_mismatch")
    draft = remote.get("draft")
    if type(draft) is not bool:
        return _reject("invalid_remote_release")
    remote_assets = _remote_assets(remote)
    unexpected = sorted(set(remote_assets) - set(expected_assets))
    if unexpected:
        return _reject("unexpected_asset")
    mismatch = []
    for name in sorted(set(remote_assets) & set(expected_assets)):
        asset = remote_assets[name]
        if asset.get("state") != "uploaded" or _digest(asset.get("digest")) != expected_assets[name]["sha256"]:
            mismatch.append(name)
        elif type(asset.get("size")) is not int or asset["size"] != expected_assets[name]["size"]:
            mismatch.append(name)
    if mismatch:
        return _reject("asset_mismatch")
    missing = sorted(set(expected_assets) - set(remote_assets))
    if draft:
        return {
            "action": "resume",
            "upload": missing,
            "publish": True,
        }
    if missing:
        return _reject("published_asset_missing")
    return {"action": "noop", "upload": [], "publish": False}


def _validate_api_url(value: str) -> str:
    parsed = urllib.parse.urlparse(value)
    host = parsed.hostname or ""
    loopback = host in LOOPBACK_HOSTS
    require(
        bool(parsed.netloc)
        and not parsed.username
        and not parsed.password
        and not parsed.query
        and not parsed.fragment
        and not any(ord(ch) < 0x20 or ch == " " for ch in value)
        and (value.rstrip("/") == "https://api.github.com"
             or (parsed.scheme == "http" and loopback and parsed.path in ("", "/"))),
        "invalid_api_url",
    )
    return value.rstrip("/")


def _validate_upload_url(value: str, api_url: str, repository: str, release_id: int) -> str:
    require(type(release_id) is int and release_id > 0, "invalid_release_id")
    require(isinstance(value, str) and value.endswith("{?name,label}"), "invalid_upload_url")
    base = value.removesuffix("{?name,label}")
    parsed = urllib.parse.urlparse(base)
    api = urllib.parse.urlparse(api_url)
    if api.hostname in LOOPBACK_HOSTS:
        require(parsed.scheme == api.scheme and parsed.netloc == api.netloc, "invalid_upload_url")
    else:
        require(parsed.scheme == "https" and parsed.netloc == "uploads.github.com", "invalid_upload_url")
    require(
        parsed.path == f"/repos/{repository}/releases/{release_id}/assets"
        and not parsed.params and not parsed.query and not parsed.fragment,
        "invalid_upload_url",
    )
    return value


class _RejectRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


class GitHubReleaseClient:
    def __init__(self, repository: str, token: str, api_url: str = "https://api.github.com") -> None:
        validate_repository_value(repository)
        require(bool(token), "missing_github_token")
        self.repository = repository
        self.token = token
        self.api_url = _validate_api_url(api_url)
        self.api_is_loopback = (urllib.parse.urlparse(self.api_url).hostname or "") in LOOPBACK_HOSTS
        if self.api_is_loopback:
            require(token == "synthetic-token", "loopback_requires_synthetic_token")

    def _request(
        self,
        method: str,
        url: str,
        *,
        expected_status: tuple[int, ...],
        json_body: Any = None,
        data: bytes | None = None,
        content_type: str | None = None,
        include_link: bool = False,
    ) -> Any:
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {self.token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agent-ops-release-gate",
        }
        body = data
        if json_body is not None:
            body = canonical_json(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        elif content_type is not None:
            headers["Content-Type"] = content_type
        request = urllib.request.Request(url, data=body, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _RejectRedirects())
        try:
            with opener.open(request, timeout=60) as response:
                status = response.status
                links = response.headers.get_all("Link", []) if include_link else []
                require(len(links) <= 1, "invalid_pagination_link")
                link = links[0] if links else None
                raw = response.read(10 * 1024 * 1024 + 1)
                require(len(raw) <= 10 * 1024 * 1024, "api_response_too_large")
        except urllib.error.HTTPError as error:
            raise PublicationError(f"api_http_{error.code}") from error
        except (urllib.error.URLError, OSError) as error:
            raise PublicationError("api_unavailable") from error
        require(status in expected_status, f"api_http_{status}")
        if not raw:
            return (None, link) if include_link else None
        try:
            value = json.loads(raw.decode("utf-8"))
            return (value, link) if include_link else value
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise PublicationError("invalid_api_response") from error

    def get_release_by_tag(self, tag: str) -> dict[str, Any] | None:
        releases: list[Any] = []
        seen: set[int] = set()
        for page in range(1, 11):
            query = urllib.parse.urlencode({"per_page": 100, "page": page})
            url = f"{self.api_url}/repos/{self.repository}/releases?{query}"
            value, link = self._request("GET", url, expected_status=(200,), include_link=True)
            require(isinstance(value, list), "invalid_api_response")
            require(len(value) <= 100, "invalid_api_response")
            for row in value:
                require(isinstance(row, dict) and type(row.get("id")) is int and row["id"] > 0,
                        "invalid_release_id")
                require(row["id"] not in seen, "duplicate_release_id")
                require(valid_ref_name(row.get("tag_name")), "invalid_release_tag")
                require(type(row.get("draft")) is bool, "invalid_release_draft")
                seen.add(row["id"])
            releases.extend(value)
            try:
                more = checked_next(link, url, page)
            except PaginationError as error:
                raise PublicationError("invalid_pagination_link") from error
            if not more:
                break
            require(bool(value), "invalid_pagination_link")
        else:
            raise PublicationError("api_pagination_limit")
        require(all(isinstance(item, dict) for item in releases), "invalid_api_response")
        matches = [item for item in releases if item.get("tag_name") == tag]
        require(len(matches) <= 1, "duplicate_release_for_tag")
        return matches[0] if matches else None

    def require_tag(self, expected: dict[str, Any]) -> None:
        tag = expected["tag"]
        url = f"{self.api_url}/repos/{self.repository}/git/ref/tags/{tag}"
        value = self._request("GET", url, expected_status=(200,))
        obj = value.get("object") if isinstance(value, dict) else None
        require(
            isinstance(value, dict)
            and value.get("ref") == f"refs/tags/{tag}"
            and isinstance(obj, dict)
            and obj.get("type") == "tag"
            and obj.get("sha") == expected["tag_object"],
            "remote_tag_mismatch",
        )

    def create_draft(self, expected: dict[str, Any]) -> dict[str, Any]:
        url = f"{self.api_url}/repos/{self.repository}/releases"
        value = self._request(
            "POST",
            url,
            expected_status=(201,),
            json_body={
                "tag_name": expected["tag"],
                "target_commitish": expected["commit"],
                "name": expected["name"],
                "body": expected["body"],
                "draft": True,
                "prerelease": False,
            },
        )
        require(isinstance(value, dict), "invalid_api_response")
        return value

    def upload_asset(self, upload_url: str, name: str, data: bytes) -> None:
        base = upload_url.split("{", 1)[0]
        url = base + "?name=" + urllib.parse.quote(name, safe="")
        value = self._request(
            "POST",
            url,
            expected_status=(201,),
            data=data,
            content_type="application/octet-stream",
        )
        require(isinstance(value, dict) and value.get("name") == name, "invalid_upload_response")

    def publish_release(self, release_id: int) -> None:
        require(type(release_id) is int and release_id > 0, "invalid_release_id")
        url = f"{self.api_url}/repos/{self.repository}/releases/{release_id}"
        value = self._request(
            "PATCH", url, expected_status=(200,), json_body={"draft": False}
        )
        require(isinstance(value, dict) and value.get("draft") is False, "invalid_publish_response")


def _load_assets(plan: dict[str, Any], asset_dir: Path) -> tuple[dict[str, bytes], dict[str, dict[str, Any]]]:
    assets = _expected_assets(plan)
    loaded: dict[str, bytes] = {}
    try:
        asset_dir = asset_dir.resolve()
    except OSError as error:
        raise PublicationError("invalid_asset_dir") from error
    for name, item in assets.items():
        path = asset_dir / name
        require(path.is_file() and not path.is_symlink() and path.resolve().parent == asset_dir, "local_asset_missing")
        try:
            data = path.read_bytes()
        except OSError as error:
            raise PublicationError("local_asset_unreadable") from error
        require(len(data) == item["size"], "local_asset_size_mismatch")
        require(sha256_hex(data) == item["sha256"], "local_asset_digest_mismatch")
        loaded[name] = data
    return loaded, assets


def publish_release(client: GitHubReleaseClient, plan: dict[str, Any], asset_dir: Path) -> dict[str, Any]:
    require(isinstance(plan, dict), "invalid_release_plan")
    require(type(plan.get("schema_version")) is int and plan["schema_version"] == 1,
            "invalid_release_plan")
    require(plan.get("repository") == client.repository, "repository_mismatch")
    require(set(plan) == {"schema_version", "repository", "tag", "commit", "tag_object", "name", "body", "assets"},
            "invalid_release_plan")
    require(isinstance(plan.get("tag"), str) and TAG_RE.fullmatch(plan["tag"]),
            "invalid_release_plan")
    require(all(isinstance(plan.get(k), str) and OID_RE.fullmatch(plan[k])
                for k in ("commit", "tag_object")), "invalid_release_plan")
    loaded, assets = _load_assets(plan, asset_dir)
    # Plan is generated by the checked gate, not an arbitrary asset bundle.
    version = plan["tag"][1:]
    archive = f"agent-ops-{version}.tar.gz"
    require(set(assets) == {archive, f"agent-ops-{version}.manifest.json", archive + ".sha256"},
            "invalid_release_asset_set")
    client.require_tag(plan)
    remote = client.get_release_by_tag(plan["tag"])
    decision = plan_publication(remote, plan)
    if decision["action"] == "reject":
        raise PublicationError(decision["reason"])
    if decision["action"] == "noop":
        return {"result": "noop", "tag": plan["tag"], "commit": plan["commit"], "uploaded": []}

    def identity(value: Any) -> int:
        require(isinstance(value, dict), "release_disappeared")
        release_id = value.get("id")
        require(type(release_id) is int and release_id > 0, "invalid_release_id")
        return release_id

    if decision["action"] == "create":
        client.require_tag(plan)
        created = client.create_draft(plan)
        release_id = identity(created)
        require(plan_publication(created, plan)["action"] == "resume", "unexpected_create_state")
    else:
        release_id = identity(remote)

    def current_draft() -> tuple[dict[str, Any], dict[str, Any]]:
        value = client.get_release_by_tag(plan["tag"])
        require(identity(value) == release_id, "release_identity_changed")
        current = plan_publication(value, plan)
        if current["action"] == "reject":
            raise PublicationError(current["reason"])
        require(current["action"] == "resume", "unexpected_publish_state")
        return value, current

    uploaded: list[str] = []
    # Each prospective upload gets a fresh identity/metadata/assets and tag read;
    # an observed conflict stops without attempting another write.
    for name in sorted(assets):
        remote, current = current_draft()
        checked_upload_url = _validate_upload_url(
            remote.get("upload_url"), client.api_url, client.repository, release_id
        )
        if name not in current["upload"]:
            continue
        client.require_tag(plan)
        client.upload_asset(checked_upload_url, name, loaded[name])
        uploaded.append(name)
    remote, current = current_draft()
    require(current["upload"] == [], "incomplete_remote_assets")
    client.require_tag(plan)
    client.publish_release(release_id)
    client.require_tag(plan)
    final = client.get_release_by_tag(plan["tag"])
    require(identity(final) == release_id, "release_identity_changed")
    final_decision = plan_publication(final, plan)
    if final_decision["action"] == "reject":
        raise PublicationError(final_decision["reason"])
    require(final_decision["action"] == "noop", "publish_verification_failed")
    return {
        "result": "published",
        "tag": plan["tag"],
        "commit": plan["commit"],
        "uploaded": uploaded,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--asset-dir", type=Path, required=True)
    parser.add_argument("--api-url", default=None)
    args = parser.parse_args(argv)
    try:
        try:
            plan = json.loads(args.plan.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise PublicationError("invalid_release_plan") from error
        require(isinstance(plan, dict), "invalid_release_plan")
        require(plan.get("repository") == args.repository, "repository_mismatch")
        api_url = args.api_url or os.environ.get("GITHUB_API_URL", "https://api.github.com")
        client = GitHubReleaseClient(
            args.repository, os.environ.get("GITHUB_TOKEN", ""), api_url
        )
        result = publish_release(client, plan, args.asset_dir)
    except PublicationError as error:
        print(f"Rejected: {error.reason}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
