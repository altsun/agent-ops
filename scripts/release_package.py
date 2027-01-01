"""Build a deterministic, allowlisted release package from an exact Git commit.

This module is intentionally standard-library only. It reads committed blobs
through Git (never the working tree), rejects unallowlisted tracked files in the
guarded catalog/hook roots, and binds the package manifest to exact version,
commit, annotated tag, CI evidence and provenance evidence.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tomllib
from pathlib import Path
from typing import Any

PACKAGE_NAME = "agent-ops"
SCHEMA_VERSION = 1
COMMIT_RE = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?\Z")
VERSION_RE = re.compile(
    r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?\Z"
)
REPOSITORY_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")

# Explicit allowlist of source paths and roles. Files under GUARDED_PREFIXES are
# checked in full: any tracked path there that does not match this table fails
# closed instead of being silently omitted or accidentally included.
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
GUARDED_PREFIXES = (
    "catalog/rules/",
    "catalog/skills/",
    "catalog/profiles/",
    "catalog/verification/",
    ".githooks/",
)
REQUIRED_PATHS = (
    "LICENSE",
    "config/defaults.yaml",
    ".codex/hooks.json",
    ".githooks/pre-push",
    "schemas/project-manifest.v1.schema.json",
)
REQUIRED_GROUPS = ("rules", "skills", "hooks", "catalog", "manifest")
SUPPORTED_MODES = {"100644", "100755"}
CI_REQUIRED = {
    "repository",
    "workflow",
    "workflow_path",
    "event",
    "head_sha",
    "head_branch",
    "run_id",
    "run_attempt",
    "status",
    "conclusion",
    "html_url",
}
PROVENANCE_REQUIRED = {
    "repository",
    "tag",
    "commit",
    "tag_object",
    "source_sha256",
    "evidence_sha256",
}


class ReleaseError(ValueError):
    """A fail-closed release packaging rejection with a stable reason code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def require(condition: Any, code: str) -> None:
    if not condition:
        raise ReleaseError(code)


def validate_repository_value(value: Any) -> str:
    require(isinstance(value, str) and REPOSITORY_RE.fullmatch(value), "invalid_repository")
    owner, repository = value.split("/", 1)
    require(owner not in {".", ".."} and repository not in {".", ".."}, "invalid_repository")
    return value


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git(repo: Path, *args: str, binary: bool = False) -> bytes | str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_NO_LAZY_FETCH="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_ATTR_NOSYSTEM="1",
    )
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            env=env,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ReleaseError("git_unavailable") from error
    require(result.returncode == 0, "git_command_failed")
    if binary:
        return result.stdout
    try:
        return result.stdout.decode("utf-8").strip()
    except UnicodeDecodeError as error:
        raise ReleaseError("git_output_not_utf8") from error


def validate_commit(repo: Path, commit: str) -> None:
    require(isinstance(commit, str) and COMMIT_RE.fullmatch(commit), "invalid_commit")
    try:
        resolved = _git(repo, "rev-parse", "--verify", f"{commit}^{{commit}}")
    except ReleaseError as error:
        if error.code == "git_command_failed":
            raise ReleaseError("commit_unavailable") from error
        raise
    require(resolved == commit, "commit_unavailable")


def _read_metadata_blob(repo: Path, commit: str, relative: str) -> bytes:
    return _git(repo, "cat-file", "blob", f"{commit}:{relative}", binary=True)  # type: ignore[return-value]


def read_project_version(repo: Path, commit: str) -> str:
    try:
        pyproject = tomllib.loads(
            _read_metadata_blob(repo, commit, "pyproject.toml").decode("utf-8")
        )
        package = json.loads(
            _read_metadata_blob(repo, commit, "package.json").decode("utf-8")
        )
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, json.JSONDecodeError) as error:
        raise ReleaseError("invalid_project_metadata") from error
    project = pyproject.get("project") if isinstance(pyproject, dict) else None
    require(isinstance(project, dict), "invalid_project_metadata")
    version = project.get("version")
    require(isinstance(version, str) and VERSION_RE.fullmatch(version), "invalid_project_version")
    require(isinstance(package, dict), "invalid_project_metadata")
    require(package.get("version") == version, "package_version_mismatch")
    return version


