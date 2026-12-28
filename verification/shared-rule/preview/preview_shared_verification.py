"""Read-only wrapper around the trusted local Agent-Ops catalog resolver.

Only temporary shadow manifests are written. Project outputs are previewed by
catalog.distribute(..., dry_run=True, adopt=False), never applied.
"""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

RULE = "core/verification"
PRIOR_RULE_BLOB = "d12ba2d3c6ab2b36455bc1b624b79ceec27e046b"
TARGET_RULE_BLOB = "602d23439274c945c731b8397d90ca74af8e62cf"
REVIEWER_RULE_BLOB = "50035f0dd5e8453e4c2f9b0d0dd5508f4b05aa85"
REVIEWER_CONTRACT_BLOB = "44955bedf818cbe17bdd78e402f1e127817f9309"
RULE_PATH = "catalog/rules/core/verification.md"
RULE_TRANSITIONS = {TARGET_RULE_BLOB: PRIOR_RULE_BLOB, REVIEWER_RULE_BLOB: TARGET_RULE_BLOB}
RENDERER_BLOBS = {
    "src/agentops/catalog.py": "fec87af371591956482aaab415c9beabdf72445b",
    "src/agentops/contract.py": "bd3151a5211d25ba53fa785f0f94158c210140dd",
    "src/agentops/__init__.py": "55db7677943e2922ba7d7b9501a1656183dcaddd",
    "schemas/project-manifest.v1.schema.json": "710af0be7292ff4a2130acf8c6268dbdaec85340",
}
SHA = re.compile(r"[a-f0-9]{40}\Z")
REV = re.compile(r"sha256:[a-f0-9]{64}\Z")
OUTPUT = re.compile(r"\.agents/skills/[a-z0-9_-]+/.+\Z")


class Blocked(Exception):
    pass


def require(condition, code):
    if not condition:
        raise Blocked(code)


def no_git_network():
    for name in list(os.environ):
        if name.startswith("GIT_"):
            del os.environ[name]
    os.environ.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                      GIT_ATTR_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1",
                      GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0",
                      GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="core.fsmonitor",
                      GIT_CONFIG_VALUE_0="false", GIT_CONFIG_KEY_1="core.untrackedCache",
                      GIT_CONFIG_VALUE_1="false")


def git_bytes(source, *args):
    return subprocess.run(["git", "-c", f"safe.directory={source.as_posix()}",
                           "-C", str(source), *args], check=True, capture_output=True,
                          timeout=20).stdout


def git(source, *args):
    return git_bytes(source, *args).decode("utf-8").strip()


def blob_id(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def reject_links(path):
    # Check before resolve() so a junction/symlink cannot be hidden by canonicalization.
    for item in [path, *path.parents]:
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        require(not item.is_symlink() and not getattr(item, "is_junction", lambda: False)()
                and not (getattr(info, "st_file_attributes", 0) & 0x400), "reparse_or_symlink")
    return path


def root(path):
    path = reject_links(Path(os.path.abspath(path)))
    require(path.is_dir(), "directory_missing")
    return path.resolve()


def source_guard(source, expected):
    require(SHA.fullmatch(expected), "invalid_expected_commit")
    require(git(source, "rev-parse", "HEAD") == expected, "catalog_head_mismatch")
    require(not git(source, "status", "--porcelain", "--untracked-files=all"), "catalog_dirty")
    reject_links(source / "src/agentops")
    # contract.schema() otherwise prefers a shadow package schema directory.
    packaged_schemas = reject_links(source / "src/agentops/schemas")
    require(not packaged_schemas.exists(), "unexpected_packaged_schema_directory")
    data = reject_links(source / RULE_PATH).read_bytes()
    target_blob = blob_id(data)
    require(target_blob in (PRIOR_RULE_BLOB, TARGET_RULE_BLOB, REVIEWER_RULE_BLOB),
            "unexpected_verification_rule_blob")
    for rel, expected_blob in RENDERER_BLOBS.items():
        if target_blob == REVIEWER_RULE_BLOB and rel == "src/agentops/contract.py":
            expected_blob = REVIEWER_CONTRACT_BLOB
        path = reject_links(source / rel)
        data = path.read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == expected_blob,
                "unexpected_renderer_blob")


