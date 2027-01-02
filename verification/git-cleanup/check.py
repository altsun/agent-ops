"""Disposable real-Git acceptance and bounded model, no live cleanup."""
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
import atexit
import inspect
import os
import stat
import sys
import types
import subprocess
import tempfile

from decision import Observation, ancestor, decide, git, git_env, output, settings_drift, worktrees


def run(repo, *args):
    return output(repo, *args)


@dataclass(frozen=True)
class FixturePartial:
    worktree: str
    local_tip: str
    local_ref: str


@dataclass
class FixtureRecord:
    observation: Observation
    identities: tuple
    worktree_identity: tuple
    partial: FixturePartial | None = None


_FIXTURES = {}


def directory_identity(path):
    value = Path(path).stat(follow_symlinks=False)
    if (not stat.S_ISDIR(value.st_mode) or Path(path).is_symlink()
            or getattr(value, "st_file_attributes", 0) & 0x400
            or not value.st_ino):
        raise AssertionError("fixture directory identity unknown")
    return value.st_dev, value.st_ino


def registered_fixture(root, repo, wt, obs):
    # Registry is minted only after exclusive creation of a new synthetic
    # fixture. A caller-crafted path, Observation, or prior receipt is not
    # evidence that this process owns an existing repository.
    key = (root.resolve(), repo.resolve(), wt.resolve())
    record = _FIXTURES.get(key)
    check(record is not None and record.observation is obs,
          "unregistered fixture capability")
    current = tuple(directory_identity(path) for path in
                    (root, repo.parent, repo, repo.parent / "origin.git", repo / ".git"))
    check(current == record.identities, "fixture resource identity changed")
    if os.path.lexists(wt):
        check(directory_identity(wt) == record.worktree_identity,
              "fixture worktree identity changed")
    return record


def cold_fixture(root, method="merge"):
    origin, repo, wt = root / "origin.git", root / "repo", root / "linked"
    root.mkdir()
    subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(origin)],
                   check=True, capture_output=True, env=git_env())
    subprocess.run(["git", "clone", str(origin), str(repo)], check=True, capture_output=True, env=git_env())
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
    return register_fixture(root, repo, wt, origin, obs)


def register_fixture(root, repo, wt, origin, obs):
    key = (root.parent.resolve(), repo.resolve(), wt.resolve())
    check(key not in _FIXTURES, "fixture capability collision")
    _FIXTURES[key] = FixtureRecord(
        obs, tuple(directory_identity(path) for path in
                   (root.parent, root, repo, origin, repo / ".git")),
        directory_identity(wt),
    )
    return repo, wt, obs


@dataclass(frozen=True)
class FixtureSeed:
    temporary: tempfile.TemporaryDirectory
    origin: Path
    head: str
    integration: str
    identity: tuple


_SEED = None


def origin_matches(origin, head, integration):
    rows = run(origin, "show-ref", "--heads").splitlines()
    return len(rows) == 2 and set(rows) == {
        f"{head} refs/heads/topic", f"{integration} refs/heads/main",
    }


def ordinary_object_store(objects):
    """A fresh fixture has ordinary, independently owned object files only."""
    if (objects / "info" / "alternates").exists():
        return False
    try:
        directory_identity(objects)
        pending = [objects]
        while pending:
            for item in pending.pop().iterdir():
                info = item.lstat()
                if item.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
                    return False
                if stat.S_ISDIR(info.st_mode):
                    pending.append(item)
                elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    return False
    except (OSError, AssertionError):
        return False
    return True


def fixture_seed():
    """Reuse only a private graph, never a mutable case or external source."""
    global _SEED
    if _SEED is None:
        temporary = tempfile.TemporaryDirectory(prefix="agentops-fixture-seed-")
        try:
            root = Path(temporary.name) / "case-seed"
            _, _, observation = cold_fixture(root)
            origin = root / "origin.git"
            _SEED = FixtureSeed(temporary, origin, observation.merged_head,
                                observation.integration, directory_identity(origin))
            atexit.register(temporary.cleanup)
        except BaseException:
            temporary.cleanup()
            raise
    check(directory_identity(_SEED.origin) == _SEED.identity and
          origin_matches(_SEED.origin, _SEED.head, _SEED.integration), "seed graph drift")
    return _SEED