def validate_tag(repo: Path, tag: str, commit: str, version: str) -> str:
    require(isinstance(tag, str) and tag == "v" + version, "tag_version_mismatch")
    ref = "refs/tags/" + tag
    check = subprocess.run(
        ["git", "-C", str(repo), "check-ref-format", ref],
        env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        | {
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_ATTR_NOSYSTEM": "1",
        },
        capture_output=True,
        timeout=30,
        check=False,
    )
    require(check.returncode == 0, "invalid_tag_name")
    try:
        tag_oid = _git(repo, "show-ref", "--verify", "--hash", ref)
    except ReleaseError as error:
        if error.code == "git_command_failed":
            raise ReleaseError("missing_tag") from error
        raise
    require(isinstance(tag_oid, str) and COMMIT_RE.fullmatch(tag_oid), "missing_tag")
    require(_git(repo, "cat-file", "-t", tag_oid) == "tag", "annotated_tag_required")
    tag_body = _git(repo, "cat-file", "tag", tag_oid)
    expected_header = f"object {commit}\ntype commit\ntag {tag}\n"
    require(isinstance(tag_body, str) and tag_body.startswith(expected_header), "tag_binding_mismatch")
    require(_git(repo, "rev-parse", "--verify", f"{tag_oid}^{{commit}}") == commit, "tag_commit_mismatch")
    return tag_oid


