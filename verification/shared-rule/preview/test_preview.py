"""Synthetic integration harness. Never modifies the reference catalog or real projects."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

HERE = Path(__file__).resolve().parent
BLOBS = {
    "src/agentops/__init__.py": "55db7677943e2922ba7d7b9501a1656183dcaddd",
    "src/agentops/catalog.py": "fec87af371591956482aaab415c9beabdf72445b",
    "src/agentops/contract.py": "bd3151a5211d25ba53fa785f0f94158c210140dd",
    "schemas/project-manifest.v1.schema.json": "710af0be7292ff4a2130acf8c6268dbdaec85340",
    "catalog/rules/core/verification.md": "d12ba2d3c6ab2b36455bc1b624b79ceec27e046b",
}


def put(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))
    return p


def git(source, *args):
    return subprocess.run(["git", "-C", str(source), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def commit(source):
    git(source, "add", ".")
    git(source, "-c", "user.name=Synthetic", "-c", "user.email=synthetic@example.invalid",
        "commit", "-m", "Synthetic fixture")
    return git(source, "rev-parse", "HEAD")


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def model_check(preview):
    cases = list(itertools.product((False, True), repeat=6))
    # Independent specification: only the single allowed vector is eligible.
    oracle = lambda vector: vector == (True, False, False, False, False, False)
    for v in cases:
        assert (not preview.scope_blockers(*v)) == oracle(v), v
    print("PASS bounded model: 64 gate vectors, agreement with independent known-answer oracle")
    for i, name in enumerate(("lock", "adoption", "unrelated", "snapshot", "manual_duplicate", "ownership")):
        def mutant(v):
            ignored = list(v)
            ignored[i] = (i == 0)
            return not preview.scope_blockers(*ignored)
        failures = sum(mutant(v) != oracle(v) for v in cases)
        assert failures == 1, (name, failures)
        print(f"PASS negative control: ignore_{name} rejected ({failures} counterexample)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference-catalog", type=Path, required=True)
    parser.add_argument("--powershell", type=Path, help="Optional native pwsh executable; exercises PS wrapper too")
    args = parser.parse_args()
    sys.path.insert(0, str(HERE))
    import preview_shared_verification as preview
    preview.no_git_network()
    with tempfile.TemporaryDirectory(prefix="synthetic-agentops-") as d:
        base = Path(d).resolve()
        source, projects, data = base / "catalog checkout", base / "projects", base / "user-data"
        for folder in (source, projects, data):
            folder.mkdir()
        os.environ["XDG_DATA_HOME"] = str(data)
        os.environ["LOCALAPPDATA"] = str(data)
        for rel, expected in BLOBS.items():
            raw = (args.reference_catalog / rel).read_bytes()
            if rel != "catalog/rules/core/verification.md":
                raw = raw.replace(b"\r\n", b"\n")
            assert hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == expected, rel
            p = source / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
        print("PASS: five reference blobs match pinned GitHub blob IDs")
        rule = (source / "catalog/rules/core/verification.md").read_text(encoding="utf-8")
        (source / "catalog/rules/core/verification.md").unlink()
        put(source, ".gitattributes", "* text eol=lf\n")
        put(source, "config/defaults.yaml", "rules:\n  include: [core/coding, core/security, core/git]\nskills:\n  include: [implement-feature]\n")
        for name in ("coding", "security", "git"):
            put(source, f"catalog/rules/core/{name}.md", f"# Synthetic {name}\n")
        put(source, "catalog/rules/extra/project.md", "# Project-specific selected rule\n")
        for name, stack in (("default", None), ("backend-python", "python"), ("backend-typescript", "typescript")):
            put(source, f"catalog/profiles/{name}.yaml", f"rules:\n  include: [stacks/{stack}]\nskills: {{}}\n" if stack else "rules: {}\nskills: {}\n")
            if stack:
                put(source, f"catalog/rules/stacks/{stack}.md", f"# Synthetic {stack}\n")
        put(source, "catalog/skills/implement-feature/SKILL.md", "# Synthetic skill\n")
        verifier = "raise AssertionError('verifier must never be executed')\n"
        put(source, "catalog/verification/coderabbit/check_policy.py", verifier)
        git(source, "init")
        git(source, "config", "core.autocrlf", "false")
        old = commit(source)
        git(source, "tag", "old-catalog")
        sys.path.insert(0, str(source / "src"))
        from agentops import catalog
        import yaml
        # Fail rather than allowing even the test setup to use real user storage.
        assert catalog.user_data_path("agentops", appauthor=False).resolve().is_relative_to(data)
        manual = "# Synthetic manual rule\r\nPreserve exactly.\r\n"
        policy = "reviews:\r\n  auto_review:\r\n    enabled: false\r\n"

        def manifest(p, *, pin=None, profile="default", extra=None, cr=True):
            value = {"schema_version": 1, "project": {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, p.name)), "slug": p.name},
                     "catalog": {"profile": profile}, "rules": {"include": ["extra/project"]},
                     "verification": {"coderabbit": cr}}
            if pin:
                value["catalog"]["ref"] = pin
            if extra:
                value.update(extra)
            put(p, ".agentops.yaml", yaml.safe_dump(value, sort_keys=False).replace("\n", "\r\n"))

        def create(name, pin=None, profile="default", cr=True, sync=True):
            p = projects / name
            p.mkdir()
            manifest(p, pin=pin, profile=profile, cr=cr)
            put(p, "AGENTS.md", manual)
            put(p, ".coderabbit.yaml", policy)
            if sync:
                # Setup only: apply the OLD catalog in an isolated synthetic directory.
                catalog.distribute(p, catalog.resolve(source, p), dry_run=False, adopt=True)
            return p

        pinned = create("pinned", old, "backend-python")
        unpinned = create("unpinned", profile="backend-typescript", cr=False)
        symbolic = create("symbolic", "old-catalog")
        optout = create("optout")
        manifest(optout, extra={"rules": {"include": ["extra/project", preview.RULE], "exclude": [preview.RULE]}})
        duplicate = create("explicit-include")
        manifest(duplicate, extra={"rules": {"include": ["extra/project", preview.RULE]}})
        drift = create("drift")
        p = drift / "AGENTS.md"
        p.write_bytes(p.read_bytes().replace(b"# Synthetic coding", b"# Edited coding"))
        missing = create("missing-owned")
        (missing / "verification/coderabbit/check_policy.py").unlink()
        adopt = create("adoption", cr=False)
        manifest(adopt, cr=True)
        put(adopt, "verification/coderabbit/check_policy.py", verifier)
        conflict = create("verifier-conflict", cr=False)
        manifest(conflict, cr=True)
        put(conflict, "verification/coderabbit/check_policy.py", "# Different local verifier\n")
        unrelated = create("unrelated-skill")
        manifest(unrelated, extra={"skills": {"exclude": ["implement-feature"]}})
        recovery = create("recovery")
        journal = catalog.recovery_journal(recovery)
        journal.parent.mkdir(parents=True, exist_ok=True)
        journal.write_text("[]", encoding="utf-8")
        missing_snap = create("missing-snapshot")
        next((missing_snap / ".agentops/snapshots").glob("*.json")).unlink()
        bad_pin = create("bad-pin")
        manifest(bad_pin, pin="f" * 40)
        first = create("initial", sync=False)
        corrupt = create("corrupt-lock")
        lock = json.loads((corrupt / catalog.LOCK).read_text(encoding="utf-8"))
        lock["managed_outputs"].append(lock["managed_outputs"][0])
        put(corrupt, catalog.LOCK, json.dumps(lock))
        no_manifest = projects / "no-manifest"
        no_manifest.mkdir()
        invalid = create("invalid-manifest")
        with (invalid / ".agentops.yaml").open("ab") as f:
            f.write(b"rules: {}\n")
        manual_dup = create("manual-duplicate")
        with (manual_dup / "AGENTS.md").open("ab") as f:
            f.write(rule.encode())
        # New target, same synthetic catalog except the exact PR #70 rule and registration.
        put(source, "catalog/rules/core/verification.md", rule)
        put(source, "config/defaults.yaml", "rules:\n  include: [core/coding, core/security, core/git, core/verification]\nskills:\n  include: [implement-feature]\n")
        target = commit(source)
        current = create("current", sync=False)
        catalog.distribute(current, catalog.resolve(source, current), dry_run=False, adopt=True)
        rev_only = create("revision-only", sync=False)
        catalog.distribute(rev_only, catalog.resolve(source, rev_only), dry_run=False, adopt=True)
        # A new catalog commit with no output changes gives a lock-only preview.
        put(source, "README.md", "# Synthetic metadata-only follow-up\n")
        target2 = commit(source)
        # Move current to the exact target, leaving revision-only on its prior lock.
        catalog.distribute(current, catalog.resolve(source, current, update=True), dry_run=False)
        paths = sorted(projects.iterdir())
        before = {p.name: tree(p) for p in paths}
        journal_before = tree(data)
        catalog_before = tree(source)
        cmd = [sys.executable, "-I", "-B", str(HERE / "preview_shared_verification.py"),
               "--catalog", str(source), "--expected-commit", target2, "--include-diff", "--", *map(str, paths)]
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        assert run.returncode == 2, (run.returncode, run.stdout, run.stderr)
        results = {Path(r["project"]).name: r for r in json.loads(run.stdout)["projects"]}
        expected = {"pinned": ("rule_update_preview", None), "unpinned": ("rule_update_preview", None),
                    "symbolic": ("rule_update_preview", None), "explicit-include": ("rule_update_preview", None),
                    "optout": ("opted_out", None), "drift": ("blocked", "drift"),
                    "missing-owned": ("blocked", "drift"), "adoption": ("blocked", "explicit_adoption_required"),
                    "verifier-conflict": ("blocked", "unowned_verifier_conflict"),
                    "unrelated-skill": ("blocked", "unrelated_managed_changes"), "recovery": ("blocked", "recovery_required"),
                    "missing-snapshot": ("blocked", "prior_snapshot_missing"), "bad-pin": ("blocked", "pin_unresolved_locally"),
                    "initial": ("blocked", "initial_sync_requires_separate_approval"),
                    "corrupt-lock": ("blocked", "invalid_lock_entry"), "no-manifest": ("no_manifest", None),
                    "invalid-manifest": ("blocked", "duplicate_or_invalid_yaml_key"),
                    "manual-duplicate": ("blocked", "duplicate_rule_in_manual_content"),
                    "current": ("already_current", None), "revision-only": ("revision_only_preview", None)}
        assert set(results) == set(expected)
        for name, (status, blocker) in expected.items():
            r = results[name]
            assert r["status"] == status and (not blocker or blocker in r["blockers"]), (name, r)
            assert r["applied"] is False and r["approval_required"] is True
            print(f"PASS fixture {name}: {status}" + (f" ({blocker})" if blocker else ""))
        for p in (pinned, unpinned, symbolic, duplicate):
            r = results[p.name]
            assert r["changed_outputs"] == ["AGENTS.md"] and r["target_rule_count"] == 1
            assert r["unrelated_changes"] == [] and not r["adoption_required"]
            # Independent oracle: every added/deleted line is from the exact new rule or its separator.
            diff = r["local_diff"]
            added = [line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
            removed = [line for line in diff.splitlines() if line.startswith("-") and not line.startswith("---")]
            assert not removed and "\n".join(added).strip() == rule.strip(), (p.name, diff)
        assert results["pinned"]["proposed_pin"] == {"from": old, "to": target2, "hypothetical": True}
        assert "proposed_pin" not in results["optout"]
        assert results["current"]["local_diff"] == ""
        assert results["revision-only"]["local_diff"] == ""
        print("PASS independent diff oracle: rule-only additions, no deletions; pin proposal exact")
        assert before == {p.name: tree(p) for p in paths} and journal_before == tree(data)
        assert catalog_before == tree(source)
        print("PASS byte-for-byte inventory: all project files, catalog files and recovery journal unchanged")
        bad = cmd.copy()
        bad[bad.index("--expected-commit") + 1] = "0" * 40
        rr = subprocess.run(bad, capture_output=True, text=True, timeout=90)
        assert rr.returncode == 1 and json.loads(rr.stdout)["fatal"] == "catalog_head_mismatch"
        print("PASS negative control: wrong catalog HEAD rejected")
        dirty = put(source, "catalog/rules/core/coding.md", "# Dirty synthetic catalog\n")
        rr = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        assert rr.returncode == 1 and json.loads(rr.stdout)["fatal"] == "catalog_dirty"
        git(source, "restore", "--", dirty.relative_to(source).as_posix())
        assert catalog_before == tree(source) or git(source, "status", "--porcelain") == ""
        print("PASS negative control: dirty catalog rejected")
        # Confirm proposed lock hashes with a known-answer hash, not with wrapper code.
        for p in (pinned, unpinned, symbolic, duplicate):
            r = results[p.name]
            assert r["proposed_lock"]["catalog_commit"] == target2
            assert r["proposed_lock"]["config_revision"] == r["target_revision"]
            assert r["proposed_lock"]["snapshot"].endswith(r["target_revision"][7:] + ".json")
            old_lock = json.loads((p / catalog.LOCK).read_text(encoding="utf-8"))
            old_other = {i["path"]: i["content_hash"] for i in old_lock["managed_outputs"] if i["path"] != "AGENTS.md"}
            new_other = {i["path"]: i["content_hash"] for i in r["proposed_lock"]["managed_outputs"] if i["path"] != "AGENTS.md"}
            assert old_other == new_other
        print("PASS proposed lock: unchanged non-AGENTS ownership and hashes")
        if args.powershell:
            # Avoid shell quoting ambiguities: one invocation from a temporary PS harness.
            ps = base / "run.ps1"
            quote = lambda value: "'" + str(value).replace("'", "''") + "'"
            ps.write_text("& " + quote(HERE / "Preview-SharedVerification.ps1") +
                          " -CatalogPath " + quote(source) + " -ExpectedCommit " + quote(target2) +
                          " -PythonExe " + quote(sys.executable) + " -ProjectPath @(" + quote(pinned) +
                          "," + quote(current) + ") -IncludeDiff\nexit $LASTEXITCODE\n", encoding="utf-8")
            pp = subprocess.run([str(args.powershell), "-NoProfile", "-File", str(ps)], capture_output=True, text=True, timeout=90)
            assert pp.returncode == 0, (pp.stdout, pp.stderr)
            assert [r["status"] for r in json.loads(pp.stdout)["projects"]] == ["rule_update_preview", "already_current"]
            assert before == {p.name: tree(p) for p in paths} and journal_before == tree(data) and git(source, "status", "--porcelain") == ""
            print("PASS PowerShell entrypoint")
        else:
            print("NOT RUN PowerShell entrypoint: no --powershell supplied")
        model_check(preview)
        print("PASS all executed synthetic fixture checks; no real-project acceptance implied")
        return 0


if __name__ == "__main__":
    sys.exit(main())
