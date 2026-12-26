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



_CHILD_ENV = None


def child_environment(parent, data, temp):
    # PATH and platform runtime values are trusted prerequisites, not credentials.
    keep=('PATH','SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','PATHEXT',
          'OS','PROCESSOR_ARCHITECTURE','LANG','LC_ALL','LC_CTYPE')
    env={name:parent[name] for name in keep if name in parent}
    # Runtime caches must not enter the fixture journal. Only the two
    # storage locator variables point to the synthetic data directory.
    env.update(LOCALAPPDATA=str(data),XDG_DATA_HOME=str(data))
    env.update({name:str(temp) for name in (
        'HOME','USERPROFILE','APPDATA','XDG_CONFIG_HOME','XDG_CACHE_HOME',
        'XDG_STATE_HOME','TEMP','TMP','TMPDIR')})
    # Explicitly preserve the preview helper's offline Git policy.
    env.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,
               GIT_ATTR_NOSYSTEM='1',GIT_ALLOW_PROTOCOL='',GIT_NO_LAZY_FETCH='1',
               GIT_TERMINAL_PROMPT='0',GIT_OPTIONAL_LOCKS='0',GIT_CONFIG_COUNT='2',
               GIT_CONFIG_KEY_0='core.fsmonitor',GIT_CONFIG_VALUE_0='false',
               GIT_CONFIG_KEY_1='core.untrackedCache',GIT_CONFIG_VALUE_1='false')
    env.update(POWERSHELL_TELEMETRY_OPTOUT='1',POWERSHELL_UPDATECHECK='Off')
    return env


def child_run(*args, **kwargs):
    if _CHILD_ENV is None or 'env' in kwargs:
        raise RuntimeError('child_environment_required')
    return subprocess.run(*args, env=dict(_CHILD_ENV), **kwargs)


def child_check_output(*args, **kwargs):
    if _CHILD_ENV is None or 'env' in kwargs:
        raise RuntimeError('child_environment_required')
    return subprocess.check_output(*args, env=dict(_CHILD_ENV), **kwargs)


def put(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))
    return p


