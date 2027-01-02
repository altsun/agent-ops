"""Offline tests for opt-in verified catalog release fetch (issue #204)."""

from __future__ import annotations

import copy
import gzip
import hashlib
import http.server
import io
import json
import os
import shutil
import stat
import tarfile
import threading

import pytest
import yaml
from typer.testing import CliRunner

from agentops import cli
from agentops.catalog import config_status, distribute, resolve
from agentops.catalog_release import (
    RELEASE_RECORD,
    FetchError,
    fetch_release,
    verify_release_source,
)

VERSION = "0.1.0"
TAG = "v0.1.0"
COMMIT = "1" * 40
TAG_OBJECT = "2" * 40
REPOSITORY = "altsun/agent-ops"
PROVENANCE = {
    "tag_object": TAG_OBJECT,
    "source_sha256": "3" * 64,
    "evidence_sha256": "4" * 64,
    "record_sha256": "5" * 64,
}
CI = {
    "workflow": "checks",
    "workflow_path": ".github/workflows/ci.yml",
    "run_id": 4242,
    "run_attempt": 1,
    "status": "completed",
    "conclusion": "success",
    "html_url": f"https://github.com/{REPOSITORY}/actions/runs/4242",
}


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _tar_bytes(entries):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, mode, data in entries:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = mode
            info.uid = 0
            info.gid = 0
            info.uname = ""
            info.gname = ""
            info.mtime = 0
            archive.addfile(info, io.BytesIO(data))
    compressed = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=compressed, mtime=0, compresslevel=9
    ) as stream:
        stream.write(buffer.getvalue())
    return compressed.getvalue()