def trusted_prior_rule(source, lock, snapshot, target_blob):
    """Only recognize the exact prior rule from the verified project's lock."""
    if not lock or snapshot != "verified" or target_blob not in RULE_TRANSITIONS:
        return None
    commit = lock["catalog_commit"]
    # An empty lookup in a readable tree is legitimate first adoption; do not
    # confuse it with Git failing to read the locked commit/tree or the blob.
    try:
        entry = git_bytes(source, "ls-tree", "--full-tree", "-z", f"{commit}^{{commit}}", "--", RULE_PATH)
        if not entry:
            require(target_blob != REVIEWER_RULE_BLOB, "locked_rule_history_unrecognized")
            return None
        raw = git_bytes(source, "show", f"{commit}:{RULE_PATH}")
    except subprocess.SubprocessError:
        raise Blocked("locked_catalog_history_unavailable") from None
    digest = blob_id(raw)
    if target_blob == REVIEWER_RULE_BLOB:
        require(digest in (RULE_TRANSITIONS[target_blob], target_blob),
                "locked_rule_history_unrecognized")
    return raw.decode("utf-8").rstrip() if digest == RULE_TRANSITIONS[target_blob] else None


def managed_upgrade_matches(current, target, previous_rule, target_rule):
    """Reconstruct the entire known prior render; never ignore arbitrary drift."""
    if not previous_rule or previous_rule == target_rule:
        return False
    old_block = f"\n{previous_rule}\n"
    new_block = f"\n{target_rule}\n"
    return target.count(new_block) == 1 and current == target.replace(new_block, old_block, 1)


def contains_manual_rule(manual, *verified_rules):
    """Compare exact text except for platform line endings; never rewrite it."""
    manual_lf = (manual or "").replace("\r\n", "\n").replace("\r", "\n")
    return any(rule and rule in manual_lf for rule in verified_rules)


def safe(catalog, project, rel):
    return reject_links(catalog.safe_path(project, rel))


def digest(path, limit=None):
    if not path.is_file():
        return None
    if limit is None:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    with path.open("rb") as stream:
        content = stream.read(limit + 1)
    return None if len(content) > limit else hashlib.sha256(content).hexdigest()


def load_manifest(catalog, path):
    import yaml

    class UniqueLoader(yaml.SafeLoader):
        def __init__(self, stream):
            super().__init__(stream)
            self._validated_mappings = set()

        def flatten_mapping(self, node):
            # Check explicit keys before PyYAML expands merge keys. Merged entries
            # may be overridden by explicit keys and are not duplicate explicits.
            if id(node) not in self._validated_mappings:
                self._validated_mappings.add(id(node))
                explicit = set()
                for key_node, _ in node.value:
                    if key_node.tag == "tag:yaml.org,2002:merge":
                        continue
                    key = self.construct_object(key_node)
                    require(isinstance(key, str) and key not in explicit, "duplicate_or_invalid_yaml_key")
                    explicit.add(key)
            super().flatten_mapping(node)

    def mapping(loader, node):
        loader.flatten_mapping(node)
        result = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node)
            require(isinstance(key, str), "duplicate_or_invalid_yaml_key")
            result[key] = loader.construct_object(value_node)
        return result

    UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    require(path.stat().st_size <= 65536, "configuration_too_large")
    parsed = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueLoader)
    require(isinstance(parsed, dict) and catalog.validator("project-manifest").is_valid(parsed),
            "invalid_project_manifest")
    return parsed


def read_json(path):
    require(path.stat().st_size <= 16 * 1024 * 1024, "record_too_large")

    def unique(pairs):
        result = {}
        for k, v in pairs:
            require(k not in result, "duplicate_json_key")
            result[k] = v
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def get_lock(catalog, project, lockpath):
    if not lockpath.exists():
        return None, {}
    lock = read_json(lockpath)
    require(isinstance(lock, dict) and lock.get("schema_version") == 1
            and SHA.fullmatch(str(lock.get("catalog_commit")))
            and REV.fullmatch(str(lock.get("config_revision")))
            and isinstance(lock.get("profile"), str) and isinstance(lock.get("renderer_version"), str)
            and isinstance(lock.get("unreproducible"), bool)
            and isinstance(lock.get("managed_outputs"), list), "invalid_lock")
    owned = {}
    folded = set()
    for item in lock["managed_outputs"]:
        require(isinstance(item, dict), "invalid_lock_entry")
        rel = item.get("path")
        require(isinstance(rel, str) and (rel in ("AGENTS.md", catalog.CODERABBIT_VERIFIER)
                or OUTPUT.fullmatch(rel)), "invalid_managed_output")
        require(rel.casefold() not in folded and item.get("mode") ==
                ("section" if rel == "AGENTS.md" else "file")
                and REV.fullmatch(str(item.get("content_hash"))), "invalid_lock_entry")
        safe(catalog, project, rel)
        folded.add(rel.casefold())
        owned[rel] = item
    require("AGENTS.md" in owned, "missing_instruction_ownership")
    return lock, owned