def git(source, *args):
    return child_run(["git", "-C", str(source), *args], check=True,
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


def model_check_upgrade(preview):
    # Finite model: two independent frame positions, known-old and wrong
    # provenance, plus a missing/duplicate target occurrence. The oracle
    # constructs its expected old render by joining frame and rule components.
    old_rule, new_rule = "# old", "# new"
    frame = ("before", "after")
    traces = 0
    positives = 0
    mutants = {"ignore_frame": 0, "ignore_provenance": 0, "ignore_uniqueness": 0}
    for prefix_ok, suffix_ok, trust, cardinality in itertools.product(
            (False, True), (False, True), (False, True), (0, 1, 2)):
        current = "\n".join((frame[0] if prefix_ok else "changed", old_rule,
                            frame[1] if suffix_ok else "changed"))
        target = "\n".join((frame[0], *([new_rule] * cardinality), frame[1]))
        oracle = prefix_ok and suffix_ok and trust and cardinality == 1
        actual = preview.managed_upgrade_matches(current, target, old_rule if trust else None, new_rule)
        assert actual == oracle, (current, target, trust, oracle)
        traces += 1
        positives += oracle
        mutants["ignore_frame"] += oracle != (trust and cardinality == 1)
        mutants["ignore_provenance"] += oracle != (prefix_ok and suffix_ok and cardinality == 1)
        mutants["ignore_uniqueness"] += oracle != (prefix_ok and suffix_ok and trust and cardinality >= 1)
    assert (traces, positives, mutants) == (24, 1, {
        "ignore_frame": 3, "ignore_provenance": 1, "ignore_uniqueness": 1,
    })
    print(f"PASS bounded upgrade gate: {traces} cases, {positives} positive witness, "
          f"mutants detected: {mutants}")


def main():
    global _CHILD_ENV
    if not __debug__:
        raise RuntimeError("verification requires assertions enabled")
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference-catalog", type=Path, required=True)
    parser.add_argument("--upgrade-reference-catalog", type=Path, required=True,
                        help="Local catalog containing the exact rule from PR #72")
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
        temp = base / "child-temp"
        temp.mkdir()
        _CHILD_ENV = child_environment(os.environ, data, temp)
        for rel, expected in BLOBS.items():
            raw = (args.reference_catalog / rel).read_bytes()
            if rel != "catalog/rules/core/verification.md":
                raw = raw.replace(b"\r\n", b"\n")
            assert hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == expected, rel
            p = source / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
        print("PASS: five reference blobs match pinned GitHub blob IDs")
        # Windows platformdirs may use a Known Folder instead of LOCALAPPDATA.
        # Substitute only the storage locator in the synthetic catalog, never
        # the pinned resolver/distributor or the parent's user configuration.
        if sys.platform == "win32":
            put(source, "src/platformdirs.py",
                "from pathlib import Path\n"
                "def user_data_path(appname, *, appauthor):\n"
                "    assert appname == 'agentops' and appauthor is False\n"
                f"    return Path({str(data)!r}) / 'agentops'\n")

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
        first_adoption_upgrade = create("upgrade-existing-history-without-rule")
        unavailable_history = create("upgrade-unavailable-history")
        unknown_commit = "f" * 40
        lockpath = unavailable_history / catalog.LOCK
        lock = json.loads(lockpath.read_text(encoding="utf-8"))
        snap_rel = ".agentops/snapshots/" + lock["config_revision"].removeprefix("sha256:") + ".json"
        snapshot = json.loads((unavailable_history / snap_rel).read_text(encoding="utf-8"))
        # Catalog commit is provenance, not an input to the config revision hash.
        # Keep both records aligned so this only fails the offline history check.
        for rel, record in ((catalog.LOCK, lock), (snap_rel, snapshot)):
            record["catalog_commit"] = unknown_commit
            put(unavailable_history, rel, json.dumps(record))

        optout = create("optout")
        manifest(optout, extra={"rules": {"include": ["extra/project", preview.RULE], "exclude": [preview.RULE]}})
        optout_missing = create("optout-missing-snapshot")
        optout_uninitialized = create("optout-uninitialized", sync=False)
        for fixture in (optout_missing, optout_uninitialized):
            manifest(fixture, extra={"rules": {"include": ["extra/project"], "exclude": [preview.RULE]}})
        next((optout_missing / ".agentops/snapshots").glob("*.json")).unlink()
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
            f.write(rule.replace("\n", "\r\n").encode())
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
        paths = sorted(set(projects.iterdir()) - {first_adoption_upgrade, unavailable_history})
        before = {p.name: tree(p) for p in paths}
        journal_before = tree(data)
        catalog_before = tree(source)
        # Deliberately do not pass -B: the direct helper must enforce read-only imports.
        cmd = [sys.executable, "-I", str(HERE / "preview_shared_verification.py"),
               "--catalog", str(source), "--expected-commit", target2, "--include-diff", "--", *map(str, paths)]
        run = child_run(cmd, capture_output=True, text=True, timeout=90)
        assert run.returncode == 2, (run.returncode, run.stdout, run.stderr)
        results = {Path(r["project"]).name: r for r in json.loads(run.stdout)["projects"]}
        expected = {"pinned": ("rule_update_preview", None), "unpinned": ("rule_update_preview", None),
                    "symbolic": ("rule_update_preview", None), "explicit-include": ("rule_update_preview", None),
                    "optout": ("opted_out", None),
                    "optout-missing-snapshot": ("blocked", "prior_snapshot_missing"),
                    "optout-uninitialized": ("opted_out", None), "drift": ("blocked", "drift"),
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
        # Independent rule-selection/snapshot truth table with real preview reports.
        rows = {
            ("optout", "verified"): ("opted_out", []),
            ("optout-missing-snapshot", "missing"): ("blocked", ["prior_snapshot_missing"]),
            ("optout-uninitialized", "not_applicable"): ("opted_out", []),
            ("pinned", "verified"): ("rule_update_preview", []),
            ("missing-snapshot", "missing"): ("blocked", ["prior_snapshot_missing"]),
            ("initial", "not_applicable"): ("blocked", ["initial_sync_requires_separate_approval",
                                                   "explicit_adoption_required", "unrelated_managed_changes"]),
        }
        for (name, snapshot), (status, blockers) in rows.items():
            result = results[name]
            assert result["snapshot"] == snapshot and result["status"] == status, (name, result)
            assert set(result["blockers"]) == set(blockers), (name, result)
            if name.startswith("optout"):
                assert "proposed_pin" not in result and "proposed_lock" not in result and "local_diff" not in result
        print("PASS snapshot/opt-out truth table: six known-answer reports")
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
        rr = child_run(bad, capture_output=True, text=True, timeout=90)
        assert rr.returncode == 1 and json.loads(rr.stdout)["fatal"] == "catalog_head_mismatch"
        print("PASS negative control: wrong catalog HEAD rejected")
        dirty = put(source, "catalog/rules/core/coding.md", "# Dirty synthetic catalog\n")
        rr = child_run(cmd, capture_output=True, text=True, timeout=90)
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
            if sys.platform == "win32":
                audit = base / "read-fixture-acls.ps1"
                acl_paths = [source, pinned, current, data, pinned / ".agentops.yaml", pinned / "AGENTS.md"]
                audit.write_text("\n".join("(Get-Acl -LiteralPath " + quote(path) + ").Sddl"
                                            for path in acl_paths), encoding="utf-8")
                ps_command = [str(args.powershell), "-NoProfile", "-File"]
                acl_before = child_check_output([*ps_command, str(audit)], timeout=30)
                assert len(acl_before.splitlines()) == len(acl_paths)
            for preference, expected_rc in itertools.product(("$false", "$true"), (0, 1, 2)):
                selected = (pinned, current) if expected_rc == 0 else (optout_missing,)
                exact_commit = "0" * 40 if expected_rc == 1 else target2
                ps.write_text(
                    "$PSNativeCommandUseErrorActionPreference = " + preference + "\n& " +
                    quote(HERE / "Preview-SharedVerification.ps1") +
                    " -CatalogPath " + quote(source) + " -ExpectedCommit " + quote(exact_commit) +
                    " -PythonExe " + quote(sys.executable) + " -ProjectPath @(" +
                    ",".join(map(quote, selected)) + ") -IncludeDiff\n" +
                    "$rc = $LASTEXITCODE\n" +
                    "if ($PSNativeCommandUseErrorActionPreference -ne " + preference +
                    ") { throw 'Native preference changed in caller' }\nexit $rc\n", encoding="utf-8")
                pp = child_run([str(args.powershell), "-NoProfile", "-File", str(ps)],
                                    capture_output=True, text=True, timeout=90)
                assert pp.returncode == expected_rc, (preference, expected_rc, pp.stdout, pp.stderr)
                output = json.loads(pp.stdout)
                if expected_rc == 0:
                    assert [r["status"] for r in output["projects"]] == ["rule_update_preview", "already_current"]
                elif expected_rc == 1:
                    assert output["fatal"] == "catalog_head_mismatch"
                else:
                    assert output["projects"][0]["blockers"] == ["prior_snapshot_missing"]
            print("PASS PowerShell entrypoint: all exit statuses with both caller preferences")
            assert before == {p.name: tree(p) for p in paths} and journal_before == tree(data) and git(source, "status", "--porcelain") == ""
            if sys.platform == "win32":
                assert child_check_output([*ps_command, str(audit)], timeout=30) == acl_before
                link = base / "fixture-project-junction"
                mk_junction = base / "make-fixture-junction.ps1"
                mk_junction.write_text("$ErrorActionPreference = 'Stop'\nNew-Item -ItemType Junction -Path "
                                       + quote(link) + " -Target " + quote(pinned)
                                       + " | Out-Null\n", encoding="utf-8")
                child_run([*ps_command, str(mk_junction)], check=True, timeout=30)
                assert link.is_junction() and link.resolve() == pinned
                try:
                    link_run = child_run([sys.executable, "-I", "-B",
                                               str(HERE / "preview_shared_verification.py"), "--catalog",
                                               str(source), "--expected-commit", target2, "--", str(link)],
                                              capture_output=True, text=True, timeout=90)
                    assert link_run.returncode == 1
                    assert json.loads(link_run.stdout)["fatal"] == "reparse_or_symlink"
                    assert before[pinned.name] == tree(pinned)
                finally:
                    # rmdir removes the junction itself, never its target.
                    link.rmdir()
                print("PASS Windows fixture ACL unchanged; synthetic project junction rejected")
        else:
            print("NOT RUN PowerShell entrypoint: no --powershell supplied")
        # Upgrade separately: install the exact previous rule through the native
        # resolver, then preview the exact new version on the same synthetic catalog.
        assert git(source, "status", "--porcelain") == ""
        before_upgrade = target2
        upgrade = create("upgrade-clean", before_upgrade)
        upgrade_local_drift = create("upgrade-local-drift", before_upgrade)
        drift_file = upgrade_local_drift / "AGENTS.md"
        drift_file.write_bytes(drift_file.read_bytes().replace(b"# Synthetic coding", b"# Unrelated local edit"))
        upgrade_other_rule = create("upgrade-other-rule", before_upgrade)
        manifest(upgrade_other_rule, pin=before_upgrade,
                 extra={"rules": {"include": ["extra/project", "extra/unrelated"]}})
        upgrade_manual = create("upgrade-manual-duplicate", before_upgrade)
        with (upgrade_manual / "AGENTS.md").open("ab") as f:
            f.write(rule.encode())
        upgrade_baseline = create("upgrade-baseline-duplicate", before_upgrade, sync=False)
        manifest(upgrade_baseline, pin=before_upgrade,
                 extra={"rules": {"include": ["extra/project"], "exclude": [preview.RULE]}})
        catalog.distribute(upgrade_baseline, catalog.resolve(source, upgrade_baseline),
                           dry_run=False, adopt=True)
        manifest(upgrade_baseline, pin=before_upgrade)
        with (upgrade_baseline / "AGENTS.md").open("ab") as f:
            f.write(rule.replace("\n", "\r").encode())
        put(source, "catalog/rules/extra/unrelated.md", "# An unrelated selected rule\n")
        new_rule = (args.upgrade_reference_catalog / preview.RULE_PATH).read_bytes()
        assert preview.blob_id(new_rule) == "602d23439274c945c731b8397d90ca74af8e62cf"
        put(source, preview.RULE_PATH, new_rule.decode("utf-8"))
        upgraded_catalog = commit(source)
        missing = child_run(["git", "-C", str(source), "cat-file", "-e",
                                  unknown_commit + "^{commit}"], capture_output=True, timeout=20)
        assert missing.returncode != 0
        assert git(source, "ls-tree", old, "--", preview.RULE_PATH) == ""
        upgrade_paths = [upgrade, upgrade_local_drift, upgrade_other_rule, upgrade_manual, upgrade_baseline,
                         first_adoption_upgrade, unavailable_history]
        upgrade_before = [tree(p) for p in upgrade_paths]
        source_before = tree(source)
        data_before = tree(data)
        cmd2 = [sys.executable, "-I", "-B", str(HERE / "preview_shared_verification.py"),
                "--catalog", str(source), "--expected-commit", upgraded_catalog,
                "--include-diff", "--", *map(str, upgrade_paths)]
        run = child_run(cmd2, capture_output=True, text=True, timeout=90)
        assert run.returncode == 2, (run.returncode, run.stdout, run.stderr)
        reports = json.loads(run.stdout)["projects"]
        r_clean, r_drift, r_other, r_manual, r_baseline, r_first, r_missing = reports
        assert r_clean["status"] == "rule_update_preview" and r_clean["prior_rule_verified"]
        assert r_clean["changed_outputs"] == ["AGENTS.md"] and r_clean["unrelated_changes"] == []
        assert r_drift["status"] == "blocked" and "drift" in r_drift["blockers"]
        assert r_other["status"] == "blocked" and "unrelated_managed_changes" in r_other["blockers"]
        assert r_manual["status"] == "blocked" and "duplicate_rule_in_manual_content" in r_manual["blockers"]
        assert r_baseline["status"] == "blocked" and "duplicate_rule_in_manual_content" in r_baseline["blockers"]
        assert r_baseline["unrelated_changes"] == []
        assert r_first["pin_kind"] == r_missing["pin_kind"] == "unpinned"
        assert r_first["snapshot"] == r_missing["snapshot"] == "verified"
        assert r_first["changed_outputs"] == r_missing["changed_outputs"] == ["AGENTS.md"]
        assert r_first["status"] == "rule_update_preview" and r_first["blockers"] == []
        assert r_missing["status"] == "blocked"
        assert r_missing["blockers"] == ["locked_catalog_history_unavailable"]
        assert all(not r["applied"] and r["approval_required"] for r in reports)
        assert [tree(p) for p in upgrade_paths] == upgrade_before
        assert tree(source) == source_before and tree(data) == data_before
        upgraded_manifest = create("independent-target-render", sync=False)
        old_pin = json.loads((upgrade / catalog.LOCK).read_text(encoding="utf-8"))
        natural_target = catalog.resolve(source, upgraded_manifest)["files"]["AGENTS.md"]
        historical_revision = old_pin["config_revision"].removeprefix("sha256:")
        historical_section = json.loads(
            (upgrade / ".agentops" / "snapshots" / f"{historical_revision}.json").read_text(encoding="utf-8")
        )["files"]["AGENTS.md"]
        # Exact implementation-independent witness: the native historical and
        # target renders differ only by their checked-in old/new rule blocks.
        old_parts = historical_section.split("\n" + rule.rstrip() + "\n")
        new_parts = natural_target.split("\n" + new_rule.decode("utf-8").rstrip() + "\n")
        assert len(old_parts) == len(new_parts) == 2 and old_parts == new_parts
        print("PASS #70 to #72 native-render fixture: two eligible previews, five controls blocked, no writes")
        # Exact-history oracle based on fixture construction: commits created
        # before, during, and after the prior rule, plus one absent object ID.
        histories = ((old, None), (before_upgrade, rule.rstrip()),
                     (upgraded_catalog, None), (unknown_commit, "blocked"))
        for revision, expected in histories:
            try:
                actual = preview.trusted_prior_rule(
                    source, {"catalog_commit": revision}, "verified", preview.TARGET_RULE_BLOB
                )
            except preview.Blocked as error:
                assert str(error) == "locked_catalog_history_unavailable"
                actual = "blocked"
            assert actual == expected, (revision, actual)
        print("PASS history oracle: absent path, exact prior blob, target blob, and unavailable commit")
        target_snippet = "target\nline"
        prior_snippet = "prior\nline"
        cases = 0
        for newline, text_case, trusted in itertools.product(
            ("\n", "\r\n", "\r"),
            ("target", "prior", "near_miss", "empty"),
            (False, True),
        ):
            fragment = {"target": target_snippet, "prior": prior_snippet,
                        "near_miss": "prior\nother", "empty": ""}[text_case]
            source_text = "manual header" + newline + fragment.replace("\n", newline)
            expected_duplicate = text_case == "target" or text_case == "prior" and trusted
            assert preview.contains_manual_rule(
                source_text, target_snippet, prior_snippet if trusted else None
            ) == expected_duplicate
            cases += 1
        print(f"PASS manual rule oracle: {cases} exact-text, line-ending and trust cases")
        print("PASS direct CLI without -B preserved the catalog tree, including ignored files")
        model_check(preview)
        model_check_upgrade(preview)
        print("PASS all executed synthetic fixture checks; no real-project acceptance implied")
        return 0


if __name__ == "__main__":
    sys.exit(main())
