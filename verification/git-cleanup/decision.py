"""Read-only cleanup decision using real Git plus explicit external observations.

External observations are not authenticated by this module. No production apply
entrypoint exists. An integration must supply live, authoritative observations
and writer exclusion before treating a receipt as actionable.
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class Observation:
    repository: str
    remote_url: str
    target: str
    candidate: str
    pr: int
    merged: bool
    merged_target: str
    merged_head: str
    integration: str
    ci_sha: str
    ci: str
    ci_na_reason: str
    owned: bool
    authorized: bool
    dependencies_clear: bool
    sessions_clear: bool
    protected_or_shared_or_foreign: bool
    scope: bool
    writer_exclusion: bool


def git_env():
    # Never trust process Git location/config overrides (hooks can export them).
    env = {key: value for key, value in os.environ.items()
           if not key.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0")
    return env


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, timeout=30,
        check=False, env=git_env()
    )


def output(repo, *args):
    result = git(repo, *args)
    if result.returncode:
        raise RuntimeError("GIT_COMMAND_FAILED")
    return result.stdout.decode("utf-8", errors="strict").strip()


def ancestor(repo, left, right):
    code = git(repo, "merge-base", "--is-ancestor", left, right).returncode
    if code not in (0, 1):
        raise RuntimeError("ANCESTRY_ERROR")
    return code == 0


def worktrees(repo):
    raw = git(repo, "worktree", "list", "--porcelain", "-z")
    if raw.returncode:
        raise RuntimeError("WORKTREE_LIST_FAILED")
    records = []
    for block in raw.stdout.decode("utf-8", errors="strict").split("\0\0"):
        if block:
            fields = dict(
                (parts[0], parts[1] if len(parts) > 1 else "")
                for item in block.split("\0") if item
                for parts in [item.split(" ", 1)]
            )
            if "worktree" not in fields:
                raise RuntimeError("WORKTREE_LIST_INVALID")
            records.append(fields)
    return records


def clean(path):
    if not Path(path).is_dir():
        return False
    # Ignore nothing: valuable ignored files cannot be distinguished safely.
    result = git(path, "status", "--porcelain=v1", "-z", "--untracked-files=all",
                 "--ignored", "--ignore-submodules=none")
    if result.returncode or result.stdout:
        return False
    # Git status may hide tracked changes with assume-unchanged/skip-worktree.
    flags = git(path, "ls-files", "-v", "-z")
    if flags.returncode or any(
        entry[:1].islower() or entry.startswith(b"S ")
        for entry in flags.stdout.split(b"\0") if entry
    ):
        return False
    # Refuse all submodules, including uninitialized ones.
    tracked = git(path, "ls-files", "--stage", "-z")
    if tracked.returncode or any(r.startswith(b"160000 ") for r in tracked.stdout.split(b"\0")):
        return False
    for state in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge",
                  "rebase-apply", "sequencer", "BISECT_START", "index.lock"):
        location = Path(output(path, "rev-parse", "--git-path", state))
        if not location.is_absolute():
            location = Path(path) / location
        if location.exists():
            return False
    return True


def decide(repo, obs: Observation):
    receipt = {"observation": asdict(obs), "external_evidence_verified": False,
               "decision": "HOLD", "reason": None,
               "target_tip": None, "local_tip": None, "remote_tip": None,
               "worktrees": [], "apply_authorized": False}

    def result(reason, decision="HOLD"):
        receipt.update(decision=decision, reason=reason)
        return receipt

    for value in (obs.repository, obs.remote_url, obs.target, obs.candidate,
                  obs.merged_target, obs.merged_head, obs.integration, obs.ci_sha,
                  obs.ci, obs.ci_na_reason):
        if not isinstance(value, str):
            return result("INVALID_OBSERVATION")
    if obs.scope is False:
        return result("OUTSIDE_SCOPE", "NOT_IN_SCOPE")
    if obs.scope is not True:
        return result("UNKNOWN_SCOPE")
    if obs.owned is not True or obs.authorized is not True:
        return result("OWNERSHIP_OR_AUTHORITY_UNKNOWN")
    if obs.protected_or_shared_or_foreign is not False:
        return result("PROTECTED_OR_UNKNOWN_REF")
    if obs.dependencies_clear is not True:
        return result("PR_DEPENDENCY_OR_UNKNOWN")
    if obs.sessions_clear is not True or obs.writer_exclusion is not True:
        return result("SESSION_OR_EXCLUSION_UNKNOWN")
    if (obs.merged is not True or type(obs.pr) is not int or obs.pr <= 0
            or obs.merged_target != obs.target):
        return result("PR_NOT_VERIFIED_MERGED")
    if (obs.ci_sha != obs.integration or not (
            obs.ci == "success" or (obs.ci == "not_applicable" and bool(obs.ci_na_reason.strip()))
    )):
        return result("POST_MERGE_CI_UNVERIFIED")
    try:
        if not obs.repository or not obs.remote_url:
            return result("IDENTITY_UNKNOWN")
        if obs.candidate == obs.target or obs.candidate in ("main", "master"):
            return result("PROTECTED_OR_UNKNOWN_REF")
        for name in (obs.target, obs.candidate):
            if not name or git(repo, "check-ref-format", "refs/heads/" + name).returncode:
                return result("INVALID_REF")
        if output(repo, "remote", "get-url", "origin") != obs.remote_url:
            return result("REMOTE_MISMATCH")
        if output(repo, "rev-parse", "--is-shallow-repository") != "false":
            return result("SHALLOW_REPOSITORY")
        if output(repo, "for-each-ref", "--format=%(refname)", "refs/replace"):
            return result("REPLACED_GRAPH")
        grafts = Path(output(repo, "rev-parse", "--git-path", "info/grafts"))
        if not grafts.is_absolute():
            grafts = Path(repo) / grafts
        if grafts.exists():
            return result("REPLACED_GRAPH")
        for sha in (obs.merged_head, obs.integration):
            if len(sha) not in (40, 64) or any(c not in "0123456789abcdef" for c in sha):
                return result("INVALID_SHA")
            if output(repo, "rev-parse", "--verify", sha + "^{commit}") != sha:
                return result("INVALID_SHA")
        # Explicit non-forced fetch. Never accept an old tracking tip on failure.
        refspecs = [f"refs/heads/{name}:refs/remotes/origin/{name}"
                    for name in (obs.target, obs.candidate)]
        fetched = git(repo, "fetch", "--no-tags", "--no-write-fetch-head",
                      "--refmap=", "origin", *refspecs)
        if fetched.returncode:
            return result("FETCH_FAILED")
        target = output(repo, "rev-parse", "--verify", "refs/remotes/origin/" + obs.target)
        local = output(repo, "rev-parse", "--verify", "refs/heads/" + obs.candidate)
        remote = output(repo, "rev-parse", "--verify", "refs/remotes/origin/" + obs.candidate)
        receipt.update(target_tip=target, local_tip=local, remote_tip=remote)
        if not ancestor(repo, obs.integration, target):
            return result("INTEGRATION_NOT_ON_TARGET")
        if not ancestor(repo, obs.merged_head, target):
            return result("LEGACY_NON_ANCESTOR")
        if local != obs.merged_head or remote != obs.merged_head:
            return result("CANDIDATE_TIP_CHANGED")
        if not ancestor(repo, local, target) or not ancestor(repo, remote, target):
            return result("CANDIDATE_NON_ANCESTOR")
        # Verify merge commit parentage, not merely historical containment.
        parents = output(repo, "rev-list", "--parents", "-n", "1", obs.integration).split()
        if len(parents) != 3 or parents[2] != obs.merged_head:
            return result("MERGE_PARENT_UNVERIFIED")
        trees = worktrees(repo)
        for index, item in enumerate(trees):
            branch = item.get("branch")
            if branch == "refs/heads/" + obs.candidate:
                path = item["worktree"]
                receipt["worktrees"].append(path)
                if index == 0 or "locked" in item or "prunable" in item:
                    return result("WORKTREE_LOCKED_OR_PRIMARY")
                if item.get("HEAD") != local or not clean(path):
                    return result("WORKTREE_DIRTY_OR_UNKNOWN")
            elif item.get("HEAD") == local and "detached" in item:
                return result("DETACHED_DEPENDENCY")
        if len(receipt["worktrees"]) > 1:
            return result("MULTIPLE_CANDIDATE_WORKTREES")
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
        return result("OBSERVATION_FAILED")
    return result("ALL_OBSERVED_GATES_PASS", "ELIGIBLE")


def settings_drift(settings):
    required = {"allow_merge_commit": True, "allow_squash_merge": False,
                "allow_rebase_merge": False, "delete_branch_on_merge": False}
    return {key: "PASS" if settings.get(key) is value else "HOLD"
            for key, value in required.items()}
