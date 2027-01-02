"""Offline L3 verification for the opt-in catalog release fetch (issue #204).

Covers loopback HTTP positive/negative controls, an independent package oracle
derived from the documented release format, two separate mutation-evidence
families (acceptance-invariant verdict flips with valid/invalid controls, and
reason-diagnostic single-guard removals), a historical v0.1.0-format
compatibility receipt, and offline sync-from-record integration. No live GitHub
API, network beyond loopback, secrets or production data is used.
"""

from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import http.server
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import agentops.catalog_release as release  # noqa: E402
from agentops import catalog  # noqa: E402

VERSION = "0.1.0"
TAG = "v0.1.0"
COMMIT = "1" * 40
TAG_OBJECT = "2" * 40
REPOSITORY = "altsun/agent-ops"
ROOT_DIR = f"agent-ops-{VERSION}"

CI = {
    "workflow": "checks",
    "workflow_path": ".github/workflows/ci.yml",
    "run_id": 4242,
    "run_attempt": 1,
    "status": "completed",
    "conclusion": "success",
    "html_url": f"https://github.com/{REPOSITORY}/actions/runs/4242",
}
PROVENANCE = {
    "tag_object": TAG_OBJECT,
    "source_sha256": "3" * 64,
    "evidence_sha256": "4" * 64,
    "record_sha256": "5" * 64,
}
# Independent copy of the documented allowlist (docs/github-releases.md).
ORACLE_ALLOWLIST = (
    (r"LICENSE", "license"),
    (r"catalog/rules/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*\.md", "rules"),
    (r"catalog/skills/[a-z0-9][a-z0-9_-]*/SKILL\.md", "skills"),
    (r"catalog/skills/[a-z0-9][a-z0-9_-]*/agents/[a-z0-9][a-z0-9._-]*\.yaml", "skills"),
    (r"catalog/skills/[a-z0-9][a-z0-9_-]*/references/[a-z0-9][a-z0-9._-]*\.md", "skills"),
    (r"catalog/agents\.yaml", "catalog"),
    (r"catalog/profiles/[a-z0-9][a-z0-9_-]*\.yaml", "catalog"),
    (r"catalog/verification/coderabbit/check_policy\.py", "catalog"),
    (r"config/defaults\.yaml", "catalog"),
    (r"\.codex/hooks\.json", "hooks"),
    (r"\.githooks/pre-push", "hooks"),
    (r"schemas/project-manifest\.v1\.schema\.json", "manifest"),
)
ORACLE_REQUIRED_PATHS = (
    "LICENSE",
    "config/defaults.yaml",
    ".codex/hooks.json",
    ".githooks/pre-push",
    "schemas/project-manifest.v1.schema.json",
)
ORACLE_REQUIRED_GROUPS = ("rules", "skills", "hooks", "catalog", "manifest")


class VerificationError(ValueError):
    pass


def require(condition: Any, reason: str) -> None:
    if not condition:
        raise VerificationError(reason)


def canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fixture_files() -> dict[str, tuple[bytes, str, str]]:
    return {
        "LICENSE": (b"MIT synthetic license\n", "license", "0644"),
        "catalog/rules/core/coding.md": (b"# Coding rule\n", "rules", "0644"),
        "catalog/rules/core/extra.md": (b"# Extra rule\n", "rules", "0644"),
        "catalog/rules/core/verification.md": (b"# Verification rule\n", "rules", "0644"),
        "catalog/skills/fix-bug/SKILL.md": (b"# Fix bug\n", "skills", "0644"),
        "catalog/agents.yaml": (
            b"schema_version: 1\ndefault:\n  reviewer_model: null\nagents: {}\n",
            "catalog",
            "0644",
        ),
        "catalog/profiles/default.yaml": (
            b"rules:\n  include: []\nskills:\n  include: []\n",
            "catalog",
            "0644",
        ),
        "config/defaults.yaml": (
            b"rules:\n  include: [core/coding, core/verification]\nskills:\n  include: [fix-bug]\n",
            "catalog",
            "0644",
        ),
        ".codex/hooks.json": (b"{}\n", "hooks", "0644"),
        ".githooks/pre-push": (b"#!/bin/sh\nexit 0\n", "hooks", "0755"),
        "schemas/project-manifest.v1.schema.json": (b"{}\n", "manifest", "0644"),
    }


def tar_gz(entries: list[tuple[str, int, bytes]], *, mtime: int = 0) -> bytes:
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, mode, data in entries:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = mode
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mtime = mtime
            archive.addfile(info, io.BytesIO(data))
    out = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0, compresslevel=9) as stream:
        stream.write(raw.getvalue())
    return out.getvalue()


