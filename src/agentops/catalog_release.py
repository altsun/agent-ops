"""Opt-in verified fetch of pinned GitHub Release catalog packages (issue #204).

The command is explicit and opt-in: the operator supplies the exact release tag
and the expected archive SHA-256 from an independent trusted pin. Nothing here
is reachable from ``.agentops.yaml``, ``sync`` never uses the network, and the
default git-checkout distribution path is unchanged. A successful fetch leaves
an offline directory with a local verification record; ``sync`` requires and
re-verifies that record before resolving catalog content from it.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import stat
import tarfile
import tempfile
import time
import zlib
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

PACKAGE_NAME = "agent-ops"
MANIFEST_SCHEMA_VERSION = 1
RELEASE_RECORD = ".agentops-release.json"
RECORD_SCHEMA_VERSION = 1
DEFAULT_REPOSITORY = "altsun/agent-ops"
DEFAULT_BASE_URL = "https://github.com"
DEFAULT_TIMEOUT_SECONDS = 60.0
MAX_MANIFEST_BYTES = 1 << 20
MAX_ARCHIVE_BYTES = 64 << 20
MAX_TAR_BYTES = 64 << 20
MAX_EXTRACTED_BYTES = 32 << 20
MAX_RECORD_BYTES = 1 << 20
MAX_REDIRECTS = 3
GITHUB_ASSET_HOSTS = frozenset(
    {
        "github.com",
        "objects.githubusercontent.com",
        "release-assets.githubusercontent.com",
    }
)
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
MODE_BITS = {"0644": 0o644, "0755": 0o755}
VERSION_RE = re.compile(
    r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?\Z"
)
COMMIT_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z")
REPOSITORY_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")

# Documented package allowlist (kept byte-for-byte consistent with
# scripts/release_package.py ALLOWLIST and docs/github-releases.md). A verified
# package may contain only these paths, with the matching role.
ALLOWLIST: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"LICENSE\Z"), "license"),
    (re.compile(r"catalog/rules/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*\.md\Z"), "rules"),
    (re.compile(r"catalog/skills/[a-z0-9][a-z0-9_-]*/SKILL\.md\Z"), "skills"),
    (
        re.compile(
            r"catalog/skills/[a-z0-9][a-z0-9_-]*/agents/[a-z0-9][a-z0-9._-]*\.yaml\Z"
        ),
        "skills",
    ),
    (
        re.compile(
            r"catalog/skills/[a-z0-9][a-z0-9_-]*/references/[a-z0-9][a-z0-9._-]*\.md\Z"
        ),
        "skills",
    ),
    (re.compile(r"catalog/agents\.yaml\Z"), "catalog"),
    (re.compile(r"catalog/profiles/[a-z0-9][a-z0-9_-]*\.yaml\Z"), "catalog"),
    (re.compile(r"catalog/verification/coderabbit/check_policy\.py\Z"), "catalog"),
    (re.compile(r"config/defaults\.yaml\Z"), "catalog"),
    (re.compile(r"\.codex/hooks\.json\Z"), "hooks"),
    (re.compile(r"\.githooks/pre-push\Z"), "hooks"),
    (re.compile(r"schemas/project-manifest\.v1\.schema\.json\Z"), "manifest"),
)
REQUIRED_PATHS = (
    "LICENSE",
    "config/defaults.yaml",
    ".codex/hooks.json",
    ".githooks/pre-push",
    "schemas/project-manifest.v1.schema.json",
)
REQUIRED_GROUPS = ("rules", "skills", "hooks", "catalog", "manifest")
MANIFEST_KEYS = frozenset(
    {
        "schema_version",
        "package",
        "version",
        "tag",
        "tag_object",
        "commit",
        "repository",
        "files",
        "evidence",
        "archive",
    }
)
ARCHIVE_KEYS = frozenset({"filename", "sha256", "size"})
FILE_KEYS = frozenset({"path", "role", "mode", "sha256", "size"})
CI_KEYS = frozenset(
    {
        "workflow",
        "workflow_path",
        "run_id",
        "run_attempt",
        "status",
        "conclusion",
        "html_url",
    }
)
PROVENANCE_KEYS = frozenset(
    {"tag_object", "source_sha256", "evidence_sha256", "record_sha256"}
)
RECORD_KEYS = frozenset(
    {
        "schema_version",
        "package",
        "version",
        "tag",
        "tag_object",
        "commit",
        "repository",
        "archive",
        "manifest",
        "inner_manifest_sha256",
        "evidence",
        "files",
    }
)


class FetchError(ValueError):
    """A fail-closed fetch/verification rejection with a stable reason code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def require(condition: Any, code: str) -> None:
    if not condition:
        raise FetchError(code)


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_release_tag(tag: str) -> str:
    """Return the exact version for a pinned ``v<version>`` tag; never 'latest'."""
    require(isinstance(tag, str) and tag.startswith("v"), "invalid_release_tag")
    version = tag[1:]
    require(VERSION_RE.fullmatch(version) is not None, "invalid_release_tag")
    return version