def collect_files(repo: Path, commit: str) -> list[dict[str, Any]]:
    raw = _git(repo, "ls-tree", "-r", "-z", "--full-tree", commit, binary=True)
    require(isinstance(raw, bytes) and raw, "empty_tree")
    files: dict[str, dict[str, Any]] = {}
    for record in raw.split(b"\0"):
        if not record:
            continue
        meta, separator, path_bytes = record.partition(b"\t")
        require(bool(separator), "invalid_tree_record")
        parts = meta.decode("ascii", errors="strict").split(" ")
        require(len(parts) == 3, "invalid_tree_record")
        mode, kind, oid = parts
        try:
            path = path_bytes.decode("utf-8", errors="strict")
        except UnicodeDecodeError as error:
            raise ReleaseError("invalid_path") from error
        require(
            path
            and not path.startswith("/")
            and "\\" not in path
            and "\n" not in path
            and "\r" not in path
            and ".." not in path.split("/")
            and path.split("/")[0] not in ("", "."),
            "invalid_path",
        )
        matched = next(((pattern, role) for pattern, role in ALLOWLIST if pattern.fullmatch(path)), None)
        guarded = any(path.startswith(prefix) for prefix in GUARDED_PREFIXES)
        if matched is None:
            require(not guarded, f"unallowlisted_path:{path}")
            continue
        require(kind == "blob" and mode in SUPPORTED_MODES, f"unsupported_entry:{path}")
        if path == "LICENSE":
            require(mode == "100644", "invalid_license_mode")
        require(oid and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", oid), "invalid_object_id")
        content = _git(repo, "cat-file", "blob", oid, binary=True)
        require(isinstance(content, bytes) and content, f"empty_file:{path}")
        require(path not in files, f"duplicate_path:{path}")
        files[path] = {
            "path": path,
            "role": matched[1],
            "mode": 0o755 if mode == "100755" else 0o644,
            "content": content,
            "sha256": sha256_hex(content),
            "size": len(content),
        }
    for path in REQUIRED_PATHS:
        require(path in files, f"missing_required_path:{path}")
    for group in REQUIRED_GROUPS:
        require(any(item["role"] == group for item in files.values()), f"missing_group:{group}")
    return [files[path] for path in sorted(files)]


def collect_metadata(repo: Path, commit: str, tag: str, repository: str) -> dict[str, Any]:
    validate_repository_value(repository)
    validate_commit(repo, commit)
    version = read_project_version(repo, commit)
    tag_object = validate_tag(repo, tag, commit, version)
    files = collect_files(repo, commit)
    return {
        "schema_version": SCHEMA_VERSION,
        "package": PACKAGE_NAME,
        "version": version,
        "tag": tag,
        "tag_object": tag_object,
        "commit": commit,
        "repository": repository,
        "files": files,
    }


def validate_ci_evidence(value: Any, metadata: dict[str, Any]) -> dict[str, Any]:
    require(isinstance(value, dict), "invalid_ci_evidence")
    require(set(value) == CI_REQUIRED, "invalid_ci_evidence_fields")
    require(value.get("repository") == metadata["repository"], "ci_repository_mismatch")
    require(value.get("workflow") == "checks", "ci_workflow_mismatch")
    require(value.get("workflow_path") == ".github/workflows/ci.yml", "ci_workflow_path_mismatch")
    require(value.get("event") == "push", "ci_event_mismatch")
    require(value.get("head_sha") == metadata["commit"], "ci_commit_mismatch")
    require(value.get("head_branch") == metadata["tag"], "ci_tag_mismatch")
    require(type(value.get("run_id")) is int and value["run_id"] > 0, "invalid_ci_run_id")
    require(type(value.get("run_attempt")) is int and value["run_attempt"] > 0, "invalid_ci_attempt")
    require(value.get("status") == "completed", "ci_not_completed")
    require(value.get("conclusion") == "success", "ci_not_success")
    require(
        isinstance(value.get("html_url"), str)
        and value["html_url"]
        == f"https://github.com/{metadata['repository']}/actions/runs/{value['run_id']}",
        "invalid_ci_url",
    )
    return value


def validate_provenance_record(value: Any, metadata: dict[str, Any]) -> dict[str, Any]:
    require(isinstance(value, dict), "invalid_provenance_record")
    require(set(value) == PROVENANCE_REQUIRED, "invalid_provenance_record_fields")
    require(value.get("repository") == metadata["repository"], "provenance_repository_mismatch")
    require(value.get("tag") == metadata["tag"], "provenance_tag_mismatch")
    require(value.get("commit") == metadata["commit"], "provenance_commit_mismatch")
    require(value.get("tag_object") == metadata["tag_object"], "provenance_tag_object_mismatch")
    for field in ("source_sha256", "evidence_sha256"):
        require(
            isinstance(value.get(field), str) and SHA256_RE.fullmatch(value[field]),
            f"invalid_provenance_{field}",
        )
    return value


def _tar_bytes(root: str, entries: list[tuple[str, int, bytes]]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for relative, mode, content in entries:
            info = tarfile.TarInfo(f"{root}/{relative}")
            info.size = len(content)
            info.mode = mode
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mtime = 0
            archive.addfile(info, io.BytesIO(content))
    compressed = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=compressed, mtime=0, compresslevel=9) as stream:
        stream.write(buffer.getvalue())
    return compressed.getvalue()


def atomic_write(path: Path, data: bytes) -> None:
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


def build_package(
    repo: Path,
    commit: str,
    tag: str,
    repository: str,
    output_dir: Path,
    *,
    ci_evidence: Any,
    provenance_record: Any,
    provenance_record_sha256: str,
) -> dict[str, Any]:
    require(isinstance(provenance_record_sha256, str) and SHA256_RE.fullmatch(provenance_record_sha256), "invalid_provenance_record_sha256")
    metadata = collect_metadata(repo, commit, tag, repository)
    ci = validate_ci_evidence(ci_evidence, metadata)
    provenance = validate_provenance_record(provenance_record, metadata)
    manifest_files = [
        {
            "path": item["path"],
            "role": item["role"],
            "mode": "0755" if item["mode"] == 0o755 else "0644",
            "sha256": item["sha256"],
            "size": item["size"],
        }
        for item in metadata["files"]
    ]
    evidence = {
        "ci": {
            "workflow": ci["workflow"],
            "workflow_path": ci["workflow_path"],
            "run_id": ci["run_id"],
            "run_attempt": ci["run_attempt"],
            "status": ci["status"],
            "conclusion": ci["conclusion"],
            "html_url": ci["html_url"],
        },
        "provenance": {
            "tag_object": provenance["tag_object"],
            "source_sha256": provenance["source_sha256"],
            "evidence_sha256": provenance["evidence_sha256"],
            "record_sha256": provenance_record_sha256,
        },
    }
    inner_manifest = {
        "schema_version": SCHEMA_VERSION,
        "package": PACKAGE_NAME,
        "version": metadata["version"],
        "tag": metadata["tag"],
        "tag_object": metadata["tag_object"],
        "commit": metadata["commit"],
        "repository": metadata["repository"],
        "files": manifest_files,
        "evidence": evidence,
    }
    inner_bytes = (canonical_json(inner_manifest) + "\n").encode("utf-8")
    root = f"{PACKAGE_NAME}-{metadata['version']}"
    entries = [(item["path"], item["mode"], item["content"]) for item in metadata["files"]]
    entries.append(("manifest.json", 0o644, inner_bytes))
    archive_bytes = _tar_bytes(root, entries)
    archive_sha256 = sha256_hex(archive_bytes)
    archive_name = f"{PACKAGE_NAME}-{metadata['version']}.tar.gz"
    manifest_name = f"{PACKAGE_NAME}-{metadata['version']}.manifest.json"
    checksum_name = f"{archive_name}.sha256"
    sidecar = {
        **inner_manifest,
        "archive": {
            "filename": archive_name,
            "sha256": archive_sha256,
            "size": len(archive_bytes),
        },
    }
    sidecar_bytes = (json.dumps(sidecar, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
    checksum_bytes = f"{archive_sha256}  {archive_name}\n".encode("ascii")
    output_dir = output_dir.resolve()
    archive_path = output_dir / archive_name
    manifest_path = output_dir / manifest_name
    checksum_path = output_dir / checksum_name
    atomic_write(archive_path, archive_bytes)
    atomic_write(manifest_path, sidecar_bytes)
    atomic_write(checksum_path, checksum_bytes)
    return {
        "archive": archive_path,
        "manifest": manifest_path,
        "checksum": checksum_path,
        "archive_sha256": archive_sha256,
        "manifest_sha256": sha256_hex(sidecar_bytes),
        "checksum_sha256": sha256_hex(checksum_bytes),
        "version": metadata["version"],
        "tag": metadata["tag"],
        "tag_object": metadata["tag_object"],
        "commit": metadata["commit"],
        "repository": metadata["repository"],
        "inner_manifest": inner_manifest,
    }


def verify_package(result: dict[str, Any]) -> None:
    """Re-open written package assets and prove inner/outer identity and hashes."""
    archive_path = Path(result["archive"])
    manifest_path = Path(result["manifest"])
    checksum_path = Path(result["checksum"])
    try:
        archive_bytes = archive_path.read_bytes()
        manifest_bytes = manifest_path.read_bytes()
        checksum_bytes = checksum_path.read_bytes()
    except OSError as error:
        raise ReleaseError("package_asset_unreadable") from error
    require(bool(archive_bytes) and bool(manifest_bytes) and bool(checksum_bytes), "package_asset_empty")
    archive_sha = sha256_hex(archive_bytes)
    require(archive_sha == result["archive_sha256"], "package_archive_hash_mismatch")
    require(sha256_hex(manifest_bytes) == result["manifest_sha256"], "package_manifest_hash_mismatch")
    require(sha256_hex(checksum_bytes) == result["checksum_sha256"], "package_checksum_hash_mismatch")
    require(
        checksum_bytes == f"{archive_sha}  {archive_path.name}\n".encode("ascii"),
        "package_checksum_content_mismatch",
    )
    require(isinstance(result.get("inner_manifest"), dict), "package_manifest_invalid")
    inner_manifest = result["inner_manifest"]
    try:
        sidecar = json.loads(manifest_bytes.decode("utf-8"))
        inner = json.loads((canonical_json(inner_manifest) + "\n").encode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ReleaseError("package_manifest_invalid") from error
    require(
        inner_manifest.get("schema_version") == SCHEMA_VERSION
        and inner_manifest.get("package") == PACKAGE_NAME,
        "package_manifest_identity_mismatch",
    )
    for field in ("version", "tag", "tag_object", "commit", "repository"):
        require(
            inner_manifest.get(field) == result.get(field),
            "package_manifest_identity_mismatch",
        )
    require(isinstance(sidecar, dict) and sidecar.get("archive") == {
        "filename": archive_path.name,
        "sha256": archive_sha,
        "size": len(archive_bytes),
    }, "package_manifest_archive_mismatch")
    sidecar_without_archive = {key: value for key, value in sidecar.items() if key != "archive"}
    require(sidecar_without_archive == inner, "package_manifest_inner_mismatch")
    require(isinstance(inner_manifest.get("files"), list), "package_manifest_invalid")
    # An internally consistent but re-sealed archive without the legal notice
    # is not a valid package. Do not collapse duplicate license entries.
    notices = [item for item in inner_manifest["files"]
               if isinstance(item, dict) and item.get("path") == "LICENSE"]
    require(len(notices) == 1, "package_license_count_mismatch")
    require(notices[0].get("role") == "license" and notices[0].get("mode") == "0644",
            "package_license_metadata_mismatch")
    expected_files = {item["path"]: item for item in inner_manifest["files"]}
    try:
        with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as archive:
            members = archive.getmembers()
            require(
                all(member.isfile() and not member.issym() and not member.islnk() for member in members),
                "package_archive_non_file_member",
            )
            names = [member.name for member in members]
            require(len(names) == len(set(names)), "package_archive_duplicate_member")
            root = f"{PACKAGE_NAME}-{result['version']}"
            expected_names = {f"{root}/{path}" for path in expected_files} | {f"{root}/manifest.json"}
            require(set(names) == expected_names, "package_archive_members_mismatch")
            require(
                names == [f"{root}/{path}" for path in sorted(expected_files)] + [f"{root}/manifest.json"],
                "package_archive_member_order_mismatch",
            )
            for member in members:
                relative = member.name.removeprefix(root + "/")
                content = archive.extractfile(member)
                require(content is not None, "package_archive_member_unreadable")
                data = content.read()
                if relative == "manifest.json":
                    require(member.mode == 0o644, "package_file_mode_mismatch")
                    require(
                        data == (canonical_json(inner_manifest) + "\n").encode("utf-8"),
                        "package_inner_manifest_mismatch",
                    )
                else:
                    item = expected_files[relative]
                    require(len(data) == item["size"], "package_file_size_mismatch")
                    require(sha256_hex(data) == item["sha256"], "package_file_hash_mismatch")
                    require(
                        member.mode == (0o755 if item["mode"] == "0755" else 0o644),
                        "package_file_mode_mismatch",
                    )
                require(member.mtime == 0 and member.uid == 0 and member.gid == 0,
                        "package_nondeterministic_metadata")
                require(member.uname == "" and member.gname == "", "package_nondeterministic_owner")
    except (OSError, tarfile.TarError, EOFError, KeyError) as error:
        raise ReleaseError("package_archive_invalid") from error


def _load_json_object(path: Path, code: str) -> tuple[dict[str, Any], bytes]:
    try:
        data = path.read_bytes()
    except OSError as error:
        raise ReleaseError(code) from error
    require(bool(data), code)
    try:
        value = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ReleaseError(code) from error
    require(isinstance(value, dict), code)
    return value, data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--repository", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--ci-evidence", type=Path, required=True)
    parser.add_argument("--provenance-record", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        ci, _ = _load_json_object(args.ci_evidence, "missing_ci_evidence")
        provenance, provenance_bytes = _load_json_object(
            args.provenance_record, "missing_provenance_record"
        )
        result = build_package(
            args.repo_root.resolve(),
            args.commit,
            args.tag,
            args.repository,
            args.output_dir,
            ci_evidence=ci,
            provenance_record=provenance,
            provenance_record_sha256=sha256_hex(provenance_bytes),
        )
    except ReleaseError as error:
        print(f"Rejected: {error.code}", file=sys.stderr)
        return 1
    summary = {key: value for key, value in result.items() if key != "inner_manifest"}
    summary = {
        key: (str(value) if isinstance(value, Path) else value)
        for key, value in summary.items()
    }
    print(canonical_json(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
