import copy
import json
import os
import runpy
import shutil
from pathlib import Path
from uuid import UUID

import pytest
import yaml

from agentops.catalog import (
    config_status,
    distribute,
    fingerprint,
    git,
    read_yaml,
    recovery_journal,
    resolve,
    safe_path,
    section,
)
from agentops.settings import load_settings

IDENTITY = "project:\n  id: 54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c\n  slug: synthetic\n"


@pytest.fixture
def catalog_origin(tmp_path, monkeypatch):
    # Ignore workstation Git attributes/configuration; the fixture controls EOL explicitly.
    for key in tuple(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_ATTR_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    source = tmp_path / "origin"
    source.mkdir()
    for name in ("catalog", "config"):
        shutil.copytree(Path(name), source / name)
    # The real repo pins LF. This synthetic commit deliberately allows both
    # checkout EOLs, to exercise the renderer rather than Git's LF protection.
    (source / ".gitattributes").write_bytes(b"* text\n")
    git(source, "init")
    git(source, "config", "core.autocrlf", "false")
    git(source, "config", "core.eol", "lf")
    git(source, "add", ".")
    git(source, "-c", "user.name=Synthetic Test", "-c",
        "user.email=synthetic@example.invalid", "commit", "-m", "fixture")
    return source


def make_device(origin, root, eol, device_id):
    root.mkdir()
    source = root / "catalog checkout"
    git(origin, "clone", "--no-local", "--config", "core.autocrlf=false",
        "--config", f"core.eol={eol}", str(origin), str(source))
    commit = git(origin, "rev-parse", "HEAD")
    assert git(source, "rev-parse", "HEAD") == commit
    assert git(source, "status", "--porcelain") == ""
    project = root / "project checkout"
    project.mkdir()
    manifest = ("schema_version: 1\n" + IDENTITY + "catalog:\n  profile: backend-python\n"
                f"  ref: {commit}\n")
    newline = "\r\n" if eol == "crlf" else "\n"
    (project / ".agentops.yaml").write_bytes(manifest.replace("\n", newline).encode())
    data = root / "user"
    data.mkdir()
    (data / "config.json").write_text(json.dumps({
        "device_id": str(device_id), "api_url": "http://127.0.0.1:1", "environment": "test",
    }), encoding="utf-8")
    return source, project, data


@pytest.fixture(params=["lf", "crlf"])
def catalog(catalog_origin, tmp_path, monkeypatch, request):
    source, project, data = make_device(catalog_origin, tmp_path / "device", request.param,
                                        UUID(int=1))
    monkeypatch.setenv("AGENTOPS_DATA_DIR", str(data))
    monkeypatch.setattr("agentops.catalog.user_data_path", lambda *a, **kw: data)
    return source, project


def test_independent_devices_render_identical_managed_outputs(
    catalog_origin, tmp_path, monkeypatch,
):
    devices = [make_device(catalog_origin, tmp_path / name, eol, UUID(int=index))
               for index, (name, eol) in enumerate((("Linux profile", "lf"),
                                                    ("Windows profile", "crlf")), 1)]
    reports = []
    for (source, project, data), newline in zip(devices, (b"\n", b"\r\n"), strict=True):
        with monkeypatch.context() as mp:
            mp.setenv("AGENTOPS_DATA_DIR", str(data))
            mp.setattr("agentops.catalog.user_data_path", lambda *a, data=data, **kw: data)
            # Prove the input differs at the byte level, not merely by a label.
            for relative in ("config/defaults.yaml", "catalog/rules/core/coding.md",
                             "catalog/skills/fix-bug/SKILL.md"):
                raw = (source / relative).read_bytes()
                assert newline in raw
                assert (b"\r\n" in raw) == (newline == b"\r\n")
            manual = b"Device-local manual instructions." + newline
            agents = project / "AGENTS.md"
            agents.write_bytes(manual)
            resolved = resolve(source, project)
            assert not resolved["unreproducible"]
            distribute(project, resolved, dry_run=False, adopt=True)
            assert config_status(project)["status"] == "synced"
            assert agents.read_bytes().startswith(manual)
            assert distribute(project, resolved) == ""
            lock = json.loads((project / ".agentops.lock.json").read_text(encoding="utf-8"))
            actual = {}
            for item in lock["managed_outputs"]:
                text = (project / item["path"]).read_bytes().decode()
                if item["mode"] == "section":
                    text = section(text)
                assert text is not None and "\r" not in text
                assert fingerprint(text) == item["content_hash"]
                actual[item["path"]] = text
            assert actual == resolved["files"]
            for skill in lock["skills"]:
                prefix = f'.agents/skills/{skill["name"]}/'
                assert fingerprint({p: text for p, text in actual.items()
                                    if p.startswith(prefix)}) == skill["content_hash"]
            reports.append((load_settings(data).device_id, resolved, lock, actual))
    assert reports[0][0] != reports[1][0]
    assert reports[0][1:] == reports[1][1:]
    assert devices[0][1] != devices[1][1]
    assert read_yaml(devices[0][1] / ".agentops.yaml") == read_yaml(
        devices[1][1] / ".agentops.yaml"
    )
    journals = []
    # A line-ending rewrite of a managed file is still drift, not an adoption.
    for source, project, data in devices:
        with monkeypatch.context() as mp:
            mp.setattr("agentops.catalog.user_data_path", lambda *a, data=data, **kw: data)
            journals.append(recovery_journal(project))
            assert config_status(project)["status"] == "synced"
            if project == devices[0][1]:
                skill = project / ".agents/skills/fix-bug/SKILL.md"
                changed = skill.read_bytes().replace(b"\n", b"\r\n")
                skill.write_bytes(changed)
                assert config_status(project)["drift"] == [".agents/skills/fix-bug/SKILL.md"]
                with pytest.raises(ValueError, match="managed_content_drift"):
                    distribute(project, resolve(source, project), dry_run=False)
                assert skill.read_bytes() == changed
    assert journals[0] != journals[1]


@pytest.mark.parametrize("profile", ["default", "backend-python", "backend-typescript"])
def test_shared_verification_rule_distribution(catalog, profile):
    source, project = catalog
    manifest = project / ".agentops.yaml"
    original = manifest.read_text(encoding="utf-8").replace("backend-python", profile)
    manifest.write_text(original, encoding="utf-8")
    rule = (source / "catalog/rules/core/verification.md").read_text(encoding="utf-8").rstrip()
    first = resolve(source, project)
    assert first["files"]["AGENTS.md"].count(rule) == 1
    distribute(project, first, dry_run=False)
    assert config_status(project)["status"] == "synced"
    assert (project / "AGENTS.md").read_text(encoding="utf-8").count(rule) == 1
    assert distribute(project, first) == ""

    manifest.write_text(original + "rules:\n  include: [core/verification]\n", encoding="utf-8")
    assert resolve(source, project) == first  # Explicit include does not duplicate the rule.

    manifest.write_text(original + "rules:\n  exclude: [core/verification]\n", encoding="utf-8")
    excluded = resolve(source, project)
    assert rule not in excluded["files"]["AGENTS.md"]
    assert excluded["config_revision"] != first["config_revision"]
    distribute(project, excluded, dry_run=False)
    assert rule not in (project / "AGENTS.md").read_text(encoding="utf-8")
    assert config_status(project)["status"] == "synced"

    manifest.write_text(original, encoding="utf-8")
    assert resolve(source, project) == first
    distribute(project, first, dry_run=False)
    assert (project / "AGENTS.md").read_text(encoding="utf-8").count(rule) == 1
    assert config_status(project)["status"] == "synced"


def test_agent_reviewer_designations_are_generated_from_registry(catalog):
    source, project = catalog
    registry = read_yaml(source / "catalog/agents.yaml")
    rule = (source / "catalog/rules/core/verification.md").read_text(encoding="utf-8")
    resolved = resolve(source, project)
    agents_md = resolved["files"]["AGENTS.md"]
    assert agents_md.count("## Reviewer designations") == 1
    assert "- Default for agents without an entry: `gpt-6.2-astra`." in agents_md
    assert "- `mana` (Mana): reviewer model `gpt-6.2-astra`." in agents_md
    assert "- `deepseek` (DeepSeek): reviewer model `deepseek-flash`." in agents_md
    # The shared policy stays agent-neutral: designations live only in the registry
    # and the generated block, never in the rule prose itself.
    for entry in registry["agents"].values():
        assert entry["display_name"] not in rule
        assert entry["reviewer_model"] not in rule
    assert registry["default"]["reviewer_model"] not in rule
    manifest = project / ".agentops.yaml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + "rules:\n  exclude: [core/verification]\n",
        encoding="utf-8",
    )
    excluded = resolve(source, project)
    assert "## Reviewer designations" not in excluded["files"]["AGENTS.md"]