def make_package(*, include_agents: bool = True):
    """Build a synthetic verified package using only the documented format."""
    raw_files = {
        "LICENSE": (b"MIT synthetic license\n", "license", "0644"),
        "catalog/rules/core/coding.md": (b"# Coding rule\n", "rules", "0644"),
        "catalog/rules/core/verification.md": (
            b"# Verification rule\n\nReviewer designations are generated.\n"
            if include_agents
            else b"# Historical verification rule\n",
            "rules",
            "0644",
        ),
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
    if not include_agents:
        raw_files.pop("catalog/agents.yaml")
    files = [
        {
            "path": path,
            "role": role,
            "mode": mode,
            "sha256": _sha(data),
            "size": len(data),
        }
        for path, (data, role, mode) in sorted(raw_files.items())
    ]
    evidence = {"ci": dict(CI), "provenance": dict(PROVENANCE)}
    inner = {
        "schema_version": 1,
        "package": "agent-ops",
        "version": VERSION,
        "tag": TAG,
        "tag_object": TAG_OBJECT,
        "commit": COMMIT,
        "repository": REPOSITORY,
        "files": copy.deepcopy(files),
        "evidence": evidence,
    }
    inner_bytes = (_canonical(inner) + "\n").encode("utf-8")
    root = f"agent-ops-{VERSION}"
    entries = [
        (f"{root}/{path}", 0o755 if mode == "0755" else 0o644, raw_files[path][0])
        for path, (_, _, mode) in sorted(raw_files.items())
    ]
    entries.append((f"{root}/manifest.json", 0o644, inner_bytes))
    archive = _tar_bytes(entries)
    sidecar = {**inner, "archive": {
        "filename": f"{root}.tar.gz",
        "sha256": _sha(archive),
        "size": len(archive),
    }}
    sidecar_bytes = (
        json.dumps(sidecar, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode("utf-8")
    return {
        "files": raw_files,
        "sidecar": sidecar,
        "sidecar_bytes": sidecar_bytes,
        "archive": archive,
        "inner_bytes": inner_bytes,
        "manifest_name": f"{root}.manifest.json",
        "archive_name": f"{root}.tar.gz",
        "sha256": _sha(archive),
    }


class ReleaseServer:
    def __init__(self) -> None:
        self.routes: dict[str, tuple[int, dict[str, str], bytes]] = {}
        self.requests: list[str] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                outer.requests.append(self.path)
                status, headers, body = outer.routes.get(
                    self.path, (404, {}, b"not found")
                )
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args) -> None:
                return

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base_url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def install(self, package: dict) -> None:
        prefix = f"/{REPOSITORY}/releases/download/{TAG}"
        self.routes[f"{prefix}/{package['manifest_name']}"] = (
            200,
            {},
            package["sidecar_bytes"],
        )
        self.routes[f"{prefix}/{package['archive_name']}"] = (
            200,
            {},
            package["archive"],
        )


@pytest.fixture
def server():
    instance = ReleaseServer()
    try:
        yield instance
    finally:
        instance.close()


def fetch_kwargs(server, output, package):
    return {
        "release": TAG,
        "sha256": package["sha256"],
        "output": output,
        "repository": REPOSITORY,
        "base_url": server.base_url,
        "allow_loopback_http": True,
        "timeout_seconds": 10.0,
    }


def project_manifest(ref: str | None = None) -> str:
    data = {
        "schema_version": 1,
        "project": {"id": "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c", "slug": "synthetic"},
        "catalog": {"profile": "default"},
    }
    if ref is not None:
        data["catalog"]["ref"] = ref
    return yaml.safe_dump(data)


def test_fetch_verifies_package_and_sync_resolves_from_record(server, tmp_path, monkeypatch):
    monkeypatch.setattr("agentops.catalog.user_data_path", lambda *a, **kw: tmp_path / "userdata")
    package = make_package()
    server.install(package)
    output = tmp_path / "verified"
    result = fetch_release(**fetch_kwargs(server, output, package))
    assert result["status"] == "verified"
    assert result["tag"] == TAG
    assert result["commit"] == COMMIT
    assert result["archive_sha256"] == package["sha256"]
    assert (output / RELEASE_RECORD).is_file()
    assert (output / "manifest.json").read_bytes() == package["inner_bytes"]
    record = json.loads((output / RELEASE_RECORD).read_text(encoding="utf-8"))
    assert record["archive"]["sha256"] == package["sha256"]
    assert record["manifest"]["sha256"] == _sha(package["sidecar_bytes"])
    assert record["evidence"] == {"ci": CI, "provenance": PROVENANCE}
    assert verify_release_source(output)["commit"] == COMMIT

    project = tmp_path / "project"
    project.mkdir()
    (project / ".agentops.yaml").write_text(project_manifest(ref=TAG), encoding="utf-8")
    resolved = resolve(output, project)
    assert resolved["catalog_commit"] == COMMIT
    assert resolved["unreproducible"] is False
    distribute(project, resolved, dry_run=False)
    assert config_status(project)["status"] == "synced"
    agents = (project / "AGENTS.md").read_text(encoding="utf-8")
    assert "# Coding rule" in agents
    assert "Reviewer designations" in agents


def test_cli_fetch_success_and_specific_failure(server, tmp_path):
    package = make_package()
    server.install(package)
    runner = CliRunner()
    args = [
        "catalog", "fetch",
        "--release", TAG,
        "--sha256", package["sha256"],
        "--output", str(tmp_path / "ok"),
        "--repository", REPOSITORY,
        "--base-url", server.base_url,
        "--allow-loopback-http",
    ]
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["status"] == "verified"

    bad = [*args]
    bad[bad.index("--output") + 1] = str(tmp_path / "bad")
    bad[bad.index("--sha256") + 1] = "0" * 64
    failed = runner.invoke(cli.app, bad)
    assert failed.exit_code != 0
    assert "archive_sha256_mismatch" in failed.output
    assert not (tmp_path / "bad").exists()


def test_invalid_arguments_are_rejected(server, tmp_path):
    package = make_package()
    server.install(package)
    kwargs = fetch_kwargs(server, tmp_path / "out", package)
    for field, value in (
        ("release", "latest"),
        ("release", "0.1.0"),
        ("sha256", "abc"),
        ("repository", "../evil"),
        ("timeout_seconds", 0),
    ):
        bad = {**kwargs, field: value}
        with pytest.raises(FetchError):
            fetch_release(**bad)
        assert not (tmp_path / "out").exists()
    with pytest.raises(FetchError) as error:
        fetch_release(**{**kwargs, "base_url": "http://example.invalid"})
    assert str(error.value) == "insecure_release_url"


def test_negative_binding_controls_fail_closed(server, tmp_path):
    base = make_package()
    server.install(base)
    cases = []

    def mutate_manifest(name, change, expected):
        package = copy.deepcopy(base)
        sidecar = json.loads(json.dumps(package["sidecar"]))
        change(sidecar)
        package["sidecar_bytes"] = (
            json.dumps(sidecar, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        ).encode("utf-8")
        cases.append((name, package, expected))

    mutate_manifest("schema", lambda m: m.__setitem__("schema_version", 2),
                    "unsupported_manifest_schema_version")
    mutate_manifest("version", lambda m: m.__setitem__("version", "9.9.9"),
                    "manifest_version_mismatch")
    mutate_manifest("tag", lambda m: m.__setitem__("tag", "v9.9.9"),
                    "manifest_tag_mismatch")
    mutate_manifest("commit", lambda m: m.__setitem__("commit", "not-a-commit"),
                    "manifest_commit_invalid")
    mutate_manifest("repository", lambda m: m.__setitem__("repository", "evil/repo"),
                    "manifest_repository_mismatch")
    mutate_manifest("archive-sha",
                    lambda m: m["archive"].__setitem__("sha256", "0" * 64),
                    "manifest_archive_pin_mismatch")
    mutate_manifest("archive-size",
                    lambda m: m["archive"].__setitem__("size", 1),
                    "manifest_archive_size_mismatch")

    def allowlist(m):
        m["files"][0]["path"] = "evil.txt"
    mutate_manifest("allowlist", allowlist, "allowlist_violation:evil.txt")

    def traversal(m):
        m["files"][0]["path"] = "../evil"
    mutate_manifest("traversal", traversal, "unsafe_path:../evil")

    def duplicate(m):
        m["files"].append(copy.deepcopy(m["files"][-1]))
    mutate_manifest(
        "duplicate", duplicate, "duplicate_path:schemas/project-manifest.v1.schema.json"
    )

    for name, package, expected in cases:
        server.install(package)
        output = tmp_path / f"out-{name}"
        with pytest.raises(FetchError) as error:
            fetch_release(**fetch_kwargs(server, output, package))
        assert str(error.value) == expected, (name, str(error.value))
        assert not output.exists()

    # Pin mismatch with an otherwise valid archive and manifest.
    server.install(base)
    bad_pin = {**fetch_kwargs(server, tmp_path / "pin", base), "sha256": "0" * 64}
    with pytest.raises(FetchError) as error:
        fetch_release(**bad_pin)
    assert str(error.value) == "archive_sha256_mismatch"
    assert not (tmp_path / "pin").exists()


def test_archive_member_controls(server, tmp_path):
    base = make_package()
    inner = json.loads((base["inner_bytes"]).decode("utf-8"))
    root = f"agent-ops-{VERSION}"

    def rebuild(entries, *, sidecar_change=None):
        package = copy.deepcopy(base)
        archive = _tar_bytes(entries)
        package["archive"] = archive
        package["sha256"] = _sha(archive)
        sidecar = copy.deepcopy(package["sidecar"])
        sidecar["archive"]["sha256"] = package["sha256"]
        sidecar["archive"]["size"] = len(archive)
        if sidecar_change:
            sidecar_change(sidecar)
        package["sidecar"] = sidecar
        package["sidecar_bytes"] = (
            json.dumps(sidecar, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        ).encode("utf-8")
        return package

    entries = []
    for item in inner["files"]:
        data, _, mode = base["files"][item["path"]]
        entries.append(
            (f"{root}/{item['path']}", 0o755 if item["mode"] == "0755" else 0o644, data)
        )
    entries.append((f"{root}/manifest.json", 0o644, base["inner_bytes"]))

    def check(name, entries_variant, expected):
        package = rebuild(entries_variant)
        server.install(package)
        output = tmp_path / name
        with pytest.raises(FetchError) as error:
            fetch_release(**fetch_kwargs(server, output, package))
        assert str(error.value) == expected, (name, str(error.value))
        assert not output.exists()

    extra = [*entries, (f"{root}/extra.txt", 0o644, b"x")]
    check("extra", extra, f"archive_extra_member:{root}/extra.txt")
    missing = [entry for entry in entries if not entry[0].endswith("LICENSE")]
    check("missing", missing, f"archive_missing_member:{root}/LICENSE")
    duplicate = [*entries, entries[0]]
    check("duplicate", duplicate, "archive_duplicate_member")
    traversal = [*entries, (f"{root}/../evil", 0o644, b"x")]
    check("traversal", traversal, f"unsafe_member_path:{root}/../evil")
    absolute = [*entries, ("/etc/passwd", 0o644, b"x")]
    check("absolute", absolute, "unsafe_member_path:/etc/passwd")
    symlink_entries = [*entries]
    link = tarfile.TarInfo(f"{root}/link")
    link.type = tarfile.SYMTYPE
    link.linkname = "LICENSE"
    symlink_package = rebuild(symlink_entries)
    # Build a raw archive containing a symlink member using the same serializer.
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name, mode, data in symlink_entries:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = mode
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mtime = 0
            archive.addfile(info, io.BytesIO(data))
        archive.addfile(link)
    compressed = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=compressed, mtime=0, compresslevel=9
    ) as stream:
        stream.write(buffer.getvalue())
    archive_bytes = compressed.getvalue()
    symlink_package["archive"] = archive_bytes
    symlink_package["sha256"] = _sha(archive_bytes)
    sidecar = copy.deepcopy(base["sidecar"])
    sidecar["archive"]["sha256"] = symlink_package["sha256"]
    sidecar["archive"]["size"] = len(archive_bytes)
    symlink_package["sidecar_bytes"] = (
        json.dumps(sidecar, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode("utf-8")
    server.install(symlink_package)
    with pytest.raises(FetchError) as error:
        fetch_release(**fetch_kwargs(server, tmp_path / "symlink", symlink_package))
    assert str(error.value) == "archive_non_file_member"

    replaced = [*entries]
    replaced[0] = (replaced[0][0], replaced[0][1], replaced[0][2] + b"tamper")
    package = rebuild(replaced)
    server.install(package)
    with pytest.raises(FetchError) as error:
        fetch_release(**fetch_kwargs(server, tmp_path / "content", package))
    assert str(error.value).startswith("archive_member_size_mismatch:")

    reordered = [entries[-1], *entries[:-1]]
    check("order", reordered, "archive_member_order_mismatch")


def test_http_controls_loopback(server, tmp_path):
    package = make_package()
    server.install(package)
    prefix = f"/{REPOSITORY}/releases/download/{TAG}"

    # Same-origin redirect is followed to the asset.
    server.routes[f"{prefix}/{package['manifest_name']}"] = (
        302,
        {"Location": f"{prefix}/{package['manifest_name']}?real=1"},
        b"",
    )
    server.routes[f"{prefix}/{package['manifest_name']}?real=1"] = (
        200,
        {},
        package["sidecar_bytes"],
    )
    output = tmp_path / "redirect-ok"
    result = fetch_release(**fetch_kwargs(server, output, package))
    assert result["status"] == "verified"
    assert f"{prefix}/{package['manifest_name']}" in server.requests

    # Redirect to a different origin is rejected without following it.
    other = ReleaseServer()
    try:
        other.install(package)
        server.install(package)
        server.routes[f"{prefix}/{package['manifest_name']}"] = (
            302,
            {"Location": f"{other.base_url}{prefix}/{package['manifest_name']}"},
            b"",
        )
        before = len(other.requests)
        with pytest.raises(FetchError) as error:
            fetch_release(**fetch_kwargs(server, tmp_path / "redirect-bad", package))
        assert str(error.value) == "untrusted_release_host"
        assert len(other.requests) == before
    finally:
        other.close()

    # 500, missing asset and declared/actual oversize fail closed.
    server.install(package)
    server.routes[f"{prefix}/{package['archive_name']}"] = (500, {}, b"error")
    with pytest.raises(FetchError) as error:
        fetch_release(**fetch_kwargs(server, tmp_path / "status", package))
    assert str(error.value) == "http_status:500"

    server.install(package)
    del server.routes[f"{prefix}/{package['manifest_name']}"]
    with pytest.raises(FetchError) as error:
        fetch_release(**fetch_kwargs(server, tmp_path / "missing", package))
    assert str(error.value) == "http_status:404"
    assert not (tmp_path / "missing").exists()


def test_sync_rejects_tampered_or_incomplete_release_directory(server, tmp_path):
    package = make_package()
    server.install(package)
    output = tmp_path / "release"
    fetch_release(**fetch_kwargs(server, output, package))
    project = tmp_path / "project"
    project.mkdir()
    (project / ".agentops.yaml").write_text(project_manifest(), encoding="utf-8")

    expected_commit = verify_release_source(output)["commit"]

    # Tampered extracted file is rejected by sync's re-verification.
    target = output / "catalog/rules/core/coding.md"
    original = target.read_bytes()
    target.write_bytes(b"tampered\n")
    with pytest.raises(FetchError) as error:
        verify_release_source(output)
    assert str(error.value).startswith("release_file_size_mismatch:")
    target.write_bytes(original)

    # Extra file is rejected; release directory is not a trusted source anymore.
    (output / "extra.txt").write_text("x", encoding="utf-8")
    with pytest.raises(FetchError) as error:
        verify_release_source(output)
    assert str(error.value).startswith("release_extra_file:extra.txt")
    (output / "extra.txt").unlink()

    # Missing file is rejected.
    (output / "LICENSE").unlink()
    with pytest.raises(FetchError) as error:
        verify_release_source(output)
    assert str(error.value).startswith("release_missing_file:LICENSE")

    # Restore valid package and prove sync still works, then check ref binding.
    output2 = tmp_path / "release2"
    server.install(package)
    fetch_release(**fetch_kwargs(server, output2, package))
    record_path = output2 / RELEASE_RECORD
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["commit"] == expected_commit
    (project / ".agentops.yaml").write_text(project_manifest(ref="v9.9.9"), encoding="utf-8")
    with pytest.raises(ValueError, match="checkout_does_not_match_ref"):
        resolve(output2, project)
    record["commit"] = COMMIT
    record_path.write_text(
        json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
    (project / ".agentops.yaml").write_text(project_manifest(ref=TAG), encoding="utf-8")
    assert resolve(output2, project)["catalog_commit"] == COMMIT

    incomplete = tmp_path / "incomplete"
    shutil.copytree(output2, incomplete)
    (incomplete / RELEASE_RECORD).unlink()
    with pytest.raises(ValueError, match="release_record_missing"):
        resolve(incomplete, project)


def _git_catalog_source(root):
    from agentops.catalog import git
    source = root / "git-catalog-origin"
    (source / "catalog/rules/core").mkdir(parents=True)
    (source / "catalog/profiles").mkdir(parents=True)
    (source / "config").mkdir(parents=True)
    (source / "catalog/rules/core/coding.md").write_text("# Coding rule\n", encoding="utf-8")
    (source / "catalog/profiles/default.yaml").write_text(
        "rules:\n  include: []\nskills:\n  include: []\n", encoding="utf-8")
    (source / "config/defaults.yaml").write_text(
        "rules:\n  include: [core/coding]\nskills:\n  include: []\n", encoding="utf-8")
    git(source, "init")
    git(source, "add", ".")
    git(source, "-c", "user.name=Synthetic Test", "-c",
        "user.email=synthetic@example.invalid", "commit", "-m", "fixture")
    return source


def test_git_checkout_classification_precedes_incidental_root_files(tmp_path):
    from agentops.catalog import git
    source = _git_catalog_source(tmp_path)
    project = tmp_path / "project"
    project.mkdir()
    (project / ".agentops.yaml").write_text(project_manifest(), encoding="utf-8")
    head = git(source, "rev-parse", "HEAD")
    for name in ("manifest.json", ".agentops-release.json"):
        (source / name).write_text("{}\n", encoding="utf-8")
        resolved = resolve(source, project)
        assert resolved["catalog_commit"] == head
        assert resolved["unreproducible"] is False
        (source / name).unlink()


def test_release_like_directory_without_record_is_rejected(tmp_path):
    source = tmp_path / "incomplete-release"
    source.mkdir()
    (source / "manifest.json").write_text("{}\n", encoding="utf-8")
    project = tmp_path / "project"
    project.mkdir()
    (project / ".agentops.yaml").write_text(project_manifest(), encoding="utf-8")
    with pytest.raises(ValueError, match="release_record_missing"):
        resolve(source, project)


def test_historical_v0_1_0_format_package_fetches_and_syncs(server, tmp_path, monkeypatch):
    monkeypatch.setattr("agentops.catalog.user_data_path", lambda *a, **kw: tmp_path / "userdata")
    package = make_package(include_agents=False)
    server.install(package)
    output = tmp_path / "historical"
    result = fetch_release(**fetch_kwargs(server, output, package))
    assert result["status"] == "verified"
    project = tmp_path / "project"
    project.mkdir()
    (project / ".agentops.yaml").write_text(project_manifest(), encoding="utf-8")
    resolved = resolve(output, project)
    assert resolved["catalog_commit"] == COMMIT
    assert "Historical verification rule" in resolved["files"]["AGENTS.md"]


def test_materialized_modes_and_sync_readback_contract(server, tmp_path, monkeypatch):
    monkeypatch.setattr("agentops.catalog.user_data_path", lambda *a, **kw: tmp_path / "userdata")
    package = make_package()
    server.install(package)
    output = tmp_path / "modes"
    fetch_release(**fetch_kwargs(server, output, package))
    for item in json.loads(package["sidecar_bytes"])["files"]:
        target = output.joinpath(*item["path"].split("/"))
        mode = stat.S_IMODE(target.stat().st_mode)
        if os.name == "nt":
            assert mode & stat.S_IWRITE
        else:
            assert mode == (0o755 if item["mode"] == "0755" else 0o644)
    manifest_mode = stat.S_IMODE((output / "manifest.json").stat().st_mode)
    if os.name == "nt":
        assert manifest_mode & stat.S_IWRITE
    else:
        assert manifest_mode == 0o644
    hook = output / ".githooks/pre-push"
    os.chmod(hook, 0o444)
    try:
        with pytest.raises(FetchError, match="release_mode_mismatch:.githooks/pre-push"):
            verify_release_source(output)
    finally:
        os.chmod(hook, 0o755)


def test_materialization_mode_failure_leaves_no_output(server, tmp_path, monkeypatch):
    import agentops.catalog_release as release_module
    package = make_package()
    server.install(package)

    def fail_chmod(path, mode):
        raise OSError("simulated chmod failure")

    monkeypatch.setattr(release_module.os, "chmod", fail_chmod)
    output = tmp_path / "mode-fail"
    with pytest.raises(FetchError, match="materialize_mode_failed:"):
        fetch_release(**fetch_kwargs(server, output, package))
    assert not output.exists()


@pytest.mark.skipif(os.name == "nt", reason="POSIX mode bits are not represented on NTFS")
def test_materialization_readback_rejects_wrong_mode(server, tmp_path, monkeypatch):
    import agentops.catalog_release as release_module
    package = make_package()
    server.install(package)

    def noop_chmod(path, mode):
        return None

    monkeypatch.setattr(release_module.os, "chmod", noop_chmod)
    output = tmp_path / "mode-readback"
    with pytest.raises(FetchError, match="materialize_mode_mismatch:"):
        fetch_release(**fetch_kwargs(server, output, package))
    assert not output.exists()


def _try_symlink(link, target):
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
        return True
    except (OSError, NotImplementedError):
        return False


def test_destination_and_source_link_safety(server, tmp_path, monkeypatch):
    monkeypatch.setattr("agentops.catalog.user_data_path", lambda *a, **kw: tmp_path / "userdata")
    package = make_package()
    server.install(package)

    dangling = tmp_path / "dangling-output"
    if _try_symlink(dangling, tmp_path / "missing-target"):
        with pytest.raises(FetchError, match="output_symlink_not_allowed"):
            fetch_release(**fetch_kwargs(server, dangling, package))

    real_parent = tmp_path / "real-parent"
    real_parent.mkdir()
    parent_link = tmp_path / "parent-link"
    if _try_symlink(parent_link, real_parent):
        with pytest.raises(FetchError, match="output_parent_symlink_not_allowed"):
            fetch_release(**fetch_kwargs(server, parent_link / "out", package))

    output = tmp_path / "release"
    fetch_release(**fetch_kwargs(server, output, package))
    source_link = tmp_path / "release-link"
    if _try_symlink(source_link, output):
        with pytest.raises(FetchError, match="release_source_symlink_not_allowed"):
            verify_release_source(source_link)
        project = tmp_path / "project"
        project.mkdir()
        (project / ".agentops.yaml").write_text(project_manifest(), encoding="utf-8")
        with pytest.raises(ValueError, match="release_source_symlink_not_allowed"):
            resolve(source_link, project)

    if os.name == "nt":
        import _winapi
        junction = tmp_path / "parent-junction"
        _winapi.CreateJunction(str(real_parent), str(junction))
        with pytest.raises(FetchError, match="output_parent_symlink_not_allowed"):
            fetch_release(**fetch_kwargs(server, junction / "out", package))
