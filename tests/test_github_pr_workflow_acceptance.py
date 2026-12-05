"""Distribution acceptance for the real resolver; no agent/model invocation."""

import hashlib
import json
import os
import shutil
import socket
from pathlib import Path
from uuid import UUID

import pytest
import yaml

from agentops import catalog

NAME = "github-pr-workflow"
PREFIX = f".agents/skills/{NAME}/"
REQUIRED = {"SKILL.md", "agents/openai.yaml", "references/verification.md"}
MANUAL = b"Synthetic project instructions.\r\nKeep this line.\r\n"
ROOT = Path(__file__).resolve().parents[1]
PROJECT_ID = UUID(int=1)
LOCK = ".agentops.lock.json"


def canonical_hash(value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode()).hexdigest()


def tree(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes() if path.is_file() else None
        for path in root.rglob("*")
    }


def commit(source, message):
    catalog.git(source, "add", ".")
    catalog.git(source, "-c", "user.name=Synthetic Test", "-c",
                "user.email=synthetic@example.invalid", "commit", "-m", message)
    return catalog.git(source, "rev-parse", "HEAD")


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    # Reuse the same local-Git/isolated-state strategy as tests/test_catalog.py.
    for key in tuple(os.environ):
        if key.startswith(("GIT_", "OPENAI_", "CODEX_", "AGENTOPS_")):
            monkeypatch.delenv(key, raising=False)
    data = tmp_path / "isolated-user-data"
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(data))
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.null.Keyring")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_ATTR_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    monkeypatch.setattr(catalog, "user_data_path", lambda *a, **kw: data)

    def deny_network(*args, **kwargs):
        raise AssertionError("acceptance test attempted a network connection")

    monkeypatch.setattr(socket.socket, "connect", deny_network)
    monkeypatch.setattr(socket.socket, "connect_ex", deny_network)
    monkeypatch.setattr(socket, "create_connection", deny_network)
    source = tmp_path / "catalog checkout"
    source.mkdir()
    shutil.copytree(ROOT / "catalog", source / "catalog")
    (source / "config").mkdir()
    shutil.copyfile(ROOT / "config/defaults.yaml", source / "config/defaults.yaml")
    (source / ".gitattributes").write_bytes(b"* text eol=lf\n")
    catalog.git(source, "init", "--template=")
    catalog.git(source, "config", "core.autocrlf", "false")
    commit(source, "synthetic catalog fixture")
    project = tmp_path / "project checkout"
    project.mkdir()
    (project / "AGENTS.md").write_bytes(MANUAL)
    (project / "local.txt").write_bytes(b"Unmanaged synthetic file.\n")
    return source, project, data


def manifest(source, project, *, profile="backend-python", include=False, exclude=False,
             project_id=PROJECT_ID):
    document = {
        "schema_version": 1,
        "project": {"id": str(project_id), "slug": "synthetic-pr-acceptance"},
        "catalog": {"profile": profile, "ref": catalog.git(source, "rev-parse", "HEAD")},
        "agents": {"enabled": ["codex"]},
        "telemetry": {"enabled": False},
    }
    if include or exclude:
        document["skills"] = {}
        if include:
            document["skills"]["include"] = [NAME]
        if exclude:
            document["skills"]["exclude"] = [NAME]
    (project / ".agentops.yaml").write_text(yaml.safe_dump(document), encoding="utf-8")


def read_lock(project):
    return json.loads((project / LOCK).read_text(encoding="utf-8"))


def read_snapshot(project, revision):
    return json.loads((project / ".agentops/snapshots" / f"{revision[7:]}.json")
                      .read_text(encoding="utf-8"))


def bundle(source):
    directory = source / "catalog/skills" / NAME
    result = {
        PREFIX + path.relative_to(directory).as_posix(): path.read_text(encoding="utf-8")
        for path in directory.rglob("*") if path.is_file()
    }
    assert {key.removeprefix(PREFIX) for key in result} >= REQUIRED
    return result


def assert_absent(project):
    assert not any(path.is_file() for path in (project / PREFIX).rglob("*"))
    lock = read_lock(project)
    assert NAME not in {skill["name"] for skill in lock["skills"]}
    assert not any(item["path"].startswith(PREFIX) for item in lock["managed_outputs"])