def test_agent_registry_extension_and_fail_closed(catalog):
    source, project = catalog
    registry_path = source / "catalog/agents.yaml"
    base = read_yaml(registry_path)
    first = resolve(source, project)
    extended = copy.deepcopy(base)
    extended["agents"]["synthetic-agent"] = {
        "display_name": "Synthetic Agent",
        "reviewer_model": "synthetic-reviewer",
    }
    registry_path.write_text(yaml.safe_dump(extended, sort_keys=False), encoding="utf-8")
    resolved = resolve(source, project, allow_dirty=True)
    agents_md = resolved["files"]["AGENTS.md"]
    # One registry entry is enough: no policy or checker change is needed.
    assert (
        "- `synthetic-agent` (Synthetic Agent): reviewer model `synthetic-reviewer`."
        in agents_md
    )
    assert resolved["config_revision"] != first["config_revision"]
    assert "Synthetic Agent" not in (source / "catalog/rules/core/verification.md").read_text(
        encoding="utf-8"
    )
    # Missing designations are rendered as explicit blockers, never a silent fallback.
    blocked = copy.deepcopy(extended)
    blocked["agents"]["deepseek"]["reviewer_model"] = None
    blocked["default"]["reviewer_model"] = None
    registry_path.write_text(yaml.safe_dump(blocked, sort_keys=False), encoding="utf-8")
    blocked_md = resolve(source, project, allow_dirty=True)["files"]["AGENTS.md"]
    assert (
        "- Default for agents without an entry: none — stop and report the blocker."
        in blocked_md
    )
    assert (
        "- `deepseek` (DeepSeek): reviewer model none — stop and report the blocker."
        in blocked_md
    )


