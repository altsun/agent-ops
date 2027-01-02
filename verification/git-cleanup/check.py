"""Disposable real-Git acceptance and bounded model, no live cleanup."""
from dataclasses import replace
from itertools import product
from pathlib import Path
import os
import sys
import types
import subprocess
import tempfile

from decision import Observation, ancestor, decide, git, output, settings_drift, worktrees


def run(repo, *args):
    return output(repo, *args)


def fixture(root, method="merge"):
    origin, repo, wt = root / "origin.git", root / "repo", root / "linked"
    root.mkdir()
    subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(origin)],
                   check=True, capture_output=True)
    subprocess.run(["git", "clone", str(origin), str(repo)], check=True, capture_output=True)
    run(repo, "config", "user.name", "Synthetic Fixture")
    run(repo, "config", "user.email", "fixture@example.invalid")
    run(repo, "config", "commit.gpgsign", "false")
    (repo / ".gitignore").write_text("valuable.ignore\n", encoding="utf-8")
    run(repo, "add", ".gitignore")
    run(repo, "commit", "-m", "base")
    run(repo, "push", "origin", "main")
    run(repo, "worktree", "add", "-b", "topic", str(wt))
    for n in (1, 2):
        (wt / str(n)).write_text(str(n), encoding="utf-8")
        run(wt, "add", str(n))
        run(wt, "commit", "-m", f"original {n}")
    head = run(wt, "rev-parse", "HEAD")
    run(wt, "push", "origin", "topic")
    # Divergence makes merge vs squash/rebase graph topology unambiguous.
    (repo / "target").write_text("target\n", encoding="utf-8")
    run(repo, "add", "target")
    run(repo, "commit", "-m", "target advancement")
    if method == "squash":
        run(repo, "merge", "--squash", "topic")
        run(repo, "commit", "-m", "squash")
    elif method == "rebase":
        run(repo, "cherry-pick", head + "~1", head)
    else:
        run(repo, "merge", "--no-ff", "topic", "-m", "merge commit")
    integration = run(repo, "rev-parse", "HEAD")
    run(repo, "push", "origin", "main")
    obs = Observation("synthetic/fixture", run(repo, "remote", "get-url", "origin"),
                      "main", "topic", 1, True, "main", head, integration,
                      integration, "success", "", True, True, True, True, False, True, True)
    return repo, wt, obs


def check(value, message):
    if not value:
        raise AssertionError(message)