def validate_pin(value: str) -> str:
    require(
        isinstance(value, str) and SHA256_RE.fullmatch(value) is not None,
        "invalid_sha256_pin",
    )
    return value


def validate_repository(value: Any) -> str:
    require(
        isinstance(value, str) and REPOSITORY_RE.fullmatch(value) is not None,
        "invalid_repository",
    )
    owner, name = value.split("/", 1)
    require(owner not in {".", ".."} and name not in {".", ".."}, "invalid_repository")
    return str(value)


def validate_base_url(base_url: str, allow_loopback_http: bool) -> str:
    require(
        isinstance(base_url, str) and base_url and base_url == base_url.strip(),
        "invalid_release_url",
    )
    parts = urlsplit(base_url)
    require(parts.scheme in {"http", "https"} and bool(parts.hostname), "invalid_release_url")
    require(parts.username is None and parts.password is None, "invalid_release_url")
    require(not parts.query and not parts.fragment, "invalid_release_url")
    if parts.scheme == "http":
        require(
            allow_loopback_http and parts.hostname in LOOPBACK_HOSTS,
            "insecure_release_url",
        )
    return base_url.rstrip("/")


def _allowed_hosts(base_url: str) -> frozenset[str]:
    host = urlsplit(base_url).hostname or ""
    if host == "github.com":
        return GITHUB_ASSET_HOSTS
    return frozenset({host})


def _check_url(url: str, base_url: str, allow_loopback_http: bool) -> None:
    parts = urlsplit(url)
    base = urlsplit(base_url)
    require(parts.scheme in {"http", "https"} and bool(parts.hostname), "invalid_release_url")
    require(parts.username is None and parts.password is None, "invalid_release_url")
    require(not parts.fragment, "invalid_release_url")
    require(parts.hostname in _allowed_hosts(base_url), "untrusted_release_host")
    if parts.scheme == "http":
        require(
            allow_loopback_http
            and base.scheme == "http"
            and parts.hostname in LOOPBACK_HOSTS,
            "insecure_release_url",
        )
    if base.hostname != "github.com":
        require(parts.port == base.port, "untrusted_release_host")


def _fetch_bytes(
    client: httpx.Client,
    url: str,
    *,
    max_bytes: int,
    base_url: str,
    allow_loopback_http: bool,
    deadline: float,
) -> bytes:
    current = url
    for hop in range(MAX_REDIRECTS + 1):
        _check_url(current, base_url, allow_loopback_http)
        try:
            with client.stream("GET", current) as response:
                status = response.status_code
                if status in REDIRECT_STATUSES:
                    location = response.headers.get("location")
                    require(bool(location), "redirect_without_location")
                    require(hop < MAX_REDIRECTS, "too_many_redirects")
                    current = urljoin(current, location)
                    continue
                require(status == 200, f"http_status:{status}")
                declared = response.headers.get("content-length")
                if declared is not None:
                    require(declared.isdigit(), "invalid_content_length")
                    require(int(declared) <= max_bytes, "response_too_large")
                data = bytearray()
                for chunk in response.iter_bytes():
                    require(time.monotonic() <= deadline, "download_timeout")
                    require(len(data) + len(chunk) <= max_bytes, "response_too_large")
                    data.extend(chunk)
                require(time.monotonic() <= deadline, "download_timeout")
                return bytes(data)
        except httpx.TimeoutException as error:
            raise FetchError("download_timeout") from error
        except httpx.HTTPError as error:
            raise FetchError("download_error") from error
    raise FetchError("too_many_redirects")