def test_agent_registry_rejects_invalid_designations(catalog):
    source, project = catalog
    registry_path = source / "catalog/agents.yaml"
    original = read_yaml(registry_path)
    cases = (
        (lambda data: data["agents"]["deepseek"].pop("reviewer_model"), "invalid_agent_entry"),
        (
            lambda data: data["agents"]["deepseek"].update(reviewer_model="DeepSeek Flash"),
            "invalid_reviewer_model",
        ),
        (
            lambda data: data["agents"].update({"Bad Slug": data["agents"].pop("deepseek")}),
            "invalid_agent_slug",
        ),
        (lambda data: data.update(extra=True), "invalid_agent_registry"),
        (lambda data: data.update(agents=[]), "invalid_agent_registry"),
        (
            lambda data: data["agents"]["mana"].update(display_name="Mana [x](y)"),
            "invalid_agent_display_name",
        ),
        (
            lambda data: data["agents"]["mana"].update(author_models=["synthetic-model"]),
            "invalid_agent_entry",
        ),
        (lambda data: data["default"].update(extra=True), "invalid_agent_registry"),
    )
    for mutate, error in cases:
        candidate = copy.deepcopy(original)
        mutate(candidate)
        registry_path.write_text(yaml.safe_dump(candidate, sort_keys=False), encoding="utf-8")
        with pytest.raises(ValueError, match=error):
            resolve(source, project, allow_dirty=True)


def test_missing_agent_registry_fails_closed_for_new_rules(catalog):
    source, project = catalog
    registry_path = source / "catalog/agents.yaml"
    rule_path = source / "catalog/rules/core/verification.md"
    original_rule = rule_path.read_text(encoding="utf-8")
    registry_path.unlink()
    with pytest.raises(ValueError, match="missing_agent_registry"):
        resolve(source, project, allow_dirty=True)
    # Older catalogs whose shared policy never referenced designations still resolve.
    rule_path.write_text(
        original_rule.replace("Reviewer designations", "Legacy reviewer list"),
        encoding="utf-8",
    )
    legacy = resolve(source, project, allow_dirty=True)
    assert "## Reviewer designations" not in legacy["files"]["AGENTS.md"]


def test_preview_adopt_drift_and_manual_preservation(catalog):
    source, project = catalog
    agents = project / "AGENTS.md"
    agents.write_text("Manual instructions.\n", encoding="utf-8")
    resolved = resolve(source, project)
    with pytest.raises(ValueError, match="adopt"):
        distribute(project, resolved, dry_run=False)
    diff = distribute(project, resolved)
    assert "agentops:begin" in diff
    assert agents.read_text() == "Manual instructions.\n"
    assert not (project / ".agentops.lock.json").exists()
    distribute(project, resolved, dry_run=False, adopt=True)
    assert config_status(project)["status"] == "synced"
    assert agents.read_text().startswith("Manual instructions.\n")
    assert distribute(project, resolved) == ""
    agents.write_text(agents.read_text().replace("Generated by", "Edited by"), encoding="utf-8")
    assert config_status(project)["status"] == "drift"
    with pytest.raises(ValueError, match="drift"):
        distribute(project, resolved, dry_run=False)


