"""Offline catalog resolution and ownership-checked configuration distribution."""

import difflib
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import yaml
from platformdirs import user_data_path

from agentops.catalog_release import RELEASE_RECORD, verify_release_source
from agentops.contract import validator

BEGIN = "<!-- agentops:begin -->"
END = "<!-- agentops:end -->"
LOCK = ".agentops.lock.json"
CODERABBIT_VERIFIER = "verification/coderabbit/check_policy.py"
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]*(?:/[a-z0-9][a-z0-9_-]*)*\Z")
AGENT_SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")
REVIEWER_MODEL = re.compile(r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?\Z")
AGENT_DISPLAY_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9 ._-]{0,62}[A-Za-z0-9])?\Z")
REVIEWER_SECTION = "## Reviewer designations"


def fingerprint(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode()).hexdigest()


def safe_path(root: Path, relative: str) -> Path:
    part = Path(relative)
    if part.is_absolute() or ".." in part.parts or ":" in relative or "\\" in relative:
        raise ValueError("unsafe_path")
    target = root / part
    for parent in [target, *target.parents]:
        if parent == root.parent:
            break
        if parent.is_symlink() or (hasattr(parent, "is_junction") and parent.is_junction()):
            raise ValueError("symlink_or_junction")
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError("path_escape")
    return target


def read_yaml(path: Path) -> dict[str, Any]:
    if path.stat().st_size > 65536:
        raise ValueError("configuration_too_large")
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("invalid_configuration")
    return value