def _require_safe_relative(path: Any, code: str) -> None:
    require(
        isinstance(path, str)
        and bool(path)
        and not path.startswith("/")
        and "\\" not in path
        and ":" not in path
        and "\x00" not in path
        and "\n" not in path
        and "\r" not in path,
        f"{code}:{path}",
    )
    require(
        all(part not in {"", ".", ".."} for part in path.split("/")),
        f"{code}:{path}",
    )


def validate_files(value: Any) -> list[dict[str, Any]]:
    require(isinstance(value, list) and bool(value), "manifest_files_invalid")
    files: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in value:
        require(isinstance(item, dict) and set(item) == FILE_KEYS, "manifest_file_invalid")
        path = item["path"]
        _require_safe_relative(path, "unsafe_path")
        matched = next(
            ((pattern, role) for pattern, role in ALLOWLIST if pattern.fullmatch(path)),
            None,
        )
        require(matched is not None and matched[1] == item["role"], f"allowlist_violation:{path}")
        require(path not in seen, f"duplicate_path:{path}")
        seen.add(path)
        mode = item["mode"]
        require(mode in {"0644", "0755"}, f"invalid_mode:{path}")
        if path == "LICENSE":
            require(mode == "0644", "invalid_license_mode")
        digest = item["sha256"]
        require(
            isinstance(digest, str) and SHA256_RE.fullmatch(digest) is not None,
            f"invalid_sha256:{path}",
        )
        size = item["size"]
        require(type(size) is int and size > 0, f"invalid_size:{path}")
        files.append(
            {
                "path": path,
                "role": item["role"],
                "mode": mode,
                "sha256": digest,
                "size": size,
            }
        )
    require(
        [item["path"] for item in files] == sorted(seen),
        "manifest_file_order_mismatch",
    )
    for required in REQUIRED_PATHS:
        require(required in seen, f"missing_required_path:{required}")
    for group in REQUIRED_GROUPS:
        require(
            any(item["role"] == group for item in files),
            f"missing_group:{group}",
        )
    require(
        sum(1 for item in files if item["path"] == "LICENSE") == 1,
        "license_count_mismatch",
    )
    return files


def validate_evidence(
    value: Any, *, repository: str, tag_object: str
) -> dict[str, Any]:
    require(
        isinstance(value, dict) and set(value) == {"ci", "provenance"},
        "manifest_evidence_invalid",
    )
    ci = value.get("ci")
    provenance = value.get("provenance")
    require(
        isinstance(ci, dict) and set(ci) == CI_KEYS,
        "manifest_ci_evidence_invalid",
    )
    require(
        ci.get("workflow") == "checks"
        and ci.get("workflow_path") == ".github/workflows/ci.yml",
        "manifest_ci_evidence_invalid",
    )
    require(
        type(ci.get("run_id")) is int and ci["run_id"] > 0,
        "manifest_ci_evidence_invalid",
    )
    require(
        type(ci.get("run_attempt")) is int and ci["run_attempt"] > 0,
        "manifest_ci_evidence_invalid",
    )
    require(
        ci.get("status") == "completed" and ci.get("conclusion") == "success",
        "manifest_ci_evidence_invalid",
    )
    require(
        ci.get("html_url")
        == f"https://github.com/{repository}/actions/runs/{ci['run_id']}",
        "manifest_ci_evidence_invalid",
    )
    require(
        isinstance(provenance, dict) and set(provenance) == PROVENANCE_KEYS,
        "manifest_provenance_invalid",
    )
    require(
        provenance.get("tag_object") == tag_object,
        "manifest_provenance_tag_object_mismatch",
    )
    for field in ("source_sha256", "evidence_sha256", "record_sha256"):
        item = provenance.get(field)
        require(
            isinstance(item, str) and SHA256_RE.fullmatch(item) is not None,
            "manifest_provenance_invalid",
        )
    return {
        "ci": {key: ci[key] for key in CI_KEYS},
        "provenance": {key: provenance[key] for key in PROVENANCE_KEYS},
    }