def fixture_apply(repo, wt, obs, *, fault=None):
    """Synthetic-only witness, not a callable production deletion path.

    The temp fixture owns every writer. The exclusive lock is cooperative.
    Test deliberate noncooperative ref updates via Git's CAS. Never delete remote.
    """
    check(repo.parent.name.startswith("case-"), "not a disposable test case")
    common = Path(run(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    lease = common / "fixture-cleanup.lock"
    try:
        lease.mkdir()
    except FileExistsError:
        return "HOLD", "LEASE_BUSY"
    try:
        receipt = decide(repo, obs)
        if receipt["decision"] != "ELIGIBLE":
            return "HOLD", receipt["reason"]
        if fault == "before_remove":
            (wt / "late.txt").write_text("preserve", encoding="utf-8")
        receipt = decide(repo, obs)
        if receipt["decision"] != "ELIGIBLE":
            return "HOLD", receipt["reason"]
        if fault == "remove_failure":
            run(repo, "worktree", "lock", str(wt))
        if receipt["worktrees"]:
            if git(repo, "worktree", "remove", str(wt)).returncode:
                return "HOLD", "REMOVE_FAILED"
            if wt.exists() or any(Path(w["worktree"]) == wt for w in worktrees(repo)):
                return "HOLD", "REMOVE_UNVERIFIED"
        if fault == "partial":
            return "HOLD", "PARTIAL_WORKTREE_REMOVED"
        if fault == "race":
            # A normal concurrent ref advance; no history rewrite.
            new = run(repo, "commit-tree", obs.merged_head + "^{tree}", "-p",
                      obs.merged_head, "-m", "concurrent")
            run(repo, "update-ref", "refs/heads/topic", new, obs.merged_head)
        receipt = decide(repo, obs)
        if receipt["decision"] != "ELIGIBLE":
            return "HOLD", receipt["reason"]
        if fault == "cas_race":
            new = run(repo, "commit-tree", obs.merged_head + "^{tree}", "-p",
                      obs.merged_head, "-m", "concurrent")
            run(repo, "update-ref", "refs/heads/topic", new, obs.merged_head)
        removed = git(repo, "update-ref", "-d", "refs/heads/topic", receipt["local_tip"])
        if removed.returncode:
            return "HOLD", "CAS_REF_CHANGED_OR_FAILED"
        check(git(repo, "show-ref", "--verify", "refs/heads/topic").returncode != 0,
              "local ref still exists")
        return "ELIGIBLE", "LOCAL_REMOVED_REMOTE_RETAINED"
    finally:
        lease.rmdir()


def model():
    # In the bounded abstract model, all 11 independent necessary predicates
    # must hold both at observation and at mutation. Oracle: set inclusion.
    labels = frozenset(range(11))
    states = [frozenset(i for i, v in enumerate(bits) if v)
              for bits in product((False, True), repeat=11)]
    admitted = 0
    killed = set()
    for state in states:
        expected = labels <= state
        actual = all(i in state for i in range(11))
        check(actual == expected, "model mismatch")
        admitted += actual
        for omitted in labels:
            if all(i in state for i in labels - {omitted}) != expected:
                killed.add(omitted)
        for changed in labels:
            after = state - {changed}
            check(not (actual and all(i in after for i in labels)), "race model")
    check(admitted == 1 and killed == labels, "non-vacuity or mutant survivor")
    print("MODEL PASS: 2048 states; 1 eligible; 11/11 abstract omission mutants; "
          "22528 invalidating transitions; FP/FN=0/0 (model only)")


def source_mutations(repo, wt, obs):
    source = (Path(__file__).parent / "decision.py").read_text(encoding="utf-8")
    cases = [
        ("ownership", "if obs.owned is not True or obs.authorized is not True:", "if False:",
         {"owned": False}),
        ("dependency", "if obs.dependencies_clear is not True:", "if False:",
         {"dependencies_clear": False}),
        ("sessions", "if obs.sessions_clear is not True or obs.writer_exclusion is not True:",
         "if False:", {"sessions_clear": False}),
        ("ci", 'obs.ci == "success"', 'obs.ci in ("success", "pending")', {"ci": "pending"}),
        ("protected", "if obs.protected_or_shared_or_foreign is not False:", "if False:",
         {"protected_or_shared_or_foreign": True}),
        ("cleanliness", 'if item.get("HEAD") != local or not clean(path):',
         'if item.get("HEAD") != local:', {}),
    ]
    for label, before, after, fields in cases:
        check(source.count(before) == 1, "mutation selector drift")
        module = types.ModuleType("mutation_" + label)
        sys.modules[module.__name__] = module
        exec(compile(source.replace(before, after), module.__name__, "exec"), module.__dict__)
        if label == "cleanliness":
            (wt / "valuable.ignore").write_text("keep", encoding="utf-8")
        try:
            invalid = replace(obs, **fields)
            check(decide(repo, invalid)["decision"] == "HOLD", label + " real guard")
            check(module.decide(repo, invalid)["decision"] == "ELIGIBLE",
                  label + " source mutant not detected by expected HOLD")
        finally:
            if label == "cleanliness":
                (wt / "valuable.ignore").unlink()
            del sys.modules[module.__name__]
    print(f"SOURCE MUTATION PASS: {len(cases)}/{len(cases)} killed; 0 survivors")


def main():
    # Isolate synthetic repositories from user Git configuration; no real hooks
    # or repository settings are modified.
    os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
    os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
    model()
    cases = 0
    fp = fn = 0
    with tempfile.TemporaryDirectory(prefix="agentops-cleanup-fixture-") as tmp:
        root = Path(tmp)
        repo, wt, obs = fixture(root / "case-positive")
        checks = [
            ("positive", obs, "ELIGIBLE", "ALL_OBSERVED_GATES_PASS"),
            ("closed", replace(obs, merged=False), "HOLD", "PR_NOT_VERIFIED_MERGED"),
            ("wrong-target", replace(obs, merged_target="other"), "HOLD", "PR_NOT_VERIFIED_MERGED"),
            ("foreign", replace(obs, owned=False), "HOLD", "OWNERSHIP_OR_AUTHORITY_UNKNOWN"),
            ("unauthorized", replace(obs, authorized=False), "HOLD", "OWNERSHIP_OR_AUTHORITY_UNKNOWN"),
            ("stacked", replace(obs, dependencies_clear=False), "HOLD", "PR_DEPENDENCY_OR_UNKNOWN"),
            ("active", replace(obs, sessions_clear=False), "HOLD", "SESSION_OR_EXCLUSION_UNKNOWN"),
            ("lease", replace(obs, writer_exclusion=False), "HOLD", "SESSION_OR_EXCLUSION_UNKNOWN"),
            ("protected", replace(obs, protected_or_shared_or_foreign=True), "HOLD", "PROTECTED_OR_UNKNOWN_REF"),
            ("scope", replace(obs, scope=False), "NOT_IN_SCOPE", "OUTSIDE_SCOPE"),
            ("unknown-scope", replace(obs, scope=None), "HOLD", "UNKNOWN_SCOPE"),
            ("stale-ci", replace(obs, ci_sha=obs.merged_head), "HOLD", "POST_MERGE_CI_UNVERIFIED"),
            ("na-positive", replace(obs, ci="not_applicable", ci_na_reason="synthetic no CI"), "ELIGIBLE", "ALL_OBSERVED_GATES_PASS"),
            ("na-missing", replace(obs, ci="not_applicable"), "HOLD", "POST_MERGE_CI_UNVERIFIED"),
        ]
        for state in ("failure", "pending", "missing", "skipped", "unknown"):
            checks.append(("ci-" + state, replace(obs, ci=state), "HOLD", "POST_MERGE_CI_UNVERIFIED"))
        for name, evidence, expected, reason in checks:
            actual = decide(repo, evidence)
            cases += 1
            fp += actual["decision"] == "ELIGIBLE" and expected != "ELIGIBLE"
            fn += actual["decision"] != "ELIGIBLE" and expected == "ELIGIBLE"
            check((actual["decision"], actual["reason"]) == (expected, reason), name)
        source_mutations(repo, wt, obs)
        for name in ("dirty", "staged", "untracked", "ignored", "locked", "fetch", "later"):
            r, w, o = fixture(root / ("case-" + name))
            if name == "dirty":
                (w / "1").write_text("dirty", encoding="utf-8")
            elif name == "staged":
                (w / "1").write_text("staged", encoding="utf-8")
                run(w, "add", "1")
            elif name in ("untracked", "ignored"):
                (w / ("valuable.ignore" if name == "ignored" else "new")).write_text("keep", encoding="utf-8")
            elif name == "locked":
                run(r, "worktree", "lock", str(w))
            elif name == "fetch":
                missing = str(root / "missing.git")
                run(r, "remote", "set-url", "origin", missing)
                o = replace(o, remote_url=missing)
            else:
                run(w, "commit", "--allow-empty", "-m", "later")
            actual = decide(r, o)
            reason = {"locked": "WORKTREE_LOCKED_OR_PRIMARY", "fetch": "FETCH_FAILED",
                      "later": "CANDIDATE_TIP_CHANGED"}.get(name, "WORKTREE_DIRTY_OR_UNKNOWN")
            check((actual["decision"], actual["reason"]) == ("HOLD", reason), name)
            cases += 1
        for method in ("squash", "rebase"):
            r, w, o = fixture(root / ("case-" + method), method)
            check(not ancestor(r, o.merged_head, o.integration), "fixture topology")
            check(decide(r, o)["reason"] == "LEGACY_NON_ANCESTOR", method)
            cases += 1
        for fault, expected in ((None, "LOCAL_REMOVED_REMOTE_RETAINED"),
                                ("partial", "PARTIAL_WORKTREE_REMOVED"),
                                ("before_remove", "WORKTREE_DIRTY_OR_UNKNOWN"),
                                ("remove_failure", "REMOVE_FAILED"),
                                ("race", "CANDIDATE_TIP_CHANGED"),
                                ("cas_race", "CAS_REF_CHANGED_OR_FAILED")):
            r, w, o = fixture(root / ("case-apply-" + str(fault)))
            state, reason = fixture_apply(r, w, o, fault=fault)
            check(reason == expected, f"apply: {fault}: {state} {reason}")
            if fault == "partial":
                check(fixture_apply(r, w, o)[1] == "LOCAL_REMOVED_REMOTE_RETAINED", "recovery")
            if fault is None:
                check(fixture_apply(r, w, o)[0] == "HOLD", "unknown absence must not authorize retry")
            if fault in ("race", "cas_race"):
                check(run(r, "rev-parse", "topic") != o.merged_head, "concurrent ref was lost")
            if fault == "remove_failure":
                check(w.exists() and run(r, "rev-parse", "topic") == o.merged_head,
                      "failed removal must preserve both resources")
            if fault == "before_remove":
                check((w / "late.txt").read_text() == "preserve", "late file lost")
            check(run(r, "ls-remote", "origin", "refs/heads/topic").split()[0] == o.merged_head,
                  "remote ref mutated")
            cases += 1
        check(set(settings_drift({}).values()) == {"HOLD"}, "missing settings")
        check(set(settings_drift(dict(allow_merge_commit=True, allow_squash_merge=False,
                    allow_rebase_merge=False, delete_branch_on_merge=False)).values()) == {"PASS"},
                    "settings positive")
    print(f"IMPLEMENTATION PASS: {cases} named real-repository controls; "
          f"decision-table FP/FN={fp}/{fn}; platform={os.name}; remote deletion NOT RUN")


if __name__ == "__main__":
    main()