def verify_snapshot(catalog, project, lock, owned):
    if not lock:
        return "not_applicable"
    path = safe(catalog, project, ".agentops/snapshots/" + lock["config_revision"][7:] + ".json")
    if not path.is_file():
        return "missing"
    snapshot = read_json(path)
    require(isinstance(snapshot, dict) and isinstance(snapshot.get("files"), dict), "invalid_snapshot")
    files = snapshot["files"]
    require(set(files) == set(owned) and all(isinstance(v, str) for v in files.values()),
            "snapshot_ownership_mismatch")
    require(all(catalog.fingerprint(v) == owned[k]["content_hash"] for k, v in files.items()),
            "snapshot_ownership_mismatch")
    revision = catalog.fingerprint({"profile": snapshot.get("profile"), "files": files,
                                    "renderer_version": snapshot.get("renderer_version")})
    require(revision == snapshot.get("config_revision") == lock["config_revision"] and
            snapshot.get("catalog_commit") == lock["catalog_commit"] and
            snapshot.get("profile") == lock["profile"] and
            snapshot.get("renderer_version") == lock["renderer_version"] and
            snapshot.get("schema_version") == 1, "snapshot_revision_mismatch")
    return "verified"


def shadow_resolve(catalog, source, project, manifest, temp_root):
    import yaml
    # Validate project reference paths against the REAL root before using a shadow.
    for rel in manifest.get("context", {}).get("project_files", []):
        safe(catalog, project, rel)
    with tempfile.TemporaryDirectory(prefix="agentops-preview-", dir=temp_root) as directory:
        shadow = Path(directory)
        # The renderer does not use telemetry, project identity or agent labels.
        # Never copy those fields into temporary storage.
        reduced = {k: v for k, v in manifest.items() if k not in ("telemetry", "project", "agents")}
        reduced["project"] = {"id": "00000000-0000-4000-8000-000000000000", "slug": "preview-synthetic"}
        (shadow / ".agentops.yaml").write_text(yaml.safe_dump(reduced, sort_keys=False), encoding="utf-8")
        return catalog.resolve(source, shadow, allow_dirty=False, update=True)


def scope_blockers(has_lock, adoption, unrelated, snapshot_missing, manual_duplicate, ownership_changed):
    """Eligibility gate; a candidate is only a preview, never permission to apply."""
    blockers = []
    if not has_lock:
        blockers.append("initial_sync_requires_separate_approval")
    if adoption:
        blockers.append("explicit_adoption_required")
    if unrelated:
        blockers.append("unrelated_managed_changes")
    if snapshot_missing:
        blockers.append("prior_snapshot_missing")
    if manual_duplicate:
        blockers.append("duplicate_rule_in_manual_content")
    if ownership_changed:
        blockers.append("ownership_set_change")
    return blockers