def fixture(root, method="merge", *, cold=False):
    # Preserve the cold constructor for direct and inherited-environment
    # witnesses, and for the independently built squash/rebase graphs.
    if cold or method != "merge":
        return cold_fixture(root, method)
    seed = fixture_seed()
    origin, repo, wt = root / "origin.git", root / "repo", root / "linked"
    root.mkdir()
    subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(origin)],
                   check=True, capture_output=True, env=git_env())
    # A fresh bare origin receives only the two pinned local seed refs. It
    # has no configured upstream and shares neither refs nor object files.
    run(origin, "fetch", "--no-tags", "--no-write-fetch-head", str(seed.origin),
        "refs/heads/main:refs/heads/main", "refs/heads/topic:refs/heads/topic")
    subprocess.run(["git", "clone", "--no-local", str(origin), str(repo)],
                   check=True, capture_output=True, env=git_env())
    run(repo, "config", "user.name", "Synthetic Fixture")
    run(repo, "config", "user.email", "fixture@example.invalid")
    run(repo, "config", "commit.gpgsign", "false")
    # Match the empty-origin cold setup (no origin/HEAD or topic tracking).
    run(repo, "remote", "set-head", "origin", "-d")
    run(repo, "worktree", "add", "--no-track", "-b", "topic", str(wt),
        "refs/remotes/origin/topic")
    head = run(wt, "rev-parse", "HEAD")
    integration = run(repo, "rev-parse", "HEAD")
    check((head, integration) == (seed.head, seed.integration) and
          origin_matches(origin, head, integration) and
          not run(origin, "remote") and
          ordinary_object_store(origin / "objects") and
          ordinary_object_store(repo / ".git" / "objects") and
          origin_matches(seed.origin, seed.head, seed.integration), "fresh fixture graph/storage")
    obs = Observation("synthetic/fixture", run(repo, "remote", "get-url", "origin"),
                      "main", "topic", 1, True, "main", head, integration,
                      integration, "success", "", True, True, True, True, False, True, True)
    return register_fixture(root, repo, wt, origin, obs)


def fixture_seed_controls(root, cold_repo, cold_obs):
    # Independent, literal graph and isolation witnesses. Retain fresh
    # per-case roots and test actual distinct refs, not merely equal bytes.
    a, aw, ao = fixture(root / "case-seed-control-a")
    b, bw, bo = fixture(root / "case-seed-control-b")
    seed = fixture_seed()
    cold_trees = tuple(run(cold_repo, "rev-parse", oid + "^{tree}")
                       for oid in (cold_obs.merged_head, cold_obs.integration))
    for repo, wt, obs in ((a, aw, ao), (b, bw, bo)):
        parents = run(repo, "rev-list", "--parents", "-n", "1", obs.integration).split()
        check(len(parents) == 3 and parents[2] == obs.merged_head and
              run(repo, "rev-list", "--count", obs.merged_head) == "3" and
              run(repo, "rev-list", "--count", obs.integration) == "5" and
              tuple(run(repo, "rev-parse", oid + "^{tree}")
                    for oid in (obs.merged_head, obs.integration)) == cold_trees and
              run(wt, "rev-parse", "HEAD") == obs.merged_head and
              not run(wt, "status", "--porcelain"), "literal cold-equivalent graph")
    check(len({directory_identity(path) for path in
               (a / ".git" / "objects", b / ".git" / "objects", seed.origin / "objects",
                a.parent / "origin.git" / "objects", b.parent / "origin.git" / "objects")}) == 5,
          "real object-directory identity alias")
    run(aw, "commit", "--allow-empty", "-m", "independent synthetic advance")
    check(run(a, "rev-parse", "topic") != ao.merged_head and
          run(b, "rev-parse", "topic") == bo.merged_head and
          origin_matches(a.parent / "origin.git", ao.merged_head, ao.integration) and
          origin_matches(b.parent / "origin.git", bo.merged_head, bo.integration) and
          origin_matches(seed.origin, seed.head, seed.integration), "seed/case ref isolation")

    # Negative and causal omission controls use only a new fake object-store
    # directory, not the actual Git object database. No Git call reads it.
    objects = root / "storage-control"
    (objects / "info").mkdir(parents=True)
    raw = objects / "ordinary"
    raw.write_bytes(b"synthetic only")
    check(ordinary_object_store(objects), "ordinary synthetic storage")
    source = inspect.getsource(ordinary_object_store)
    cases = (
        ("alternate", 'if (objects / "info" / "alternates").exists():',
         'if False:', objects / "info" / "alternates"),
        ("hardlink", 'or info.st_nlink != 1', '', objects / "duplicate"),
    )
    for label, before, after, marker in cases:
        check(source.count(before) == 1, "storage mutation selector")
        if label == "alternate":
            marker.write_bytes(b"synthetic invalid path, never passed to Git")
        else:
            os.link(raw, marker)
        try:
            changed = dict(globals())
            exec(compile(source.replace(before, after), "storage_mutant", "exec"), changed)
            check(not ordinary_object_store(objects) and changed["ordinary_object_store"](objects),
                  "storage guard omission " + label)
        finally:
            marker.unlink()
    check(ordinary_object_store(objects), "synthetic storage restored")
    print("FIXTURE ISOLATION PASS: literal cold graph, distinct refs and stores; 2/2 omission mutants")