def test_profiles_exclusion_snapshot_and_revision(catalog):
    source, project = catalog
    first = resolve(source, project)
    assert first == resolve(source, project)
    distribute(project, first, dry_run=False)
    manifest = project / ".agentops.yaml"
    manifest.write_text("schema_version: 1\n" + IDENTITY +
                        "skills:\n  exclude: [fix-bug]\n", encoding="utf-8")
    second = resolve(source, project)
    assert second["config_revision"] != first["config_revision"]
    distribute(project, second, dry_run=False)
    assert not (project / ".agents/skills/fix-bug/SKILL.md").exists()
    snapshot = project / ".agentops/snapshots" / (first["config_revision"][7:] + ".json")
    # Snapshots are canonical UTF-8, independently of checkout EOL and OS locale.
    raw = snapshot.read_bytes()
    restored = json.loads(snapshot.read_text(encoding="utf-8"))
    assert restored == first == json.loads(raw)

    # A total single-byte decoder permits JSON parsing but corrupts Unicode.
    # Exercise the actual content-hash guard without relying on the host locale.
    misdecoded = json.loads(raw.decode("latin-1"))
    assert misdecoded != restored  # Non-vacuous for the current Unicode catalog.
    assert misdecoded["config_revision"] == first["config_revision"]
    before_rejection = {
        path: path.read_bytes()
        for path in (project / "AGENTS.md", project / ".agentops.lock.json", snapshot)
    }
    with pytest.raises(ValueError, match="^snapshot_content_hash_mismatch$"):
        distribute(project, misdecoded, dry_run=False)
    assert all(path.read_bytes() == value for path, value in before_rejection.items())
    assert not (project / ".agents/skills/fix-bug/SKILL.md").exists()

    distribute(project, restored, dry_run=False)
    assert (project / ".agents/skills/fix-bug/SKILL.md").is_file()
    assert json.loads((project / ".agentops.lock.json").read_text())["config_revision"] == (
        first["config_revision"])


def test_dirty_unknown_keys_and_traversal(catalog):
    source, project = catalog
    rule = source / "catalog/rules/core/coding.md"
    rule.write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="dirty"):
        resolve(source, project)
    assert resolve(source, project, allow_dirty=True)["unreproducible"] is True
    (project / ".agentops.yaml").write_text("schema_version: 1\napi_url: evil\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown_manifest"):
        resolve(source, project, allow_dirty=True)
    for relative in ("../escape", "C:/escape", "a\\b"):
        with pytest.raises(ValueError):
            safe_path(project, relative)


def test_preserves_manual_crlf_and_rejects_tampered_snapshot(catalog):
    source, project = catalog
    manual = b"Manual instructions.\r\nSecond line.\r\n"
    agents = project / "AGENTS.md"
    agents.write_bytes(manual)
    resolved = resolve(source, project)
    distribute(project, resolved, adopt=True, dry_run=False)
    assert agents.read_bytes().startswith(manual)
    resolved["files"]["AGENTS.md"] = "tampered"
    with pytest.raises(ValueError, match="snapshot_content_hash"):
        distribute(project, resolved, dry_run=False)