def plan(catalog, source, project, target, temp_root, include_diff):
    report = {"project": str(project), "status": "blocked", "blockers": [],
              "approval_required": True, "applied": False}
    try:
        manifestpath = safe(catalog, project, ".agentops.yaml")
        lockpath = safe(catalog, project, catalog.LOCK)
        policy = safe(catalog, project, ".coderabbit.yaml")
        report["manual_coderabbit_config"] = {"present": policy.is_file(), "sha256": digest(policy),
                                               "changed": False, "behavior_verified": False}
        report["manifest_sha256"] = digest(manifestpath, 65536)
        report["lock_sha256"] = digest(lockpath, 16 * 1024 * 1024)
        if not manifestpath.is_file():
            lock, owned = get_lock(catalog, project, lockpath)
            state = catalog.config_status(project)
            report.update(lock_commit=lock["catalog_commit"] if lock else None,
                          lock_revision=lock["config_revision"] if lock else None,
                          owned_outputs=sorted(owned), drift_status=state["status"], drift=state.get("drift", []))
            if lock:
                report["blockers"].append("orphan_lock_without_manifest")
            report["status"] = "no_manifest"
            return report
        manifest = load_manifest(catalog, manifestpath)
        ref = manifest.get("catalog", {}).get("ref")
        rules = manifest.get("rules", {})
        report.update(slug=manifest["project"]["slug"], profile=manifest.get("catalog", {}).get("profile", "default"),
                      pin=ref, pin_kind="unpinned" if ref is None else "commit" if SHA.fullmatch(ref) else "symbolic",
                      rules_include=rules.get("include", []), rules_exclude=rules.get("exclude", []),
                      coderabbit_opt_in=manifest.get("verification", {}).get("coderabbit", False))
        lock, owned = get_lock(catalog, project, lockpath)
        report.update(lock_commit=lock["catalog_commit"] if lock else None,
                      lock_revision=lock["config_revision"] if lock else None,
                      owned_outputs=sorted(owned))
        state = catalog.config_status(project)
        report.update(drift_status=state["status"], drift=state.get("drift", []))
        require(state["status"] not in ("drift", "recovery_required"), state["status"])
        require(not (lock and lock.get("unreproducible")), "unreproducible_lock")
        report["snapshot"] = verify_snapshot(catalog, project, lock, owned)
        rule_data = reject_links(source / RULE_PATH).read_bytes()
        target_blob = blob_id(rule_data)
        require(target_blob in (PRIOR_RULE_BLOB, TARGET_RULE_BLOB, REVIEWER_RULE_BLOB),
                "unexpected_verification_rule_blob")
        # The exact #147 revision is a locked upgrade, not first adoption.
        # Check history before opt-outs or native diagnostics as well.
        if target_blob == REVIEWER_RULE_BLOB:
            require(bool(lock), "initial_sync_requires_separate_approval")
            require(report["snapshot"] == "verified", "prior_snapshot_missing")
            prior_rule = trusted_prior_rule(source, lock, report["snapshot"], target_blob)
        proposed = copy.deepcopy(manifest)
        if ref is not None:
            try:
                pin_commit = git(source, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
            except subprocess.CalledProcessError:
                raise Blocked("pin_unresolved_locally") from None
            report["pin_resolved"] = pin_commit
            if pin_commit != target:
                require(not lock or pin_commit == lock["catalog_commit"], "pin_lock_mismatch")
                proposed["catalog"]["ref"] = target
                report["proposed_pin"] = {"from": ref, "to": target, "hypothetical": True}
        def inputs_unchanged():
            return (digest(manifestpath, 65536) == report["manifest_sha256"] and
                    digest(lockpath, 16 * 1024 * 1024) == report["lock_sha256"] and
                    digest(policy) == report["manual_coderabbit_config"]["sha256"] and
                    catalog.config_status(project) == state)
        if RULE in rules.get("exclude", []):
            report.pop("proposed_pin", None)
            require(report["snapshot"] != "missing", "prior_snapshot_missing")
            require(inputs_unchanged(), "project_changed_during_preview")
            report["status"] = "opted_out"
            return report
        resolved = shadow_resolve(catalog, source, project, proposed, temp_root)
        if "proposed_pin" not in report:
            # Real resolver path as well, when the actual manifest matches checkout.
            require(catalog.resolve(source, project, allow_dirty=False, update=True) == resolved,
                    "shadow_resolution_mismatch")
        excluded = copy.deepcopy(proposed)
        selection = excluded.setdefault("rules", {})
        selection.setdefault("exclude", []).append(RULE)
        baseline = shadow_resolve(catalog, source, project, excluded, temp_root)
        files = resolved["files"]
        rule_text = rule_data.decode("utf-8").rstrip()
        require(files["AGENTS.md"].count(rule_text) == 1 and
                rule_text not in baseline["files"]["AGENTS.md"], "rule_selection_mismatch")
        require({k:v for k,v in files.items() if k != "AGENTS.md"} ==
                {k:v for k,v in baseline["files"].items() if k != "AGENTS.md"}, "rule_scope_mismatch")
        report["target_revision"] = resolved["config_revision"]
        report["target_rule_count"] = 1
        report["proposed_managed_outputs"] = sorted(files)
        report["proposed_lock"] = {
            "catalog_commit": target, "config_revision": resolved["config_revision"],
            "managed_outputs": [{"path": p, "mode": "section" if p == "AGENTS.md" else "file",
                                 "content_hash": catalog.fingerprint(files[p])} for p in sorted(files)],
            "snapshot": ".agentops/snapshots/" + resolved["config_revision"][7:] + ".json",
            "hypothetical": True,
        }
        observed = {}
        changed, adoption = [], []
        current_section = None
        manual = None
        for relative in sorted(set(files) | set(owned)):
            path = safe(catalog, project, relative)
            require(not path.exists() or path.is_file(), "output_not_file")
            raw = path.read_bytes() if path.is_file() else None
            observed[relative] = hashlib.sha256(raw).hexdigest() if raw is not None else None
            before = raw.decode("utf-8") if raw is not None else None
            current = catalog.section(before) if relative == "AGENTS.md" and before is not None else before
            if relative == "AGENTS.md":
                current_section = current
                manual = before.replace(current, "", 1) if before is not None and current is not None else before
            if relative not in owned and path.exists():
                adoption.append(relative)
            if current != files.get(relative):
                changed.append(relative)
        report.update(changed_outputs=changed, adoption_required=adoption)
        # Native preview validates ownership and recovery; no apply/adoption switch exists.
        diff = catalog.distribute(project, resolved, dry_run=True, adopt=False)
        report["native_preview_succeeded"] = True
        if include_diff:
            report["local_diff"] = diff
        unrelated = [p for p in changed if p != "AGENTS.md"]
        if target_blob != REVIEWER_RULE_BLOB:
            prior_rule = trusted_prior_rule(source, lock, report["snapshot"], target_blob)
        report["manual_contains_exact_rule"] = contains_manual_rule(manual, rule_text, prior_rule)
        eligible_sections = (files["AGENTS.md"],) if target_blob == REVIEWER_RULE_BLOB else (
            None, files["AGENTS.md"], baseline["files"]["AGENTS.md"])
        if current_section not in eligible_sections:
            if managed_upgrade_matches(current_section, files["AGENTS.md"], prior_rule, rule_text):
                report["prior_rule_verified"] = True
            else:
                unrelated.append("AGENTS.md:other_managed_changes")
        report["unrelated_changes"] = unrelated
        report["blockers"].extend(scope_blockers(
            bool(lock), bool(adoption), bool(unrelated), report["snapshot"] == "missing",
            report["manual_contains_exact_rule"], bool(lock and set(owned) != set(files))))
        require(inputs_unchanged() and
                all(digest(safe(catalog, project, relative)) == checksum
                    for relative, checksum in observed.items()), "project_changed_during_preview")
        if report["blockers"]:
            return report
        if changed:
            report["status"] = "rule_update_preview"
        elif lock["catalog_commit"] != target or lock["config_revision"] != resolved["config_revision"] or "proposed_pin" in report:
            report["status"] = "revision_only_preview"
        else:
            report["status"] = "already_current"
    except Blocked as exc:
        report["blockers"].append(str(exc))
    except Exception as exc:
        # Only known error codes, never tracebacks or raw manifest contents.
        code = str(exc).split(":", 1)[0] if isinstance(exc, ValueError) else type(exc).__name__
        report["blockers"].append(code if re.fullmatch(r"[a-zA-Z_]{1,80}", code) else "preview_error")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--include-diff", action="store_true")
    parser.add_argument("projects", nargs="+")
    args = parser.parse_args()
    result = {"mode": "preview_only", "expected_commit": args.expected_commit, "projects": []}
    try:
        require(sys.version_info >= (3, 12), "python_3_12_required")
        no_git_network()
        source = root(args.catalog)
        source_guard(source, args.expected_commit)
        projects = [root(p) for p in args.projects]
        require(len(set(projects)) == len(projects), "duplicate_project")
        require(all(not p.is_relative_to(source) and not source.is_relative_to(p) for p in projects),
                "catalog_project_overlap")
        require(all(not a.is_relative_to(b) for a in projects for b in projects if a != b), "overlapping_projects")
        tmp = root(tempfile.gettempdir())
        require(all(not tmp.is_relative_to(p) for p in [source, *projects]), "unsafe_temp_root")
        # Use the exact checkout source rather than a possibly stale installed package.
        # Direct CLI invocations have the same no-write contract as the PS wrapper.
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(source / "src"))
        from agentops import catalog
        require(Path(catalog.__file__).resolve() == source / "src/agentops/catalog.py", "wrong_resolver_import")
        result["projects"] = [plan(catalog, source, p, args.expected_commit, tmp, args.include_diff) for p in projects]
        source_guard(source, args.expected_commit)
    except Exception as exc:
        result["fatal"] = str(exc) if isinstance(exc, Blocked) else type(exc).__name__
        result["projects"] = []
    print(json.dumps(result, ensure_ascii=True, indent=2))
    if "fatal" in result:
        return 1
    return 2 if any(p["status"] in ("blocked", "no_manifest") for p in result["projects"]) else 0


if __name__ == "__main__":
    sys.exit(main())