def validate_manifest(
    manifest: Any,
    *,
    tag: str,
    version: str,
    repository: str,
    pin: str,
    archive_bytes: bytes,
) -> dict[str, Any]:
    require(isinstance(manifest, dict), "manifest_invalid")
    require(
        type(manifest.get("schema_version")) is int
        and manifest.get("schema_version") == MANIFEST_SCHEMA_VERSION,
        "unsupported_manifest_schema_version",
    )
    require(set(manifest) == MANIFEST_KEYS, "manifest_fields_invalid")
    require(manifest.get("package") == PACKAGE_NAME, "manifest_package_mismatch")
    require(manifest.get("version") == version, "manifest_version_mismatch")
    require(manifest.get("tag") == tag, "manifest_tag_mismatch")
    commit = manifest.get("commit")
    require(
        isinstance(commit, str) and COMMIT_RE.fullmatch(commit) is not None,
        "manifest_commit_invalid",
    )
    tag_object = manifest.get("tag_object")
    require(
        isinstance(tag_object, str) and COMMIT_RE.fullmatch(tag_object) is not None,
        "manifest_tag_object_invalid",
    )
    require(manifest.get("repository") == repository, "manifest_repository_mismatch")
    archive = manifest.get("archive")
    require(
        isinstance(archive, dict) and set(archive) == ARCHIVE_KEYS,
        "manifest_archive_invalid",
    )
    require(
        archive.get("filename") == f"{PACKAGE_NAME}-{version}.tar.gz",
        "manifest_archive_name_mismatch",
    )
    require(
        archive.get("sha256") == pin,
        "manifest_archive_pin_mismatch",
    )
    require(
        archive.get("sha256") == sha256_hex(archive_bytes),
        "manifest_archive_sha256_mismatch",
    )
    require(
        type(archive.get("size")) is int and archive.get("size") == len(archive_bytes),
        "manifest_archive_size_mismatch",
    )
    files = validate_files(manifest.get("files"))
    evidence = validate_evidence(
        manifest.get("evidence"), repository=repository, tag_object=tag_object
    )
    inner_manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "package": PACKAGE_NAME,
        "version": version,
        "tag": tag,
        "tag_object": tag_object,
        "commit": commit,
        "repository": repository,
        "files": files,
        "evidence": evidence,
    }
    require(
        {key: value for key, value in manifest.items() if key != "archive"} == inner_manifest,
        "manifest_inner_mismatch",
    )
    return {
        "commit": commit,
        "tag_object": tag_object,
        "files": files,
        "evidence": evidence,
        "inner_manifest": inner_manifest,
    }


def _member_metadata_valid(member: tarfile.TarInfo) -> bool:
    return (
        member.mtime == 0
        and member.uid == 0
        and member.gid == 0
        and member.uname == ""
        and member.gname == ""
    )


def _decompress_bounded(data: bytes, limit: int) -> bytes:
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    try:
        output = decompressor.decompress(data, limit + 1)
    except zlib.error as error:
        raise FetchError("archive_invalid") from error
    if not decompressor.eof:
        if output and decompressor.unconsumed_tail:
            raise FetchError("archive_too_large")
        raise FetchError("archive_invalid")
    if decompressor.unused_data:
        raise FetchError("archive_invalid")
    require(
        len(output) <= limit and not decompressor.unconsumed_tail,
        "archive_too_large",
    )
    return output