def build_package(
    files: dict[str, tuple[bytes, str, str]] | None = None,
    *,
    entries_transform: Any = None,
    manifest_mutator: Any = None,
    manifest_overrides: dict[str, Any] | None = None,
    tar_mtime: int = 0,
    include_manifest_member: bool = True,
) -> dict[str, Any]:
    files = files if files is not None else fixture_files()
    sorted_paths = sorted(files)
    file_entries = [
        {
            "path": path,
            "role": files[path][1],
            "mode": files[path][2],
            "sha256": sha(files[path][0]),
            "size": len(files[path][0]),
        }
        for path in sorted_paths
    ]
    inner = {
        "schema_version": 1,
        "package": "agent-ops",
        "version": VERSION,
        "tag": TAG,
        "tag_object": TAG_OBJECT,
        "commit": COMMIT,
        "repository": REPOSITORY,
        "files": copy.deepcopy(file_entries),
        "evidence": {"ci": dict(CI), "provenance": dict(PROVENANCE)},
    }
    if manifest_overrides:
        # Applied before inner_bytes so the inner manifest, archive and sidecar
        # stay internally consistent for a specific binding mutation.
        inner.update(copy.deepcopy(manifest_overrides))
    inner_bytes = (canonical(inner) + "\n").encode("utf-8")
    entries: list[tuple[str, int, bytes]] = [
        (
            f"{ROOT_DIR}/{path}",
            0o755 if files[path][2] == "0755" else 0o644,
            files[path][0],
        )
        for path in sorted_paths
    ]
    if include_manifest_member:
        entries.append((f"{ROOT_DIR}/manifest.json", 0o644, inner_bytes))
    if entries_transform is not None:
        entries = entries_transform(entries)
    archive = tar_gz(entries, mtime=tar_mtime)
    sidecar = {**copy.deepcopy(inner), "archive": {
        "filename": f"{ROOT_DIR}.tar.gz",
        "sha256": sha(archive),
        "size": len(archive),
    }}
    if manifest_mutator is not None:
        manifest_mutator(sidecar)
    sidecar_bytes = (
        json.dumps(sidecar, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode("utf-8")
    return {
        "files": files,
        "entries": entries,
        "archive": archive,
        "sha256": sha(archive),
        "sidecar_bytes": sidecar_bytes,
        "inner_bytes": inner_bytes,
        "manifest_name": f"{ROOT_DIR}.manifest.json",
        "archive_name": f"{ROOT_DIR}.tar.gz",
    }


def _safe_path(path: Any, prefix: str) -> bool:
    if not isinstance(path, str) or not path:
        return False
    if path.startswith("/") or "\\" in path or ":" in path:
        return False
    if any(ch in path for ch in ("\x00", "\n", "\r")):
        return False
    return all(part not in {"", ".", ".."} for part in path.split("/"))


def oracle_valid(
    package: dict[str, Any],
    *,
    pin: str,
    tag: str = TAG,
    repository: str = REPOSITORY,
    version: str = VERSION,
) -> bool:
    """Independent reference verdict derived from the documented release format."""
    archive = package["archive"]
    try:
        manifest = json.loads(package["sidecar_bytes"].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(manifest, dict):
        return False
    keys = {"schema_version", "package", "version", "tag", "tag_object", "commit",
            "repository", "files", "evidence", "archive"}
    if set(manifest) != keys or type(manifest.get("schema_version")) is not int:
        return False
    if manifest["schema_version"] != 1 or manifest.get("package") != "agent-ops":
        return False
    if manifest.get("version") != version or manifest.get("tag") != tag:
        return False
    if sha(archive) != pin:
        return False
    if not isinstance(manifest.get("commit"), str) or not re.fullmatch(
        r"[0-9a-f]{40}(?:[0-9a-f]{24})?", manifest["commit"]
    ):
        return False
    if not isinstance(manifest.get("tag_object"), str) or not re.fullmatch(
        r"[0-9a-f]{40}(?:[0-9a-f]{24})?", manifest["tag_object"]
    ):
        return False
    if manifest.get("repository") != repository:
        return False
    meta = manifest.get("archive")
    if not isinstance(meta, dict) or set(meta) != {"filename", "sha256", "size"}:
        return False
    if meta.get("filename") != f"agent-ops-{version}.tar.gz":
        return False
    if meta.get("sha256") != pin or meta.get("size") != len(archive):
        return False
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        return False
    seen: list[str] = []
    for item in files:
        if not isinstance(item, dict) or set(item) != {"path", "role", "mode", "sha256", "size"}:
            return False
        path = item["path"]
        if not _safe_path(path, "path") or path in seen:
            return False
        seen.append(path)
        if not any(
            re.fullmatch(pattern, path) and role == item["role"]
            for pattern, role in ORACLE_ALLOWLIST
        ):
            return False
        if item["mode"] not in {"0644", "0755"}:
            return False
        if path == "LICENSE" and item["mode"] != "0644":
            return False
        if not isinstance(item["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"]):
            return False
        if type(item["size"]) is not int or item["size"] <= 0:
            return False
    if seen != sorted(seen):
        return False
    if any(path not in seen for path in ORACLE_REQUIRED_PATHS):
        return False
    if any(not any(f["role"] == group for f in files) for group in ORACLE_REQUIRED_GROUPS):
        return False
    if sum(1 for f in files if f["path"] == "LICENSE") != 1:
        return False
    evidence = manifest.get("evidence")
    if not isinstance(evidence, dict) or set(evidence) != {"ci", "provenance"}:
        return False
    ci = evidence.get("ci")
    if not isinstance(ci, dict) or set(ci) != set(CI):
        return False
    if (ci.get("workflow") != "checks"
            or ci.get("workflow_path") != ".github/workflows/ci.yml"
            or ci.get("status") != "completed" or ci.get("conclusion") != "success"
            or type(ci.get("run_id")) is not int or ci["run_id"] <= 0
            or type(ci.get("run_attempt")) is not int or ci["run_attempt"] <= 0
            or ci.get("html_url") != f"https://github.com/{repository}/actions/runs/{ci.get('run_id')}"):
        return False
    prov = evidence.get("provenance")
    if not isinstance(prov, dict) or set(prov) != set(PROVENANCE):
        return False
    if prov.get("tag_object") != manifest["tag_object"]:
        return False
    if any(
        not isinstance(prov.get(field), str) or not re.fullmatch(r"[0-9a-f]{64}", prov[field])
        for field in ("source_sha256", "evidence_sha256", "record_sha256")
    ):
        return False
    inner = {k: v for k, v in manifest.items() if k != "archive"}
    inner_bytes = (canonical(inner) + "\n").encode("utf-8")
    expected_names = [f"{f'agent-ops-{version}'}/{f['path']}" for f in files]
    expected_names.append(f"{f'agent-ops-{version}'}/manifest.json")
    expected_by_name = {f"agent-ops-{version}/{f['path']}": f for f in files}
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            members = tar.getmembers()
            if not members:
                return False
            names: list[str] = []
            for member in members:
                if not member.isreg() or member.issym() or member.islnk():
                    return False
                if not _safe_path(member.name, "member") or not member.name.startswith(
                    f"agent-ops-{version}/"
                ):
                    return False
                if (member.mtime != 0 or member.uid != 0 or member.gid != 0
                        or member.uname != "" or member.gname != ""):
                    return False
                names.append(member.name)
            if len(names) != len(set(names)) or names != expected_names:
                return False
            for member in members:
                if member.name == f"agent-ops-{version}/manifest.json":
                    if member.mode != 0o644 or member.size != len(inner_bytes):
                        return False
                    stream = tar.extractfile(member)
                    if stream is None or stream.read(len(inner_bytes) + 1) != inner_bytes:
                        return False
                    continue
                item = expected_by_name[member.name]
                if member.mode != (0o755 if item["mode"] == "0755" else 0o644):
                    return False
                if member.size != item["size"]:
                    return False
                stream = tar.extractfile(member)
                if stream is None:
                    return False
                data = stream.read(item["size"] + 1)
                if len(data) != item["size"] or sha(data) != item["sha256"]:
                    return False
    except (tarfile.TarError, OSError, EOFError):
        return False
    return True


class FetchServer:
    def __init__(self) -> None:
        self.routes: dict[str, dict[str, Any]] = {}
        self.requests: list[str] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def do_GET(self) -> None:  # noqa: N802
                outer.requests.append(self.path)
                spec = outer.routes.get(self.path)
                if spec is None:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if spec.get("delay"):
                    time.sleep(float(spec["delay"]))
                self.send_response(int(spec.get("status", 200)))
                headers = spec.get("headers", {})
                for name, value in headers.items():
                    self.send_header(name, value)
                body = spec.get("body", b"")
                if "content_length" in spec:
                    self.send_header("Content-Length", str(spec["content_length"]))
                elif spec.get("omit_length"):
                    self.close_connection = True
                else:
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except OSError:
                    pass

            def log_message(self, *args: Any) -> None:
                return

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base_url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    def install(self, package: dict[str, Any], *, route_tag: str = TAG) -> None:
        prefix = f"/{REPOSITORY}/releases/download/{route_tag}"
        self.routes[f"{prefix}/{package['manifest_name']}"] = {
            "status": 200, "body": package["sidecar_bytes"],
        }
        self.routes[f"{prefix}/{package['archive_name']}"] = {
            "status": 200, "body": package["archive"],
        }

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)


def attempt(
    server: FetchServer,
    package: dict[str, Any],
    output: Path,
    *,
    pin: str | None = None,
    **overrides: Any,
) -> tuple[dict[str, Any] | None, str | None]:
    kwargs: dict[str, Any] = {
        "release": TAG,
        "sha256": pin if pin is not None else package["sha256"],
        "output": output,
        "repository": REPOSITORY,
        "base_url": server.base_url,
        "allow_loopback_http": True,
        "timeout_seconds": 5.0,
    }
    kwargs.update(overrides)
    try:
        result = release.fetch_release(**kwargs)
    except release.FetchError as error:
        return None, str(error)
    except Exception as error:  # noqa: BLE001
        return None, f"unexpected:{type(error).__name__}"
    return result, None


def sort_files(manifest: dict[str, Any]) -> None:
    manifest["files"] = sorted(manifest["files"], key=lambda item: item["path"])


class Evidence:
    def __init__(self) -> None:
        self.positive = 0
        self.negative = 0
        self.compared = 0
        self.false_positive = 0
        self.false_negative = 0

    def check_oracle(self, package: dict[str, Any], *, pin: str, expected_valid: bool) -> None:
        self.compared += 1
        verdict = oracle_valid(package, pin=pin)
        if verdict != expected_valid:
            if verdict:
                self.false_positive += 1
            else:
                self.false_negative += 1
            raise VerificationError(
                f"oracle mismatch: verdict={verdict} expected={expected_valid}"
            )


def run_controls(root: Path, evidence: Evidence) -> None:
    server = FetchServer()
    try:
        base = build_package()
        server.install(base)
        out = root / "positive"
        result, error = attempt(server, base, out)
        require(error is None and result is not None, f"positive fetch failed: {error}")
        require(result["status"] == "verified", "positive status")
        evidence.check_oracle(base, pin=base["sha256"], expected_valid=True)
        evidence.positive += 1
        for item in json.loads(base["sidecar_bytes"])["files"]:
            target = out.joinpath(*item["path"].split("/"))
            require(target.read_bytes() == base["files"][item["path"]][0],
                    f"extracted bytes mismatch: {item['path']}")
            require(sha(target.read_bytes()) == item["sha256"], "extracted hash")
            mode = stat.S_IMODE(target.stat().st_mode)
            if os.name == "nt":
                # NTFS has no POSIX permission bits; materialization promises a
                # writable file and manifest/record mode metadata only.
                require(bool(mode & stat.S_IWRITE), f"materialized writable: {item['path']}")
            else:
                require(mode == (0o755 if item["mode"] == "0755" else 0o644),
                        f"materialized mode: {item['path']}")
        require((out / "manifest.json").read_bytes() == base["inner_bytes"], "inner manifest")
        manifest_mode = stat.S_IMODE((out / "manifest.json").stat().st_mode)
        if os.name == "nt":
            require(bool(manifest_mode & stat.S_IWRITE), "manifest writable")
        else:
            require(manifest_mode == 0o644, "manifest mode")
        record = json.loads((out / release.RELEASE_RECORD).read_text(encoding="utf-8"))
        require(record["archive"]["sha256"] == sha(base["archive"]), "record archive digest")
        require(record["manifest"]["sha256"] == sha(base["sidecar_bytes"]), "record manifest")
        require(record["tag"] == TAG and record["commit"] == COMMIT, "record binding")
        require(record["evidence"] == {"ci": CI, "provenance": PROVENANCE}, "record evidence")

        # Offline sync resolves the verified directory using its record.
        project = root / "project"
        project.mkdir()
        (project / ".agentops.yaml").write_text(
            "schema_version: 1\n"
            "project:\n  id: 54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c\n  slug: synthetic\n"
            f"catalog:\n  profile: default\n  ref: {TAG}\n",
            encoding="utf-8",
        )
        resolved = catalog.resolve(out, project)
        require(resolved["catalog_commit"] == COMMIT, "sync record commit")
        evidence.positive += 1

        # Historical v0.1.0-format package compatibility (format-level offline
        # receipt only): the v0.1.0 producer allowlist had no catalog/agents.yaml
        # and the historical verification rule has no generated Reviewer
        # designations section. No immutable released v0.1.0 bytes are used.
        historical_files = {
            path: value for path, value in fixture_files().items()
            if path != "catalog/agents.yaml"
        }
        historical = build_package(historical_files)
        server.install(historical)
        historical_out = root / "historical-v0.1.0-format"
        result, error = attempt(server, historical, historical_out)
        require(error is None and result is not None, f"historical fetch: {error}")
        require(result["tag"] == TAG and result["commit"] == COMMIT, "historical result")
        evidence.check_oracle(historical, pin=historical["sha256"], expected_valid=True)
        evidence.positive += 1
        historical_project = root / "historical-project"
        historical_project.mkdir()
        (historical_project / ".agentops.yaml").write_text(
            "schema_version: 1\n"
            "project:\n  id: 54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c\n  slug: synthetic\n"
            "catalog:\n  profile: default\n",
            encoding="utf-8",
        )
        historical_resolved = catalog.resolve(historical_out, historical_project)
        require(historical_resolved["catalog_commit"] == COMMIT, "historical sync commit")
        evidence.positive += 1

        # Restore the base package routes for the remaining controls.
        server.install(base)

        # Tampering with an extracted file is rejected by sync re-verification.
        tampered = root / "tampered"
        shutil.copytree(out, tampered)
        target = tampered / "catalog/rules/core/coding.md"
        target.write_bytes(b"# Tampered rule, longer content\n")
        tampered_project = root / "tampered-project"
        tampered_project.mkdir()
        shutil.copy2(project / ".agentops.yaml", tampered_project / ".agentops.yaml")
        try:
            catalog.resolve(tampered, tampered_project)
            raise VerificationError("tampered release directory accepted by sync")
        except ValueError as error:
            require("release_file" in str(error), f"unexpected sync rejection: {error}")
        evidence.negative += 1

        # Package-level (manifest/archive) controls.
        cases: list[tuple[str, dict[str, Any], str]] = []

        def manifest_case(name: str, mutate: Any, expected: str) -> None:
            cases.append((name, build_package(manifest_mutator=mutate), expected))

        manifest_case("schema", lambda m: m.__setitem__("schema_version", 2),
                      "unsupported_manifest_schema_version")
        manifest_case("version", lambda m: m.__setitem__("version", "9.9.9"),
                      "manifest_version_mismatch")
        manifest_case("tag", lambda m: m.__setitem__("tag", "v9.9.9"),
                      "manifest_tag_mismatch")
        manifest_case("commit", lambda m: m.__setitem__("commit", "not-a-commit"),
                      "manifest_commit_invalid")
        manifest_case("repository", lambda m: m.__setitem__("repository", "evil/repo"),
                      "manifest_repository_mismatch")
        manifest_case("archive-pin",
                      lambda m: m["archive"].__setitem__("sha256", "0" * 64),
                      "manifest_archive_pin_mismatch")
        manifest_case("archive-size", lambda m: m["archive"].__setitem__("size", 1),
                      "manifest_archive_size_mismatch")
        manifest_case("evidence",
                      lambda m: m["evidence"]["ci"].__setitem__(
                          "conclusion", "failure"),
                      "manifest_ci_evidence_invalid")
        manifest_case("provenance",
                      lambda m: m["evidence"]["provenance"].__setitem__(
                          "tag_object", "9" * 40),
                      "manifest_provenance_tag_object_mismatch")

        def rename_extra(manifest: dict[str, Any]) -> None:
            for item in manifest["files"]:
                if item["path"] == "catalog/rules/core/extra.md":
                    item["path"] = "evil.txt"
            sort_files(manifest)
        manifest_case("allowlist", rename_extra, "allowlist_violation:evil.txt")

        def traversal_manifest(manifest: dict[str, Any]) -> None:
            manifest["files"][0]["path"] = "../evil"
            sort_files(manifest)
        manifest_case("traversal-manifest", traversal_manifest, "unsafe_path:../evil")

        def duplicate_manifest(manifest: dict[str, Any]) -> None:
            manifest["files"].append(copy.deepcopy(manifest["files"][-1]))
        manifest_case("duplicate", duplicate_manifest,
                      "duplicate_path:schemas/project-manifest.v1.schema.json")

        def missing_license(manifest: dict[str, Any]) -> None:
            manifest["files"] = [f for f in manifest["files"] if f["path"] != "LICENSE"]
        manifest_case("missing-license", missing_license,
                      "missing_required_path:LICENSE")

        def bad_mode(manifest: dict[str, Any]) -> None:
            for item in manifest["files"]:
                if item["path"] == "catalog/rules/core/coding.md":
                    item["mode"] = "0777"
        manifest_case("mode", bad_mode, "invalid_mode:catalog/rules/core/coding.md")

        def license_mode(manifest: dict[str, Any]) -> None:
            for item in manifest["files"]:
                if item["path"] == "LICENSE":
                    item["mode"] = "0755"
        manifest_case("license-mode", license_mode, "invalid_license_mode")

        def archive_transform(transform: Any) -> Any:
            return build_package(entries_transform=transform)

        def drop_license(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            return [entry for entry in entries if not entry[0].endswith("/LICENSE")]
        cases.append(("archive-missing", archive_transform(drop_license),
                      f"archive_missing_member:{ROOT_DIR}/LICENSE"))

        def add_extra(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            return [*entries, (f"{ROOT_DIR}/extra.txt", 0o644, b"x")]
        cases.append(("archive-extra", archive_transform(add_extra),
                      f"archive_extra_member:{ROOT_DIR}/extra.txt"))

        def duplicate_member(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            return [*entries, entries[0]]
        cases.append(("archive-duplicate", archive_transform(duplicate_member),
                      "archive_duplicate_member"))

        def add_traversal(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            return [*entries, (f"{ROOT_DIR}/../evil", 0o644, b"x")]
        cases.append(("archive-traversal", archive_transform(add_traversal),
                      f"unsafe_member_path:{ROOT_DIR}/../evil"))

        def add_absolute(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            return [*entries, ("/etc/passwd", 0o644, b"x")]
        cases.append(("archive-absolute", archive_transform(add_absolute),
                      "unsafe_member_path:/etc/passwd"))

        def reorder(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            return [entries[-1], *entries[:-1]]
        cases.append(("archive-order", archive_transform(reorder),
                      "archive_member_order_mismatch"))

        def mode_change(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            changed = []
            for name, mode, data in entries:
                if name.endswith("/LICENSE"):
                    changed.append((name, 0o755, data))
                else:
                    changed.append((name, mode, data))
            return changed
        cases.append(("archive-mode", archive_transform(mode_change),
                      "archive_member_mode_mismatch:LICENSE"))

        def size_change(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            changed = []
            for name, mode, data in entries:
                if name.endswith("/LICENSE"):
                    changed.append((name, mode, data + b"x"))
                else:
                    changed.append((name, mode, data))
            return changed
        cases.append(("archive-size", archive_transform(size_change),
                      "archive_member_size_mismatch:LICENSE"))

        def hash_change(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            changed = []
            for name, mode, data in entries:
                if name.endswith("/LICENSE"):
                    changed.append((name, mode, data.replace(b"M", b"X", 1)))
                else:
                    changed.append((name, mode, data))
            return changed
        cases.append(("archive-hash", archive_transform(hash_change),
                      "archive_member_hash_mismatch:LICENSE"))

        def inner_change(entries: list[tuple[str, int, bytes]]) -> list[tuple[str, int, bytes]]:
            changed = []
            for name, mode, data in entries:
                if name.endswith("/manifest.json"):
                    altered = data.replace(b'"v0.1.0"', b'"v0.1.1"', 1)
                    changed.append((name, mode, altered))
                else:
                    changed.append((name, mode, data))
            return changed
        cases.append(("inner-manifest", archive_transform(inner_change),
                      "archive_inner_manifest_mismatch"))

        def inner_size_change(entries: list[tuple[str, int, bytes]]) -> list[
            tuple[str, int, bytes]
        ]:
            changed = []
            for name, mode, data in entries:
                if name.endswith("/manifest.json"):
                    changed.append((name, mode, data + b" "))
                else:
                    changed.append((name, mode, data))
            return changed
        cases.append(("inner-manifest-size", archive_transform(inner_size_change),
                      "archive_inner_manifest_size_mismatch"))

        metadata_package = build_package(tar_mtime=1)
        cases.append(("archive-metadata", metadata_package,
                      "archive_nondeterministic_metadata"))

        # Manifest invalid JSON and missing fields.
        bad_json = copy.deepcopy(base)
        bad_json["sidecar_bytes"] = b"{not json"
        cases.append(("manifest-json", bad_json, "manifest_invalid_json"))

        extra_field = build_package(manifest_mutator=lambda m: m.__setitem__("extra", 1))
        cases.append(("manifest-fields", extra_field, "manifest_fields_invalid"))

        # Pin mismatch (valid archive/manifest; trusted pin differs).
        cases.append(("pin", base, "archive_sha256_mismatch"))

        for index, (name, package, expected) in enumerate(cases):
            server.install(package)
            output = root / f"negative-{index}-{name}"
            pin = "0" * 64 if name == "pin" else package["sha256"]
            if name == "pin":
                error_result, error_code = attempt(server, package, output, pin=pin)
            else:
                error_result, error_code = attempt(server, package, output)
            require(error_result is None, f"{name}: invalid package accepted")
            require(error_code is not None and error_code.startswith(expected),
                    f"{name}: expected {expected}, got {error_code}")
            require(not output.exists(), f"{name}: partial output left behind")
            evidence.check_oracle(package, pin=pin, expected_valid=False)
            evidence.negative += 1

        # Symlink archive member is rejected before extraction.
        archive = io.BytesIO()
        entries = base["entries"]
        with tarfile.open(fileobj=archive, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for name, mode, data in entries:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = mode
                info.uid = info.gid = 0
                info.uname = info.gname = ""
                info.mtime = 0
                tar.addfile(info, io.BytesIO(data))
            link = tarfile.TarInfo(f"{ROOT_DIR}/link")
            link.type = tarfile.SYMTYPE
            link.linkname = "LICENSE"
            tar.addfile(link)
        compressed = io.BytesIO()
        with gzip.GzipFile(filename="", mode="wb", fileobj=compressed, mtime=0,
                           compresslevel=9) as stream:
            stream.write(archive.getvalue())
        symlink_package = copy.deepcopy(base)
        symlink_package["archive"] = compressed.getvalue()
        symlink_package["sha256"] = sha(symlink_package["archive"])
        sidecar = json.loads(base["sidecar_bytes"].decode("utf-8"))
        sidecar["archive"]["sha256"] = symlink_package["sha256"]
        sidecar["archive"]["size"] = len(symlink_package["archive"])
        symlink_package["sidecar_bytes"] = (
            json.dumps(sidecar, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        ).encode("utf-8")
        server.install(symlink_package)
        error_result, error_code = attempt(server, symlink_package, root / "symlink")
        require(error_result is None and error_code == "archive_non_file_member",
                f"symlink control: {error_code}")
        require(not (root / "symlink").exists(), "symlink control left output")
        evidence.check_oracle(symlink_package, pin=symlink_package["sha256"],
                              expected_valid=False)
        evidence.negative += 1

        # Invalid arguments and pre-existing output.
        server.install(base)
        for index, overrides in enumerate((
            {"release": "latest"},
            {"release": "0.1.0"},
            {"sha256": "abc"},
            {"repository": "../evil"},
            {"timeout_seconds": 0},
            {"base_url": "http://example.invalid"},
        )):
            output = root / f"argument-{index}"
            result, code = attempt(server, base, output, **overrides)
            require(result is None and code is not None, f"argument control {overrides}")
            require(not output.exists(), "argument control output")
            evidence.negative += 1
        existing = root / "existing"
        existing.mkdir()
        result, code = attempt(server, base, existing)
        require(result is None and code == "output_exists", f"output_exists: {code}")
        evidence.negative += 1

        # HTTP controls.
        prefix = f"/{REPOSITORY}/releases/download/{TAG}"
        manifest_path = f"{prefix}/{base['manifest_name']}"
        archive_path = f"{prefix}/{base['archive_name']}"

        def http_case(name: str, setup: Any, expected: str, **overrides: Any) -> None:
            server.install(base)
            setup()
            output = root / f"http-{name}"
            result, code = attempt(server, base, output, **overrides)
            require(result is None and code == expected,
                    f"http {name}: expected {expected}, got {code}")
            require(not output.exists(), f"http {name}: output left")
            evidence.negative += 1

        def redirect_ok() -> None:
            server.routes[manifest_path] = {
                "status": 302, "headers": {"Location": manifest_path + "?real=1"}, "body": b"",
            }
            server.routes[manifest_path + "?real=1"] = {
                "status": 200, "body": base["sidecar_bytes"],
            }
        server.install(base)
        redirect_ok()
        output = root / "positive-redirect"
        result, code = attempt(server, base, output)
        require(code is None and result is not None, f"same-origin redirect: {code}")
        evidence.positive += 1

        http_case("404", lambda: server.routes.pop(manifest_path), "http_status:404")
        http_case("500", lambda: server.routes.__setitem__(
            archive_path, {"status": 500, "body": b"error"}), "http_status:500")
        http_case("redirect-no-location", lambda: server.routes.__setitem__(
            manifest_path, {"status": 302, "body": b""}), "redirect_without_location")
        http_case("redirect-off-host", lambda: server.routes.__setitem__(
            manifest_path, {"status": 302, "headers": {
                "Location": f"http://127.0.0.9:{server.server.server_address[1]}"
                            f"{manifest_path}"}, "body": b""}), "untrusted_release_host")
        http_case("redirect-loop", lambda: server.routes.__setitem__(
            manifest_path, {"status": 302, "headers": {"Location": manifest_path},
                            "body": b""}), "too_many_redirects")
        http_case("oversize-declared", lambda: server.routes.__setitem__(
            manifest_path, {"status": 200, "body": base["sidecar_bytes"],
                            "content_length": release.MAX_MANIFEST_BYTES + 1}),
            "response_too_large")
        http_case("timeout", lambda: server.routes.__setitem__(
            manifest_path, {"status": 200, "body": base["sidecar_bytes"], "delay": 0.6}),
            "download_timeout", timeout_seconds=0.2)

        # Streaming size bound with a lowered module cap and no Content-Length.
        server.install(base)
        server.routes[manifest_path] = {
            "status": 200, "body": base["sidecar_bytes"], "omit_length": True,
        }
        old_cap = release.MAX_MANIFEST_BYTES
        release.MAX_MANIFEST_BYTES = 16
        try:
            result, code = attempt(server, base, root / "http-stream-oversize",
                                   timeout_seconds=2.0)
        finally:
            release.MAX_MANIFEST_BYTES = old_cap
        require(result is None and code == "response_too_large",
                f"stream oversize: {code}")
        evidence.negative += 1

        # Failure during materialization leaves no output directory.
        blocked = root / "blocked"
        blocked.write_text("not a directory", encoding="utf-8")
        result, code = attempt(server, base, blocked / "child")
        require(result is None and code is not None, "blocked parent control")
        evidence.negative += 1
    finally:
        server.close()


def load_mutant(source: str, name: str, directory: Path) -> Any:
    path = directory / f"{name}.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, "mutant import spec")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _remove_output(output: Path) -> None:
    if output.is_symlink():
        output.unlink()
    elif output.exists():
        if output.is_dir():
            shutil.rmtree(output)
        else:
            output.unlink()


def baseline_outcome(server: FetchServer, package: dict[str, Any], *, pin: str,
                     output: Path) -> str:
    server.install(package)
    _remove_output(output)
    result, code = attempt(server, package, output, pin=pin)
    return "accepted" if result is not None else f"rejected:{code}"


def mutant_fetch(module: Any, server: FetchServer, package: dict[str, Any], *,
                 pin: str, output: Path, workspace: Path) -> str:
    server.install(package)
    _remove_output(output)
    stray = workspace / "evil"
    try:
        module.fetch_release(
            release=TAG,
            sha256=pin,
            output=output,
            repository=REPOSITORY,
            base_url=server.base_url,
            allow_loopback_http=True,
            timeout_seconds=5.0,
        )
    except module.FetchError as error:
        observed = f"rejected:{error}"
    except Exception as error:  # noqa: BLE001
        observed = f"unexpected:{type(error).__name__}"
    else:
        observed = "accepted"
    finally:
        # A traversal mutant may materialize "../evil" beside the temp directory.
        if stray.exists() and not stray.is_symlink():
            stray.unlink()
    return observed


def run_acceptance_mutants(workspace: Path) -> list[dict[str, Any]]:
    """Mutants that must flip the accept/reject verdict, with controls.

    Each case mutates production so a known-invalid package is accepted
    ("accepts-invalid") or a known-valid package is rejected ("rejects-valid").
    A case is killed only when the verdict actually flips and the opposite
    valid/invalid control still has its baseline outcome (specificity).
    """
    source = (ROOT / "src/agentops/catalog_release.py").read_text(encoding="utf-8")
    server = FetchServer()
    try:
        base = build_package()
        files_with_evil = {**fixture_files(), "evil.txt": (b"x\n", "rules", "0644")}
        files_with_traversal = {**fixture_files(), "../evil": (b"x\n", "rules", "0644")}
        tag_patch = build_package(manifest_overrides={"tag": "v9.9.9"})

        def change_license_mode(entries: list[tuple[str, int, bytes]]) -> list[
            tuple[str, int, bytes]
        ]:
            changed = []
            for name, mode, data in entries:
                if name.endswith("/LICENSE"):
                    changed.append((name, 0o755, data))
                else:
                    changed.append((name, mode, data))
            return changed

        def change_coding_content(entries: list[tuple[str, int, bytes]]) -> list[
            tuple[str, int, bytes]
        ]:
            changed = []
            for name, mode, data in entries:
                if name.endswith("/catalog/rules/core/coding.md"):
                    changed.append((name, mode, b"# Xoding rule\n"))
                else:
                    changed.append((name, mode, data))
            return changed

        cases: list[dict[str, Any]] = [
            {
                "name": "pin-binding-removed",
                "direction": "accepts-invalid",
                "package": base,
                "pin": "0" * 64,
                "replacements": [
                    ('    require(actual_archive_sha256 == pin, "archive_sha256_mismatch")',
                     "    pass  # mutant: direct pin binding removed"),
                    ('    require(\n'
                     '        archive.get("sha256") == pin,\n'
                     '        "manifest_archive_pin_mismatch",\n'
                     '    )',
                     "    pass  # mutant: manifest pin binding removed"),
                ],
            },
            {
                "name": "tag-binding-removed",
                "direction": "accepts-invalid",
                "package": tag_patch,
                "pin": None,
                "replacements": [
                    ('    require(manifest.get("tag") == tag, "manifest_tag_mismatch")',
                     "    pass  # mutant: tag binding removed"),
                    ('        "version": version,\n        "tag": tag,\n',
                     '        "version": version,\n        "tag": manifest.get("tag"),\n'
                     '        # mutant: inner-manifest tag binding follows the manifest\n'),
                ],
            },
            {
                "name": "commit-format-binding-removed",
                "direction": "accepts-invalid",
                "package": build_package(manifest_overrides={"commit": "not-a-commit"}),
                "pin": None,
                "replacements": [
                    ('    require(\n'
                     '        isinstance(commit, str) and '
                     'COMMIT_RE.fullmatch(commit) is not None,\n'
                     '        "manifest_commit_invalid",\n'
                     '    )',
                     "    pass  # mutant: commit format binding removed"),
                ],
            },
            {
                "name": "allowlist-binding-removed",
                "direction": "accepts-invalid",
                "package": build_package(files_with_evil),
                "pin": None,
                "replacements": [
                    ('        require(matched is not None and matched[1] == item["role"], '
                     'f"allowlist_violation:{path}")',
                     "        pass  # mutant: allowlist binding removed"),
                ],
            },
            {
                "name": "archive-mode-binding-removed",
                "direction": "accepts-invalid",
                "package": build_package(entries_transform=change_license_mode),
                "pin": None,
                "replacements": [
                    ('                require(member.mode == (0o755 if item["mode"] == "0755" '
                     'else 0o644),\n'
                     '                        f"archive_member_mode_mismatch:{item[\'path\']}")',
                     "                pass  # mutant: archive member mode binding removed"),
                ],
            },
            {
                "name": "path-safety-and-allowlist-removed",
                "direction": "accepts-invalid",
                "package": build_package(files_with_traversal),
                "pin": None,
                "replacements": [
                    ('    require(\n'
                     '        all(part not in {"", ".", ".."} for part in path.split("/")),\n'
                     '        f"{code}:{path}",\n'
                     '    )',
                     "    pass  # mutant: unsafe path part binding removed"),
                    ('        require(matched is not None and matched[1] == item["role"], '
                     'f"allowlist_violation:{path}")',
                     "        pass  # mutant: allowlist binding removed"),
                ],
            },
            {
                "name": "archive-and-materialize-hash-binding-removed",
                "direction": "accepts-invalid",
                "package": build_package(entries_transform=change_coding_content),
                "pin": None,
                "replacements": [
                    ('                require(\n'
                     '                    sha256_hex(data) == item["sha256"],\n'
                     '                    f"archive_member_hash_mismatch:{item[\'path\']}",\n'
                     '                )',
                     "                pass  # mutant: archive member hash binding removed"),
                    ('                len(data) == item["size"] and '
                     'sha256_hex(data) == item["sha256"],\n',
                     '                len(data) == item["size"],\n'
                     '                # mutant: materialize hash readback removed\n'),
                ],
            },
            {
                "name": "overstrict-version-check",
                "direction": "rejects-valid",
                "package": base,
                "pin": None,
                "replacements": [
                    ('    require(manifest.get("version") == version, "manifest_version_mismatch")',
                     '    require(manifest.get("version") == "9.9.9", "manifest_'
                     'version_mismatch")'),
                ],
            },
        ]
        reports: list[dict[str, Any]] = []
        for index, case in enumerate(cases):
            mutated = source
            for old, new in case["replacements"]:
                require(old in mutated, f"mutant anchor missing: {case['name']}")
                mutated = mutated.replace(old, new, 1)
            directory = workspace / f"acceptance-{index}"
            module = load_mutant(mutated, "catalog_release_mutant", directory)
            pin = case["pin"] if case["pin"] is not None else case["package"]["sha256"]
            baseline = baseline_outcome(
                server, case["package"], pin=pin,
                output=workspace / f"acceptance-{index}-base",
            )
            mutant_observed = mutant_fetch(
                module, server, case["package"], pin=pin,
                output=workspace / f"acceptance-{index}-out", workspace=workspace,
            )
            if case["direction"] == "accepts-invalid":
                require(baseline.startswith("rejected:"),
                        f"baseline not invalid: {case['name']}")
                flipped = mutant_observed == "accepted"
                specificity = mutant_fetch(
                    module, server, base, pin=base["sha256"],
                    output=workspace / f"acceptance-{index}-valid", workspace=workspace,
                ) == "accepted"
                specificity_label = "valid-still-accepted" if specificity else "failed"
            else:
                require(baseline == "accepted", f"baseline not valid: {case['name']}")
                flipped = mutant_observed.startswith("rejected:")
                specificity = mutant_fetch(
                    module, server, tag_patch, pin=tag_patch["sha256"],
                    output=workspace / f"acceptance-{index}-invalid", workspace=workspace,
                ).startswith("rejected:")
                specificity_label = "invalid-still-rejected" if specificity else "failed"
            reports.append({
                "name": case["name"],
                "direction": case["direction"],
                "baseline": baseline,
                "mutant": mutant_observed[:120],
                "verdict_flipped": flipped,
                "specificity": specificity_label,
                "killed": bool(flipped and specificity),
            })
        return reports
    finally:
        server.close()


def run_diagnostic_mutants(workspace: Path) -> list[dict[str, Any]]:
    """Single-guard removals reported as reason diagnostics, not kills.

    These mutants still reject the invalid package because another layer holds;
    they record whether the rejection reason changed. They are not counted as
    acceptance-invariant mutation kills.
    """
    source = (ROOT / "src/agentops/catalog_release.py").read_text(encoding="utf-8")
    server = FetchServer()
    try:
        base = build_package()
        version_patch = build_package(
            manifest_mutator=lambda m: m.__setitem__("version", "9.9.9")
        )
        tag_patch = build_package(manifest_mutator=lambda m: m.__setitem__("tag", "v9.9.9"))
        commit_patch = build_package(
            manifest_mutator=lambda m: m.__setitem__("commit", "not-a-commit")
        )

        def rename_extra(manifest: dict[str, Any]) -> None:
            for item in manifest["files"]:
                if item["path"] == "catalog/rules/core/extra.md":
                    item["path"] = "evil.txt"
            sort_files(manifest)
        allow_patch = build_package(manifest_mutator=rename_extra)

        def traversal_entries(entries: list[tuple[str, int, bytes]]) -> list[
            tuple[str, int, bytes]
        ]:
            return [*entries, (f"{ROOT_DIR}/../evil", 0o644, b"x")]
        path_patch = build_package(entries_transform=traversal_entries)

        cases = [
            ("hash-pin-diagnostic",
             '    require(actual_archive_sha256 == pin, "archive_sha256_mismatch")',
             "    pass  # mutant: archive pin binding removed",
             base, "0" * 64),
            ("version-diagnostic",
             '    require(manifest.get("version") == version, "manifest_version_mismatch")',
             "    pass  # mutant: version binding removed",
             version_patch, None),
            ("tag-diagnostic",
             '    require(manifest.get("tag") == tag, "manifest_tag_mismatch")',
             "    pass  # mutant: tag binding removed",
             tag_patch, None),
            ("commit-diagnostic",
             '    require(\n'
             '        isinstance(commit, str) and COMMIT_RE.fullmatch(commit) is not None,\n'
             '        "manifest_commit_invalid",\n'
             '    )',
             "    pass  # mutant: commit binding removed",
             commit_patch, None),
            ("allowlist-diagnostic",
             '        require(matched is not None and matched[1] == item["role"], '
             'f"allowlist_violation:{path}")',
             "        pass  # mutant: allowlist binding removed",
             allow_patch, None),
            ("path-safety-diagnostic",
             '    require(\n'
             '        all(part not in {"", ".", ".."} for part in path.split("/")),\n'
             '        f"{code}:{path}",\n'
             '    )',
             "    pass  # mutant: path safety binding removed",
             path_patch, None),
        ]
        reports: list[dict[str, Any]] = []
        for index, (name, old, new, package, pin_override) in enumerate(cases):
            require(old in source, f"mutant anchor missing: {name}")
            mutated = source.replace(old, new, 1)
            directory = workspace / f"diagnostic-{index}"
            module = load_mutant(mutated, "catalog_release_mutant", directory)
            pin = pin_override if pin_override is not None else package["sha256"]
            baseline = baseline_outcome(
                server, package, pin=pin, output=workspace / f"diagnostic-{index}-base",
            )
            observed = mutant_fetch(
                module, server, package, pin=pin,
                output=workspace / f"diagnostic-{index}-out", workspace=workspace,
            )
            reports.append({
                "name": name,
                "baseline": baseline,
                "mutant": observed[:120],
                "still_rejected": observed.startswith("rejected:"),
                "reason_changed": observed != baseline,
            })
        return reports
    finally:
        server.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-out", type=Path)
    args = parser.parse_args(argv)
    evidence = Evidence()
    try:
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            run_controls(workspace, evidence)
            acceptance = run_acceptance_mutants(workspace)
            diagnostic = run_diagnostic_mutants(workspace)
        acceptance_total = len(acceptance)
        acceptance_killed = sum(1 for item in acceptance if item["killed"])
        acceptance_survived = acceptance_total - acceptance_killed
        require(acceptance_survived == 0,
                f"surviving acceptance-invariant mutation: {acceptance}")
        require(all(item["still_rejected"] for item in diagnostic),
                f"diagnostic mutant accepted invalid input: {diagnostic}")
        require(evidence.false_positive == 0 and evidence.false_negative == 0,
                "oracle discrepancy")
        diagnostic_changed = sum(1 for item in diagnostic if item["reason_changed"])
        payload = {
            "schema_version": 2,
            "tool": "verification/catalog-fetch/check.py",
            "controls": {
                "positive": evidence.positive,
                "negative": evidence.negative,
            },
            "oracle": {
                "compared": evidence.compared,
                "false_positive": evidence.false_positive,
                "false_negative": evidence.false_negative,
            },
            "mutants": {
                "acceptance_invariant": {
                    "total": acceptance_total,
                    "killed": acceptance_killed,
                    "survived": acceptance_survived,
                    "items": acceptance,
                },
                "diagnostic": {
                    "total": len(diagnostic),
                    "still_rejected": sum(
                        1 for item in diagnostic if item["still_rejected"]
                    ),
                    "reason_changed": diagnostic_changed,
                    "items": diagnostic,
                },
            },
            "historical_v0_1_0_format": {
                "fixture": (
                    "offline synthetic package built from the v0.1.0 producer "
                    "allowlist (no catalog/agents.yaml) and a verification rule "
                    "without a generated Reviewer designations section"
                ),
                "fetch": "accepted",
                "offline_sync": "accepted",
                "actual_v0_1_0_release_artifact": (
                    "NOT RUN: no immutable released v0.1.0 bytes were downloaded "
                    "or used; format-level receipt only"
                ),
            },
            "limits": (
                "Bounded offline synthetic controls only; no live GitHub API, "
                "signed-tag or provenance verification. The oracle re-implements "
                "the documented release format independently from production code "
                "but shares the same specification and Python stdlib tar/gzip. "
                "Acceptance-invariant mutants are verdict flips with opposite "
                "controls; diagnostic mutants only record rejection-reason changes "
                "and are not counted as kills. Windows mode checks cover the "
                "writable attribute only because NTFS has no POSIX mode bits."
            ),
        }
        text = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        if args.evidence_out is not None:
            args.evidence_out.write_text(text, encoding="utf-8", newline="\n")
        print(
            f"PASS controls: {evidence.positive} positive, {evidence.negative} negative"
        )
        print(
            f"PASS oracle: {evidence.compared} compared, "
            f"FP={evidence.false_positive} FN={evidence.false_negative}"
        )
        print(
            f"PASS mutants: acceptance {acceptance_killed}/{acceptance_total} killed, "
            f"{acceptance_survived} surviving; diagnostic {len(diagnostic)} still "
            f"rejected, {diagnostic_changed} reason changed"
        )
        return 0
    except (VerificationError, release.FetchError, OSError, ValueError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