def assert_installed(source, project, resolved):
    expected = bundle(source)
    actual = {PREFIX + path.relative_to(project / PREFIX).as_posix():
              path.read_bytes().decode("utf-8")
              for path in (project / PREFIX).rglob("*") if path.is_file()}
    assert actual == expected
    lock = read_lock(project)
    assert lock["catalog_commit"] == catalog.git(source, "rev-parse", "HEAD")
    assert lock["config_revision"] == resolved["config_revision"]
    assert lock["unreproducible"] is False
    assert lock["config_revision"] == canonical_hash({
        "profile": lock["profile"], "files": resolved["files"],
        "renderer_version": lock["renderer_version"],
    })
    assert [item for item in lock["skills"] if item["name"] == NAME] == [{
        "name": NAME, "content_hash": canonical_hash(expected),
    }]
    owned = {item["path"]: item for item in lock["managed_outputs"]}
    assert {key for key in owned if key.startswith(PREFIX)} == set(expected)
    for relative, text in expected.items():
        assert owned[relative] == {
            "path": relative, "mode": "file", "content_hash": canonical_hash(text),
        }
    assert read_snapshot(project, lock["config_revision"]) == resolved
    assert catalog.config_status(project) == {
        "status": "synced", "config_revision": resolved["config_revision"],
        "drift": [], "unreproducible": False,
    }


def baseline(source, project):
    manifest(source, project)
    resolved = catalog.resolve(source, project)
    catalog.distribute(project, resolved, dry_run=False, adopt=True)
    assert_absent(project)
    return resolved


def enable(source, project):
    manifest(source, project, include=True)
    resolved = catalog.resolve(source, project)
    catalog.distribute(project, resolved, dry_run=False)
    assert_installed(source, project, resolved)
    return resolved


@pytest.mark.parametrize("profile", ["default", "backend-python", "backend-typescript"])
def test_opt_in_preview_apply_and_exclude(sandbox, profile):
    source, project, data = sandbox
    manifest(source, project, profile=profile)
    before = catalog.resolve(source, project)
    assert NAME not in {item["name"] for item in before["skills"]}
    original = tree(project), tree(data)
    assert PREFIX not in catalog.distribute(project, before)
    assert (tree(project), tree(data)) == original
    assert catalog.config_status(project)["status"] == "not_synced"
    catalog.distribute(project, before, dry_run=False, adopt=True)
    assert_absent(project)
    manifest(source, project, profile=profile, include=True)
    enabled = catalog.resolve(source, project)
    assert enabled["config_revision"] != before["config_revision"]
    assert {key: value for key, value in enabled["files"].items()
            if not key.startswith(PREFIX)} == before["files"]
    original = tree(project), tree(data)
    diff = catalog.distribute(project, enabled)
    for relative in bundle(source):
        assert f"+++ {relative}" in diff
    assert (tree(project), tree(data)) == original
    assert_absent(project)
    catalog.distribute(project, enabled, dry_run=False)
    assert_installed(source, project, enabled)
    assert (project / "AGENTS.md").read_bytes().startswith(MANUAL)
    original = tree(project), tree(data)
    assert catalog.distribute(project, catalog.resolve(source, project), dry_run=False) == ""
    assert (tree(project), tree(data)) == original
    manifest(source, project, profile=profile, include=True, exclude=True)
    excluded = catalog.resolve(source, project)
    assert excluded == before
    catalog.distribute(project, excluded, dry_run=False)
    assert_absent(project)
    assert (project / "local.txt").read_bytes() == b"Unmanaged synthetic file.\n"


def test_opt_in_is_project_local(sandbox):
    source, project, data = sandbox
    baseline(source, project)
    neighbor = project.parent / "independent project"
    neighbor.mkdir()
    manifest(source, neighbor, project_id=UUID(int=2))
    resolved = catalog.resolve(source, neighbor)
    catalog.distribute(neighbor, resolved, dry_run=False)
    original = tree(neighbor)
    enable(source, project)
    assert tree(neighbor) == original
    assert_absent(neighbor)
    assert catalog.config_status(neighbor)["status"] == "synced"
    assert not any(data.glob("config-recovery/*.json"))