def verify_archive(
    archive_bytes: bytes,
    files: list[dict[str, Any]],
    inner_manifest: dict[str, Any],
    version: str,
) -> dict[str, bytes]:
    root = f"{PACKAGE_NAME}-{version}"
    expected_inner = (canonical_json(inner_manifest) + "\n").encode("utf-8")
    expected_names = [f"{root}/{item['path']}" for item in files] + [
        f"{root}/manifest.json"
    ]
    expected_paths = {f"{root}/{item['path']}": item for item in files}
    tar_bytes = _decompress_bounded(archive_bytes, MAX_TAR_BYTES)
    extracted: dict[str, bytes] = {}
    total = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:") as archive:
            members = archive.getmembers()
            require(bool(members), "archive_empty")
            require(
                all(
                    member.isreg() and not member.issym() and not member.islnk()
                    for member in members
                ),
                "archive_non_file_member",
            )
            names: list[str] = []
            for member in members:
                name = member.name
                _require_safe_relative(name, "unsafe_member_path")
                require(
                    name.startswith(root + "/"),
                    f"archive_member_outside_root:{name}",
                )
                names.append(name)
            require(len(names) == len(set(names)), "archive_duplicate_member")
            missing = sorted(set(expected_names) - set(names))
            require(not missing, f"archive_missing_member:{missing[0] if missing else ''}")
            extra = sorted(set(names) - set(expected_names))
            require(not extra, f"archive_extra_member:{extra[0] if extra else ''}")
            require(names == expected_names, "archive_member_order_mismatch")
            for member in members:
                require(_member_metadata_valid(member), "archive_nondeterministic_metadata")
                total += member.size
                require(total <= MAX_EXTRACTED_BYTES, "archive_too_large")
                relative = member.name[len(root) + 1 :]
                if relative == "manifest.json":
                    require(member.mode == 0o644, "archive_manifest_mode_mismatch")
                    require(
                        member.size == len(expected_inner),
                        "archive_inner_manifest_size_mismatch",
                    )
                    content = archive.extractfile(member)
                    if content is None:
                        raise FetchError("archive_member_unreadable")
                    data = content.read(len(expected_inner) + 1)
                    require(data == expected_inner, "archive_inner_manifest_mismatch")
                    continue
                item = expected_paths[member.name]
                require(member.mode == (0o755 if item["mode"] == "0755" else 0o644),
                        f"archive_member_mode_mismatch:{item['path']}")
                require(member.size == item["size"], f"archive_member_size_mismatch:{item['path']}")
                content = archive.extractfile(member)
                if content is None:
                    raise FetchError("archive_member_unreadable")
                data = content.read(item["size"] + 1)
                require(len(data) == item["size"], f"archive_member_size_mismatch:{item['path']}")
                require(
                    sha256_hex(data) == item["sha256"],
                    f"archive_member_hash_mismatch:{item['path']}",
                )
                extracted[item["path"]] = data
    except (tarfile.TarError, OSError, EOFError, zlib.error) as error:
        raise FetchError("archive_invalid") from error
    require(set(extracted) == {item["path"] for item in files}, "archive_members_mismatch")
    return extracted


def _is_link_like(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())


def _expected_mode(item: dict[str, Any]) -> int:
    return MODE_BITS[item["mode"]]


def _verify_platform_mode(path: Path, item: dict[str, Any], *, prefix: str) -> None:
    """Verify the documented platform mode semantics for a materialized file.

    POSIX: permission bits must equal the manifest/record mode exactly
    (0644 or 0755). Windows/NTFS has no POSIX permission bits; os.chmod only
    toggles the read-only attribute, so a materialized file must be writable
    and the manifest/record mode remains authoritative metadata (an executable
    bit is not representable or asserted on NTFS).
    """
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except OSError as error:
        raise FetchError(f"{prefix}_stat_failed:{item['path']}") from error
    if os.name == "nt":
        require(bool(mode & stat.S_IWRITE), f"{prefix}_mode_mismatch:{item['path']}")
    else:
        require(mode == _expected_mode(item), f"{prefix}_mode_mismatch:{item['path']}")


def _apply_platform_mode(path: Path, item: dict[str, Any], *, prefix: str) -> None:
    try:
        os.chmod(path, _expected_mode(item))
    except OSError as error:
        raise FetchError(f"{prefix}_mode_failed:{item['path']}") from error


def _check_output_path(output: Path) -> Path:
    """Validate the lexical destination path before resolving it.

    Mirrors the catalog no-symlink/junction policy: neither the destination
    itself (including a dangling symlink/junction) nor its parent directory may
    be a link, and the destination must not exist. Ancestors above the parent
    are the caller's chosen filesystem location, as with a project root.
    """
    path = Path(output)
    require(not any(part == ".." for part in path.parts), "unsafe_output_path")
    require(not _is_link_like(path), "output_symlink_not_allowed")
    require(not os.path.lexists(path), "output_exists")
    require(not _is_link_like(path.parent), "output_parent_symlink_not_allowed")
    return path