def _reviewer_model(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not REVIEWER_MODEL.fullmatch(value):
        raise ValueError("invalid_reviewer_model")
    return value


def read_agent_registry(source: Path) -> dict[str, Any]:
    """Read the bounded agent-to-reviewer model registry from the catalog source."""
    data = read_yaml(safe_path(source, "catalog/agents.yaml"))
    if set(data) - {"schema_version", "default", "agents"} or data.get("schema_version") != 1:
        raise ValueError("invalid_agent_registry")
    default = data.get("default")
    default_model = None
    if default is not None:
        if not isinstance(default, dict) or set(default) != {"reviewer_model"}:
            raise ValueError("invalid_agent_registry")
        default_model = _reviewer_model(default["reviewer_model"])
    agents_raw = data.get("agents")
    if not isinstance(agents_raw, dict):
        raise ValueError("invalid_agent_registry")
    agents: dict[str, dict[str, str | None]] = {}
    for slug, entry in agents_raw.items():
        if not isinstance(slug, str) or not AGENT_SLUG.fullmatch(slug):
            raise ValueError("invalid_agent_slug")
        if not isinstance(entry, dict) or set(entry) != {"display_name", "reviewer_model"}:
            raise ValueError("invalid_agent_entry")
        display_name = entry["display_name"]
        if not isinstance(display_name, str) or not AGENT_DISPLAY_NAME.fullmatch(display_name):
            raise ValueError("invalid_agent_display_name")
        agents[slug] = {
            "display_name": display_name,
            "reviewer_model": _reviewer_model(entry["reviewer_model"]),
        }
    return {"default_model": default_model, "agents": agents}


def render_reviewer_designations(registry: dict[str, Any]) -> str:
    """Render the registry as the managed, agent-neutral designation section."""
    lines = [
        REVIEWER_SECTION,
        "",
        "Generated from `catalog/agents.yaml`; edit that source, not this section.",
        "Use the creating agent's stable `agent:<slug>` attribution as the key.",
        "",
    ]
    default_model = registry["default_model"]
    if default_model:
        lines.append(f"- Default for agents without an entry: `{default_model}`.")
    else:
        lines.append(
            "- Default for agents without an entry: none — stop and report the blocker."
        )
    for slug in sorted(registry["agents"]):
        entry = registry["agents"][slug]
        model = entry["reviewer_model"]
        target = f"`{model}`" if model else "none — stop and report the blocker"
        lines.append(f"- `{slug}` ({entry['display_name']}): reviewer model {target}.")
    return "\n".join(lines) + "\n"


def atomic_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid4()}.tmp")
    try:
        with temp.open("x", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def git(source: Path, *args: str) -> str:
    result = subprocess.run(["git", "-c", f"safe.directory={source.as_posix()}",
                             "-C", str(source), *args], check=True,
                            capture_output=True, text=True, timeout=15)
    return result.stdout.strip()


def resolve(source: Path, project: Path, allow_dirty: bool = False,
            update: bool = False) -> dict[str, Any]:
    original_source = Path(source)
    source, project = original_source.resolve(), Path(project).resolve()
    manifest = read_yaml(safe_path(project, ".agentops.yaml"))
    allowed = {"schema_version", "project", "catalog", "agents", "rules", "skills",
               "context", "telemetry", "sync", "verification"}
    if set(manifest) - allowed or manifest.get("schema_version") != 1:
        raise ValueError("unknown_manifest_key_or_version")
    if not validator("project-manifest").is_valid(manifest):
        raise ValueError("invalid_project_manifest")
    selection = manifest.get("catalog", {})
    if set(selection) - {"ref", "profile"}:
        raise ValueError("unknown_catalog_key")
    release = None
    record_path = source / RELEASE_RECORD
    git_marker = source / ".git"
    if git_marker.exists() or git_marker.is_symlink():
        # An ordinary Git checkout or worktree (".git" directory or gitfile)
        # keeps the existing Git resolution path even when an incidental file
        # such as manifest.json or .agentops-release.json exists at its root.
        commit = git(source, "rev-parse", "HEAD")
        dirty = bool(git(source, "status", "--porcelain", "--", "catalog", "config"))
    elif record_path.exists() or record_path.is_symlink():
        # An extracted, fetch-verified release directory is not a Git checkout.
        # Require and re-verify its local record; never fall back to Git here.
        release = verify_release_source(original_source)
        commit = release["commit"]
        dirty = False
    elif (source / "manifest.json").exists() or (source / "manifest.json").is_symlink():
        # A release-like directory without its verification record is incomplete
        # (for example interrupted extraction) and must not be accepted by sync.
        raise ValueError("release_record_missing")
    else:
        commit = git(source, "rev-parse", "HEAD")
        dirty = bool(git(source, "status", "--porcelain", "--", "catalog", "config"))
    if dirty and not allow_dirty:
        raise ValueError("catalog_dirty")
    lockpath = safe_path(project, LOCK)
    previous = json.loads(lockpath.read_text(encoding="utf-8")) if lockpath.exists() else None
    ref = selection.get("ref")
    if ref:
        if release is not None:
            if ref not in (release["commit"], release["tag"]):
                raise ValueError("checkout_does_not_match_ref")
        elif git(source, "rev-parse", "--verify", "--end-of-options",
                 f"{ref}^{{commit}}") != commit:
            raise ValueError("checkout_does_not_match_ref")
    if previous and not update and previous["catalog_commit"] != commit:
        raise ValueError("checkout_does_not_match_lock_use_update")
    profile = selection.get("profile", "default")
    if not isinstance(profile, str) or not IDENTIFIER.fullmatch(profile) or "/" in profile:
        raise ValueError("invalid_profile")
    defaults = read_yaml(safe_path(source, "config/defaults.yaml"))
    profile_data = read_yaml(safe_path(source, f"catalog/profiles/{profile}.yaml"))
    files: dict[str, str] = {}
    rules: list[str] = []
    skill_names: list[str] = []
    for category, selected in (("rules", rules), ("skills", skill_names)):
        for layer in (defaults, profile_data, manifest):
            if layer is not manifest and set(layer) - {"rules", "skills"}:
                raise ValueError("unknown_profile_key")
            options = layer.get(category, {})
            if not isinstance(options, dict) or set(options) - {"include", "exclude"}:
                raise ValueError("invalid_selection")
            for action in ("include", "exclude"):
                values = options.get(action, [])
                if not isinstance(values, list) or any(
                    not isinstance(v, str) or not IDENTIFIER.fullmatch(v) for v in values
                ):
                    raise ValueError("invalid_catalog_identifier")
                for value in values:
                    if action == "include" and value not in selected:
                        selected.append(value)
                    elif action == "exclude" and value in selected:
                        selected.remove(value)
    content = ["Generated by agent-ops; edit the catalog source.\n"]
    for name in rules:
        path = safe_path(source, f"catalog/rules/{name}.md")
        content.append(path.read_text(encoding="utf-8").rstrip() + "\n")
    if "core/verification" in rules:
        registry_path = safe_path(source, "catalog/agents.yaml")
        if registry_path.exists():
            content.append(render_reviewer_designations(read_agent_registry(source)))
        else:
            rule_text = safe_path(source, "catalog/rules/core/verification.md").read_text(
                encoding="utf-8"
            )
            if "Reviewer designations" in rule_text:
                raise ValueError("missing_agent_registry")
    context = manifest.get("context", {})
    if set(context) - {"project_files"}:
        raise ValueError("unknown_context_key")
    for relative in context.get("project_files", []):
        safe_path(project, relative)
        if "\n" in relative or "\r" in relative:
            raise ValueError("invalid_context_path")
        content.append(f"Project reference: {relative}\n")
    sync = manifest.get("sync", {})
    if set(sync) - {"mode", "instruction_mode"} or sync.get("mode", "copy") != "copy" or (
        sync.get("instruction_mode", "managed_section") != "managed_section"
    ):
        raise ValueError("unsupported_sync_mode")
    files["AGENTS.md"] = BEGIN + "\n" + "\n".join(content) + END
    skills = []
    for name in skill_names:
        if "/" in name:
            raise ValueError("invalid_skill_name")
        directory = safe_path(source, f"catalog/skills/{name}")
        if not (directory / "SKILL.md").is_file():
            raise ValueError("missing_skill")
        distributed = {}
        for path in sorted(directory.rglob("*")):
            relative = path.relative_to(source).as_posix()
            safe_path(source, relative)
            if path.is_file():
                target = f".agents/skills/{name}/{path.relative_to(directory).as_posix()}"
                distributed[target] = path.read_text(encoding="utf-8")
        files.update(distributed)
        skills.append({"name": name, "content_hash": fingerprint(distributed)})
    # A verifier is a passive, explicitly selected file, never an executable command.
    if manifest.get("verification", {}).get("coderabbit") is True:
        verifier = safe_path(source, f"catalog/{CODERABBIT_VERIFIER}")
        if not verifier.is_file():
            raise ValueError("missing_coderabbit_verifier")
        files[CODERABBIT_VERIFIER] = verifier.read_text(encoding="utf-8")
    revision = fingerprint({"profile": profile, "files": files, "renderer_version": "0.1.0"})
    return {"schema_version": 1, "catalog_commit": commit, "profile": profile,
            "config_revision": revision, "renderer_version": "0.1.0",
            "unreproducible": dirty, "files": files, "skills": skills}


def section(text: str) -> str | None:
    if BEGIN not in text and END not in text:
        return None
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        raise ValueError("invalid_managed_markers")
    return text[text.index(BEGIN):text.index(END) + len(END)]


def recovery_journal(project: Path) -> Path:
    root = user_data_path("agentops", appauthor=False).resolve()
    if root.is_relative_to(project):
        raise ValueError("recovery_storage_inside_project")
    identity = hashlib.sha256(os.fsencode(os.path.normcase(str(project)))).hexdigest()
    return safe_path(root, f"config-recovery/{identity}.json")


def recover_distribution(project: Path, dry_run: bool) -> None:
    journal = recovery_journal(project)
    if not journal.exists():
        return
    if dry_run:
        raise ValueError("configuration_recovery_required:rerun_with_no_dry_run")
    entries = json.loads(journal.read_text(encoding="utf-8"))
    restore: list[tuple[Path, str | None]] = []
    for entry in entries:
        relative = entry["path"]
        if relative not in ("AGENTS.md", LOCK, CODERABBIT_VERIFIER) and not re.fullmatch(
            r"\.agents/skills/[a-z0-9_-]+/.+", relative
        ):
            raise ValueError("invalid_recovery_path")
        path = safe_path(project, relative)
        current = None
        if path.exists():
            with path.open(encoding="utf-8", newline="") as stream:
                current = stream.read()
        if current not in (entry["before"], entry["after"]):
            raise ValueError(f"configuration_recovery_drift:{relative}")
        restore.append((path, entry["before"]))
    # Keep the journal until every restore succeeds, including after process termination.
    for path, before in restore:
        if before is None:
            path.unlink(missing_ok=True)
        else:
            atomic_text(path, before)
    journal.unlink()


def distribute(project: Path, resolved: dict[str, Any], *, dry_run: bool = True,
               adopt: bool = False) -> str:
    project = project.resolve()
    recover_distribution(project, dry_run)
    lockpath = safe_path(project, LOCK)
    old = json.loads(lockpath.read_text(encoding="utf-8")) if lockpath.exists() else {}
    owned = {item["path"]: item for item in old.get("managed_outputs", [])}
    files = resolved["files"]
    if not isinstance(files, dict) or "AGENTS.md" not in files:
        raise ValueError("invalid_snapshot")
    expected = fingerprint({"profile": resolved["profile"], "files": files,
                            "renderer_version": resolved["renderer_version"]})
    if expected != resolved["config_revision"]:
        raise ValueError("snapshot_content_hash_mismatch")
    if CODERABBIT_VERIFIER in files:
        # Rollback must not bypass the current project's explicit opt-in either.
        manifest = read_yaml(safe_path(project, ".agentops.yaml"))
        if not validator("project-manifest").is_valid(manifest) or (
            manifest.get("verification", {}).get("coderabbit") is not True
        ):
            raise ValueError("coderabbit_verifier_opt_in_required")
        if not isinstance(files[CODERABBIT_VERIFIER], str) or not files[CODERABBIT_VERIFIER]:
            raise ValueError("invalid_coderabbit_verifier")
    changes: dict[Path, str | None] = {}
    originals: dict[Path, str | None] = {}
    diffs: list[str] = []
    for relative in sorted(set(owned) | set(files)):
        if relative not in ("AGENTS.md", CODERABBIT_VERIFIER) and not re.fullmatch(
            r"\.agents/skills/[a-z0-9_-]+/.+", relative
        ):
            raise ValueError("invalid_managed_output")
        path = safe_path(project, relative)
        if path.exists():
            with path.open(encoding="utf-8", newline="") as stream:
                before = stream.read()
        else:
            before = ""
        current = section(before) if relative == "AGENTS.md" else before
        if relative in owned:
            if current is None or fingerprint(current) != owned[relative]["content_hash"]:
                raise ValueError(f"managed_content_drift:{relative}")
        elif path.exists():
            if relative == CODERABBIT_VERIFIER:
                # Identical legacy copies can be explicitly adopted; never overwrite
                # an unowned, locally modified verifier, even with --adopt.
                if before != files.get(relative):
                    raise ValueError(f"unowned_verifier_conflict:{relative}")
                if dry_run:
                    diffs.append(f"# Explicit adoption required: {relative}\n")
            if not adopt and not dry_run:
                raise ValueError(f"explicit_adopt_required:{relative}")
        new = files.get(relative)
        if relative == "AGENTS.md":
            if new is None:
                raise ValueError("missing_instructions")
            if current is None:
                after = before + ("\n" if before and not before.endswith("\n") else "") + new + "\n"
            else:
                after = before.replace(current, new, 1)
        else:
            after = new
        changes[path] = after
        originals[path] = before if path.exists() else None
        diffs.extend(difflib.unified_diff(before.splitlines(True), (after or "").splitlines(True),
                                          fromfile=relative, tofile=relative))
    if not dry_run:
        # All ownership/path checks complete before the first mutation; lock written last.
        snapshot = safe_path(project, ".agentops/snapshots/" +
                             resolved["config_revision"].removeprefix("sha256:") + ".json")
        atomic_text(snapshot, json.dumps(resolved, ensure_ascii=False, sort_keys=True))
        lock = {key: value for key, value in resolved.items() if key != "files"}
        lock["managed_outputs"] = [{"path": name,
                                    "mode": "section" if name == "AGENTS.md" else "file",
                                    "content_hash": fingerprint(value)}
                                   for name, value in sorted(files.items())]
        changes[lockpath] = json.dumps(lock, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        originals[lockpath] = None
        if lockpath.exists():
            with lockpath.open(encoding="utf-8", newline="") as stream:
                originals[lockpath] = stream.read()
        journal = recovery_journal(project)
        atomic_text(journal, json.dumps([
            {"path": path.relative_to(project).as_posix(), "before": originals[path],
             "after": after} for path, after in changes.items()], ensure_ascii=False))
        try:
            for path, after in changes.items():
                if after is None:
                    path.unlink(missing_ok=True)
                else:
                    atomic_text(path, after)
        except Exception:
            recover_distribution(project, dry_run=False)
            raise
        journal.unlink()
    return "".join(diffs)


def config_status(project: Path) -> dict[str, Any]:
    project = project.resolve()
    if recovery_journal(project).exists():
        return {"status": "recovery_required", "config_revision": None}
    lockpath = safe_path(project, LOCK)
    if not lockpath.exists():
        return {"status": "not_synced", "config_revision": None}
    lock = json.loads(lockpath.read_text(encoding="utf-8"))
    drift = []
    for item in lock["managed_outputs"]:
        path = safe_path(project, item["path"])
        text = None
        if path.is_file():
            with path.open(encoding="utf-8", newline="") as stream:
                text = stream.read()
            if item["mode"] == "section":
                text = section(text)
        if text is None or fingerprint(text) != item["content_hash"]:
            drift.append(item["path"])
    return {"status": "drift" if drift else "synced",
            "config_revision": lock["config_revision"], "drift": drift,
            "unreproducible": lock.get("unreproducible", False)}