def test_snapshot_rollback_and_restore(sandbox):
    source, project, data = sandbox
    old = baseline(source, project)
    active = enable(source, project)
    # Unowned notes must survive both rollback and opt-in restoration.
    note = project / PREFIX / "local-note.md"
    note.write_bytes(b"Unmanaged local note.\n")
    manual = (project / "AGENTS.md").read_bytes() + b"Manual addition.\n"
    (project / "AGENTS.md").write_bytes(manual)
    original = tree(project), tree(data)
    rollback = read_snapshot(project, old["config_revision"])
    diff = catalog.distribute(project, rollback)
    for relative in bundle(source):
        assert f"--- {relative}" in diff
    assert (tree(project), tree(data)) == original
    catalog.distribute(project, rollback, dry_run=False)
    assert note.read_bytes() == b"Unmanaged local note.\n"
    assert (project / "AGENTS.md").read_bytes() == manual
    assert read_lock(project)["config_revision"] == old["config_revision"]
    assert all(not (project / relative).exists() for relative in bundle(source))
    # Snapshot rollback does not rewrite the project's manifest.
    assert catalog.resolve(source, project)["config_revision"] == active["config_revision"]
    catalog.distribute(project, read_snapshot(project, active["config_revision"]), dry_run=False)
    assert note.read_bytes() == b"Unmanaged local note.\n"
    assert all((project / key).read_bytes().decode() == text
               for key, text in bundle(source).items())
    assert read_lock(project)["config_revision"] == active["config_revision"]
    assert catalog.config_status(project)["status"] == "synced"
    assert (project / "AGENTS.md").read_bytes() == manual


@pytest.mark.parametrize("relative", sorted(REQUIRED))
def test_drift_blocks_disable_and_rollback(sandbox, relative):
    source, project, data = sandbox
    old = baseline(source, project)
    enable(source, project)
    changed = project / PREFIX / relative
    changed.write_bytes(changed.read_bytes() + b"\nSynthetic manual edit.\n")
    manifest(source, project, include=False)
    assert catalog.config_status(project)["drift"] == [PREFIX + relative]
    original = tree(project), tree(data)
    candidates = (catalog.resolve(source, project), read_snapshot(project, old["config_revision"]))
    for candidate in candidates:
        with pytest.raises(ValueError, match="managed_content_drift"):
            catalog.distribute(project, candidate, dry_run=False)
        assert (tree(project), tree(data)) == original


def test_unowned_support_file_requires_adopt(sandbox):
    source, project, data = sandbox
    baseline(source, project)
    manifest(source, project, include=True)
    existing = project / PREFIX / "references/verification.md"
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"Synthetic user-owned file.\n")
    resolved = catalog.resolve(source, project)
    original = tree(project), tree(data)
    assert PREFIX + "references/verification.md" in catalog.distribute(project, resolved)
    assert (tree(project), tree(data)) == original
    with pytest.raises(ValueError, match="explicit_adopt_required"):
        catalog.distribute(project, resolved, dry_run=False)
    assert (tree(project), tree(data)) == original
    catalog.distribute(project, resolved, dry_run=False, adopt=True)
    assert_installed(source, project, resolved)


def test_pinned_update_and_snapshot_rollback(sandbox):
    source, project, data = sandbox
    baseline(source, project)
    first = enable(source, project)
    ref = source / "catalog/skills" / NAME / "references/verification.md"
    original_text = ref.read_text(encoding="utf-8").encode("utf-8")
    ref.write_bytes(original_text + b"\nSynthetic catalog update.\n")
    with pytest.raises(ValueError, match="catalog_dirty"):
        catalog.resolve(source, project)
    second_commit = commit(source, "synthetic support-file update")
    with pytest.raises(ValueError, match="checkout_does_not_match_ref"):
        catalog.resolve(source, project, update=True)
    manifest(source, project, include=True)
    with pytest.raises(ValueError, match="checkout_does_not_match_lock"):
        catalog.resolve(source, project)
    second = catalog.resolve(source, project, update=True)
    assert second["config_revision"] != first["config_revision"]
    original = tree(project), tree(data)
    assert PREFIX + "references/verification.md" in catalog.distribute(project, second)
    assert (tree(project), tree(data)) == original
    catalog.distribute(project, second, dry_run=False)
    assert_installed(source, project, second)
    assert read_lock(project)["catalog_commit"] == second_commit
    catalog.distribute(project, read_snapshot(project, first["config_revision"]), dry_run=False)
    assert (project / PREFIX / "references/verification.md").read_bytes() == original_text
    assert read_lock(project)["catalog_commit"] == first["catalog_commit"]
    assert catalog.config_status(project)["status"] == "synced"
    with pytest.raises(ValueError, match="checkout_does_not_match_lock"):
        catalog.resolve(source, project)