def _write_record_file(path: Path, content: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(content)


def materialize_release(
    output: Path,
    *,
    files: list[dict[str, Any]],
    extracted: dict[str, bytes],
    inner_bytes: bytes,
    record: dict[str, Any],
) -> None:
    output = _check_output_path(output).resolve()
    require(not output.exists() and not output.is_symlink(), "output_exists")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise FetchError("output_write_failed") from error
    require(not _is_link_like(output.parent), "output_parent_symlink_not_allowed")
    temp = Path(tempfile.mkdtemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent))
    try:
        for item in files:
            target = temp.joinpath(*item["path"].split("/"))
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(extracted[item["path"]])
            except OSError as error:
                raise FetchError(f"output_write_failed:{item['path']}") from error
            _apply_platform_mode(target, item, prefix="materialize")
        manifest_target = temp / "manifest.json"
        manifest_target.write_bytes(inner_bytes)
        _apply_platform_mode(manifest_target, {"path": "manifest.json", "mode": "0644"},
                             prefix="materialize")
        for item in files:
            target = temp.joinpath(*item["path"].split("/"))
            data = target.read_bytes()
            require(
                len(data) == item["size"] and sha256_hex(data) == item["sha256"],
                f"materialize_mismatch:{item['path']}",
            )
            _verify_platform_mode(target, item, prefix="materialize")
        require(
            manifest_target.read_bytes() == inner_bytes,
            "materialize_manifest_mismatch",
        )
        _verify_platform_mode(manifest_target, {"path": "manifest.json", "mode": "0644"},
                              prefix="materialize")
        _write_record_file(
            temp / RELEASE_RECORD,
            json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        )
        require(not output.exists() and not output.is_symlink(), "output_exists")
        rename_error: OSError | None = None
        for attempt in range(8):
            try:
                os.rename(temp, output)
                rename_error = None
                break
            except OSError as error:
                rename_error = error
                if output.exists() or output.is_symlink() or attempt == 7:
                    break
                # Windows may briefly deny a directory rename while a scanner
                # or indexer holds a newly written file. Retry with backoff.
                time.sleep(min(1.0, 0.05 * (2 ** attempt)))
        if rename_error is not None:
            raise rename_error
    except FetchError:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    except OSError as error:
        shutil.rmtree(temp, ignore_errors=True)
        raise FetchError("output_write_failed") from error


