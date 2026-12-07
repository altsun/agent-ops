"""Exercise distribution as data; never import or run the catalog verifier."""

import ast
import hashlib
import json
import os
import shutil
from itertools import product
from pathlib import Path

import pytest
import yaml

from agentops import catalog

ROOT = Path(__file__).resolve().parents[1]
TARGET = "verification/coderabbit/check_policy.py"
SOURCE = ROOT / "catalog" / TARGET
POLICY = ROOT / "tests/fixtures/coderabbit/manual-only.yaml"
ORIGINAL = "680cb39b5dd3b5124009fd4822257bdd91c8cc7e"
ORIGINAL_POLICY = "b3a064819367e71233d7616b0f77d56348520ab7"
MANIFEST = (
    "schema_version: 1\nproject:\n  id: 54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c\n"
    "  slug: synthetic\n"
)


def blob_sha(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def commit(source):
    catalog.git(source, "add", ".")
    catalog.git(source, "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                "commit", "-m", "synthetic fixture")


def select(project, selection="  coderabbit: true\n"):
    manifest = MANIFEST if selection is None else MANIFEST + "verification:\n" + selection
    (project / ".agentops.yaml").write_text(manifest, encoding="utf-8")


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    for key in tuple(os.environ):
        if key.startswith("GIT_"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_ATTR_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    source, project = tmp_path / "catalog checkout", tmp_path / "project checkout"
    source.mkdir()
    project.mkdir()
    (source / "catalog/profiles").mkdir(parents=True)
    (source / "config").mkdir()
    (source / "catalog/profiles/default.yaml").write_text("{}\n", encoding="utf-8")
    (source / "config/defaults.yaml").write_text("{}\n", encoding="utf-8")
    (source / ".gitattributes").write_text("* text\n", encoding="utf-8")
    script = source / "catalog" / TARGET
    script.parent.mkdir(parents=True)
    shutil.copyfile(SOURCE, script)
    catalog.git(source, "init")
    catalog.git(source, "config", "core.autocrlf", "false")
    catalog.git(source, "config", "core.eol", "lf")
    commit(source)
    select(project)
    shutil.copyfile(POLICY, project / ".coderabbit.yaml")
    monkeypatch.setattr(catalog, "user_data_path", lambda *a, **kw: tmp_path / "user")
    return source, project


def snapshot(project, resolved):
    rev = resolved["config_revision"][7:]
    return json.loads((project / ".agentops/snapshots" / f"{rev}.json").read_text())


def state(project):
    return {p.relative_to(project).as_posix(): p.read_bytes()
            for p in project.rglob("*") if p.is_file()}


def test_initial_artifacts_are_exact_and_script_is_only_parsed():
    # Normalize checkout EOL to the pinned Git blob representation, not policy drift.
    raw = SOURCE.read_text(encoding="utf-8").encode()
    assert blob_sha(raw) == ORIGINAL
    assert hashlib.sha256(raw).hexdigest() == (
        "5375fba93c5dac77c6ac2107bed1c52e2442d454416ad082c1f9f14ca7ce7ad6"
    )
    assert isinstance(ast.parse(raw), ast.Module)  # syntax only; no exec/import
    assert blob_sha(POLICY.read_text(encoding="utf-8").encode()) == ORIGINAL_POLICY


@pytest.mark.parametrize("selection", [None, "  coderabbit: false\n", "  {}\n"])
def test_opt_in_default_off_preserves_unowned_files(workspace, selection):
    source, project = workspace
    select(project, selection)
    target = project / TARGET
    target.parent.mkdir(parents=True)
    target.write_bytes(b"local unowned verifier\n")
    resolved = catalog.resolve(source, project)
    assert TARGET not in resolved["files"]
    catalog.distribute(project, resolved, dry_run=False)
    assert target.read_bytes() == b"local unowned verifier\n"
    assert (project / ".coderabbit.yaml").read_bytes() == POLICY.read_bytes()
    lock = json.loads((project / catalog.LOCK).read_text())
    assert TARGET not in {item["path"] for item in lock["managed_outputs"]}


@pytest.mark.parametrize("selection", [
    '  coderabbit: "true"\n', "  coderabbit: 1\n", "  coderabbit: null\n",
    "  other: true\n", "  coderabbit: true\n  command: evil\n",
    "  coderabbit: {source: ../evil.py}\n",
])
def test_invalid_manifest_controls_are_rejected(workspace, selection):
    source, project = workspace
    select(project, selection)
    before = state(project)
    with pytest.raises(ValueError, match="invalid_project_manifest"):
        catalog.resolve(source, project)
    assert state(project) == before


def test_preview_apply_idempotence_and_adopt(workspace):
    source, project = workspace
    resolved = catalog.resolve(source, project)
    target = project / TARGET
    before = state(project)
    assert TARGET in catalog.distribute(project, resolved)
    assert state(project) == before and not target.parent.exists()
    assert not catalog.recovery_journal(project).exists()
    target.parent.mkdir(parents=True)
    target.write_bytes(SOURCE.read_text(encoding="utf-8").encode())
    before = state(project)
    assert "Explicit adoption required" in catalog.distribute(project, resolved)
    with pytest.raises(ValueError, match="explicit_adopt_required"):
        catalog.distribute(project, resolved, dry_run=False)
    assert state(project) == before
    catalog.distribute(project, resolved, dry_run=False, adopt=True)
    assert blob_sha(target.read_bytes()) == ORIGINAL
    assert catalog.config_status(project)["status"] == "synced"
    assert catalog.distribute(project, resolved) == ""
    lock = json.loads((project / catalog.LOCK).read_text())
    assert {"path": TARGET, "mode": "file", "content_hash":
            catalog.fingerprint(resolved["files"][TARGET])} in lock["managed_outputs"]
    assert snapshot(project, resolved) == resolved
    assert (project / ".coderabbit.yaml").read_bytes() == POLICY.read_bytes()


@pytest.mark.parametrize("replacement", [b"different\n", b"", None])
def test_unowned_conflict_even_with_adopt(workspace, replacement):
    source, project = workspace
    target = project / TARGET
    target.parent.mkdir(parents=True)
    raw = SOURCE.read_text(encoding="utf-8").encode()
    target.write_bytes(raw.replace(b"\n", b"\r\n") if replacement is None else replacement)
    before = state(project)
    for dry_run in (True, False):
        with pytest.raises(ValueError, match="unowned_verifier_conflict"):
            catalog.distribute(project, catalog.resolve(source, project),
                               adopt=True, dry_run=dry_run)
        assert state(project) == before


@pytest.mark.parametrize("change", ["edit", "delete", "crlf"])
def test_drift_blocks_sync_opt_out_and_rollback(workspace, change):
    source, project = workspace
    resolved = catalog.resolve(source, project)
    catalog.distribute(project, resolved, dry_run=False)
    target = project / TARGET
    if change == "delete":
        target.unlink()
    else:
        raw = target.read_bytes()
        target.write_bytes(raw + b"# edit\n" if change == "edit" else
                           raw.replace(b"\n", b"\r\n"))
    assert catalog.config_status(project)["drift"] == [TARGET]
    for dry_run in (True, False):
        before = state(project)
        with pytest.raises(ValueError, match="managed_content_drift"):
            catalog.distribute(project, snapshot(project, resolved),
                               dry_run=dry_run, adopt=True)
        assert state(project) == before
    select(project, None)
    before = state(project)
    with pytest.raises(ValueError, match="managed_content_drift"):
        catalog.distribute(project, catalog.resolve(source, project), dry_run=False)
    assert state(project) == before


def test_old_snapshot_opt_out_and_explicit_rollback(workspace):
    source, project = workspace
    select(project, None)
    old = catalog.resolve(source, project)
    catalog.distribute(project, old, dry_run=False)
    select(project)
    first = catalog.resolve(source, project)
    assert first["config_revision"] != old["config_revision"]
    catalog.distribute(project, first, dry_run=False)
    catalog.distribute(project, snapshot(project, old), dry_run=False)
    assert not (project / TARGET).exists()
    assert catalog.config_status(project)["config_revision"] == old["config_revision"]
    catalog.distribute(project, snapshot(project, first), dry_run=False)
    assert blob_sha((project / TARGET).read_bytes()) == ORIGINAL
    select(project, None)
    catalog.distribute(project, catalog.resolve(source, project), dry_run=False)
    before = state(project)
    assert TARGET not in before
    with pytest.raises(ValueError, match="opt_in_required"):
        catalog.distribute(project, snapshot(project, first), dry_run=False)
    assert state(project) == before
    select(project)
    catalog.distribute(project, snapshot(project, first), dry_run=False)
    assert catalog.config_status(project)["status"] == "synced"


def test_update_pin_and_recovery_without_execution(workspace, monkeypatch):
    source, project = workspace
    first = catalog.resolve(source, project)
    catalog.distribute(project, first, dry_run=False)
    target = project / TARGET
    script = source / "catalog" / TARGET
    # A trap payload would fail immediately if imported or executed.
    trap = "raise RuntimeError('catalog script must never run')\n"
    script.write_text(trap, encoding="utf-8")
    with pytest.raises(ValueError, match="catalog_dirty"):
        catalog.resolve(source, project)
    dirty = catalog.resolve(source, project, allow_dirty=True)
    assert dirty["unreproducible"] is True
    commit(source)
    with pytest.raises(ValueError, match="match_lock"):
        catalog.resolve(source, project)
    second = catalog.resolve(source, project, update=True)
    assert second["config_revision"] != first["config_revision"]
    assert second["catalog_commit"] != first["catalog_commit"]
    assert trap in catalog.distribute(project, second)
    atomic = catalog.atomic_text

    class Interrupted(BaseException):
        pass

    def interrupt(path, content):
        atomic(path, content)
        if path == target:
            raise Interrupted()

    monkeypatch.setattr(catalog, "atomic_text", interrupt)
    with pytest.raises(Interrupted):
        catalog.distribute(project, second, dry_run=False)
    monkeypatch.setattr(catalog, "atomic_text", atomic)
    assert target.read_bytes() == trap.encode()
    assert catalog.config_status(project)["status"] == "recovery_required"
    with pytest.raises(ValueError, match="recovery_required"):
        catalog.distribute(project, first)
    # Recovery must not overwrite a post-interruption manual edit.
    target.write_bytes(b"manual edit\n")
    with pytest.raises(ValueError, match="recovery_drift"):
        catalog.distribute(project, first, dry_run=False)
    assert target.read_bytes() == b"manual edit\n"
    target.write_bytes(trap.encode())
    catalog.distribute(project, snapshot(project, first), dry_run=False)
    assert blob_sha(target.read_bytes()) == ORIGINAL
    assert catalog.config_status(project)["status"] == "synced"
    catalog.distribute(project, second, dry_run=False)
    assert target.read_bytes() == trap.encode()
    assert catalog.config_status(project)["status"] == "synced"
    catalog.distribute(project, snapshot(project, first), dry_run=False)
    assert blob_sha(target.read_bytes()) == ORIGINAL


def test_tampered_snapshot_and_unapproved_paths(workspace):
    source, project = workspace
    first = catalog.resolve(source, project)
    before = state(project)
    first["files"][TARGET] += "# tampered\n"
    with pytest.raises(ValueError, match="snapshot_content_hash_mismatch"):
        catalog.distribute(project, first, dry_run=False)
    for path in (".coderabbit.yaml", "verification/coderabbit/extra.py",
                 ".github/workflows/review.yml", "verification/coderabbit/../evil.py"):
        forged = catalog.resolve(source, project)
        forged["files"][path] = "forged\n"
        forged["config_revision"] = catalog.fingerprint({
            k: forged[k] for k in ("profile", "files", "renderer_version")
        })
        with pytest.raises(ValueError, match="invalid_managed_output"):
            catalog.distribute(project, forged, dry_run=False)
    assert state(project) == before


@pytest.mark.parametrize("location", ["source", "target"])
def test_symlink_is_rejected(workspace, tmp_path, location):
    source, project = workspace
    external = tmp_path / "external.py"
    external.write_bytes(b"untouched\n")
    target = (source / "catalog" / TARGET) if location == "source" else project / TARGET
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    try:
        target.symlink_to(external)
    except OSError:
        pytest.skip("symlink unavailable on this account")
    with pytest.raises(ValueError, match="symlink_or_junction"):
        resolved = catalog.resolve(source, project, allow_dirty=True)
        catalog.distribute(project, resolved, dry_run=False)
    assert external.read_bytes() == b"untouched\n"


def test_missing_source_and_profile_cannot_enable(workspace):
    source, project = workspace
    (source / "catalog" / TARGET).unlink()
    with pytest.raises(ValueError, match="missing_coderabbit_verifier"):
        catalog.resolve(source, project, allow_dirty=True)
    select(project, None)
    (source / "config/defaults.yaml").write_text("verification: {coderabbit: true}\n")
    with pytest.raises(ValueError, match="unknown_profile_key"):
        catalog.resolve(source, project, allow_dirty=True)


def test_canonical_lf_from_independent_checkout(workspace, tmp_path):
    source, project = workspace
    first = catalog.resolve(source, project)
    clone = tmp_path / "second checkout"
    # Synthetic repo allows native EOL; the real agent-ops repo pins LF.
    catalog.git(source, "clone", "--no-local", "--config", "core.autocrlf=false",
                "--config", "core.eol=crlf", str(source), str(clone))
    path = clone / "catalog" / TARGET
    assert b"\r\n" in path.read_bytes()
    assert b"\r\n" not in (source / "catalog" / TARGET).read_bytes()
    assert not catalog.git(clone, "status", "--porcelain")
    second = catalog.resolve(clone, project)
    assert first == second
    catalog.distribute(project, second, dry_run=False)
    assert blob_sha((project / TARGET).read_bytes()) == ORIGINAL


# Independent fixture-only check. Not the distributed verifier or a service test.
# Strictly pin this known baseline, including every write-like switch.
EXPECTED = {
    "version": 2, "language": "en-US", "early_access": False,
    "reviews": {
        "profile": "chill", "request_changes_workflow": False, "review_status": False,
        "review_progress": False, "commit_status": False,
        "auto_review": {"enabled": False, "auto_incremental_review": False,
                        "description_keyword": "", "labels": [], "drafts": False},
        "slop_detection": {"enabled": False}, "auto_approvals": {"enabled": False},
        "finishing_touches": {key: {"enabled": False}
                              for key in ("autofix", "fix_ci", "unit_tests")},
    },
    "chat": {"auto_reply": False},
}


def baseline_policy(text):
    if any(ord(char) not in (10, 13) and not 32 <= ord(char) <= 126 for char in text):
        raise ValueError("nonprintable policy")
    for token in yaml.scan(text):
        if isinstance(token, (yaml.AliasToken, yaml.AnchorToken)):
            raise ValueError("alias or anchor")
    node = yaml.compose(text, Loader=yaml.SafeLoader)

    def check_keys(item):
        if isinstance(item, yaml.MappingNode):
            keys = [key.value for key, _ in item.value if isinstance(key, yaml.ScalarNode)]
            if len(keys) != len(item.value) or len(set(keys)) != len(keys):
                raise ValueError("duplicate or invalid key")
            for _, child in item.value:
                check_keys(child)
        elif isinstance(item, yaml.SequenceNode):
            for child in item.value:
                check_keys(child)

    check_keys(node)
    loaded = yaml.safe_load(text)
    # JSON comparison distinguishes booleans from integers (False == 0 in Python).
    if json.dumps(loaded, sort_keys=True) != json.dumps(EXPECTED, sort_keys=True):
        raise ValueError("not the pinned manual-only baseline")
    return loaded


def test_independent_policy_model_64_valuations():
    policy = baseline_policy(POLICY.read_text(encoding="utf-8"))
    settings = policy["reviews"]["auto_review"]
    for opened, updated, draft, label, keyword, manual in product((False, True), repeat=6):
        automatic = (not draft or settings["drafts"]) and (
            (opened and settings["enabled"])
            or (updated and settings["enabled"] and settings["auto_incremental_review"])
            or (opened and label and bool(settings["labels"]))
            or (opened and keyword and bool(settings["description_keyword"]))
        )
        assert not automatic
        assert (automatic or (manual and not draft)) == (manual and not draft)


@pytest.mark.parametrize("mutation", [
    lambda t: t.replace("auto_review:\n    enabled: false", "auto_review:\n    enabled: true"),
    lambda t: t.replace('description_keyword: ""', 'description_keyword: "fixture"'),
    lambda t: t.replace("labels: []", 'labels: ["fixture"]'),
    lambda t: t + "\nversion: 2\n",
    lambda t: t + '\nextra_config: "fixture"\n',
    lambda t: t.replace("\n", "\v", 1),
    lambda t: "# invalid\x00\n" + t,
    lambda t: t.replace("auto_reply: false", "auto_reply: true"),
    lambda t: t.replace("drafts: false", "drafts: true"),
    lambda t: t.replace("auto_incremental_review: false", "auto_incremental_review: true"),
])
def test_independent_policy_negative_controls(mutation):
    text = POLICY.read_text(encoding="utf-8")
    changed = mutation(text)
    assert changed != text
    with pytest.raises(ValueError):
        baseline_policy(changed)


@pytest.mark.parametrize("newline, spaces", product(("\n", "\r\n", "\r"), (" ", "  ")))
def test_independent_policy_formatting_variants(newline, spaces):
    text = POLICY.read_text(encoding="utf-8")
    text = text.replace('description_keyword: ""', f'description_keyword:{spaces}""')
    text = text.replace("labels: []", f"labels:{spaces}[]")
    assert baseline_policy(text.replace("\n", newline)) == EXPECTED