def test_tampered_support_snapshot_rejected(sandbox):
    source, project, data = sandbox
    baseline(source, project)
    active = enable(source, project)
    snapshot = read_snapshot(project, active["config_revision"])
    snapshot["files"][PREFIX + "references/verification.md"] += "Tampered synthetic content."
    original = tree(project), tree(data)
    with pytest.raises(ValueError, match="snapshot_content_hash"):
        catalog.distribute(project, snapshot, dry_run=False)
    assert (tree(project), tree(data)) == original


@pytest.mark.parametrize("target", ["agents/openai.yaml", LOCK])
@pytest.mark.parametrize("interrupted", [False, True])
def test_failed_apply_recovers_owned_outputs(sandbox, monkeypatch, target, interrupted):
    source, project, data = sandbox
    old = baseline(source, project)
    owned = {item["path"]: (project / item["path"]).read_bytes()
             for item in read_lock(project)["managed_outputs"]}
    original_lock = (project / LOCK).read_bytes()
    manifest(source, project, include=True)
    desired = catalog.resolve(source, project)
    atomic = catalog.atomic_text
    target_path = project / (target if target == LOCK else PREFIX + target)

    class Interrupted(BaseException):
        pass

    def fail_once(path, content):
        if path == target_path:
            monkeypatch.setattr(catalog, "atomic_text", atomic)
            atomic(path, content)
            raise Interrupted() if interrupted else OSError("synthetic write failure")
        atomic(path, content)

    monkeypatch.setattr(catalog, "atomic_text", fail_once)
    with pytest.raises(Interrupted if interrupted else OSError):
        catalog.distribute(project, desired, dry_run=False)
    if interrupted:
        assert catalog.config_status(project)["status"] == "recovery_required"
        with pytest.raises(ValueError, match="recovery_required"):
            catalog.distribute(project, desired)
        catalog.distribute(project, old, dry_run=False)
    assert (project / LOCK).read_bytes() == original_lock
    assert all((project / path).read_bytes() == content for path, content in owned.items())
    assert_absent(project)
    assert not catalog.recovery_journal(project).exists()
    assert catalog.config_status(project)["status"] == "synced"
    # A snapshot can remain after failure; only owned outputs and lock are rolled back.
    catalog.distribute(project, desired, dry_run=False)
    assert_installed(source, project, desired)
    assert not catalog.recovery_journal(project).exists()
    assert (project / "AGENTS.md").read_bytes().startswith(MANUAL)
    assert not any(data.glob("config-recovery/*.json"))


def test_sync_cli_preview_apply_rollback(sandbox):
    # Run the real Typer app in a full checkout, not a reconstructed CLI.
    from typer.testing import CliRunner

    from agentops.cli import app

    source, project, data = sandbox
    manifest(source, project)
    runner = CliRunner()
    sync = ["sync", str(source), "--project", str(project)]

    def run(*args):
        result = runner.invoke(app, list(args))
        assert result.exit_code == 0, result.output
        return result.output

    original = tree(project), tree(data)
    assert json.loads(run(*sync).splitlines()[-1])["dry_run"] is True
    assert (tree(project), tree(data)) == original
    run(*sync, "--adopt", "--no-dry-run")
    old = read_lock(project)["config_revision"]
    assert_absent(project)
    manifest(source, project, include=True)
    original = tree(project), tree(data)
    preview = run(*sync)
    assert all(relative in preview for relative in bundle(source))
    assert (tree(project), tree(data)) == original
    run(*sync, "--no-dry-run")
    assert_installed(source, project, catalog.resolve(source, project))
    assert json.loads(run("config", "status", "--project", str(project)))["status"] == "synced"
    rollback = ["config", "rollback", old, "--project", str(project)]
    original = tree(project), tree(data)
    run(*rollback)
    assert (tree(project), tree(data)) == original
    run(*rollback, "--no-dry-run")
    assert_absent(project)
    assert read_lock(project)["config_revision"] == old
    assert (project / "AGENTS.md").read_bytes().startswith(MANUAL)