def check(value, message):
    if not value:
        raise AssertionError(message)


def fixture_apply(root, repo, wt, obs, *, fault=None, prior=None):
    """Synthetic-only witness, not a callable production deletion path.

    The temp fixture owns every writer. The exclusive lock is cooperative.
    Test deliberate noncooperative ref updates via Git's CAS. Never delete remote.
    """
    root, repo, wt = root.resolve(), repo.resolve(), wt.resolve()
    case = repo.parent
    check(case.parent == root and case.name.startswith("case-"), "outside fixture root")
    check(repo == case / "repo" and wt == case / "linked", "unrecognized fixture path")
    check(obs.candidate == "topic" and obs.target == "main", "unrecognized fixture ref")
    check(Path(obs.remote_url).resolve() == (case / "origin.git").resolve(),
          "unrecognized fixture origin")
    record = registered_fixture(root, repo, wt, obs)
    local_ref = "refs/heads/" + obs.candidate
    verified_partial = None

    def outcome(status, reason, partial=None):
        if status == "HOLD" and partial is None:
            partial = verified_partial
        return status, reason, partial
    common = Path(run(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    check(common.resolve().is_relative_to(repo), "git directory outside fixture")
    lease = common / "fixture-cleanup.lock"
    try:
        lease.mkdir()
    except FileExistsError:
        return outcome("HOLD", "LEASE_BUSY")
    try:
        receipt = decide(repo, obs)
        if receipt["decision"] != "ELIGIBLE":
            return outcome("HOLD", receipt["reason"])
        paths = [Path(path).resolve() for path in receipt["worktrees"]]
        if paths != [wt]:
            if (paths or os.path.lexists(wt) or record.partial is None
                    or prior is not record.partial
                    or prior != FixturePartial(str(wt), obs.merged_head, local_ref)):
                return outcome("HOLD", "NO_VERIFIED_WORKTREE_RECEIPT")
            verified_partial = prior
        if fault == "before_remove":
            (wt / "late.txt").write_text("preserve", encoding="utf-8")
        receipt = decide(repo, obs)
        if receipt["decision"] != "ELIGIBLE":
            return outcome("HOLD", receipt["reason"])
        if fault == "remove_failure":
            run(repo, "worktree", "lock", str(wt))
        if receipt["worktrees"]:
            if [Path(path).resolve() for path in receipt["worktrees"]] != [wt]:
                return outcome("HOLD", "WORKTREE_IDENTITY_CHANGED")
            registered_fixture(root, repo, wt, obs)
            if git(repo, "worktree", "remove", str(wt)).returncode:
                return outcome("HOLD", "REMOVE_FAILED")
            if wt.exists() or any(Path(w["worktree"]) == wt for w in worktrees(repo)):
                return outcome("HOLD", "REMOVE_UNVERIFIED")
            verified_partial = FixturePartial(str(wt), obs.merged_head, local_ref)
            record.partial = verified_partial
        if fault == "partial":
            return outcome("HOLD", "PARTIAL_WORKTREE_REMOVED")
        if fault == "race":
            # A normal concurrent ref advance; no history rewrite.
            new = run(repo, "commit-tree", obs.merged_head + "^{tree}", "-p",
                      obs.merged_head, "-m", "concurrent")
            run(repo, "update-ref", local_ref, new, obs.merged_head)
        post_obs = replace(obs, ci="pending") if fault == "ci_after_remove" else obs
        receipt = decide(repo, post_obs)
        if receipt["decision"] != "ELIGIBLE":
            return outcome("HOLD", receipt["reason"])
        if fault == "cas_race":
            new = run(repo, "commit-tree", obs.merged_head + "^{tree}", "-p",
                      obs.merged_head, "-m", "concurrent")
            run(repo, "update-ref", local_ref, new, obs.merged_head)
        registered_fixture(root, repo, wt, obs)
        removed = git(repo, "update-ref", "-d", local_ref, receipt["local_tip"])
        if removed.returncode:
            return outcome("HOLD", "CAS_REF_CHANGED_OR_FAILED")
        # Exercise a real command error separately from a missing ref.
        lookup_repo = root / "missing-repo" if fault == "lookup_failure" else repo
        if fault == "malformed_ref":
            # Fault-inject a corrupt *synthetic* loose ref, not a valid commit.
            (common / local_ref).write_text("malformed synthetic ref\n", encoding="utf-8")
        # --exists: 0 exists, 2 missing, 1 lookup error; older Git unsupported
        # also results in HOLD rather than interpreting it as absence.
        absent = git(lookup_repo, "show-ref", "--exists", local_ref)
        if absent.returncode != 2:
            return outcome("HOLD", "LOCAL_ABSENCE_UNVERIFIED")
        return outcome("ELIGIBLE", "LOCAL_REMOVED_REMOTE_RETAINED")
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
          "22528 transition checks; FP/FN=0/0 (model only)")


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
        ("fetch", "if fetched.returncode:", "if False:", {}),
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
        if label == "fetch":
            missing = str(repo.parent / "missing.git")
            run(repo, "remote", "set-url", "origin", missing)
            fields = {"remote_url": missing}
        try:
            invalid = replace(obs, **fields)
            check(decide(repo, invalid)["decision"] == "HOLD", label + " real guard")
            check(module.decide(repo, invalid)["decision"] == "ELIGIBLE",
                  label + " source mutant not detected by expected HOLD")
        finally:
            if label == "cleanliness":
                (wt / "valuable.ignore").unlink()
            if label == "fetch":
                run(repo, "remote", "set-url", "origin", obs.remote_url)
            del sys.modules[module.__name__]
    print(f"SOURCE MUTATION PASS: {len(cases)}/{len(cases)} killed; 0 survivors")


def main():
    # Isolate synthetic repositories from user Git configuration; no real hooks
    # or repository settings are modified.
    model()
    cases = 0
    fp = fn = 0
    with tempfile.TemporaryDirectory(prefix="agentops-cleanup-fixture-") as tmp:
        root = Path(tmp)
        repo, wt, obs = fixture(root / "case-positive", cold=True)
        fixture_seed_controls(root, repo, obs)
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
        for name in ("dirty", "staged", "untracked", "ignored", "locked", "fetch", "later",
                     "assume_unchanged", "skip_worktree", "replace_graph"):
            r, w, o = fixture(root / ("case-" + name))
            if name == "dirty":
                (w / "1").write_text("dirty", encoding="utf-8")
            elif name == "staged":
                (w / "1").write_text("staged", encoding="utf-8")
                run(w, "add", "1")
            elif name in ("untracked", "ignored"):
                (w / ("valuable.ignore" if name == "ignored" else "new")).write_text("keep", encoding="utf-8")
            elif name in ("assume_unchanged", "skip_worktree"):
                flag = "--assume-unchanged" if name == "assume_unchanged" else "--skip-worktree"
                run(w, "update-index", flag, "1")
                (w / "1").write_text("hidden modified content", encoding="utf-8")
            elif name == "replace_graph":
                run(r, "replace", o.integration, o.merged_head)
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
                      "later": "CANDIDATE_TIP_CHANGED",
                      "replace_graph": "REPLACED_GRAPH"}.get(name, "WORKTREE_DIRTY_OR_UNKNOWN")
            check((actual["decision"], actual["reason"]) == ("HOLD", reason), name)
            cases += 1
        for method in ("squash", "rebase"):
            r, w, o = fixture(root / ("case-" + method), method)
            check(not ancestor(r, o.merged_head, o.integration), "fixture topology")
            check(decide(r, o)["reason"] == "LEGACY_NON_ANCESTOR", method)
            cases += 1
        # An inherited hook environment must not redirect fixture commands.
        sentinel = run(repo, "rev-parse", "HEAD")
        sentinel_refs = run(repo, "for-each-ref", "--format=%(refname) %(objectname)")
        sentinel_index = (repo / ".git" / "index").read_bytes()
        injected = {"GIT_DIR": str(repo / ".git"), "GIT_WORK_TREE": str(repo),
                    "GIT_INDEX_FILE": str(repo / ".git" / "index"),
                    "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.bare",
                    "GIT_CONFIG_VALUE_0": "true"}
        previous = {k: os.environ.get(k) for k in injected}
        try:
            os.environ.update(injected)
            r, w, o = fixture(root / "case-env-isolation", cold=True)
            check(decide(r, o)["decision"] == "ELIGIBLE", "fixture redirection")
            check(run(repo, "rev-parse", "HEAD") == sentinel
                  and run(repo, "for-each-ref", "--format=%(refname) %(objectname)") == sentinel_refs
                  and (repo / ".git" / "index").read_bytes() == sentinel_index
                  and not run(repo, "status", "--porcelain"),
                  "sentinel changed via inherited environment")
            cases += 1
        finally:
            for k, value in previous.items():
                if value is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = value
        # Wrong-resource and untrusted-root requests must fail before mutation.
        for label, args, evidence in (
            ("wrong-worktree", (root, repo, repo), obs),
            ("wrong-root", (root / "elsewhere", repo, wt), obs),
            ("wrong-ref", (root, repo, wt), replace(obs, candidate="other")),
        ):
            try:
                fixture_apply(*args, evidence)
            except AssertionError:
                pass
            else:
                raise AssertionError(label + " not refused")
            check(wt.exists() and run(repo, "rev-parse", "topic") == obs.merged_head,
                  label + " modified a fixture resource")
            cases += 1
        # Correct fixture-shaped paths and booleans are insufficient without
        # the exact in-process creation capability.
        key = (root.resolve(), repo.resolve(), wt.resolve())
        saved = _FIXTURES.pop(key)
        try:
            try:
                fixture_apply(root, repo, wt, obs)
            except AssertionError as error:
                check(str(error) == "unregistered fixture capability", "registry reason")
            else:
                raise AssertionError("unregistered fixture accepted")
            check(wt.exists() and run(repo, "rev-parse", "topic") == obs.merged_head,
                  "unregistered fixture changed")
            cases += 1
        finally:
            _FIXTURES[key] = saved
        for fault, expected in ((None, "LOCAL_REMOVED_REMOTE_RETAINED"),
                                ("partial", "PARTIAL_WORKTREE_REMOVED"),
                                ("ci_after_remove", "POST_MERGE_CI_UNVERIFIED"),
                                ("lookup_failure", "LOCAL_ABSENCE_UNVERIFIED"),
                                ("malformed_ref", "LOCAL_ABSENCE_UNVERIFIED"),
                                ("before_remove", "WORKTREE_DIRTY_OR_UNKNOWN"),
                                ("remove_failure", "REMOVE_FAILED"),
                                ("race", "CANDIDATE_TIP_CHANGED"),
                                ("cas_race", "CAS_REF_CHANGED_OR_FAILED")):
            r, w, o = fixture(root / ("case-apply-" + str(fault)))
            state, reason, partial = fixture_apply(root, r, w, o, fault=fault)
            check(reason == expected, f"apply: {fault}: {state} {reason}")
            if fault in ("partial", "ci_after_remove"):
                check(fixture_apply(root, r, w, o)[1] == "NO_VERIFIED_WORKTREE_RECEIPT",
                      "unreceipted recovery must hold")
                check(fixture_apply(root, r, w, o, prior=replace(partial))[1] ==
                      "NO_VERIFIED_WORKTREE_RECEIPT", "forged equal prior")
                cases += 1
                check(fixture_apply(root, r, w, o, prior=partial)[1] ==
                      "LOCAL_REMOVED_REMOTE_RETAINED", "recovery")
            if fault in ("lookup_failure", "malformed_ref"):
                check(partial is not None, "unverified branch deletion lost receipt")
                check(fixture_apply(root, r, w, o, prior=partial)[0] == "HOLD",
                      "unverified absence must not authorize retry")
            if fault is None:
                check(fixture_apply(root, r, w, o)[0] == "HOLD", "unknown absence must not authorize retry")
            if fault in ("race", "cas_race"):
                check(partial is not None, "partial receipt missing after failed ref gate")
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