def fetch_release(
    *,
    release: str,
    sha256: str,
    output: Path,
    repository: str = DEFAULT_REPOSITORY,
    base_url: str = DEFAULT_BASE_URL,
    allow_loopback_http: bool = False,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> dict[str, Any]:
    version = parse_release_tag(release)
    pin = validate_pin(sha256)
    validated_repository = validate_repository(repository)
    base = validate_base_url(base_url, allow_loopback_http)
    require(
        isinstance(timeout_seconds, (int, float)) and timeout_seconds > 0,
        "invalid_timeout",
    )
    output = _check_output_path(Path(output))
    manifest_name = f"{PACKAGE_NAME}-{version}.manifest.json"
    archive_name = f"{PACKAGE_NAME}-{version}.tar.gz"
    prefix = f"{base}/{validated_repository}/releases/download/{release}"
    manifest_url = f"{prefix}/{manifest_name}"
    archive_url = f"{prefix}/{archive_name}"
    deadline = time.monotonic() + float(timeout_seconds)
    timeout = httpx.Timeout(float(timeout_seconds), connect=min(10.0, float(timeout_seconds)))
    with httpx.Client(
        follow_redirects=False,
        trust_env=False,
        timeout=timeout,
        headers={"User-Agent": "agentops-catalog-fetch"},
    ) as client:
        manifest_bytes = _fetch_bytes(
            client,
            manifest_url,
            max_bytes=MAX_MANIFEST_BYTES,
            base_url=base,
            allow_loopback_http=allow_loopback_http,
            deadline=deadline,
        )
        require(bool(manifest_bytes), "manifest_empty")
        archive_bytes = _fetch_bytes(
            client,
            archive_url,
            max_bytes=MAX_ARCHIVE_BYTES,
            base_url=base,
            allow_loopback_http=allow_loopback_http,
            deadline=deadline,
        )
    actual_archive_sha256 = sha256_hex(archive_bytes)
    require(actual_archive_sha256 == pin, "archive_sha256_mismatch")
    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FetchError("manifest_invalid_json") from error
    validated = validate_manifest(
        manifest,
        tag=release,
        version=version,
        repository=validated_repository,
        pin=pin,
        archive_bytes=archive_bytes,
    )
    inner_manifest = validated["inner_manifest"]
    inner_bytes = (canonical_json(inner_manifest) + "\n").encode("utf-8")
    extracted = verify_archive(archive_bytes, validated["files"], inner_manifest, version)
    record = {
        "schema_version": RECORD_SCHEMA_VERSION,
        "package": PACKAGE_NAME,
        "version": version,
        "tag": release,
        "tag_object": validated["tag_object"],
        "commit": validated["commit"],
        "repository": validated_repository,
        "archive": {
            "filename": archive_name,
            "sha256": actual_archive_sha256,
            "size": len(archive_bytes),
        },
        "manifest": {
            "filename": manifest_name,
            "sha256": sha256_hex(manifest_bytes),
            "size": len(manifest_bytes),
        },
        "inner_manifest_sha256": sha256_hex(inner_bytes),
        "evidence": validated["evidence"],
        "files": validated["files"],
    }
    materialize_release(
        output,
        files=validated["files"],
        extracted=extracted,
        inner_bytes=inner_bytes,
        record=record,
    )
    return {
        "status": "verified",
        "output": str(output.resolve()),
        "package": PACKAGE_NAME,
        "version": version,
        "tag": release,
        "commit": validated["commit"],
        "repository": validated_repository,
        "archive_sha256": actual_archive_sha256,
        "manifest_sha256": record["manifest"]["sha256"],
    }


def _validate_file_entry_list(value: Any) -> list[dict[str, Any]]:
    return validate_files(value)


def verify_release_source(source: Path) -> dict[str, Any]:
    """Re-verify an extracted release directory for offline ``sync``."""
    original = Path(source)
    require(not _is_link_like(original), "release_source_symlink_not_allowed")
    source = original.resolve()
    record_path = source / RELEASE_RECORD
    require(record_path.is_file() and not record_path.is_symlink(), "release_record_missing")
    try:
        with record_path.open("rb") as stream:
            raw = stream.read(MAX_RECORD_BYTES + 1)
    except OSError as error:
        raise FetchError("release_record_unreadable") from error
    require(len(raw) <= MAX_RECORD_BYTES, "release_record_too_large")
    try:
        record = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FetchError("release_record_invalid_json") from error
    require(isinstance(record, dict), "release_record_invalid")
    require(
        type(record.get("schema_version")) is int
        and record.get("schema_version") == RECORD_SCHEMA_VERSION,
        "unsupported_release_record_schema",
    )
    require(set(record) == RECORD_KEYS, "release_record_fields_invalid")
    require(record.get("package") == PACKAGE_NAME, "release_record_package_mismatch")
    tag = record.get("tag")
    version = record.get("version")
    require(
        isinstance(tag, str)
        and isinstance(version, str)
        and tag.startswith("v")
        and VERSION_RE.fullmatch(tag[1:]) is not None
        and tag[1:] == version,
        "release_record_tag_mismatch",
    )
    repository = validate_repository(record.get("repository"))
    commit = record.get("commit")
    require(
        isinstance(commit, str) and COMMIT_RE.fullmatch(commit) is not None,
        "release_record_commit_invalid",
    )
    tag_object = record.get("tag_object")
    require(
        isinstance(tag_object, str) and COMMIT_RE.fullmatch(tag_object) is not None,
        "release_record_tag_object_invalid",
    )
    archive = record.get("archive")
    require(
        isinstance(archive, dict) and set(archive) == ARCHIVE_KEYS,
        "release_record_archive_invalid",
    )
    require(
        archive.get("filename") == f"{PACKAGE_NAME}-{version}.tar.gz",
        "release_record_archive_invalid",
    )
    require(
        isinstance(archive.get("sha256"), str)
        and SHA256_RE.fullmatch(archive["sha256"]) is not None,
        "release_record_archive_invalid",
    )
    require(
        type(archive.get("size")) is int and archive["size"] > 0,
        "release_record_archive_invalid",
    )
    manifest_meta = record.get("manifest")
    require(
        isinstance(manifest_meta, dict) and set(manifest_meta) == {"filename", "sha256", "size"},
        "release_record_manifest_invalid",
    )
    require(
        manifest_meta.get("filename") == f"{PACKAGE_NAME}-{version}.manifest.json",
        "release_record_manifest_invalid",
    )
    require(
        isinstance(manifest_meta.get("sha256"), str)
        and SHA256_RE.fullmatch(manifest_meta["sha256"]) is not None,
        "release_record_manifest_invalid",
    )
    require(
        type(manifest_meta.get("size")) is int
        and 0 < manifest_meta["size"] <= MAX_MANIFEST_BYTES,
        "release_record_manifest_invalid",
    )
    inner_digest = record.get("inner_manifest_sha256")
    require(
        isinstance(inner_digest, str) and SHA256_RE.fullmatch(inner_digest) is not None,
        "release_record_manifest_invalid",
    )
    files = _validate_file_entry_list(record.get("files"))
    evidence = validate_evidence(
        record.get("evidence"), repository=repository, tag_object=tag_object
    )
    expected_files = {item["path"]: item for item in files}
    expected_entries = set(expected_files) | {"manifest.json", RELEASE_RECORD}
    actual: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(source, followlinks=False):
        base = Path(dirpath)
        for name in [*dirnames, *filenames]:
            path = base / name
            relative = path.relative_to(source).as_posix()
            require(not path.is_symlink(), f"release_symlink_not_allowed:{relative}")
            is_junction = getattr(path, "is_junction", lambda: False)()
            require(not is_junction, f"release_symlink_not_allowed:{relative}")
        for name in filenames:
            actual.add((base / name).relative_to(source).as_posix())
    missing = sorted(expected_entries - actual)
    require(not missing, f"release_missing_file:{missing[0] if missing else ''}")
    extra = sorted(actual - expected_entries)
    require(not extra, f"release_extra_file:{extra[0] if extra else ''}")
    for relative, item in expected_files.items():
        target = source.joinpath(*relative.split("/"))
        require(target.is_file(), f"release_missing_file:{relative}")
        require(target.stat().st_size == item["size"], f"release_file_size_mismatch:{relative}")
        try:
            data = target.read_bytes()
        except OSError as error:
            raise FetchError(f"release_file_unreadable:{relative}") from error
        require(
            len(data) == item["size"] and sha256_hex(data) == item["sha256"],
            f"release_file_hash_mismatch:{relative}",
        )
        _verify_platform_mode(target, item, prefix="release")
    manifest_path = source / "manifest.json"
    require(
        manifest_path.is_file() and not manifest_path.is_symlink(),
        "release_manifest_unreadable",
    )
    _verify_platform_mode(manifest_path, {"path": "manifest.json", "mode": "0644"},
                          prefix="release")
    require(
        manifest_path.stat().st_size <= MAX_MANIFEST_BYTES,
        "release_manifest_too_large",
    )
    try:
        manifest_bytes = manifest_path.read_bytes()
    except OSError as error:
        raise FetchError("release_manifest_unreadable") from error
    require(
        sha256_hex(manifest_bytes) == inner_digest,
        "release_manifest_hash_mismatch",
    )
    expected_inner = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "package": PACKAGE_NAME,
        "version": version,
        "tag": tag,
        "tag_object": tag_object,
        "commit": commit,
        "repository": repository,
        "files": files,
        "evidence": evidence,
    }
    require(
        manifest_bytes == (canonical_json(expected_inner) + "\n").encode("utf-8"),
        "release_manifest_mismatch",
    )
    return {
        "schema_version": record["schema_version"],
        "package": record["package"],
        "version": version,
        "tag": tag,
        "tag_object": tag_object,
        "commit": commit,
        "repository": repository,
        "archive": archive,
        "manifest": manifest_meta,
        "inner_manifest_sha256": inner_digest,
        "evidence": evidence,
        "files": files,
    }