def test_pin_and_symlink_protection(catalog):
    source, project = catalog
    resolved = resolve(source, project)
    distribute(project, resolved, dry_run=False)
    lockpath = project / ".agentops.lock.json"
    lock = json.loads(lockpath.read_text())
    lock["catalog_commit"] = "a" * 40
    lockpath.write_text(json.dumps(lock), encoding="utf-8")
    with pytest.raises(ValueError, match="match_lock"):
        resolve(source, project)
    assert resolve(source, project, update=True)["catalog_commit"] == resolved["catalog_commit"]
    link = project / "linked"
    try:
        link.symlink_to(source, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation unavailable on this Windows account")
    with pytest.raises(ValueError):
        safe_path(project, "linked/config/defaults.yaml")


@pytest.mark.parametrize("interrupted", [False, True])
@pytest.mark.parametrize("target", ["AGENTS.md", ".agentops.lock.json"])
def test_failed_update_recovers_before_retry_or_rollback(catalog, monkeypatch, interrupted, target):
    from agentops import catalog as module
    source, project = catalog
    agents = project / "AGENTS.md"
    agents.write_bytes(b"Manual instructions.\r\n")
    first = resolve(source, project)
    distribute(project, first, dry_run=False, adopt=True)
    originals = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    rule = source / "catalog/rules/core/coding.md"
    rule.write_text("Changed synthetic rule.\n", encoding="utf-8")
    skill = source / "catalog/skills/fix-bug/SKILL.md"
    skill.write_text("Changed synthetic skill.\n", encoding="utf-8")
    second = resolve(source, project, allow_dirty=True)
    atomic = module.atomic_text
    class Interrupted(BaseException):
        pass
    def fail(path, content):
        if path.name == target:
            if interrupted:
                atomic(path, content)
                raise Interrupted()
            monkeypatch.setattr(module, "atomic_text", atomic)
            raise OSError("synthetic write failure")
        atomic(path, content)
    monkeypatch.setattr(module, "atomic_text", fail)
    with pytest.raises(Interrupted if interrupted else OSError):
        distribute(project, second, dry_run=False)
    monkeypatch.setattr(module, "atomic_text", atomic)
    if interrupted:
        assert config_status(project)["status"] == "recovery_required"
        with pytest.raises(ValueError, match="recovery_required"):
            distribute(project, first)
    else:
        assert config_status(project)["status"] == "synced"
        assert all(p.read_bytes() == value for p, value in originals.items())
    distribute(project, first, dry_run=False)
    assert all(p.read_bytes() == value for p, value in originals.items())
    distribute(project, second, dry_run=False)
    assert config_status(project)["status"] == "synced"
    assert agents.read_bytes().startswith(b"Manual instructions.\r\n")


def test_apply_ignores_workspace_recovery_journal(catalog):
    source, project = catalog
    path = project / ".agentops/config-transaction.json"
    path.parent.mkdir()
    path.write_text(json.dumps([{
        "path": "AGENTS.md", "before": "Synthetic unowned instructions.", "after": None,
    }]), encoding="utf-8")
    distribute(project, resolve(source, project), dry_run=False)
    assert "Synthetic unowned instructions." not in (project / "AGENTS.md").read_text()


def test_recovery_preserves_edits_made_after_interruption(catalog, monkeypatch):
    from agentops import catalog as module
    source, project = catalog
    resolved = resolve(source, project)
    atomic = module.atomic_text
    class Interrupted(BaseException):
        pass
    def fail(path, content):
        if path.name == "AGENTS.md":
            raise Interrupted()
        atomic(path, content)
    monkeypatch.setattr(module, "atomic_text", fail)
    with pytest.raises(Interrupted):
        distribute(project, resolved, dry_run=False)
    monkeypatch.setattr(module, "atomic_text", atomic)
    skill = project / ".agents/skills/fix-bug/SKILL.md"
    skill.write_text("Manual recovery edit.", encoding="utf-8")
    with pytest.raises(ValueError, match="recovery_drift"):
        distribute(project, resolved, dry_run=False)
    assert skill.read_text() == "Manual recovery edit."


def test_distribution_probe_report_comparison(catalog_origin):
    probe = runpy.run_path("scripts/probe-config-distribution.py")
    commit = git(catalog_origin, "rev-parse", "HEAD")
    first = probe["make_report"](catalog_origin, commit, str(UUID(int=1)), "lf")
    second = probe["make_report"](catalog_origin, commit, str(UUID(int=2)), "crlf")
    compare = probe["compare"]
    assert first["observed"] and second["observed"]
    result = compare(first, second)
    assert result["observed"] and not result["physical_device_identity_verified"]
    assert not compare(first, first)["observed"]
    assert not compare(first, {**second, "observed": False})["observed"]
    assert not compare(first, {**second, "skills": []})["observed"]
    changed = {**second, "config_revision": "sha256:" + "f" * 64}
    assert compare(first, changed)["different_fields"] == ["config_revision"]
    assert not compare(first, changed)["observed"]
    with pytest.raises(ValueError, match="full_catalog_commit_required"):
        probe["make_report"](catalog_origin, "HEAD", str(UUID(int=1)), "lf")

def test_repository_size_rule_opt_in_sync(catalog):
    source, project = catalog
    exact = (source / "catalog/rules/core/repository-size.md").read_text(encoding="utf-8").strip()
    default = resolve(source, project)
    assert exact not in default["files"]["AGENTS.md"]
    manifest = project / ".agentops.yaml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + "\nrules:\n  include: [core/repository-size]\n",
        encoding="utf-8",
    )
    manual = "Synthetic manual instructions.\n"
    agents = project / "AGENTS.md"
    agents.write_text(manual, encoding="utf-8")
    selected = resolve(source, project)
    assert selected["config_revision"] != default["config_revision"]
    assert selected["files"]["AGENTS.md"].count(exact) == 1
    before = agents.read_bytes()
    distribute(project, selected, dry_run=True)
    assert agents.read_bytes() == before
    distribute(project, selected, dry_run=False, adopt=True)
    assert config_status(project)["status"] == "synced"
    assert agents.read_text(encoding="utf-8").startswith(manual)
    assert agents.read_text(encoding="utf-8").count(exact) == 1
